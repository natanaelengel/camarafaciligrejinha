"""Leitura das páginas públicas da Câmara de Igrejinha.

Funções puras: recebem HTML (texto) e devolvem dicionários.
Nenhuma faz requisição; quem busca as páginas é o coletar.py.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

BASE_PROPOSICOES = "https://igrejinha.votacaoeletronica.inf.br/"
BASE_SITE = "https://igrejinha.rs.leg.br/"

# Tipos de proposição de iniciativa exclusiva do Executivo.
SIGLAS_SO_EXECUTIVO = {"PL", "PCE", "VTT", "ME"}

# Palavras que indicam o desfecho de uma proposição na tramitação.
# A ordem importa: o primeiro padrão que casar define a categoria.
SITUACOES = [
    # "Prejudicado por Aprovação do Substitutivo": o texto do vereador foi aprovado na forma de substitutivo.
    ("aprovada_por_substitutivo", r"prejudicad\w* por aprova\w* d[oa] substitutiv"),
    ("rejeitada", r"\brejeitad"),
    ("indeferida", r"\bindeferid"),
    ("aprovada", r"\baprovad"),
    ("deferida", r"\bdeferid"),
    ("retirada", r"\bretirad"),
    ("arquivada", r"\barquivad"),
    ("vetada", r"\bvetad|\bveto\b"),
    ("promulgada", r"\bpromulgad"),
    ("sancionada", r"\bsancionad"),
]


def _texto(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _data_br(s: str) -> str | None:
    """'09/12/2026' -> '2026-12-09' (ISO)."""
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    if not m:
        return None
    d, mth, a = m.groups()
    try:
        return date(int(a), int(mth), int(d)).isoformat()
    except ValueError:
        return None


def _id_da_url(href: str, chave: str = "id") -> int | None:
    q = parse_qs(urlparse(href).query)
    try:
        return int(q[chave][0])
    except (KeyError, ValueError, IndexError):
        m = re.search(r"/id/(\d+)", href)
        return int(m.group(1)) if m else None


# ---------------------------------------------------------------- proposições

def ler_lista_proposicoes(html: str) -> dict:
    """Página de lista (?sec=nlistaproposicoes&ano=AAAA&page=N)."""
    soup = BeautifulSoup(html, "html.parser")
    itens = []
    for a in soup.select('a[href*="sec=proposicao"]'):
        pid = _id_da_url(a.get("href", ""))
        if pid is None:
            continue
        titulo = _texto(a.select_one(".pe_tit") or a)
        itens.append({"id": pid, "titulo": titulo, **_separar_titulo(titulo)})

    total = None
    for h in soup.select("h4.block-title"):
        m = re.search(r"(\d+)\s+Proposi", _texto(h))
        if m:
            total = int(m.group(1))

    paginas = [
        int(m.group(1))
        for a in soup.select('a[href*="page="]')
        if (m := re.search(r"page=(\d+)", a.get("href", "")))
    ]
    return {
        "total": total,
        "ultima_pagina": max(paginas) if paginas else 0,
        "itens": itens,
    }


def _separar_titulo(titulo: str) -> dict:
    """'PV 079/2026 - Reconhece ...' -> sigla, número, ano e ementa."""
    m = re.match(r"^\s*([A-ZÇ]+)\s+(\d+)\s*/\s*(\d{4})\s*-\s*(.*)$", titulo, re.S)
    if not m:
        return {"sigla": None, "numero": None, "ano": None, "ementa": titulo}
    sigla, num, ano, ementa = m.groups()
    return {"sigla": sigla, "numero": int(num), "ano": int(ano), "ementa": ementa.strip()}


def _classificar_autor(nome: str) -> str:
    n = nome.lower()
    if n.startswith("ver"):
        return "vereador"
    if "executivo" in n or "prefeit" in n:
        return "executivo"
    if n.startswith("mesa"):
        return "mesa"
    if n.startswith("comiss"):
        return "comissao"
    if n.startswith("bancada"):
        return "bancada"
    return "outro"


def _limpar_nome_autor(nome: str) -> tuple[str, str | None]:
    """'Ver.ª Patricia Silvana Wallauer (PL)' -> ('Patricia Silvana Wallauer', 'PL')."""
    partido = None
    m = re.search(r"\(([^()]*)\)\s*$", nome)
    if m:
        partido = PARTIDOS.get(m.group(1).strip(), m.group(1).strip()) or None
        nome = nome[: m.start()].strip()
    nome = re.sub(r"^Ver\.?(ª|a)?\s+", "", nome)
    return re.sub(r"\s+", " ", nome).strip(), partido


# Texto padrão do formulário do site quando ninguém foi escolhido: não é um autor.
PLACEHOLDER = "Selecione o Proponente"


def limpar_autores(autores: list[dict]) -> list[dict]:
    """Corrige registros já salvos: tira o "Selecione o Proponente" que o site às vezes publica."""
    out = []
    for a in autores:
        nome = a.get("nome", "")
        if nome == PLACEHOLDER:
            continue
        if PLACEHOLDER in nome:
            bruto = re.sub(r"\s+e\s+" + PLACEHOLDER + r"\s*$", "", nome)
            novo, partido = _limpar_nome_autor(bruto)
            a = {**a, "nome": novo, "partido": a.get("partido") or partido}
        out.append(a)
    return out


# O mesmo partido aparece escrito de jeitos diferentes nas fontes.
PARTIDOS = {"Progressistas": "PP", "União Brasil": "UNIÃO", "UNIÃO BRASIL": "UNIÃO"}


def ler_proposicao(html: str, pid: int) -> dict:
    """Página de detalhe (?sec=proposicao&id=N)."""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("div.proposicao") or soup

    titulo = _texto(box.select_one("h1"))
    dados = {"id": pid, "url": f"{BASE_PROPOSICOES}?sec=proposicao&id={pid}", "titulo": titulo}
    dados.update(_separar_titulo(titulo))

    # Autores: preferir os links; cair no texto se não houver link.
    autores = []
    h3 = box.select_one("h3")
    if h3:
        links = h3.select('a[href*="nproponente"]')
        brutos = [(_texto(a), _id_da_url(a.get("href", ""))) for a in links]
        if not brutos:
            txt = re.sub(r"^Proponentes?:\s*", "", _texto(h3))
            # Só separa onde começa outro autor ("... e Ver. Fulano", "..., Comissão ..."),
            # para não cortar nomes como "Comissão de Constituição e Justiça".
            inicio = r"(?=(?:Ver\.|Comiss|Mesa|Bancada|Executivo|Selecione))"
            brutos = [(p.strip(), None) for p in re.split(r",\s*" + inicio + r"|\s+e\s+" + inicio, txt) if p.strip()]
        for bruto, id_prop in brutos:
            if PLACEHOLDER in bruto:  # campo do formulário do site deixado sem escolher
                continue
            nome, partido = _limpar_nome_autor(bruto)
            autores.append({
                "nome": nome,
                "partido": partido,
                "tipo": _classificar_autor(bruto),
                "id_proponente": id_prop,
            })
    # O site às vezes deixa "Proponente:" em branco. Nos tipos que só o Executivo
    # pode propor, registramos o Executivo, marcando que foi inferido.
    if not autores and dados.get("sigla") in SIGLAS_SO_EXECUTIVO:
        autores.append({"nome": "Executivo Municipal", "partido": None, "tipo": "executivo",
                        "id_proponente": None, "inferido": True})
    dados["autores"] = autores

    # Tipo e datas
    info = _texto(box.select_one("#collapseProp"))
    m = re.search(r"Tipo de Proposição:\s*(.+?)(?:\s+Início|$)", info)
    dados["tipo"] = m.group(1).strip() if m else None
    m = re.search(r"Início da Tramitação da Proposição:\s*(\d{2}/\d{2}/\d{4})", info)
    dados["inicio_tramitacao"] = _data_br(m.group(1)) if m else None
    m = re.search(r"Última Movimentação da Proposição:\s*(\d{2}/\d{2}/\d{4})", info)
    dados["ultima_movimentacao"] = _data_br(m.group(1)) if m else None

    # Documentos (Publicações Relacionadas)
    docs = []
    for a in box.select("#collapsePubl a[href]"):
        docs.append({"nome": _texto(a), "url": urljoin(BASE_PROPOSICOES, a["href"])})
    dados["documentos"] = docs

    # Tramitação
    tramites = []
    for tr in box.select("#tbl_tramite tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        links = [urljoin(BASE_PROPOSICOES, a["href"]) for a in tds[2].select("a[href]")] if len(tds) > 2 else []
        tramites.append({"data": _data_br(_texto(tds[0])), "texto": _texto(tds[1]), "links": links})
    dados["tramitacao"] = tramites

    dados.update(_resumir_tramitacao(tramites))
    return dados


def _resumir_tramitacao(tramites: list[dict]) -> dict:
    situacao, data_situacao, texto_situacao = "em_tramitacao", None, None
    unanimidade = False
    placar = None
    for t in tramites:  # percorre em ordem; o último desfecho vale
        txt = t["texto"].lower()
        if txt.startswith(("cadastrado", "protocolado", "apreciação em plenário")):
            continue
        for nome, padrao in SITUACOES:
            if re.search(padrao, txt):
                situacao, data_situacao, texto_situacao = nome, t["data"], t["texto"]
                unanimidade = "unanimidade" in txt
                m = re.search(r"(\d+)\s*x\s*(\d+)", txt)  # "Aprovado por 7x1"
                placar = f"{m.group(1)}x{m.group(2)}" if m else None
                break

    # "Aprovada" vale mesmo quando o último passo é sanção ou promulgação.
    aprovada = False
    for t in tramites:
        txt = t["texto"].lower()
        if re.search(r"\baprovad|\bsancionad|\bpromulgad|prejudicad\w* por aprova\w* d[oa] substitutiv", txt):
            aprovada = True
        if re.search(r"\brejeitad", txt):
            aprovada = False

    datas_plenario = [
        _data_br(t["texto"]) for t in tramites
        if t["texto"].lower().startswith("apreciação em plenário")
    ]
    enviada = any("encaminhado para o executivo" in t["texto"].lower() for t in tramites)
    respondida = any(t["texto"].lower().startswith("resposta") for t in tramites)
    return {
        "situacao": situacao,
        "situacao_texto": texto_situacao,
        "situacao_data": data_situacao,
        "aprovada": aprovada,
        "unanimidade": unanimidade,
        "placar": placar,
        "datas_plenario": [d for d in datas_plenario if d],
        "encaminhada_executivo": enviada,
        "respondida_executivo": respondida if enviada else None,
    }


# ------------------------------------------------------------------- sessões

def ler_lista_sessoes(html: str) -> list[dict]:
    """Página de plenárias de um ano (igrejinha.rs.leg.br/plenaria?ano=AAAA)."""
    soup = BeautifulSoup(html, "html.parser")
    out, vistos = [], set()
    for a in soup.select('a[href*="plenaria/visualizar"]'):
        sid = _id_da_url(a["href"])
        if sid is None or sid in vistos:
            continue
        vistos.add(sid)
        box = a.find_parent(class_="box")
        txt = _texto(box) if box else _texto(a)
        m = re.search(r"presentes:\s*(\d+)\s*/\s*(\d+)", txt)
        out.append({
            "id": sid,
            "titulo": a.get("title") or _texto(a),
            "url": a["href"],
            "presentes_resumo": f"{m.group(1)}/{m.group(2)}" if m else None,
        })
    return out


def ler_sessao(html: str, sid: int, url: str | None = None) -> dict:
    """Página de detalhe de uma sessão plenária."""
    soup = BeautifulSoup(html, "html.parser")
    corpo = soup.select_one("#plenarias") or soup

    titulo = _texto(soup.select_one("h1"))
    texto = _texto(corpo)

    def campo(rotulo):
        m = re.search(rotulo + r":\s*(.+?)(?=\s+(?:Data|Hora inicial|Hora final|Pauta|Ata|Localização)\b|$)", texto)
        return m.group(1).strip() if m else None

    tipo = None
    for t in ("Sessão Extraordinária", "Sessão Solene", "Sessão Especial", "Sessão Ordinária",
              "Reunião Extraordinária", "Reunião Ordinária", "Audiência Pública"):
        if t.lower() in titulo.lower():
            tipo = t
            break
    m = re.match(r"\s*(\d+)", titulo)

    pauta = corpo.select_one('a[title*="Pauta"], a[title*="Pàuta"]')
    ata = corpo.select_one('a[title*="Ata"]')
    video = soup.select_one('iframe[src*="youtube"], a[href*="youtube.com/watch"], a[href*="youtu.be"]')

    presencas = []
    for b in soup.select(".box-present"):
        link = b.select_one('a[href*="/vereador/"]')
        nome = _texto(b.select_one("p.mb0")) or (link.get("title") if link else "")
        status_txt = _texto(b).replace(nome, "").strip()
        s = status_txt.lower()
        if "não compareceu" in s or "nao compareceu" in s or "ausente" in s:
            status = "ausente"
        elif "justific" in s:
            status = "ausencia_justificada"
        elif "compareceu" in s or "presente" in s:
            status = "presente"
        else:
            status = "desconhecido"
        presencas.append({
            "nome": nome,
            "id_vereador_site": int(m_id.group(1)) if link and (m_id := re.search(r"/vereador/(\d+)", link["href"])) else None,
            "status": status,
            "status_texto": status_txt,
        })

    return {
        "id": sid,
        "url": url or f"{BASE_SITE}plenaria/visualizar/id/{sid}/",
        "titulo": titulo,
        "tipo": tipo,
        "numero": int(m.group(1)) if m else None,
        "data": _data_br(campo("Data") or ""),
        "hora_inicial": campo("Hora inicial"),
        "hora_final": campo("Hora final"),
        "pauta_pdf": pauta["href"] if pauta else None,
        "ata_pdf": ata["href"] if ata else None,
        "video": (video.get("src") or video.get("href")) if video else None,
        "presencas": presencas,
    }


def agora_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
