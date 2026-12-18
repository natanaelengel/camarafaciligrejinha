"""Câmara Fácil Igrejinha — coletor da atuação dos vereadores (legislatura 2025–2028).

Uso (na pasta do projeto):
    python -m coletor.coletar                 # coleta o que é novo ou mudou e exporta
    python -m coletor.coletar --limite 20     # teste rápido: lê no máximo 20 detalhes
    python -m coletor.coletar --completo      # relê tudo (primeira carga ou correção)
    python -m coletor.coletar --so-exportar   # só regera as planilhas a partir do que já tem
    python -m coletor.coletar --so-gastos     # só os gastos da Câmara (TCE-RS)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta

from . import config, exportar, gastos, parsers
from .cliente import Cliente


def _ler_json(caminho, padrao=None):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def _salvar_json(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(caminho)


def _dias_desde(iso: str | None) -> float:
    if not iso:
        return 1e9
    try:
        return (datetime.now() - datetime.fromisoformat(iso)).total_seconds() / 86400
    except ValueError:
        return 1e9


def _log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# ---------------------------------------------------------------- proposições

def _diagnosticar(cli: Cliente, nome: str, html: str):
    pasta = config.DADOS / "diagnostico"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{nome}.html").write_text(html, encoding="utf-8")
    _salvar_json(pasta / f"{nome}_resposta.json", cli.ultima_resposta)
    _log(f"  ATENÇÃO: página sem proposições. Status {cli.ultima_resposta.get('status')}, "
         f"URL final {cli.ultima_resposta.get('url_final')}. Cópia salva em dados/diagnostico/{nome}.html")


def listar_proposicoes(cli: Cliente, anos: list[int], so_primeira_pagina: bool = False) -> dict[int, dict]:
    indice = {}
    for ano in anos:
        html = cli.get(config.url_lista(ano, 1))
        primeira = parsers.ler_lista_proposicoes(html)
        if not primeira["itens"]:
            _diagnosticar(cli, f"lista_{ano}", html)
        total_paginas = max(1, primeira["ultima_pagina"])
        ultima = 1 if so_primeira_pagina else total_paginas
        _log(f"{ano}: {primeira['total']} proposições em {total_paginas} páginas"
             + (" (teste: lendo só a primeira)" if so_primeira_pagina else ""))
        paginas = [primeira]
        for p in range(2, ultima + 1):
            html = cli.get(config.url_lista(ano, p))
            pg = parsers.ler_lista_proposicoes(html)
            if not pg["itens"]:
                _diagnosticar(cli, f"lista_{ano}_p{p}", html)
            paginas.append(pg)
            if p % 10 == 0:
                _log(f"  {ano}: página {p}/{ultima}")
        lidos = set()
        for pg in paginas:
            for it in pg["itens"]:
                lidos.add(it["id"])
                if it.get("ano") in anos:
                    indice[it["id"]] = it
        if not so_primeira_pagina and primeira["total"] and len(lidos) != primeira["total"]:
            _log(f"  ATENÇÃO: o site anuncia {primeira['total']} proposições em {ano}, "
                 f"mas a lista trouxe {len(lidos)}.")
    return indice


def precisa_reler_proposicao(salvo: dict | None, completo: bool) -> bool:
    if completo or not salvo or salvo.get("versao_dados") != config.VERSAO_DADOS:
        return True
    if any(a.get("tipo") == "outro" for a in salvo.get("autores", [])):
        return True  # autor não reconhecido: relê com o leitor atual
    if _dias_desde(salvo.get("coletado_em")) < config.RELER_APOS_DIAS:
        return False
    ultima = salvo.get("ultima_movimentacao")
    if not ultima:
        return True
    ativa = (date.today() - date.fromisoformat(ultima)).days <= config.CONSIDERAR_ATIVA_DIAS
    return ativa or salvo.get("situacao") == "em_tramitacao"


def coletar_proposicoes(cli: Cliente, anos: list[int], completo: bool, limite: int | None):
    indice = listar_proposicoes(cli, anos, so_primeira_pagina=bool(limite))
    if not limite:  # no teste o índice é parcial; não sobrescreve o completo
        _salvar_json(config.DADOS / "indice_proposicoes.json", indice)

    fila = []
    for pid in sorted(indice, reverse=True):
        salvo = _ler_json(config.PASTA_PROPOSICOES / f"{pid}.json")
        if precisa_reler_proposicao(salvo, completo):
            fila.append(pid)
    if limite:
        fila = fila[:limite]
    _log(f"Proposições a ler agora: {len(fila)} (de {len(indice)} no índice)")

    erros = 0
    for i, pid in enumerate(fila, 1):
        try:
            dados = parsers.ler_proposicao(cli.get(config.URL_PROPOSICAO.format(id=pid)), pid)
        except Exception as e:  # segue em frente; tenta de novo na próxima execução
            erros += 1
            _log(f"  erro na proposição {pid}: {e}")
            continue
        dados["legislatura"] = config.LEGISLATURA
        dados["versao_dados"] = config.VERSAO_DADOS
        dados["coletado_em"] = parsers.agora_iso()
        _salvar_json(config.PASTA_PROPOSICOES / f"{pid}.json", dados)
        if i % 25 == 0 or i == len(fila):
            _log(f"  {i}/{len(fila)} lidas")
    return len(fila), erros


# ------------------------------------------------------------------- sessões

def coletar_sessoes(cli: Cliente, anos: list[int], completo: bool, limite: int | None):
    fila = []
    for ano in anos:
        lista = parsers.ler_lista_sessoes(cli.get(config.URL_PLENARIAS_ANO.format(ano=ano)))
        _log(f"{ano}: {len(lista)} sessões/reuniões listadas")
        for s in lista:
            salvo = _ler_json(config.PASTA_SESSOES / f"{s['id']}.json")
            recente = bool(salvo and salvo.get("data")) and \
                (date.today() - date.fromisoformat(salvo["data"])).days <= config.RELER_SESSOES_RECENTES_DIAS
            # relê enquanto faltar ata ou presença; o vídeo, só nos últimos 60 dias (algumas sessões antigas não têm)
            idade = (date.today() - date.fromisoformat(salvo["data"])).days if salvo and salvo.get("data") else 0
            incompleta = bool(salvo) and (not salvo.get("ata_pdf") or not salvo.get("presencas")
                                          or (not salvo.get("video") and idade <= 60))
            if completo or not salvo or recente or incompleta:
                fila.append(s)
    if limite:
        fila = fila[:limite]
    _log(f"Sessões a ler agora: {len(fila)}")

    erros = 0
    for s in fila:
        try:
            dados = parsers.ler_sessao(cli.get(s["url"]), s["id"], s["url"])
        except Exception as e:
            erros += 1
            _log(f"  erro na sessão {s['id']}: {e}")
            continue
        if dados.get("data") and not (config.ANO_INICIAL <= int(dados["data"][:4]) <= config.ANO_FINAL):
            continue
        dados["presentes_resumo"] = s.get("presentes_resumo")
        dados["legislatura"] = config.LEGISLATURA
        dados["coletado_em"] = parsers.agora_iso()
        _salvar_json(config.PASTA_SESSOES / f"{s['id']}.json", dados)
    return len(fila), erros


# ---------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--completo", action="store_true", help="relê todas as páginas, ignorando o que já foi coletado")
    ap.add_argument("--limite", type=int, help="máximo de páginas de detalhe por tipo (para testar)")
    ap.add_argument("--so-proposicoes", action="store_true")
    ap.add_argument("--so-sessoes", action="store_true")
    ap.add_argument("--so-exportar", action="store_true")
    ap.add_argument("--so-gastos", action="store_true", help="só os gastos da Câmara (dados do TCE-RS)")
    args = ap.parse_args(argv)

    anos = config.anos_da_coleta()
    _log(f"Legislatura {config.LEGISLATURA} — anos: {anos}")
    cli = Cliente()
    resumo = {"inicio": parsers.agora_iso(), "anos": anos}

    if not args.so_exportar and not args.so_gastos:
        if not args.so_sessoes:
            resumo["proposicoes_lidas"], resumo["proposicoes_erros"] = coletar_proposicoes(cli, anos, args.completo, args.limite)
        if not args.so_proposicoes:
            resumo["sessoes_lidas"], resumo["sessoes_erros"] = coletar_sessoes(cli, anos, args.completo, args.limite)

    if not args.so_exportar and not args.so_proposicoes and not args.so_sessoes:
        try:  # baixa no máximo uma vez a cada 30 dias (ou sempre, com --completo)
            g = gastos.coletar(cli, anos, forcar=args.completo, log=_log)
            resumo["gastos_anos"] = sorted(g)
        except Exception as e:  # uma falha no TCE não derruba o resto da coleta
            _log(f"Gastos: não foi possível baixar do TCE ({e})")

    resumo.update(exportar.exportar())
    resumo["fim"] = parsers.agora_iso()
    resumo["requisicoes"] = cli.requisicoes
    _salvar_json(config.DADOS / "ultima_execucao.json", resumo)
    _log(f"Pronto. {cli.requisicoes} requisições. Planilhas em {config.PASTA_EXPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
