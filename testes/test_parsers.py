from pathlib import Path

from coletor import nomes, parsers

A = Path(__file__).parent / "amostras"
ler = lambda n: (A / n).read_text(encoding="utf-8")


def test_proposicao_coautoria_aprovada():
    p = parsers.ler_proposicao(ler("proposicao_98493.html"), 98493)
    assert (p["sigla"], p["numero"], p["ano"]) == ("PV", 79, 2026)
    assert p["ementa"].startswith("Reconhece a Bandinha")
    assert [a["nome"] for a in p["autores"]] == ["Patricia Silvana Wallauer", "Maxwel Luis de Matos"]
    assert [a["partido"] for a in p["autores"]] == ["PL", "PSB"]
    assert all(a["tipo"] == "vereador" for a in p["autores"])
    assert p["autores"][0]["id_proponente"] == 11671
    assert p["tipo"] == "Projeto de Lei do Legislativo (PV)"
    assert p["inicio_tramitacao"] == "2026-11-04" and p["ultima_movimentacao"] == "2026-12-09"
    assert len(p["tramitacao"]) == 7
    assert p["situacao"] == "aprovada" and p["unanimidade"] and p["situacao_data"] == "2026-12-09"
    assert p["datas_plenario"] == ["2026-11-10", "2026-12-08"]
    assert p["encaminhada_executivo"] is False and p["respondida_executivo"] is None
    assert [d["nome"] for d in p["documentos"]] == ["Anexo", "Parecer Jurídico"]


def test_indicacao_respondida():
    p = parsers.ler_proposicao(ler("proposicao_97082.html"), 97082)
    assert (p["sigla"], p["numero"], p["ano"]) == ("IND", 1268, 2025)
    assert len(p["autores"]) == 1 and p["autores"][0]["nome"] == "Maxwel Luis de Matos"
    assert p["situacao"] == "deferida" and not p["unanimidade"]
    assert p["encaminhada_executivo"] is True and p["respondida_executivo"] is True


def test_lista_proposicoes():
    l = parsers.ler_lista_proposicoes(ler("lista_2025_p30.html"))
    assert l["total"] == 1554 and l["ultima_pagina"] == 78
    assert [i["id"] for i in l["itens"]] == [95469, 97082, 97079]
    assert l["itens"][0]["sigla"] == "PINF" and l["itens"][0]["numero"] == 58


def test_lista_sessoes():
    s = parsers.ler_lista_sessoes(ler("plenarias_2026.html"))
    assert [x["id"] for x in s] == [1435, 1434]
    assert s[0]["presentes_resumo"] is None and s[1]["presentes_resumo"] == "9/9"


def test_sessao_presencas():
    s = parsers.ler_sessao(ler("sessao_1432.html"), 1432)
    assert s["data"] == "2026-11-24" and s["tipo"] == "Sessão Ordinária" and s["numero"] == 42
    assert s["hora_inicial"] == "19h" and s["hora_final"] == "22h06min"
    assert s["pauta_pdf"].endswith("pauta_da_42_sesso.pdf") and s["ata_pdf"].endswith("ata_42.pdf")
    assert "youtube" in s["video"]
    st = {p["nome"]: p["status"] for p in s["presencas"]}
    assert st == {"Atila Rodrigo de Souza": "presente", "Douglas Rodrigues Percoski": "ausente",
                  "Neidi Ione Roos Zeni": "presente"}
    assert s["presencas"][0]["id_vereador_site"] == 1042


def test_unificar_nomes():
    m = nomes.unificar(["Neimar Parreira", "Neimar Luiz Parreira", "Neidi Ione Roos Zeni",
                        "Ana Maria de Oliveira de Sá", "Ana Maria de Oliveira de Sa"])
    assert m["Neimar Parreira"] == "Neimar Luiz Parreira"
    assert m["Neidi Ione Roos Zeni"] == "Neidi Ione Roos Zeni"
    assert m["Ana Maria de Oliveira de Sa"] == m["Ana Maria de Oliveira de Sá"]


def test_situacoes_diversas():
    r = parsers._resumir_tramitacao([
        {"data": "2025-03-01", "texto": "Protocolado em: 01/03/2025", "links": []},
        {"data": "2025-03-10", "texto": "Indeferido", "links": []},
    ])
    assert r["situacao"] == "indeferida"
    r = parsers._resumir_tramitacao([{"data": "2025-03-10", "texto": "Rejeitado por 5 votos a 4", "links": []}])
    assert r["situacao"] == "rejeitada"


