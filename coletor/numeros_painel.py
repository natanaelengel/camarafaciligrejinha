"""Calcula os números do painel a partir dos dados coletados.

Uso:  python -m coletor.numeros_painel            (imprime e grava dados/export/numeros_painel.json)

Definições (as mesmas que o site mostra em "Como calculamos"):
- Projetos de lei da Câmara: PV, PCL e PELO apresentados por vereadores, Mesa, bancadas ou comissões.
- Projetos de lei da Prefeitura: PL, PCE e PELO apresentados pelo Executivo.
- Resoluções e decretos legislativos (PR, DL) aparecem à parte: não são leis.
- "Aprovado" = aprovado em plenário (inclui sancionado, promulgado e os vetados depois de aprovados).
- "Respondido" = a tramitação registra resposta da Prefeitura. Responder não quer dizer resolver.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date

from . import config, nomes
from .parsers import _resumir_tramitacao, limpar_autores

LEI_CAMARA = {"PV", "PCL", "PELO"}
LEI_PREFEITURA = {"PL", "PCE", "PELO"}
HOJE = date.today()
ENVIADOS = {"PDP": "pedidos_conserto", "PINF": "perguntas_oficiais", "IND": "indicacoes"}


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


def _e_executivo(p):
    return any(a["tipo"] == "executivo" for a in p.get("autores", []))


def _destino_lei(p):
    s = p.get("sigla")
    if _e_executivo(p):
        return "prefeitura" if s in LEI_PREFEITURA else None
    return "camara" if s in LEI_CAMARA else None


def _resultado_lei(p):
    sit = p.get("situacao")
    if sit in ("retirada", "arquivada"):
        return "retirados"
    if sit in ("rejeitada", "indeferida"):
        return "rejeitados"
    if p.get("aprovada"):
        return "vetados" if sit == "vetada" else "aprovados"
    return "em_votacao"


def _resposta(p):
    if p.get("situacao") == "retirada":
        return "retirados"
    if not p.get("encaminhada_executivo"):
        return "nao_enviados"
    return "respondidos" if p.get("respondida_executivo") else "sem_resposta"


def calcular() -> dict:
    props = _carregar(config.PASTA_PROPOSICOES)
    sessoes = _carregar(config.PASTA_SESSOES)
    todos = [a["nome"] for p in props for a in p.get("autores", []) if a["tipo"] == "vereador"]
    todos += [x["nome"] for s in sessoes for x in s.get("presencas", [])]
    mapa = nomes.unificar(todos)

    por_ano = Counter(p.get("ano") for p in props)
    por_sigla = Counter(p.get("sigla") for p in props)

    leis = {"camara": Counter(), "prefeitura": Counter()}
    so_nome_rua = 0
    for p in props:
        d = _destino_lei(p)
        if not d:
            continue
        leis[d]["total"] += 1
        leis[d][_resultado_lei(p)] += 1
        if d == "camara" and _denomina(p):
            so_nome_rua += 1

    respostas = {k: Counter() for k in ENVIADOS.values()}
    prazos = defaultdict(list)
    for p in props:
        k = ENVIADOS.get(p.get("sigla"))
        if k:
            respostas[k]["total"] += 1
            respostas[k][_resposta(p)] += 1
            envio, resp = _datas_resposta(p)
            if envio and resp:
                prazos[k].append((resp - envio).days)
            elif envio and _resposta(p) == "sem_resposta" and (HOJE - envio).days > 30:
                respostas[k]["sem_resposta_ha_mais_de_30_dias"] += 1
    for k, dias in prazos.items():
        dias.sort()
        respostas[k]["dias_ate_resposta_mediana"] = dias[len(dias) // 2]
        respostas[k]["respondidos_em_ate_30_dias"] = sum(d <= 30 for d in dias)

    # ------------------------------------------------------ por vereador
    ver = defaultdict(lambda: {"partido": None, "siglas": Counter(), "leis": Counter(),
                               "respostas": {k: Counter() for k in ENVIADOS.values()},
                               "presenca": {}, "faltas": defaultdict(list)})
    for p in props:
        vs = [a for a in p.get("autores", []) if a["tipo"] == "vereador"]
        for a in vs:
            v = ver[mapa.get(a["nome"], a["nome"])]
            if a.get("partido"):
                v["partido"] = a["partido"]
            v["siglas"][p["sigla"]] += 1
            if p.get("sigla") in LEI_CAMARA:
                v["leis"]["total"] += 1
                v["leis"][_resultado_lei(p)] += 1
                if _denomina(p):
                    v["leis"]["nome_de_rua"] += 1
            k = ENVIADOS.get(p.get("sigla"))
            if k:
                v["respostas"][k]["total"] += 1
                v["respostas"][k][_resposta(p)] += 1

    sess_ano = defaultdict(list)
    for s in sessoes:
        # Sessões ainda por acontecer aparecem na agenda sem lista de presença: ficam de fora.
        if s.get("data") and s.get("presencas"):
            sess_ano[s["data"][:4]].append(s)
    presenca_geral = {}
    for ano, lista in sorted(sess_ano.items()):
        horas = sum(_duracao(s) for s in lista)
        presentes = total = 0
        for s in lista:
            for x in s.get("presencas", []):
                nome = mapa.get(x["nome"], x["nome"])
                c = ver[nome]["presenca"].setdefault(ano, Counter())
                c["na_lista"] += 1
                total += 1
                if x["status"] == "presente":
                    c["presente"] += 1
                    presentes += 1
                else:
                    ver[nome]["faltas"][ano].append(s["data"])
        presenca_geral[ano] = {"sessoes": len(lista), "horas": round(horas, 1),
                               "presenca_media": round(100 * presentes / total, 1) if total else None,
                               "faltas": total - presentes}

    vereadores = {}
    for nome, v in sorted(ver.items()):
        vereadores[nome] = {
            "partido": v["partido"],
            "total": sum(v["siglas"].values()),
            "siglas": dict(v["siglas"]),
            "leis": dict(v["leis"]),
            "respostas": {k: dict(c) for k, c in v["respostas"].items()},
            "presenca": {a: dict(c) for a, c in v["presenca"].items()},
            "faltas": {a: sorted(d) for a, d in v["faltas"].items()},
        }

    return {
        "proposicoes_total": len(props),
        "por_ano": dict(por_ano),
        "por_sigla": dict(por_sigla.most_common()),
        "leis": {k: dict(c) for k, c in leis.items()},
        "leis_camara_so_nome_de_rua": so_nome_rua,
        "respostas_prefeitura": {k: dict(c) for k, c in respostas.items()},
        "sessoes": presenca_geral,
        "vereadores": vereadores,
    }


def _datas_resposta(p):
    envio = resp = None
    for t in p.get("tramitacao", []):
        txt = (t.get("texto") or "").lower()
        try:
            d = date.fromisoformat(t["data"])
        except (KeyError, TypeError, ValueError):
            continue
        if envio is None and "encaminhado para o executivo" in txt:
            envio = d
        elif envio and resp is None and txt.startswith("resposta"):
            resp = d
    return envio, resp


def _denomina(p):
    e = (p.get("ementa") or "").lower()
    return e.startswith(("denomina", "dá denominação", "da denominação", "dá nome", "altera a denominação"))


def _duracao(s):
    import re

    def h(t):
        m = re.match(r"\s*(\d{1,2})h(?:\s*(\d{1,2}))?", t or "")
        return int(m[1]) + int(m[2] or 0) / 60 if m else None

    a, b = h(s.get("hora_inicial")), h(s.get("hora_final"))
    return b - a if a is not None and b is not None and b > a else 0


if __name__ == "__main__":
    r = calcular()
    config.PASTA_EXPORT.mkdir(parents=True, exist_ok=True)
    (config.PASTA_EXPORT / "numeros_painel.json").write_text(json.dumps(r, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "vereadores"}, ensure_ascii=False, indent=1))
