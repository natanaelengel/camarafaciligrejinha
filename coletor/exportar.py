"""Gera as planilhas (CSV) e um JSON único para o site a partir dos arquivos coletados."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict

from . import config, nomes
from .parsers import _resumir_tramitacao, limpar_autores
from .parsers import agora_iso

# Tipos agrupados para o resumo por vereador.
GRUPOS = {
    "PV": "projetos_de_lei",
    "PCL": "projetos_de_lei",
    "PELO": "projetos_de_lei",
    "DL": "decretos_resolucoes",
    "PR": "decretos_resolucoes",
    "IND": "indicacoes",
    "PDP": "pedidos_providencia",
    "PINF": "pedidos_informacao",
    "REQ": "requerimentos",
    "MOC": "mocoes",
    "VC": "votos_congratulacao_pesar",
    "VP": "votos_congratulacao_pesar",
    "EM": "emendas",
    "PS": "emendas",
}


def _carregar(pasta):
    out = []
    for arq in sorted(pasta.glob("*.json")):
        try:
            d = json.loads(arq.read_text(encoding="utf-8"))
            if d.get("tramitacao"):  # recalcula a situação com as regras atuais, sem baixar de novo
                d.update(_resumir_tramitacao(d["tramitacao"]))
            d["autores"] = limpar_autores(d.get("autores", []))
            out.append(d)
        except json.JSONDecodeError:
            pass
    return out


def _csv(nome, linhas, campos):
    config.PASTA_EXPORT.mkdir(parents=True, exist_ok=True)
    # utf-8-sig: o Excel e o Numbers abrem com acentos corretos.
    with open(config.PASTA_EXPORT / nome, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)


def exportar() -> dict:
    props = _carregar(config.PASTA_PROPOSICOES)
    sessoes = _carregar(config.PASTA_SESSOES)

    # Unifica nomes de vereadores vindos dos dois sistemas.
    todos = [a["nome"] for p in props for a in p.get("autores", []) if a["tipo"] == "vereador"]
    todos += [pr["nome"] for s in sessoes for pr in s.get("presencas", [])]
    mapa = nomes.unificar(todos)

    # ---------------------------------------------------------- proposições
    linhas_prop, linhas_aut, linhas_tram = [], [], []
    for p in props:
        autores = p.get("autores", [])
        linhas_prop.append({
            **p,
            "autores": "; ".join(mapa.get(a["nome"], a["nome"]) for a in autores),
            "tipos_autor": "; ".join(sorted({a["tipo"] for a in autores})),
            "autor_inferido": any(a.get("inferido") for a in autores),
            "n_documentos": len(p.get("documentos", [])),
        })
        for a in autores:
            linhas_aut.append({
                "proposicao_id": p["id"], "sigla": p.get("sigla"), "numero": p.get("numero"),
                "ano": p.get("ano"), "ementa": p.get("ementa"),
                "autor": mapa.get(a["nome"], a["nome"]) if a["tipo"] == "vereador" else a["nome"],
                "autor_como_aparece": a["nome"], "partido": a.get("partido"), "tipo_autor": a["tipo"],
                "coautoria": len(autores) > 1, "situacao": p.get("situacao"), "aprovada": p.get("aprovada"),
                "respondida_executivo": p.get("respondida_executivo"), "url": p.get("url"),
            })
        for t in p.get("tramitacao", []):
            linhas_tram.append({"proposicao_id": p["id"], "sigla": p.get("sigla"), "numero": p.get("numero"),
                                "ano": p.get("ano"), "data": t["data"], "tramite": t["texto"],
                                "links": " ".join(t.get("links", []))})

    _csv("proposicoes.csv", linhas_prop, [
        "id", "sigla", "numero", "ano", "tipo", "ementa", "autores", "tipos_autor", "autor_inferido", "situacao",
        "situacao_texto", "situacao_data", "aprovada", "unanimidade", "placar", "inicio_tramitacao", "ultima_movimentacao",
        "encaminhada_executivo", "respondida_executivo", "n_documentos", "url", "legislatura", "coletado_em"])
    _csv("autorias.csv", linhas_aut, [
        "proposicao_id", "sigla", "numero", "ano", "ementa", "autor", "autor_como_aparece", "partido",
        "tipo_autor", "coautoria", "situacao", "aprovada", "respondida_executivo", "url"])
    _csv("tramitacoes.csv", linhas_tram, ["proposicao_id", "sigla", "numero", "ano", "data", "tramite", "links"])

    # -------------------------------------------------------------- sessões
    linhas_ses, linhas_pres = [], []
    for s in sorted(sessoes, key=lambda x: x.get("data") or ""):
        pres = s.get("presencas", [])
        linhas_ses.append({**s, "n_presentes": sum(x["status"] == "presente" for x in pres),
                           "n_lista": len(pres)})
        for x in pres:
            linhas_pres.append({"sessao_id": s["id"], "data": s.get("data"), "sessao": s.get("titulo"),
                                "tipo": s.get("tipo"), "vereador": mapa.get(x["nome"], x["nome"]),
                                "status": x["status"], "status_texto": x.get("status_texto")})
    _csv("sessoes.csv", linhas_ses, ["id", "data", "tipo", "numero", "titulo", "hora_inicial", "hora_final",
                                      "presentes_resumo", "n_presentes", "n_lista", "pauta_pdf", "ata_pdf",
                                      "video", "url", "legislatura"])
    _csv("presencas.csv", linhas_pres, ["sessao_id", "data", "sessao", "tipo", "vereador", "status", "status_texto"])

    # --------------------------------------------------- resumo por vereador
    resumo = defaultdict(lambda: Counter())
    partidos = {}
    for l in linhas_aut:
        if l["tipo_autor"] != "vereador":
            continue
        r = resumo[l["autor"]]
        if l["partido"]:
            partidos[l["autor"]] = l["partido"]
        r["proposicoes_total"] += 1
        r[GRUPOS.get(l["sigla"], "outros")] += 1
        if l["sigla"] in ("PV", "PCL", "PELO") and l["aprovada"]:
            r["projetos_de_lei_aprovados"] += 1
        if l["sigla"] == "PINF":
            if l["respondida_executivo"] is True:
                r["pedidos_informacao_respondidos"] += 1
    for l in linhas_pres:
        r = resumo[l["vereador"]]
        r["sessoes_na_lista"] += 1
        r["sessoes_" + l["status"]] += 1

    campos_resumo = ["vereador", "partido", "proposicoes_total", "projetos_de_lei", "projetos_de_lei_aprovados",
                     "decretos_resolucoes", "indicacoes", "pedidos_providencia", "pedidos_informacao",
                     "pedidos_informacao_respondidos", "requerimentos", "mocoes", "votos_congratulacao_pesar",
                     "emendas", "outros", "sessoes_na_lista", "sessoes_presente", "sessoes_ausente",
                     "sessoes_ausencia_justificada", "presenca_percentual"]
    linhas_res = []
    for v, c in sorted(resumo.items()):
        linha = {"vereador": v, "partido": partidos.get(v, ""), **{k: c.get(k, 0) for k in campos_resumo[2:-1]}}
        linha["presenca_percentual"] = round(100 * c["sessoes_presente"] / c["sessoes_na_lista"], 1) \
            if c["sessoes_na_lista"] else ""
        linhas_res.append(linha)
    _csv("resumo_vereadores.csv", linhas_res, campos_resumo)

    # ------------------------------------------------- gastos da Câmara (TCE)
    gastos_por_ano = {}
    for arq in sorted((config.DADOS / "gastos").glob("gastos_*.json")):
        g = json.loads(arq.read_text(encoding="utf-8"))
        gastos_por_ano[str(g["ano"])] = g
    linhas_g = [{"ano": a, "mes": m, "grupo": grp, "valor_pago": v}
                for a, g in gastos_por_ano.items()
                for grp, meses in g["por_grupo_mes"].items() for m, v in meses.items()]
    _csv("gastos_camara.csv", sorted(linhas_g, key=lambda l: (l["ano"], int(l["mes"]), l["grupo"])),
         ["ano", "mes", "grupo", "valor_pago"])
    comparacao = None
    anos_g = sorted(gastos_por_ano)
    if len(anos_g) >= 2:
        from .gastos import comparar_mesmos_meses
        comparacao = comparar_mesmos_meses(gastos_por_ano[anos_g[-2]], gastos_por_ano[anos_g[-1]])

    # ------------------------------------------- JSON único para o site
    site = {
        "gerado_em": agora_iso(),
        "legislatura": config.LEGISLATURA,
        "fontes": {
            "proposicoes": "https://igrejinha.votacaoeletronica.inf.br/",
            "sessoes": "https://igrejinha.rs.leg.br/site/plenaria/index",
            "gastos": "https://dados.tce.rs.gov.br (Despesa orçamentária por empenhos CM DE IGREJINHA)",
        },
        "vereadores": linhas_res,
        "gastos": {"por_ano": {a: {k: v for k, v in g.items() if k != "por_rubrica"} for a, g in gastos_por_ano.items()},
                   "comparacao_mesmos_meses": comparacao,
                   "aviso": "Valores pagos pela Câmara, informados ao TCE-RS. Nomes de credor não são usados: no arquivo do TCE eles não conferem com o portal da Câmara."},
        "proposicoes": [{k: v for k, v in p.items() if k != "tramitacao"} | {
            "autores": [{**a, "nome": mapa.get(a["nome"], a["nome"])} for a in p.get("autores", [])]}
            for p in props],
        "sessoes": [{**s, "presencas": [{**x, "nome": mapa.get(x["nome"], x["nome"])} for x in s.get("presencas", [])]}
                    for s in sessoes],
    }
    (config.PASTA_EXPORT / "dados_site.json").write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")

    return {"exportadas_proposicoes": len(props), "exportadas_sessoes": len(sessoes),
            "vereadores_no_resumo": len(linhas_res)}