def test_executivo_parenteses_vazios_e_partido():
    assert parsers._limpar_nome_autor("Executivo Municipal ()") == ("Executivo Municipal", None)
    assert parsers._limpar_nome_autor("Ver.ª Neidi Ione Roos Zeni (Progressistas)") == ("Neidi Ione Roos Zeni", "PP")
    assert parsers._limpar_nome_autor("Ver. Atila Rodrigo de Souza  (PSDB)") == ("Atila Rodrigo de Souza", "PSDB")


def test_aprovada_depois_sancionada_e_arquivamento():
    t = lambda *xs: [{"data": f"2025-01-{i+1:02d}", "texto": x, "links": []} for i, x in enumerate(xs)]
    r = parsers._resumir_tramitacao(t("Protocolado em: 01/01/2025", "Aprovado por unanimidade",
                                      "Encaminhado para Sanção pelo Executivo", "Sancionado em: 05/01/2025"))
    assert r["situacao"] == "sancionada" and r["aprovada"] is True
    r = parsers._resumir_tramitacao(t("Solicita Arquivamento", "Arquivado"))
    assert r["situacao"] == "arquivada" and r["aprovada"] is False
    r = parsers._resumir_tramitacao(t("Solicita Arquivamento"))
    assert r["situacao"] == "em_tramitacao"
    r = parsers._resumir_tramitacao(t("Retirado via Ofícios: Req. 1201/25 por Neidi Roos"))
    assert r["situacao"] == "retirada"
    r = parsers._resumir_tramitacao(t("Encaminhado para o Destinatário"))
    assert r["situacao"] == "em_tramitacao"


def test_url_da_lista():
    from coletor import config
    u1, u2 = config.url_lista(2025, 1), config.url_lista(2025, 2)
    assert "page=" not in u1 and u2.endswith("&page=2")
    u0 = u1
    for campo in ("especie=", "numero=", "ano=2025", "keyword=", "proponente="):
        assert campo in u0


def test_placar_e_autor_em_branco():
    t = lambda *xs: [{"data": f"2026-12-{i+1:02d}", "texto": x, "links": []} for i, x in enumerate(xs)]
    r = parsers._resumir_tramitacao(t("Pedido de Vistas por Eliton Freitag", "Aprovado por 7x1",
                                      "Encaminhado para Sanção pelo Executivo"))
    assert r["situacao"] == "aprovada" and r["placar"] == "7x1" and not r["unanimidade"]
    html = (A / "proposicao_98493.html").read_text(encoding="utf-8")
    html = html.replace("PV 079/2026", "PL 052/2026")
    html = html[:html.index("<h3>")] + "<h3>Proponente: </h3>" + html[html.index("</h3>") + 5:]
    p = parsers.ler_proposicao(html, 98221)
    assert p["autores"] == [{"nome": "Executivo Municipal", "partido": None, "tipo": "executivo",
                             "id_proponente": None, "inferido": True}]


def test_autor_comissao_sem_link_nao_e_cortado():
    html = (A / "proposicao_97082.html").read_text(encoding="utf-8")
    html = html[:html.index("<h3>")] + ("<h3>Proponentes: Comissão de Constituição e Justiça e "
            "Comissão Permanente de Infraestrutura, Desenvolvimento, Educação, Bem-Estar Social e Saúde – CIDEBS</h3>") \
           + html[html.index("</h3>") + 5:]
    nomes = [a["nome"] for a in parsers.ler_proposicao(html, 1)["autores"]]
    assert nomes == ["Comissão de Constituição e Justiça",
                     "Comissão Permanente de Infraestrutura, Desenvolvimento, Educação, Bem-Estar Social e Saúde – CIDEBS"]


def test_prejudicado_por_substitutivo_conta_como_aprovado():
    from coletor.parsers import _resumir_tramitacao
    r = _resumir_tramitacao([
        {"data": "2025-05-01", "texto": "Protocolado em: 01/05/2025"},
        {"data": "2025-06-03", "texto": "Prejudicado por Aprovação do Substitutivo 004/25"},
    ])
    assert r["situacao"] == "aprovada_por_substitutivo"
    assert r["aprovada"] is True


def test_placeholder_do_site_nao_vira_autor():
    from coletor.parsers import limpar_autores
    r = limpar_autores([
        {"nome": "Comissão de Constituição e Justiça", "tipo": "comissao", "partido": None},
        {"nome": "Patricia Silvana Wallauer (PL) e Selecione o Proponente", "tipo": "vereador", "partido": None},
        {"nome": "Selecione o Proponente", "tipo": "outro", "partido": None},
    ])
    assert [a["nome"] for a in r] == ["Comissão de Constituição e Justiça", "Patricia Silvana Wallauer"]
    assert r[1]["partido"] == "PL"
