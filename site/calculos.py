"""Calcula tudo o que o site mostra, a partir dos dados coletados.

Nada aqui é escrito à mão: cada número sai das proposições, sessões, gastos e do
CSV de recursos anunciados. As únicas entradas manuais ficam em dados/site/.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date

from coletor import config, nomes
from coletor import numeros_painel as npn

SITE = config.DADOS / "site"

# Tipo de trabalho de cada sigla (o mesmo agrupamento em todo o site).
FUNCOES = [
    ("conserto", "Pedidos de conserto e serviço", "#D08A2E", {"PDP", "IND"},
     "O vereador pede uma obra ou serviço. A Prefeitura decide se faz."),
    ("homenagens", "Homenagens e posicionamentos", "#9AA5AE", {"VC", "VP", "MOC"},
     "Votos de parabéns, de pesar e moções de apoio ou repúdio."),
    ("requerimentos", "Requerimentos", "#5B6670", {"REQ", "REC"},
     "Pedidos formais: ofícios a outros órgãos, audiências, licenças, recursos."),
    ("perguntas", "Perguntas oficiais à Prefeitura", "#2C7A9E", {"PINF"},
     "Pedidos de informação: a forma de fiscalizar o Executivo."),
    ("mudancas", "Mudanças em projetos", "#6FB7A8", {"EM", "PS"},
     "Emendas e substitutivos a projetos em votação."),
    ("leis", "Projetos de lei", "#0E6B6B", npn.LEI_CAMARA, ""),
    ("resolucoes", "Resoluções e decretos", "#1F4E8C", {"PR", "DL"}, ""),
]
MINUSC = {"conserto": "pedidos de conserto e serviço à Prefeitura", "perguntas": "perguntas oficiais à Prefeitura",
          "requerimentos": "requerimentos", "homenagens": "homenagens e posicionamentos",
          "mudancas": "mudanças em projetos", "leis": "projetos de lei", "resolucoes": "resoluções e decretos"}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
                "outubro", "novembro", "dezembro"]
URL_PROP = "https://igrejinha.votacaoeletronica.inf.br/?sec=proposicao&id={}"


# ------------------------------------------------------------------ formatação

def br(n: float, casas: int = 0) -> str:
    s = f"{n:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(a: float, t: float, casas: int = 1) -> str:
    if not t:
        return "0%"
    v = 100 * a / t
    if casas and abs(v - round(v)) < 1e-9 and round(v) == 100:
        return "100%"
    return br(v, casas) + "%"


def data_br(d: str | None) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""


def reais_curto(v: float) -> str:
    """R$ 7,2 milhões / R$ 800 mil."""
    if v >= 1_000_000:
        s = br(v / 1_000_000, 2).rstrip("0").rstrip(",")
        return f"R$ {s} {'milhão' if v < 2_000_000 else 'milhões'}"
    return f"R$ {br(round(v / 1000))} mil"


def reais(v: float) -> str:
    return "R$ " + br(round(v))


def lista_pt(itens: list[str]) -> str:
    itens = [i for i in itens if i]
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def plural(n: int, um: str, varios: str) -> str:
    return um if n == 1 else varios


def largura(v: float, maximo: float, minimo: float = 0.5) -> str:
    if not maximo:
        return "0%"
    return f"{max(minimo, 100 * v / maximo):.1f}%" if v else "0%"


# ------------------------------------------------------------------ carga

def _ler_json(caminho, padrao=None):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return padrao


def carregar():
    props = npn._carregar(config.PASTA_PROPOSICOES)
    sessoes = [s for s in npn._carregar(config.PASTA_SESSOES) if s.get("data") and s.get("presencas")]
    sessoes.sort(key=lambda s: (s["data"], s["id"]))
    todos = [a["nome"] for p in props for a in p.get("autores", []) if a["tipo"] == "vereador"]
    todos += [x["nome"] for s in sessoes for x in s.get("presencas", [])]
    mapa = nomes.unificar(todos)
    cfg = _ler_json(SITE / "vereadores.json")["vereadores"]
    resumos = _ler_json(SITE / "resumos_leis.json", {})
    conferidos = _ler_json(SITE / "recursos_conferidos.json", {}).get("conferidos", {})
    recursos = []
    arq = config.DADOS / "recursos" / "recursos_anunciados_2025_2026.csv"
    if arq.exists():
        with arq.open(encoding="utf-8-sig") as f:
            recursos = list(csv.DictReader(f))
    gastos = {}
    for g in sorted((config.DADOS / "gastos").glob("gastos_*.json")):
        d = _ler_json(g)
        if d and d.get("ano"):
            gastos[int(d["ano"])] = d
    execucao = _ler_json(config.DADOS / "ultima_execucao.json", {}) or {}
    return dict(props=props, sessoes=sessoes, mapa=mapa, cfg=cfg, resumos=resumos, conferidos=conferidos,
                recursos=recursos, gastos=gastos, execucao=execucao)


def funcao_da_sigla(sigla: str, executivo: bool) -> str | None:
    if executivo:
        return None
    for chave, _, _, siglas, _ in FUNCOES:
        if sigla in siglas:
            return chave
    return None


def resumir_ementa(e: str) -> str:
    """Resumo automático para projetos que ainda não têm resumo escrito à mão."""
    e = re.sub(r",?\s*e dá outras providências\.?", "", e, flags=re.I)
    e = re.sub(r"\s+no Município de Igrejinha", "", e)
    e = e.strip().rstrip(".")
    return (e[:220].rsplit(" ", 1)[0] + "…") if len(e) > 230 else e + "."


def resumir_pedido(e: str) -> str:
    e = re.sub(r"^Solicitam? ao Executivo (que )?", "Pede ", e)
    e = re.sub(r"^Sugerem? ao Executivo ", "Sugere ", e)
    e = re.sub(r"^Questiona(m)? ao Executivo ", "Pergunta ", e)
    return e


# ------------------------------------------------------------------ linguagem simples

TIPO_SIMPLES = {
    "PV": "Projeto de lei", "PCL": "Projeto de lei", "PL": "Projeto de lei da Prefeitura", "PCE": "Projeto de lei da Prefeitura",
    "PELO": "Mudança na Lei Orgânica, a lei principal da cidade", "EM": "Emenda: mudança em um projeto",
    "PS": "Substitutivo: nova versão de um projeto", "ME": "Mudança da Prefeitura em um projeto dela",
    "VTT": "Veto do prefeito", "PR": "Regra interna da Câmara", "DL": "Decisão da Câmara",
    "PINF": "Pergunta oficial à Prefeitura", "IND": "Sugestão à Prefeitura", "PDP": "Pedido à Prefeitura",
    "REQ": "Requerimento", "REC": "Recurso", "VC": "Parabéns da Câmara", "VP": "Pêsames da Câmara", "MOC": "Posição da Câmara",
}
_REF_SIGLA = {"PLL": "PV", "PL": "PL", "PLC": "PCE", "PLE": "PL", "PCL": "PCL", "PV": "PV", "PCE": "PCE"}


_VERBOS = ("informe|providencie|verifique|estude|realize|faça|encaminhe|envie|tome|avalie|analise|disponibilize|promova|"
           "intensifique|instale|execute|efetue|proceda|viabilize|reforce|retome|implante|crie|forneça|apresente|adote|"
           "amplie|substitua|recupere|conserte|repare|limpe|pinte|sinalize|construa|regularize|notifique|fiscalize|"
           "mantenha|garanta|inclua|retire|remova|realoque|desobstrua|pavimente|ilumine|coloque|melhore|atenda|responda")


def _min(s):
    return s[:1].lower() + s[1:] if s and not s[:2].isupper() else s


def _limpa(e):
    e = re.sub(r"\s+", " ", e or "").strip()
    e = re.sub(r",?\s*e dá outras providências\.?", "", e, flags=re.I)
    e = re.sub(r",?\s*(na forma )?que especifica(m)?\b", "", e, flags=re.I)
    e = re.sub(r",?\s*no âmbito do Município de Igrejinha,?", "", e, flags=re.I)
    e = re.sub(r"\s+no Município de Igrejinha", "", e)
    e = re.sub(r"\bo [Pp]oder [Ee]xecutivo( [Mm]unicipal)?\b", "a Prefeitura", e)
    e = re.sub(r"\bao (Poder )?Executivo( Municipal)?\b", "à Prefeitura", e)
    e = re.sub(r"\bdo (Poder )?Executivo( Municipal)?\b", "da Prefeitura", e)
    e = re.sub(r"\bpelo (Poder )?Executivo( Municipal)?\b", "pela Prefeitura", e)
    return e.strip().rstrip(".").strip()


_LEI_REF = (r"^(Altera e inclui|Altera e acrescenta|Inclui e altera|Altera|Acrescenta|Inclui|Insere|Revoga)\b.*?"
             r"\b(?:Lei(?: Municipal| Complementar)?|LC)\s*(?:Municipal\s*)?n?[º°o.]*\s*[\d.]+(?:/\d+)?"
             r"(?:,?\s*de\s*\d{1,2}º? de \w+ de \d{4}|,?\s*de\s*\d{2}/\d{2}/\d{4})?,?\s*")
_RE_LEI_CITADA = re.compile(_LEI_REF + "(?:que\\s*[\u201c\"]?|[\u201c\"])(?P<x>[^\u201d\"]+)")


def _simplifica_lei(e, apos_que=False):
    """Troca fórmulas jurídicas comuns por frases do dia a dia. apos_que: a frase vai depois de 'projeto que'."""
    if re.search(r"Orça a Receita e fixa a Despesa", e, re.I):
        ano = re.search(r"exercício de (\d{4})", e)
        a = ano[1] if ano else "o próximo ano"
        return (f"trata do orçamento da cidade para {a} (Lei Orçamentária Anual)" if apos_que else
                f"Orçamento da cidade para {a}: quanto a Prefeitura prevê arrecadar e gastar (Lei Orçamentária Anual)")
    if re.search(r"diretrizes orçamentárias", e, re.I):
        ano = re.search(r"(\d{4})", e)
        a = " de " + ano[1] if ano else ""
        return (f"define as regras para montar o orçamento da cidade{a} (Lei de Diretrizes Orçamentárias)" if apos_que else
                f"Regras para montar o orçamento da cidade{a} (Lei de Diretrizes Orçamentárias)")
    if re.search(r"Plano Plurianual", e, re.I) and re.match(r"^(Dispõe|Institui|Estabelece)", e, re.I):
        return ("trata do plano de investimentos da cidade para quatro anos (Plano Plurianual)" if apos_que else
                "Plano de investimentos da cidade para quatro anos (Plano Plurianual)")
    m = _RE_LEI_CITADA.match(e)
    if m:
        verbo = {"altera": "Muda a lei que", "acrescenta": "Acrescenta regras à lei que", "inclui": "Acrescenta regras à lei que",
                 "insere": "Acrescenta regras à lei que", "revoga": "Revoga um trecho da lei que"}.get(m[1].split()[0].lower(), "Muda a lei que")
        resto = m["x"].strip().rstrip(".").strip()
        if not resto or len(resto) < 8:
            return e
        resto = _simplifica_lei(resto, apos_que=True)
        return f"{verbo} {_min(resto)}"
    e = re.sub(r"^Denomina (via pública|rua|logradouro|estrada|travessa)\b", "Dá nome a uma rua", e, flags=re.I)
    e = re.sub(r"^Denomina (a )?praça\b", "Dá nome a uma praça", e, flags=re.I)
    e = re.sub(r"^Denomina\b", "Dá nome a", e)
    e = re.sub(r"^Institui\b", "Cria", e)
    e = re.sub(r"^Dispõe sobre (o|a|os|as)\b", lambda m: "Trata d" + m[1], e, flags=re.I)
    e = re.sub(r"^Dispõe sobre\b", "Trata de", e, flags=re.I)
    # leis citadas: nome conhecido no lugar do número; data por extenso vira só o ano
    e = re.sub(r"\ba Lei (?:Municipal |Complementar )?n?[º°]?\s*[\d.]+,?\s*de\s*\d{1,2}º? de \w+ de \d{4}\s*\((Lei [^)]+)\)", r"a \1", e)
    e = re.sub(r"\ba Lei (?:Municipal |Complementar )?n?[º°]?\s*[\d.]+,?\s*de\s*\d{1,2}º? de \w+ de \d{4}\s*\(([^)]+)\)", r"a lei “\1”", e)
    e = re.sub(r"\bn[º°]\s*([\d.]+),?\s*de\s*\d{1,2}º? de \w+ de (\d{4})", r"\1/\2", e)
    return e


def _corta(e, n=230):
    return (e[:n].rsplit(" ", 1)[0] + "…") if len(e) > n + 10 else e + "."


def frase_simples(p, resumos=None, achar=None):
    """Uma frase em linguagem simples dizendo o que o documento faz. achar(sigla, numero, ano) -> proposição."""
    s, e = p.get("sigla", ""), p.get("ementa", "")
    resumos = resumos or {}
    if str(p.get("id")) in resumos:
        return resumos[str(p["id"])]
    e0 = _limpa(e)

    def alvo(texto):
        """O 'que ...' do projeto alterado: usa o resumo escrito à mão dele, se houver."""
        m = re.search(r"\b(PLL|PLC|PLE|PL|PCL|PV|PCE)\s*n?[º°o.]*\s*0*(\d+)\s*/\s*(\d{2,4})", texto)
        if m and achar:
            ano = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
            ref = achar(_REF_SIGLA.get(m[1], m[1]), int(m[2]), ano)
            if ref and str(ref["id"]) in resumos:
                return _min(resumos[str(ref["id"])].rstrip("."))
        m2 = re.search(r",\s*que\s+(.+)$", texto)
        if m2:
            return _min(_simplifica_lei(m2[1], apos_que=True))
        if m and achar:
            ref = achar(_REF_SIGLA.get(m[1], m[1]), int(m[2]), int(m[3]) + (2000 if len(m[3]) == 2 else 0))
            if ref:
                return _min(_simplifica_lei(_limpa(ref.get("ementa", "")), apos_que=True))
        return None

    if s == "EM":
        tipo = (re.match(r"^E+MENDA\s+(\w+)", e0, re.I) or [None, ""])[1].lower()
        verbo = {"modificativa": "Muda um trecho do projeto", "aditiva": "Acrescenta um trecho ao projeto",
                 "supressiva": "Tira um trecho do projeto", "substitutiva": "Troca um trecho do projeto",
                 "aglutinativa": "Junta trechos do projeto"}.get(tipo, "Muda o projeto")
        a = alvo(e0)
        return _corta(f"{verbo} que {a}" if a else f"{verbo} indicado no documento")
    if s == "PS":
        a = alvo(e0)
        return _corta(f"Propõe uma nova versão completa do projeto que {a}" if a else "Propõe uma nova versão completa de um projeto")
    if s == "ME":
        tipo = (re.match(r"^Mensagem\s+(\w+)", e0, re.I) or [None, ""])[1].lower()
        verbo = {"retificativa": "A Prefeitura corrigiu o próprio projeto", "substitutiva": "A Prefeitura enviou uma nova versão do projeto",
                 "aditiva": "A Prefeitura acrescentou um trecho ao projeto", "supressiva": "A Prefeitura retirou um trecho do projeto"
                 }.get(tipo, "A Prefeitura mudou o projeto")
        a = alvo(e0)
        return _corta(f"{verbo} que {a}" if a else verbo)
    if s == "VTT":
        parcial = re.search(r"parcial", e0, re.I)
        a = alvo(e0)
        v = "O prefeito vetou parte do projeto" if parcial else "O prefeito vetou o projeto"
        return _corta(f"{v} que {a}" if a else v)
    if s in ("IND", "PDP", "PINF"):
        e1 = re.sub(r"^Sugerem? ", "Sugere ", e0)
        e1 = re.sub(r"^Solicitam? ", "Pede ", e1)
        e1 = re.sub(r"^Questiona(m)? à Prefeitura ", "Pergunta à Prefeitura ", e1)
        e1 = re.sub(r"^(Pede|Sugere) à Prefeitura (que )?(" + _VERBOS + r")\b", r"\1 que a Prefeitura \3", e1)
        e1 = re.sub(r"^(Pede|Sugere) à Prefeitura que ", r"\1 que a Prefeitura ", e1)
        return _corta(e1)
    if s == "REQ":
        e1 = re.sub(r"^(Requer(em)?|Solicitam?) (o )?envio de (um )?ofício (a|ao|à|aos|às) ", r"Pede que a Câmara envie um ofício \5 ", e0)
        e1 = re.sub(r"^Solicitam? ", "Pede ", e1)
        e1 = re.sub(r"^Solicitam? à Mesa Diretora", "Pede à Mesa Diretora da Câmara", e1)
        return _corta(e1)
    if s == "VC":
        m = re.match(r"^(Ao|À|Aos|Às|A)\s+(.+?),?\s+(pel[oa]s?\s.+)$", e0)
        if m:
            art = {"Ao": "o", "À": "a", "Aos": "os", "Às": "as", "A": ""}[m[1]]
            return _corta(f"Parabeniza {art + ' ' if art else ''}{m[2]} {m[3]}")
        return _corta("Parabeniza " + _min(e0))
    if s == "VP":
        m = re.match(r"^Aos familiares d[eoa]s?\s+(.+?),\s*como", e0)
        if m:
            return f"Lamenta a morte de {m[1]} e presta condolências à família."
        return _corta("Lamenta " + _min(e0))
    if s == "MOC":
        e1 = re.sub(r"^Moção de Apoio\s+", "A Câmara declara apoio ", e0)
        e1 = re.sub(r"^Moção de Repúdio\s+", "A Câmara declara repúdio ", e1)
        e1 = re.sub(r"^Moção de Apelo\s+", "A Câmara faz um apelo ", e1)
        e1 = re.sub(r"^Moção de (Aplauso|Congratulações)\s+", "A Câmara aplaude ", e1)
        e1 = re.sub(r"^Moção de Solidariedade\s+", "A Câmara declara solidariedade ", e1)
        return _corta(e1)
    return _corta(_simplifica_lei(e0))


def _indice_props(props):
    idx = {}
    for p in props:
        try:
            idx[(p["sigla"], int(p["numero"]), int(p["ano"]))] = p
        except (KeyError, TypeError, ValueError):
            pass
    return lambda s, n, a: idx.get((s, n, a))


# ------------------------------------------------------------------ cálculo principal

def calcular() -> dict:
    D = carregar()
    props, sessoes, mapa = D["props"], D["sessoes"], D["mapa"]
    hoje = date.today()
    nome_cfg = {v["nome"]: v for v in D["cfg"]}

    def canon(nome):
        return mapa.get(nome, nome)

    # ---------- totais gerais
    por_ano = Counter(p.get("ano") for p in props)
    anos = sorted(a for a in por_ano if a)
    total = len(props)

    leis = {"camara": Counter(), "prefeitura": Counter()}
    substitutivos = rua_camara = 0
    for p in props:
        d = npn._destino_lei(p)
        if not d:
            continue
        r = npn._resultado_lei(p)
        leis[d]["total"] += 1
        leis[d][r] += 1
        if d == "camara":
            if p.get("situacao") == "aprovada_por_substitutivo":
                substitutivos += 1
            if npn._denomina(p):
                rua_camara += 1

    # pedidos e perguntas à Prefeitura
    resp = {"conserto": Counter(), "perguntas": Counter()}
    dias = []
    for p in props:
        s = p.get("sigla")
        k = "conserto" if s in ("PDP", "IND") else "perguntas" if s == "PINF" else None
        if not k:
            continue
        r = npn._resposta(p)
        resp[k]["total"] += 1
        resp[k][r] += 1
        envio, chegou = npn._datas_resposta(p)
        if envio and chegou:
            dias.append((chegou - envio).days)
        elif envio and r == "sem_resposta" and (hoje - envio).days > 30:
            resp[k]["atrasados"] += 1
    dias.sort()
    mediana = dias[len(dias) // 2] if dias else None

    # grupos de trabalho
    grupos_n = Counter()
    for p in props:
        s, exe = p.get("sigla"), npn._e_executivo(p)
        if exe:
            grupos_n["prefeitura"] += 1
        elif s in npn.LEI_CAMARA | {"PR", "DL"}:
            grupos_n["vereadores"] += 1
        else:
            grupos_n[funcao_da_sigla(s, False) or "outros"] += 1
    lp, lc = leis["prefeitura"]["total"], leis["camara"]["total"]
    grupos = [
        ("Pedidos de conserto e serviço", grupos_n["conserto"], "#D08A2E", FUNCOES[0][4]),
        ("Homenagens e posicionamentos", grupos_n["homenagens"], "#9AA5AE", FUNCOES[1][4]),
        ("Requerimentos", grupos_n["requerimentos"], "#5B6670", FUNCOES[2][4]),
        ("Projetos da Prefeitura", grupos_n["prefeitura"], "#1F4E8C",
         f"{lp} projetos de lei, mais mensagens e vetos do prefeito."),
        ("Projetos dos vereadores", grupos_n["vereadores"], "#0E6B6B",
         f"{lc} projetos de lei, mais resoluções e decretos. {rua_camara} só dão nome a ruas."),
        ("Perguntas oficiais à Prefeitura", grupos_n["perguntas"], "#2C7A9E", FUNCOES[3][4]),
        ("Mudanças em projetos", grupos_n["mudancas"], "#6FB7A8", FUNCOES[4][4]),
    ]
    if grupos_n["outros"]:
        grupos.append(("Outros", grupos_n["outros"], "#C9CED2", "Documentos que não se encaixam nos grupos acima."))
    grupos.sort(key=lambda g: -g[1])
    gmax = max(g[1] for g in grupos) if grupos else 1
    grupos = [dict(nome=n, n=br(v), pct=pct(v, total), largura=largura(v, gmax), cor=c, explica=e)
              for n, v, c, e in grupos]

    # ---------- sessões e presença
    horas = sum(npn._duracao(s) for s in sessoes)
    pres = defaultdict(dict)
    for s in sessoes:
        for x in s["presencas"]:
            pres[canon(x["nome"])][s["id"]] = x["status"]
    na_lista_total = sum(len(v) for v in pres.values())
    presentes_total = sum(1 for v in pres.values() for st in v.values() if st == "presente")
    ultima_sessao = sessoes[-1]["data"] if sessoes else None

    # ---------- por vereador
    V = defaultdict(lambda: {"partido": None, "total": 0, "fun": Counter(), "leis": Counter(), "sozinho": 0,
                             "conserto": Counter(), "perguntas": Counter(), "lista_leis": [], "pedidos": []})
    for p in props:
        for a in p.get("autores", []):
            if a["tipo"] != "vereador":
                continue
            n = canon(a["nome"])
            v = V[n]
            if a.get("partido"):
                v["partido"] = a["partido"]
            v["total"] += 1
            s = p["sigla"]
            f = funcao_da_sigla(s, False)
            if f:
                v["fun"][f] += 1
            if s in npn.LEI_CAMARA:
                r, rua = npn._resultado_lei(p), npn._denomina(p)
                v["leis"]["total"] += 1
                v["leis"][r] += 1
                if rua:
                    v["leis"]["nome_de_rua"] += 1
                else:
                    v["leis"]["efetivas"] += 1
                    if r == "aprovados":
                        v["leis"]["efetivas_aprovadas"] += 1
                if len(p["autores"]) == 1:
                    v["sozinho"] += 1
                v["lista_leis"].append(p)
            if s in ("PDP", "IND"):
                v["conserto"]["total"] += 1
                v["conserto"][npn._resposta(p)] += 1
            if s == "PINF":
                v["perguntas"]["total"] += 1
                v["perguntas"][npn._resposta(p)] += 1
            if s in ("PDP", "IND", "PINF"):
                v["pedidos"].append(p)

    recursos_ok = [r for r in D["recursos"] if r.get("entra_na_soma") == "S" and r.get("valor_anunciado")]
    rec_por = defaultdict(list)
    for r in recursos_ok:
        rec_por[r["vereador_creditado"].split(" (")[0]].append(r)

    vereadores = []
    for cfg in D["cfg"]:
        n = cfg["nome"]
        v = V.get(n)
        if v is None:
            continue
        st = [(s, pres[n].get(s["id"])) for s in sessoes]
        na_lista = [(s, x) for s, x in st if x]
        presentes = sum(1 for _, x in na_lista if x == "presente")
        faltas = [s["data"] for s, x in na_lista if x != "presente"]
        recs = sorted(rec_por.get(n, []), key=lambda r: -float(r["valor_anunciado"]))
        vereadores.append(dict(
            cfg=cfg, nome=n, slug=cfg["slug"], partido=v["partido"] or "", total=v["total"], fun=v["fun"],
            leis=v["leis"], sozinho=v["sozinho"], conserto=v["conserto"], perguntas=v["perguntas"],
            lista_leis=v["lista_leis"], pedidos=v["pedidos"], presentes=presentes, na_lista=len(na_lista),
            faltas=faltas, quadrados=[x == "presente" for _, x in na_lista], recursos=recs,
            recursos_total=sum(float(r["valor_anunciado"]) for r in recs),
            ativo=cfg.get("situacao") == "ativo", **_mandato(cfg, n, sessoes, pres)))

    if sessoes:  # a lista de presença da sessão mais recente diz quem está no mandato
        for v in vereadores:
            v["ativo"] = v["em_exercicio"]
    ativos = [v for v in vereadores if v["ativo"]]
    # ranking e presença: todos que exerceram o mandato no período (com o período indicado)
    no_periodo = [v for v in vereadores if v["na_lista"]] or ativos

    return dict(D=D, hoje=hoje, total=total, por_ano=por_ano, anos=anos, leis=leis, substitutivos=substitutivos,
                rua_camara=rua_camara, resp=resp, mediana=mediana, grupos=grupos, sessoes=sessoes, horas=horas,
                presenca_media=pct(presentes_total, na_lista_total), faltas_total=na_lista_total - presentes_total,
                ultima_sessao=ultima_sessao, vereadores=vereadores, ativos=ativos, no_periodo=no_periodo, recursos_ok=recursos_ok,
                nome_cfg=nome_cfg)


def _mandato(cfg, nome, sessoes, pres) -> dict:
    """Situação de cada vereador a partir das listas de presença (sessões em ordem de data)."""
    datas = [s["data"] for s in sessoes if s["id"] in pres.get(nome, {})]
    if not sessoes:
        return dict(em_exercicio=cfg.get("situacao") == "ativo", periodo_parcial=False, status="", desde=None, ate=None)
    em = sessoes[-1]["id"] in pres.get(nome, {})
    desde = None
    if em:
        for s in reversed(sessoes):
            if s["id"] in pres.get(nome, {}):
                desde = s["data"]
            else:
                break
    ate = datas[-1] if datas else None
    parcial = bool(datas) and (datas[0] != sessoes[0]["data"] or not em)
    fem = cfg.get("genero") == "F"
    if em and desde and desde != sessoes[0]["data"]:
        status = (f"voltou da licença em {data_br(desde)}" if cfg.get("licenca") else f"no mandato desde {data_br(desde)}")
    elif em:
        status = ""
    elif cfg.get("suplente") and ate:
        status = f"suplente, no mandato até {data_br(ate)}"
    elif cfg.get("licenca"):
        status = f"licenciad{'a' if fem else 'o'} ({cfg['licenca']})"
    elif ate:
        status = f"fora do mandato; última sessão em {data_br(ate)}"
    else:
        status = cfg.get("nota") or f"licenciad{'a' if fem else 'o'}"
    return dict(em_exercicio=em, periodo_parcial=parcial, status=status, desde=desde, ate=ate,
                primeira=datas[0] if datas else None)


# ------------------------------------------------------------------ blocos de página

def bloco_painel(C) -> dict:
    lc, lp = C["leis"]["camara"], C["leis"]["prefeitura"]
    tot_leis = lc["total"] + lp["total"]
    rc, rp = C["resp"]["conserto"], C["resp"]["perguntas"]

    def enviados(c):
        return c["total"] - c["retirados"] - c["nao_enviados"]

    env = enviados(rc) + enviados(rp)
    ok = rc["respondidos"] + rp["respondidos"]
    sem = rc["sem_resposta"] + rp["sem_resposta"]
    atrasados = rc["atrasados"] + rp["atrasados"]
    ate = C["D"]["execucao"].get("fim", "")[:10] or C["hoje"].isoformat()
    por_ano = " e ".join(f"{br(C['por_ano'][a])} em {a}" for a in C["anos"])
    pres = sorted(C["no_periodo"], key=lambda v: (-(v["presentes"] / v["na_lista"] if v["na_lista"] else 0), -v["na_lista"], v["nome"]))
    n_sess = len(C["sessoes"])
    media_min = round(60 * C["horas"] / n_sess) if n_sess else 0
    rejeitados = lc["rejeitados"] + lp["rejeitados"]
    return dict(
        atualizado=data_br(ate),
        kpis=[
            dict(n=br(C["total"]), titulo="pedidos, projetos e homenagens apresentados",
                 sub=f"{por_ano}, até {data_br(ate)[:5]}"),
            dict(n=br(tot_leis), titulo="projetos de lei",
                 sub=f"{lc['total']} de vereadores, Mesa e comissões; {lp['total']} da Prefeitura"),
            dict(n=br(rc["total"]), titulo="pedidos de conserto e serviço à Prefeitura",
                 sub="asfalto, limpeza, iluminação, bueiros"),
            dict(n=br(rp["total"]), titulo="perguntas oficiais à Prefeitura", sub="ela tem prazo legal para responder"),
        ],
        leis_total=tot_leis, leis_camara=lc["total"], leis_prefeitura=lp["total"],
        tiles_leis=[
            dict(tipo="pos", rot="✓ Aprovados", n=br(lc["aprovados"] + lp["aprovados"]),
                 sub=f"Câmara {lc['aprovados']} · Prefeitura {lp['aprovados']}"),
            dict(tipo="neg", rot="✕ Vetados pelo prefeito", n=br(lc["vetados"] + lp["vetados"]),
                 sub="aprovados pela Câmara e barrados depois"),
            dict(tipo="neu", rot="… Ainda em votação", n=br(lc["em_votacao"] + lp["em_votacao"]),
                 sub=f"Câmara {lc['em_votacao']} · Prefeitura {lp['em_votacao']}"),
            dict(tipo="neu", rot="↩ Retirados ou arquivados", n=br(lc["retirados"] + lp["retirados"]),
                 sub=f"Câmara {lc['retirados']} · Prefeitura {lp['retirados']}"),
        ],
        nota_leis=(("Nenhum projeto de lei foi rejeitado no voto. Quem desiste retira o projeto antes. "
                    if not rejeitados else
                    f"{rejeitados} {plural(rejeitados, 'projeto de lei foi rejeitado', 'projetos de lei foram rejeitados')} no voto. ")
                   + (f"{C['substitutivos']} projetos de vereadores foram aprovados com o texto reescrito pelas comissões, o chamado substitutivo."
                      if C["substitutivos"] else "")),
        enviados=br(env), resp_pct=pct(ok, env), resp_ok=br(ok), resp_ok_sub=f"{br(rc['respondidos'])} pedidos e {br(rp['respondidos'])} perguntas",
        resp_sem=br(sem), resp_sem_sub=(f"{br(rc['sem_resposta'])} pedidos e {br(rp['sem_resposta'])} perguntas; "
                                         + (f"só {atrasados} {plural(atrasados, 'espera', 'esperam')} há mais de 30 dias" if atrasados
                                            else "nenhum espera há mais de 30 dias")),
        mediana=C["mediana"],
        grupos=C["grupos"],
        rua_camara=C["rua_camara"],
        largura_camara=f"{100 * lc['total'] / tot_leis:.1f}%" if tot_leis else "50%",
        largura_prefeitura=f"{100 * lp['total'] / tot_leis:.1f}%" if tot_leis else "50%",
        sessoes_anos=" e ".join(str(a) for a in sorted({int(s['data'][:4]) for s in C["sessoes"]})),
        sessoes_ate=data_br(C["ultima_sessao"])[:5],
        n_sessoes=n_sess, horas=f"{round(C['horas'])} h", media_sessao=f"{media_min // 60}h{media_min % 60:02d}",
        presenca_media=C["presenca_media"], faltas_total=C["faltas_total"],
        presenca=[dict(nome=v["nome"], slug=v["slug"], partido=v["partido"],
                       pct=pct(v["presentes"], v["na_lista"]), largura=f"{100 * v['presentes'] / v['na_lista']:.1f}%" if v["na_lista"] else "0%",
                       faltas=("sem faltas" if v["presentes"] == v["na_lista"]
                               else f"{v['na_lista'] - v['presentes']} {plural(v['na_lista'] - v['presentes'], 'falta', 'faltas')}"),
                       sem_faltas=v["presentes"] == v["na_lista"], status=v["status"]) for v in pres],
    )


def bloco_gastos(C) -> dict | None:
    G = C["D"]["gastos"]
    if not G:
        return None
    anos = sorted(G)
    completos = [a for a in anos if len(G[a]["meses_com_dados"]) == 12]
    ref = completos[-1] if completos else anos[-1]
    atual = anos[-1]
    g = G[ref]
    tot = g["total_pago"]
    meses = {int(k): v for k, v in g["por_mes"].items()}
    pico = max(meses, key=meses.get)
    grupos = sorted(g["por_grupo"].items(), key=lambda x: -x[1])
    pessoas = sum(v for k, v in g["por_grupo"].items() if k.startswith(("Salários", "Subsídios")))
    subsidio = sum(v for k, v in g["por_rubrica"].items() if "subsidio" in k.lower() or "subsídio" in k.lower())
    cadeiras = len(C["ativos"]) or 9
    n_meses = len(g["meses_com_dados"])
    gmax = grupos[0][1] if grupos else 1
    from coletor.gastos import comparar_mesmos_meses
    comp = None
    if atual != ref:
        c = comparar_mesmos_meses(G[ref], G[atual])
        if c["meses"]:
            linhas = []
            difs = {k: b - a for k, (a, b) in c["por_grupo"].items()}
            maior = max(difs, key=difs.get) if difs else None
            for k, (a, b) in sorted(c["por_grupo"].items(), key=lambda x: -max(x[1])):
                d = b - a
                nota = "Maior aumento do período" if k == maior and d > 0 else ""
                linhas.append(dict(nome=k.replace(" (com encargos)", ""), a=reais(a), b=reais(b),
                                   dif=("+ " if d >= 0 else "− ") + reais(abs(d)), nota=nota,
                                   destaque=abs(d) >= 20000))
            ta, tb = c["total"]
            m0, m1 = c["meses"][0], c["meses"][-1]
            comp = dict(periodo=f"{MESES_LONGOS[m0 - 1]} a {MESES_LONGOS[m1 - 1]}" if m0 != m1 else MESES_LONGOS[m0 - 1],
                        rotulo=f"{MESES[m0 - 1].capitalize()}–{MESES[m1 - 1]}", ano_a=ref, ano_b=atual,
                        total_a=reais(ta), total_b=reais(tb),
                        variacao=(("+" if tb >= ta else "−") + br(abs(100 * (tb - ta) / ta)) + "%") if ta else "",
                        linhas=linhas)
    escala = max(max(meses.values()), max((float(v) for v in G[atual]["por_mes"].values()), default=0)) * 1.05
    mes_a = {int(k): v for k, v in G[atual]["por_mes"].items()} if atual != ref else {}
    barras = [dict(mes=MESES[i - 1], h_a=f"{100 * meses.get(i, 0) / escala:.1f}%",
                   h_b=f"{100 * mes_a.get(i, 0) / escala:.1f}%",
                   dica=f"{MESES[i - 1]}: {ref} {reais(meses.get(i, 0))}" + (f" · {atual} {reais(mes_a[i])}" if i in mes_a else ""))
              for i in range(1, 13)]
    ate_atual = G[atual].get("pagamentos_ate")
    return dict(
        ref=ref, atual=atual, ate_atual=data_br(ate_atual), ate_atual_mes=MESES_LONGOS[int(ate_atual[5:7]) - 1] if ate_atual else "",
        kpis=[
            dict(n=reais_curto(tot).replace(" milhões", " mi").replace(" milhão", " mi"), titulo=f"pagos pela Câmara em {ref}",
                 sub="salários, subsídios, contas, compras e serviços"),
            dict(n=reais_curto(tot / n_meses), titulo="por mês, em média",
                 sub=f"o mês mais caro foi {MESES_LONGOS[pico - 1]}: {reais_curto(meses[pico])}"),
            dict(n=pct(pessoas, tot, 0), titulo="foram para pessoas", sub="salários dos servidores e subsídios dos vereadores"),
            dict(n=f"R$ {br(subsidio / n_meses / cadeiras / 1000, 1)} mil" if cadeiras else "—",
                 titulo="de subsídio por mês, por cadeira", sub=f"média de {ref} entre as {cadeiras} cadeiras, sem encargos"),
        ],
        grupos=[dict(nome=k, valor=reais(v), pct=pct(v, tot), largura=largura(v, gmax, 1)) for k, v in grupos],
        barras=barras, comp=comp, dois_anos=atual != ref,
    )


def bloco_recursos(C) -> dict:
    rec = C["recursos_ok"]
    conf = C["D"]["conferidos"]
    por_ver = sorted(((v["nome"], v["slug"], v["partido"], v["recursos_total"]) for v in C["vereadores"] if v["recursos_total"]),
                     key=lambda x: -x[3])
    sem = [v["nome"] for v in C["vereadores"] if not v["recursos_total"]]
    mx = por_ver[0][3] if por_ver else 1
    partidos = Counter()
    for n, s, p, t in por_ver:
        partidos[p] += t
    total = sum(float(r["valor_anunciado"]) for r in rec)
    n_conf = sum(1 for r in rec if r["noticia_id"] in conf)
    return dict(
        por_vereador=[dict(nome=n, slug=s, partido=p, valor=reais(t), largura=largura(t, mx)) for n, s, p, t in por_ver],
        sem=sem, total=reais_curto(total), n=len(rec), conferidos=n_conf,
        partidos=[dict(nome=p, valor=reais(t)) for p, t in partidos.most_common()],
        itens=[dict(data=data_br(r["data"]), vereador=r["vereador_creditado"].split(" (")[0], origem=r["parlamentar_de_origem"],
                    destino=r["destino"], valor=reais(float(r["valor_anunciado"])), url=r["fonte"],
                    conf=conf.get(r["noticia_id"])) for r in sorted(rec, key=lambda r: r["data"], reverse=True)],
    )


def bloco_ranking(C) -> dict:
    vs = sorted(C["no_periodo"], key=lambda v: -v["total"])
    cols = {
        "pres": lambda v: v["presentes"] / v["na_lista"] if v["na_lista"] else 0,
        "total": lambda v: v["total"],
        "leis": lambda v: v["leis"].get("efetivas", 0),
        "aprov": lambda v: v["leis"].get("efetivas_aprovadas", 0),
        "rua": lambda v: v["leis"].get("nome_de_rua", 0),
        "perg": lambda v: v["perguntas"].get("total", 0),
        "cons": lambda v: v["conserto"].get("total", 0),
        "hom": lambda v: v["fun"].get("homenagens", 0),
        "rec": lambda v: v["recursos_total"],
    }
    mx = {k: max((f(v) for v in vs), default=0) for k, f in cols.items()}
    linhas = []
    for v in vs:
        r = dict(nome=v["nome"], slug=v["slug"], partido=v["partido"], status=v["status"], cel={})
        for k, f in cols.items():
            x = f(v)
            txt = (pct(v["presentes"], v["na_lista"]) if k == "pres" else
                   (reais_curto(x).replace(" milhão", " mi").replace(" milhões", " mi") if x else "—") if k == "rec" else br(x))
            r["cel"][k] = dict(txt=txt, x=x, largura=largura(x, mx[k]), topo=(x == mx[k] and x > 0 and k != "rua"))
        linhas.append(r)

    def lider(k, unidade, fmt=br, n_seg=2):
        orden = sorted(vs, key=lambda v: -cols[k](v))
        topv = cols[k](orden[0]) if orden else 0
        topo = [v for v in orden if cols[k](v) == topv]
        resto = [v for v in orden if cols[k](v) < topv][:n_seg]
        seg = []
        for v in resto:
            seg.append(f"{v['cfg']['curto']} ({fmt(cols[k](v))})")
        return dict(quem=lista_pt([v["cfg"]["curto"] if len(topo) > 1 else v["nome"] for v in topo]),
                    valor=f"{fmt(topv)} {unidade}", nota=("Seguida por " if False else "Depois: ") + lista_pt(seg) + "." if seg else "")

    lideres = []
    n_sess = len(C["sessoes"])
    pres_ord = sorted([v for v in vs if v["na_lista"] * 2 >= n_sess] or vs, key=lambda v: -cols["pres"](v))
    top_p = cols["pres"](pres_ord[0]) if pres_ord else 0
    cheios = [v for v in pres_ord if cols["pres"](v) == top_p]
    lideres.append(dict(item="Presença", quem=lista_pt([v["cfg"]["curto"] for v in cheios]) if len(cheios) > 1 else cheios[0]["nome"],
                        valor=f"{pct(cheios[0]['presentes'], cheios[0]['na_lista'])} das sessões",
                        nota=("Nenhuma falta no período." if top_p == 1 else "") +
                             (" Conta quem esteve em ao menos metade das sessões." if len(pres_ord) < len(vs) else "")))
    for k, item, un in (("leis", "Projetos de lei apresentados*", "projetos"), ("aprov", "Leis aprovadas*", "aprovadas"),
                        ("perg", "Perguntas oficiais à Prefeitura", "perguntas"), ("cons", "Pedidos de conserto e serviço", "pedidos")):
        l = lider(k, un)
        lideres.append(dict(item=item, **l))
    lr = lider("rec", "", fmt=lambda x: reais_curto(x))
    lideres.append(dict(item="Recursos anunciados**", quem=lr["quem"], valor=lr["valor"].strip(),
                        nota="Valor divulgado pelo vereador. Não é dado oficial."))
    if C["resp"]["perguntas"]["total"]:
        top = max(vs, key=cols["perg"])
        lideres[3]["nota"] = f"São {top['perguntas']['total']} das {C['resp']['perguntas']['total']} perguntas da Câmara no período."
    metricas = []
    for k, rotulo, explica in METRICAS_RANKING:
        orden = sorted(linhas, key=lambda r: -r["cel"][k]["x"])
        itens, pos_ant, x_ant = [], 0, None
        for i, r in enumerate(orden, 1):
            x = r["cel"][k]["x"]
            pos = pos_ant if x == x_ant else i
            pos_ant, x_ant = pos, x
            itens.append(dict(pos=pos, r=r, c=r["cel"][k]))
        metricas.append(dict(k=k, rotulo=rotulo, explica=explica, itens=itens))
    return dict(linhas=linhas, lideres=lideres, metricas=metricas,
                licenciados=[v for v in C["vereadores"] if not v["na_lista"]],
                parciais=[v for v in vs if v["periodo_parcial"]])


METRICAS_RANKING = [
    ("pres", "Presença", "Sessões em que esteve, entre as que tiveram lista de presença publicada."),
    ("total", "Proposições", "Tudo o que apresentou: projetos, pedidos, perguntas, homenagens e requerimentos."),
    ("leis", "Projetos de lei*", "Projetos de lei apresentados, sem contar os que só dão nome a ruas e locais."),
    ("aprov", "Leis aprovadas*", "Projetos de lei aprovados, sem os nomes de rua e sem os vetados pelo prefeito."),
    ("perg", "Perguntas oficiais", "Pedidos de informação oficiais à Prefeitura."),
    ("cons", "Pedidos de conserto", "Indicações e pedidos de providência: obras e serviços pedidos à Prefeitura."),
    ("hom", "Homenagens", "Votos de congratulação, de pesar e moções."),
    ("rua", "Nomes de rua", "Projetos que dão nome a ruas, praças e prédios públicos."),
    ("rec", "Recursos anunciados**", "Valores que o próprio vereador divulgou. Não é dado oficial."),
]


ST_LEI = {"ap": ("✓ Aprovado", "pos"), "sub": ("✓ Aprovado com texto reescrito", "pos"),
          "ve": ("✕ Vetado pelo prefeito", "neg"), "vo": ("… Em votação", "neu"),
          "re": ("↩ Retirado", "neu"), "ar": ("↩ Arquivado", "neu"), "rj": ("✕ Rejeitado", "neg")}
ORDEM_LEI = {"ap": 0, "sub": 1, "ve": 2, "vo": 3, "rj": 4, "re": 5, "ar": 6}
ST_PED = {"respondidos": ("✓ Respondido", "pos"), "sem_resposta": ("⏳ Sem resposta ainda", "neg"),
          "nao_enviados": ("Ainda não enviado", "neu"), "retirados": ("Retirado", "neu")}


def _status_lei(p):
    r = npn._resultado_lei(p)
    if r == "aprovados":
        return "sub" if p.get("situacao") == "aprovada_por_substitutivo" else "ap"
    return {"vetados": "ve", "em_votacao": "vo", "rejeitados": "rj"}.get(r, "ar" if p.get("situacao") == "arquivada" else "re")


def bloco_vereador(C, v) -> dict:
    cfg = v["cfg"]
    fem = cfg.get("genero") == "F"
    ele, dele, o_a = ("ela", "dela", "a") if fem else ("ele", "dele", "o")
    cargo = "vereadora" if fem else "vereador"
    L = v["leis"]
    ap, ve, vo, re_, rua, ltot = (L.get(k, 0) for k in ("aprovados", "vetados", "em_votacao", "retirados", "nome_de_rua", "total"))
    rj = L.get("rejeitados", 0)

    top = sorted(((v["fun"].get(k, 0), k) for k, *_ in FUNCOES), reverse=True)
    (n1, k1), (n2, k2) = top[0], top[1]
    partes = [f"{ap} {plural(ap, 'foi aprovado', 'foram aprovados')}"]
    if ve:
        partes.append(f"{ve} {plural(ve, 'foi vetado', 'foram vetados')} pelo prefeito")
    if rj:
        partes.append(f"{rj} {plural(rj, 'foi rejeitado', 'foram rejeitados')}")
    if vo:
        partes.append(f"{vo} ainda {plural(vo, 'está', 'estão')} em votação")
    frase_leis = (f"Dos <strong>{ltot} projetos de lei</strong>, {lista_pt(partes)}." if ltot
                  else f"Não apresentou projetos de lei.")
    if rua:
        frase_leis += f" {rua} {plural(rua, 'dá', 'dão')} nome a ruas e locais públicos."
    if v["periodo_parcial"] and v["em_exercicio"] and v["desde"]:
        inicio = (f"Desde {data_br(v['desde'])}, quando voltou da licença," if cfg.get("licenca")
                  else f"Desde {data_br(v['desde'])}, quando entrou no mandato,")
    elif v["periodo_parcial"] and v.get("primeira") and v.get("ate"):
        inicio = f"De {data_br(v['primeira'])} a {data_br(v['ate'])}, no mandato,"
    else:
        inicio = "Desde 2025,"
    resumo = (f"{inicio} {cfg['curto']} apresentou <strong>{br(v['total'])} proposições</strong>. A maior parte são "
              f"<strong>{MINUSC[k1]}</strong> ({br(n1)}) e <strong>{MINUSC[k2]}</strong> ({br(n2)}). {frase_leis}")

    def cartao(c, tipo):
        t = c.get("total", 0)
        ok, sem = c.get("respondidos", 0), c.get("sem_resposta", 0)
        out = c.get("nao_enviados", 0) + c.get("retirados", 0)
        return dict(total=br(t), barras=[(largura(ok, t, 0), "pos"), (largura(sem, t, 0), "neg"), (largura(out, t, 0), "neu")],
                    linhas=[("✓ " + ("Respondidas" if tipo == "perguntas" else "Prefeitura respondeu"), "pos", ok),
                            ("⏳ Sem resposta ainda", "neg", sem),
                            ("Não enviada ou retirada" if tipo == "perguntas" else "Não enviados ou retirados", "neu", out)])

    funcs = sorted(((lab, v["fun"].get(k, 0), cor) for k, lab, cor, *_ in FUNCOES if v["fun"].get(k)), key=lambda x: -x[1])
    funcs = [dict(nome=("Perguntas oficiais" if lab.startswith("Perguntas") else lab), n=br(n), cor=cor,
                  pct=f"{100 * n / v['total']:.2f}%", pct_txt=pct(n, v["total"])) for lab, n, cor in funcs]
    pt = v["perguntas"].get("total", 0)
    nota_func = ""
    if pt >= 100:
        nota_func = (f"{cfg['curto']} fez <strong>{pt} das {C['resp']['perguntas']['total']} perguntas oficiais</strong> "
                     "que a Câmara enviou à Prefeitura desde 2025.")
    elif rua >= 20:
        nota_func = (f"<strong>{rua} dos {ltot} projetos de lei {dele} dão nome a ruas e locais públicos.</strong> "
                     "São leis de verdade, mas não mudam serviços nem regras.")

    leis_ef = [p for p in v["lista_leis"] if not npn._denomina(p)]
    leis_ef.sort(key=lambda p: p.get("inicio_tramitacao") or "", reverse=True)
    leis_ef.sort(key=lambda p: ORDEM_LEI[_status_lei(p)])
    projetos = []
    for p in leis_ef:
        k = _status_lei(p)
        resumo_p = C["D"]["resumos"].get(str(p["id"]))
        projetos.append(dict(sigla=f"{p['sigla']} {p['numero']}/{p['ano']}", url=URL_PROP.format(p["id"]),
                             status=ST_LEI[k][0], tipo=ST_LEI[k][1], resumo=resumo_p or resumir_ementa(p.get("ementa", "")),
                             automatico=not resumo_p, coaut=len(p.get("autores", [])) > 1))
    peds = sorted(v["pedidos"], key=lambda p: (p.get("inicio_tramitacao") or "", p["id"]), reverse=True)[:4]
    pedidos = [dict(sigla=f"{p['sigla']} {p['numero']}/{p['ano']}", url=URL_PROP.format(p["id"]),
                    ementa=frase_simples(p), status=ST_PED[npn._resposta(p)][0],
                    tipo=ST_PED[npn._resposta(p)][1]) for p in peds]
    conf = C["D"]["conferidos"]
    recursos = [dict(destino=r["destino"], valor=reais_curto(float(r["valor_anunciado"])), origem=r["parlamentar_de_origem"],
                     data=data_br(r["data"]), url=r["fonte"], conf=conf.get(r["noticia_id"])) for r in v["recursos"]]
    faltas = [data_br(d) for d in v["faltas"]]
    return dict(
        v=v, cfg=cfg, cargo=cargo, ele=ele, dele=dele, o_a=o_a, resumo=resumo,
        pres_pct=pct(v["presentes"], v["na_lista"]), pres_boa=(v["presentes"] / v["na_lista"] >= 0.9) if v["na_lista"] else True,
        faltas_txt=("Sem faltas no período." if not faltas else "Faltas: " + lista_pt(faltas) + "."),
        leis=dict(total=ltot, barras=[(largura(ap, ltot, 0), "pos"), (largura(ve + rj, ltot, 0), "neg"),
                                      (largura(vo, ltot, 0), "neu"), (largura(re_, ltot, 0), "neu2")],
                  linhas=[("✓ Aprovados", "pos", ap), ("✕ Vetados pelo prefeito", "neg", ve)]
                  + ([("✕ Rejeitados", "neg", rj)] if rj else [])
                  + [("… Em votação", "neu", vo), ("↩ Retirados ou arquivados", "neu", re_)], rua=rua),
        conserto=cartao(v["conserto"], "conserto"), perguntas=cartao(v["perguntas"], "perguntas"), n_perguntas=pt,
        funcs=funcs, nota_func=nota_func, projetos=projetos,
        titulo_proj=(f"Os {ltot} projetos de lei {dele}" if not rua
                     else f"Os {len(projetos)} projetos de lei {dele} que não são nome de rua"),
        coautoria=f"{'dos ' + str(ltot) + ': ' if rua else ''}{v['sozinho']} só {dele}, {ltot - v['sozinho']} com outros vereadores",
        pedidos=pedidos, recursos=recursos, recursos_total=reais_curto(v["recursos_total"]) if v["recursos_total"] else "",
    )


# ------------------------------------------------------------------ sessões

GRUPOS_SESSAO = [
    ("leis", "Projetos de lei, vetos e mudanças em leis", {"PV", "PCL", "PELO", "PL", "PCE", "PR", "DL", "VTT", "EM", "PS", "ME"}),
    ("perguntas", "Perguntas oficiais à Prefeitura", {"PINF"}),
    ("conserto", "Pedidos de conserto e serviço", {"PDP", "IND"}),
    ("requerimentos", "Requerimentos", {"REQ", "REC"}),
    ("homenagens", "Homenagens e moções", {"VC", "VP", "MOC"}),
]
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _video_id(url: str | None) -> str | None:
    import re
    m = re.search(r"(?:embed/|v=|youtu\.be/)([A-Za-z0-9_-]{11})", url or "")
    return m[1] if m else None


def _titulo_sessao(t: str) -> str:
    import re
    return re.sub(r"(\d+)\s*[º°o]\s", r"\1ª ", t or "").strip()


def _hora(t: str | None) -> str:
    import re
    m = re.match(r"\s*(\d{1,2})h(?:\s*(\d{1,2}))?", t or "")
    return f"{int(m[1])}h{int(m[2]):02d}" if m and m[2] else (f"{int(m[1])}h" if m else "")


def _autores(p, ver_por_nome, canon) -> list[dict]:
    """Autores como etiquetas: vereador com a cor dele; Prefeitura, Mesa, comissões e bancadas em cinza."""
    out, vistos = [], set()
    for a in p.get("autores", []):
        if a.get("tipo") == "executivo":
            e = dict(nome="Prefeitura", cor=None, slug=None)
        elif a.get("tipo") == "vereador":
            v = ver_por_nome.get(canon(a["nome"]))
            e = (dict(nome=v["cfg"]["curto"], cor=v["cfg"].get("cor"), slug=v["slug"], completo=v["nome"]) if v
                 else dict(nome=a["nome"], cor=None, slug=None))
        else:
            e = dict(nome=a.get("nome") or a.get("tipo", "").capitalize(), cor=None, slug=None)
        if e["nome"] not in vistos:
            vistos.add(e["nome"])
            out.append(e)
    return out


def bloco_sessoes(C) -> dict:
    """Todas as sessões coletadas, com vídeo, presença, documentos e itens apreciados no dia."""
    from datetime import date
    D = C["D"]
    todas = [s for s in npn._carregar(config.PASTA_SESSOES) if s.get("data")]
    manuais = (_ler_json(config.DADOS / "site" / "videos_manuais.json", {}) or {}).get("videos", {})
    todas.sort(key=lambda s: (s["data"], s["id"]))
    por_dia = defaultdict(list)
    for p in D["props"]:
        for d in p.get("datas_plenario") or []:
            por_dia[d].append(p)
    n_no_dia = Counter(s["data"] for s in todas)
    mapa_curto = {v["nome"]: v["cfg"]["curto"] for v in C["vereadores"]}
    ver_por_nome = {v["nome"]: v for v in C["vereadores"]}
    achar = _indice_props(D["props"])
    grupo_de = {sig: k for k, _, sigs in GRUPOS_SESSAO for sig in sigs}
    hoje = C["hoje"].isoformat()
    def canon(nome):
        return D["mapa"].get(nome, nome)
    lista = []
    for s in todas:
        d = date.fromisoformat(s["data"])
        pres = s.get("presencas") or []
        presentes = [x for x in pres if x.get("status") == "presente"]
        faltas = [mapa_curto.get(canon(x["nome"]), x["nome"]) for x in pres if x.get("status") != "presente"]
        itens = por_dia.get(s["data"], [])
        grupos = []
        for k, nome, _ in GRUPOS_SESSAO:
            ps = sorted((p for p in itens if grupo_de.get(p["sigla"]) == k), key=lambda p: (p["sigla"], p["numero"]))
            if not ps:
                continue
            linhas = []
            for p in ps:
                # o placar vale para a última votação do projeto: só aparece na sessão em que ela aconteceu
                ultima = max(p.get("datas_plenario") or [s["data"]])
                placar = (p.get("placar") or "").lower().replace("x", " a ") if ultima == s["data"] else ""
                linhas.append(dict(
                    sigla=f"{p['sigla']} {p['numero']}/{p['ano']}", url=URL_PROP.format(p["id"]),
                    texto=frase_simples(p, D["resumos"], achar), tipo=TIPO_SIMPLES.get(p["sigla"], p.get("tipo", "")), autores=_autores(p, ver_por_nome, canon),
                    situacao=(p.get("situacao_texto") or "").strip().rstrip("."), placar=placar,
                    dividida=bool(placar) and not placar.endswith(" a 0")))
            grupos.append(dict(k=k, nome=nome, n=len(linhas), linhas=linhas))
        dur = npn._duracao(s)
        hi, hf = _hora(s.get("hora_inicial")), _hora(s.get("hora_final"))
        lista.append(dict(
            id=s["id"], titulo=_titulo_sessao(s.get("titulo")), tipo=s.get("tipo", ""), data=s["data"],
            data_br=data_br(s["data"]), dia=f"{DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES_LONGOS[d.month - 1]} de {d.year}",
            mes=f"{MESES_LONGOS[d.month - 1].capitalize()} de {d.year}", ano=d.year,
            horario=(f"{hi} às {hf}" if hi and hf else hi), duracao=(f"{int(dur)}h{round(60 * (dur % 1)):02d}" if dur else ""),
            video=_video_id(s.get("video")) or _video_id(manuais.get(str(s["id"]))), url=s.get("url"), pauta=s.get("pauta_pdf"), ata=s.get("ata_pdf"),
            n_lista=len(pres), n_presentes=len(presentes), faltas=faltas,
            realizada=bool(pres) or s["data"] < hoje, futura=s["data"] >= hoje and not pres,
            grupos=grupos, n_itens=sum(g["n"] for g in grupos), divididas=sum(1 for g in grupos for l in g["linhas"] if l["dividida"]),
            dia_duplo=n_no_dia[s["data"]] > 1))
    for i, s in enumerate(lista):
        s["anterior"] = lista[i - 1] if i > 0 else None
        s["seguinte"] = lista[i + 1] if i + 1 < len(lista) else None
    passadas = [s for s in lista if not s["futura"]]
    meses = []
    for s in reversed(passadas):
        if not meses or meses[-1]["mes"] != s["mes"]:
            meses.append(dict(mes=s["mes"], sessoes=[]))
        meses[-1]["sessoes"].append(s)
    return dict(todas=lista, meses=meses, proximas=[s for s in lista if s["futura"]],
                n=len(passadas), com_video=sum(1 for s in passadas if s["video"]),
                horas=round(sum(npn._duracao(s) for s in todas)))
