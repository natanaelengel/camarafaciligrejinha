"""Gastos da Câmara a partir dos dados abertos do TCE-RS.

Fonte: "Despesa orçamentária por empenhos CM DE IGREJINHA <ano>"
(dados.tce.rs.gov.br). O arquivo traz empenhos, liquidações e pagamentos.

IMPORTANTE: o nome do credor nesse arquivo NÃO é confiável. Em 2026 ele
diverge do Portal da Transparência da Câmara (ex.: empenhos 1, 9, 22, 24 e 30).
Por isso este módulo NÃO guarda nome, CPF nem CNPJ de credor: só valores,
datas e tipo de despesa, que batem com o portal da Câmara.

O robots.txt do TCE libera os arquivos (bloqueia só /api/) e pede 10 s entre acessos.
"""
from __future__ import annotations

import csv
import io
import json
import time
import zipfile
from collections import defaultdict
from datetime import datetime

from . import config

# Colunas que podem ser guardadas. Tudo sobre o credor fica de fora de propósito.
COLUNAS_SEGURAS = [
    "tipo_operacao", "ano_empenho", "dt_empenho", "dt_operacao", "nr_empenho",
    "cd_elemento", "cd_rubrica", "ds_rubrica", "historico",
    "vl_empenho", "vl_liquidacao", "vl_pagamento", "mes_recebimento",
]

GRUPOS_ORDEM = [
    "Salários dos servidores (com encargos)",
    "Subsídios dos vereadores (com encargos)",
    "Manutenção, reformas e limpeza",
    "Comunicação e publicidade",
    "Equipamentos e móveis",
    "Materiais de consumo",
    "Diárias e passagens",
    "Contas de luz, água e telefone",
    "Homenagens e festividades",
    "Indenizações e restituições",
    "Serviços técnicos e outros",
]


def grupo(ds_rubrica: str, cd_elemento: str) -> str:
    """Agrupa as rubricas contábeis em categorias de linguagem simples."""
    import re
    r = (ds_rubrica or "").lower()
    e = cd_elemento or ""
    if re.search(r"subsid|agentes politicos|agentes políticos", r):
        return "Subsídios dos vereadores (com encargos)"
    if e.startswith("3.1."):
        return "Salários dos servidores (com encargos)"
    if re.search(r"di[aá]ria|passage", r):
        return "Diárias e passagens"
    if re.search(r"comunica[cç][aã]o em geral|publicidade", r):
        return "Comunicação e publicidade"
    if re.search(r"festividades|homenage", r):
        return "Homenagens e festividades"
    if re.search(r"energia|[aá]gua e esgoto|telecomunica", r):
        return "Contas de luz, água e telefone"
    if e.startswith("4.4.90.52"):
        return "Equipamentos e móveis"
    if re.search(r"manuten|limpeza e conserva", r):
        return "Manutenção, reformas e limpeza"
    if e.startswith("3.3.90.30"):
        return "Materiais de consumo"
    if e.startswith("3.3.90.93"):
        return "Indenizações e restituições"
    return "Serviços técnicos e outros"


