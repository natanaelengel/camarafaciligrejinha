"""Configuração do coletor do Câmara Fácil Igrejinha."""
import os
from datetime import date
from pathlib import Path

# --- Identificação ---------------------------------------------------------
# O contato vem do arquivo contato.txt (na pasta do projeto) ou da variável de
# ambiente CAMARA_FACIL_CONTATO. Se a Câmara tiver algum problema com o coletor,
# sabe com quem falar.
RAIZ = Path(__file__).resolve().parent.parent


def _contato() -> str:
    if os.environ.get("CAMARA_FACIL_CONTATO"):
        return os.environ["CAMARA_FACIL_CONTATO"].strip()
    arq = RAIZ / "contato.txt"
    return arq.read_text(encoding="utf-8").strip() if arq.exists() else ""


CONTATO = _contato()
# Identifica o projeto pelo endereço do site (que tem formulário de contato),
# sem expor dados pessoais de quem mantém o coletor.
USER_AGENT = "CamaraFacilIgrejinha/0.2 (projeto cidadao de dados publicos; +https://camarafaciligrejinha.com)"

# --- Ritmo -----------------------------------------------------------------
# Segundos entre requisições (mais um pequeno sorteio). Não diminua muito.
PAUSA_SEGUNDOS = 2.5

# --- Recorte ---------------------------------------------------------------
LEGISLATURA = "2025-2028"
ANO_INICIAL = 2025
ANO_FINAL = 2028


def anos_da_coleta() -> list[int]:
    """Anos da legislatura que já começaram (2025 até o ano corrente)."""
    return list(range(ANO_INICIAL, min(ANO_FINAL, date.today().year) + 1))


# --- Versão do formato dos dados ----------------------------------------------
# Aumente quando o leitor (parsers.py) passar a extrair algo novo: tudo que foi
# salvo numa versão anterior é relido na próxima coleta.
VERSAO_DADOS = 2

# --- Atualização incremental -----------------------------------------------
# Uma proposição já coletada é relida se foi lida há mais de N dias
# e teve movimentação nos últimos M dias (ou seja, ainda está "viva").
RELER_APOS_DIAS = 7
CONSIDERAR_ATIVA_DIAS = 180
# Sessões são relidas enquanto faltar ata/presença ou se forem recentes.
RELER_SESSOES_RECENTES_DIAS = 45

# --- Fontes ----------------------------------------------------------------
# Atenção, duas manias do sistema de proposições:
# 1) só responde à busca se TODOS os campos do formulário vierem no endereço, mesmo vazios;
# 2) as páginas vão de 1 a N (page=1 é a 1ª, igual a pedir sem o parâmetro);
#    "page=0" devolve "Não foram encontrados resultados".
URL_LISTA_PROPOSICOES = ("https://igrejinha.votacaoeletronica.inf.br/?sec=nlistaproposicoes"
                         "&especie=&numero=&ano={ano}&keyword=&proponente=")


def url_lista(ano: int, pagina: int = 1) -> str:
    return URL_LISTA_PROPOSICOES.format(ano=ano) + (f"&page={pagina}" if pagina > 1 else "")
URL_PROPOSICAO = "https://igrejinha.votacaoeletronica.inf.br/?sec=proposicao&id={id}"
URL_PLENARIAS_ANO = "https://igrejinha.rs.leg.br/plenaria?ano={ano}"

# --- Gastos (dados abertos do TCE-RS) ---------------------------------------
# Código do órgão "CM DE IGREJINHA" nos dados abertos do TCE-RS.
TCE_CODIGO_CAMARA = "50001"
URL_TCE_EMPENHOS = "https://dados.tce.rs.gov.br/dados/municipal/empenhos/{ano}/{orgao}.csv.zip"
PAUSA_TCE_SEGUNDOS = 10      # o robots.txt do TCE pede 10 s entre acessos
REBAIXAR_GASTOS_DIAS = 30    # baixa de novo uma vez por mês

# --- Pastas ----------------------------------------------------------------
DADOS = RAIZ / "dados"
PASTA_PROPOSICOES = DADOS / "proposicoes"
PASTA_SESSOES = DADOS / "sessoes"
PASTA_EXPORT = DADOS / "export"
ARQ_VEREADORES = RAIZ / "vereadores.json"
