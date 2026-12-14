"""Trava de segurança: só deixa publicar se a coleta nova parece saudável.

Uso: python site/conferir_coleta.py ANTERIOR.json ATUAL.json
Compara os numeros_painel.json de antes e depois da coleta. Se o total de
proposições ou de sessões cair (site fora do ar, página mudou de formato...),
sai com erro: o GitHub manda e-mail e o site continua com a versão anterior.
"""
import json
import sys


def total_sessoes(d):
    return sum(v.get("sessoes", 0) for v in d.get("sessoes", {}).values())


def main(anterior, atual):
    try:
        a = json.load(open(anterior, encoding="utf-8"))
    except FileNotFoundError:
        print("Sem coleta anterior para comparar: seguindo.")
        return 0
    b = json.load(open(atual, encoding="utf-8"))
    problemas = []
    pa, pb = a.get("proposicoes_total", 0), b.get("proposicoes_total", 0)
    if pb < pa * 0.99:
        problemas.append(f"proposições caíram de {pa} para {pb}")
    sa, sb = total_sessoes(a), total_sessoes(b)
    if sb < sa:
        problemas.append(f"sessões caíram de {sa} para {sb}")
    va, vb = len(a.get("vereadores", {})), len(b.get("vereadores", {}))
    if vb < va - 1:
        problemas.append(f"vereadores encontrados caíram de {va} para {vb}")
    if problemas:
        print("COLETA SUSPEITA, site não atualizado: " + "; ".join(problemas))
        return 1
    print(f"Coleta conferida: {pb} proposições (antes {pa}), {sb} sessões (antes {sa}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
