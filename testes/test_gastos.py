import io
import zipfile

from coletor import gastos

CAB = ("ano_recebimento,mes_recebimento,cd_orgao,nome_orgao,cd_recebimento,cd_orgao_orcamentario,nome_orgao_orcamentario,"
       "cd_unidade_orcamentaria,nome_unidade_orcamentaria,tp_unidade,tipo_operacao,ano_empenho,ano_operacao,dt_empenho,"
       "dt_operacao,nr_empenho,cd_funcao,ds_funcao,cd_subfuncao,ds_subfuncao,cd_programa,ds_programa,cd_projeto,nm_projeto,"
       "cd_elemento,cd_rubrica,ds_rubrica,cd_fonte_recurso,cd_acomp_exec_orc,cd_recurso,nm_recurso,cd_credor,nm_credor,"
       "tp_pessoa,cnpj_cpf,cgc_te,historico,vl_empenho,nr_liquidacao,vl_liquidacao,nr_pagamento,vl_pagamento,ano_licitacao,"
       "nr_licitacao,mod_licitacao,ano_contrato,nr_contrato,tp_instrumento_contratual")


def linha(op, data, elem, rub, hist, emp="0", pag="0", credor="EMPRESA QUALQUER", cpf="123"):
    base = ["2026", "3", "50001", "CM DE IGREJINHA", "1", "1", "CAMARA", "1", "CAMARA", "CMM", op, "2026", "2026",
            data, data, "2026000000001", "1", "Legislativa", "31", "Acao", "88", "Prog", "2213", "Proj", elem, "319011",
            rub, "1501", "0", "", "", "2", credor, "PJ", cpf, "0", hist, emp, "0", "", "0", pag, "0", "0", "NSA", "", "", ""]
    return ",".join('"%s"' % c if "," in c else c for c in base)


def _zip(texto):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("50001.csv", texto.encode("utf-8"))
    return buf.getvalue()


AMOSTRA = "\n".join([
    CAB,
    linha("E", "2026-01-02", "3.1.90.11", "Vencimentos e vantagens fixas - servidores", "FOLHA", emp="1000"),
    linha("P", "2026-01-05", "3.1.90.11", "Vencimentos e vantagens fixas - servidores", "FOLHA", pag="1000"),
    linha("P", "2026-01-05", "3.1.90.11", "Subsidios", "SUBSIDIO", pag="500"),
    linha("P", "2026-02-10", "3.1.90.13", "INSS - agentes politicos", "INSS", pag="100"),
    linha("P", "2026-02-11", "3.3.90.14", "Diarias no pais", "VIAGEM, BRASILIA", pag="300"),
    linha("P", "2026-03-27", "3.3.90.14", "Diarias no pais", "VALOR DEVOLVIDO", pag="-50"),
    linha("P", "2026-03-01", "3.3.90.39", "Manutencao e conservacao de bens imoveis", "REFORMA", pag="2000"),
    linha("P", "2026-03-02", "4.4.90.52", "Aparelhos e utensilios domesticos", "GELADEIRA", pag="800"),
    linha("P", "2026-03-03", "3.3.90.39", "Serviços de comunicação em geral", "TRANSMISSAO", pag="5000"),
    linha("P", "2026-03-04", "3.3.90.30", "Material para festividades e homenagens", "FLORES", pag="40"),
])


def test_nao_guarda_dados_do_credor():
    linhas = gastos.ler_zip(_zip(AMOSTRA))
    assert linhas and all("nm_credor" not in l and "cnpj_cpf" not in l for l in linhas)
    assert "EMPRESA QUALQUER" not in str(linhas)


def test_agrega_por_grupo_e_mes():
    a = gastos.agregar(gastos.ler_zip(_zip(AMOSTRA)), 2026)
    g = a["por_grupo"]
    assert g["Salários dos servidores (com encargos)"] == 1000
    assert g["Subsídios dos vereadores (com encargos)"] == 600
    assert g["Diárias e passagens"] == 250  # devolução desconta
    assert g["Manutenção, reformas e limpeza"] == 2000
    assert g["Equipamentos e móveis"] == 800
    assert g["Comunicação e publicidade"] == 5000
    assert g["Homenagens e festividades"] == 40
    assert a["total_pago"] == 9690 and a["total_empenhado"] == 1000
    assert a["por_mes"] == {"1": 1500, "2": 400, "3": 7790}
    assert a["pagamentos_ate"] == "2026-03-27" and a["meses_com_dados"] == [1, 2, 3]


def test_compara_so_meses_em_comum():
    a26 = gastos.agregar(gastos.ler_zip(_zip(AMOSTRA)), 2026)
    a25 = dict(a26, ano=2025, meses_com_dados=[1, 2, 3, 4], por_mes={**a26["por_mes"], "4": 999})
    c = gastos.comparar_mesmos_meses(a25, a26)
    assert c["meses"] == [1, 2, 3] and c["total"] == [9690, 9690]
