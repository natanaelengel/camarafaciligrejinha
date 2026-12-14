"""Unifica os nomes dos vereadores entre os dois sistemas.

O sistema de proposições escreve "Ver. Neimar Parreira" e o site da Câmara,
"Neimar Luiz Parreira". A regra: dois nomes são a mesma pessoa se o primeiro
nome é igual e todas as palavras do nome curto estão no nome longo.
Casos que a regra não resolver vão em vereadores.json -> "apelidos".
"""
from __future__ import annotations

import json
import re
import unicodedata

from . import config

PARTICULAS = {"de", "da", "do", "das", "dos", "e"}


def chave(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"^ver\.?a?\s+", "", s)
    s = re.sub(r"\(.*?\)", "", s)
    return re.sub(r"[^a-z ]+", " ", s).strip()


def _tokens(nome: str) -> list[str]:
    return [t for t in chave(nome).split() if t not in PARTICULAS]


def _apelidos() -> dict[str, str]:
    if config.ARQ_VEREADORES.exists():
        dados = json.loads(config.ARQ_VEREADORES.read_text(encoding="utf-8"))
        return {chave(k): v for k, v in dados.get("apelidos", {}).items()}
    return {}


def unificar(nomes: list[str]) -> dict[str, str]:
    """Recebe nomes como aparecem nas fontes e devolve {nome_original: nome_canonico}."""
    apelidos = _apelidos()
    unicos = sorted({n for n in nomes if n}, key=lambda n: -len(_tokens(n)))
    canonicos: list[str] = []
    mapa: dict[str, str] = {}
    for n in unicos:
        if chave(n) in apelidos:
            mapa[n] = apelidos[chave(n)]
            continue
        tn = _tokens(n)
        alvo = None
        for c in canonicos:
            tc = _tokens(c)
            if tn and tc and tn[0] == tc[0] and set(tn) <= set(tc):
                alvo = c
                break
        if alvo is None:
            canonicos.append(n)
            alvo = n
        mapa[n] = alvo
    return mapa