def _num(v) -> float:
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def ler_zip(conteudo: bytes) -> list[dict]:
    """Abre o .csv.zip do TCE e devolve as linhas só com as colunas seguras."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        bruto = z.read(nome)
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        texto = bruto.decode("latin-1")
    return ler_csv(texto)


def ler_csv(texto: str) -> list[dict]:
    leitor = csv.DictReader(io.StringIO(texto))
    return [{k: (linha.get(k) or "").strip() for k in COLUNAS_SEGURAS} for linha in leitor]


def agregar(linhas: list[dict], ano: int) -> dict:
    """Totais de pagamentos (dinheiro que saiu) por grupo e por mês."""
    pagos = [l for l in linhas if l["tipo_operacao"] == "P"]
    por_grupo = defaultdict(float)
    por_mes = defaultdict(float)
    por_grupo_mes = defaultdict(lambda: defaultdict(float))
    por_rubrica = defaultdict(float)
    for l in pagos:
        g = grupo(l["ds_rubrica"], l["cd_elemento"])
        valor = _num(l["vl_pagamento"])
        mes = int(l["dt_operacao"][5:7]) if len(l["dt_operacao"]) >= 7 else 0
        por_grupo[g] += valor
        por_mes[mes] += valor
        por_grupo_mes[g][mes] += valor
        por_rubrica[f'{l["cd_elemento"]} | {l["ds_rubrica"]}'] += valor

    datas = sorted(l["dt_operacao"] for l in pagos if l["dt_operacao"])
    empenhado = sum(_num(l["vl_empenho"]) for l in linhas if l["tipo_operacao"] == "E")
    r2 = lambda x: round(x, 2)
    return {
        "ano": ano,
        "total_pago": r2(sum(por_grupo.values())),
        "total_empenhado": r2(empenhado),
        "pagamentos_ate": datas[-1] if datas else None,
        "meses_com_dados": sorted(m for m in por_mes if m),
        "por_grupo": {g: r2(por_grupo[g]) for g in GRUPOS_ORDEM if g in por_grupo},
        "por_mes": {str(m): r2(v) for m, v in sorted(por_mes.items())},
        "por_grupo_mes": {g: {str(m): r2(v) for m, v in sorted(ms.items())} for g, ms in por_grupo_mes.items()},
        "por_rubrica": dict(sorted(((k, r2(v)) for k, v in por_rubrica.items()), key=lambda kv: -kv[1])),
    }


def comparar_mesmos_meses(a: dict, b: dict) -> dict:
    """Compara dois anos só nos meses que os dois têm (ex.: jan–mar)."""
    meses = sorted(set(map(int, a["meses_com_dados"])) & set(map(int, b["meses_com_dados"])))
    def soma(ag, g):
        return round(sum(v for m, v in ag["por_grupo_mes"].get(g, {}).items() if int(m) in meses), 2)
    grupos = [g for g in GRUPOS_ORDEM if g in a["por_grupo"] or g in b["por_grupo"]]
    return {
        "meses": meses,
        "anos": [a["ano"], b["ano"]],
        "por_grupo": {g: [soma(a, g), soma(b, g)] for g in grupos},
        "total": [round(sum(a["por_mes"].get(str(m), 0) for m in meses), 2),
                  round(sum(b["por_mes"].get(str(m), 0) for m in meses), 2)],
    }


# ------------------------------------------------------------------ coleta

def _baixar(cli, ano: int) -> tuple[bytes, str | None]:
    url = config.URL_TCE_EMPENHOS.format(ano=ano, orgao=config.TCE_CODIGO_CAMARA)
    r = cli.sessao.get(url, timeout=120)
    r.raise_for_status()
    return r.content, r.headers.get("Last-Modified")


def coletar(cli, anos: list[int], forcar: bool = False, log=print) -> dict:
    pasta = config.DADOS / "gastos"
    pasta.mkdir(parents=True, exist_ok=True)
    estado_arq = pasta / "estado.json"
    estado = json.loads(estado_arq.read_text(encoding="utf-8")) if estado_arq.exists() else {}

    resultados = {}
    for i, ano in enumerate(anos):
        info = estado.get(str(ano), {})
        if not forcar and info.get("baixado_em"):
            dias = (datetime.now() - datetime.fromisoformat(info["baixado_em"])).days
            if dias < config.REBAIXAR_GASTOS_DIAS and (pasta / f"gastos_{ano}.json").exists():
                resultados[ano] = json.loads((pasta / f"gastos_{ano}.json").read_text(encoding="utf-8"))
                continue
        if i:
            time.sleep(config.PAUSA_TCE_SEGUNDOS)
        conteudo, modificado = _baixar(cli, ano)
        agg = agregar(ler_zip(conteudo), ano)
        agg["fonte"] = config.URL_TCE_EMPENHOS.format(ano=ano, orgao=config.TCE_CODIGO_CAMARA)
        agg["atualizado_no_tce"] = modificado
        (pasta / f"gastos_{ano}.json").write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding="utf-8")
        estado[str(ano)] = {"baixado_em": datetime.now().isoformat(timespec="seconds"), "last_modified": modificado}
        valor = f"{agg['total_pago']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ate = agg['pagamentos_ate'] or ''
        log(f"Gastos {ano}: R$ {valor} pagos até {ate[8:10]}/{ate[5:7]}/{ate[:4]}")
        resultados[ano] = agg
    estado_arq.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultados
