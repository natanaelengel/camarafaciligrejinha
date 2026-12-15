"""Gera o site estático do Câmara Fácil Igrejinha na pasta public/.

Uso:  python -m site_gerador   (ver README)   ou   python site/gerar_site.py

Lê os dados coletados (dados/), calcula os números (site/calculos.py) e monta
páginas HTML prontas. Não precisa de servidor nem de banco de dados.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "site"))

from jinja2 import Environment, FileSystemLoader, select_autoescape  # noqa: E402

import calculos as K  # noqa: E402
from coletor import config  # noqa: E402

SAIDA = RAIZ / "public"
MODELOS = RAIZ / "site" / "modelos"
SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")

TERMOS = [
    ("Projeto de lei", "Proposta de uma lei nova ou de mudança numa lei. Só vale depois de aprovada pelos vereadores e assinada pelo prefeito."),
    ("Aprovado / Sancionado", "Aprovado: os vereadores votaram a favor. Sancionado: o prefeito assinou e virou lei."),
    ("Rejeitado / Vetado", "Rejeitado: a maioria dos vereadores votou contra. Vetado: o prefeito barrou o que a Câmara aprovou. A Câmara ainda pode derrubar o veto."),
    ("Pedido de providência", "Pedido de conserto ou serviço num lugar específico: um buraco, um bueiro entupido, uma poda."),
    ("Pedido de informação", "Pergunta oficial à Prefeitura sobre gastos, contratos ou obras. Ela tem prazo legal para responder."),
    ("Indicação", "Sugestão do vereador à Prefeitura, como asfaltar uma rua. A Prefeitura não é obrigada a fazer."),
    ("Moção", "Posição pública da Câmara: apoio, repúdio ou apelo sobre um tema. Não muda nenhuma lei."),
    ("Voto de congratulação / de pesar", "Parabéns oficial a uma pessoa ou entidade, ou condolências a uma família."),
    ("Requerimento", "Pedido formal do vereador: um ofício a outro órgão, uma audiência pública, uma licença, a retirada de um projeto."),
    ("Emenda", "Mudança proposta num projeto que já está em votação: tirar, acrescentar ou alterar um trecho."),
    ("Substitutivo", "Texto novo que substitui o projeto original inteiro, em geral feito por uma comissão. Quando ele é aprovado, o original fica \"prejudicado\"."),
    ("Comissão", "Grupo de vereadores que analisa os projetos antes da votação, como a de Constituição e Justiça. Pode sugerir mudanças."),
    ("Mesa Diretora", "Presidente, vice e secretários da Câmara. Cuida da administração da casa e assina projetos sobre ela, como reajustes e cargos."),
    ("Resolução e decreto legislativo", "Decisões que só valem dentro da Câmara ou sobre assuntos dela, como regras internas e títulos honoríficos. Não passam pelo prefeito."),
    ("Suplente e licença", "Quando um vereador se licencia, por exemplo para ser secretário municipal, o suplente do partido ou coligação assume a cadeira."),
    ("Subsídio", "O salário dos vereadores. É fixado numa legislatura para valer na seguinte."),
]

FONTES = [
    ("Processo legislativo da Câmara", "Proposições, autores, tramitação, resultado e documentos.", "igrejinha.votacaoeletronica.inf.br", "Em uso", "pos"),
    ("Sessões plenárias", "Datas, pauta, ata, vídeo e presença nome a nome.", "igrejinha.rs.leg.br/plenaria", "Em uso", "pos"),
    ("Gastos da Câmara", "Valores pagos pela Câmara, por tipo de despesa e por mês. Baixado uma vez por mês. Nomes de fornecedores não são usados porque não conferem com o portal da Câmara.", "dados.tce.rs.gov.br", "Em uso", "pos"),
    ("Recursos anunciados", "Notícias em que os próprios vereadores divulgam verbas conseguidas com deputados e senadores. Mostram o que foi anunciado, não o que foi pago.", "igrejinha.rs.leg.br/noticia", "Não oficial", "aviso-chip"),
    ("Conferência dos recursos", "Emendas registradas no Portal da Transparência, usadas para marcar um anúncio como \"Confere com dado oficial\".", "portaldatransparencia.gov.br", "Em uso", "pos"),
    ("Pedido pela Lei de Acesso", "Votos nominais e frequência oficial da legislatura.", "igrejinha.rs.leg.br (e-SIC)", "Aguardando", "aviso-chip"),
]

REGRAS = [
    ("Projetos de lei", "Dos vereadores: PV, PCL e PELO. Da Prefeitura: PL, PCE e PELO. Resoluções, decretos, mensagens e vetos contam à parte."),
    ("Nomes de ruas e locais", "Projetos cuja ementa começa com \"Denomina\" ou \"Dá denominação\". Contam à parte."),
    ("Pedidos de conserto e serviço", "Indicações (IND) e pedidos de providência (PDP)."),
    ("Perguntas oficiais", "Pedidos de informação (PINF). \"Respondida\" quando a tramitação registra a resposta da Prefeitura. Responder não é o mesmo que resolver."),
    ("Homenagens e posicionamentos", "Votos de congratulação (VC), de pesar (VP) e moções (MOC)."),
    ("Aprovado, vetado ou retirado", "Último resultado registrado na tramitação. Sanção, promulgação e aprovação com texto reescrito (substitutivo) contam como aprovado. Vetado: aprovado pela Câmara e barrado pelo prefeito."),
    ("Presença", "Sessões e reuniões com lista de presença publicada. Sessões marcadas para o futuro ficam de fora. Cada vereador é medido pelas sessões em que constou na lista."),
    ("Autoria", "Quando um documento tem mais de um autor, ele conta para cada um deles."),
]

ARQUIVOS = [
    ("proposicoes.csv", "Proposições", "Uma linha por proposição: tipo, número, ementa, situação, datas e link oficial."),
    ("autorias.csv", "Autorias", "Quem assina cada proposição."),
    ("tramitacoes.csv", "Tramitação", "Cada passo de cada proposição, com data."),
    ("sessoes.csv", "Sessões", "Data, tipo, horários, pauta, ata e vídeo de cada sessão."),
    ("presencas.csv", "Presenças", "Quem compareceu a cada sessão."),
    ("resumo_vereadores.csv", "Resumo por vereador", "Contagens por vereador."),
    ("gastos_camara.csv", "Gastos da Câmara", "Valores pagos por mês e tipo de despesa (TCE-RS)."),
    ("recursos_anunciados.csv", "Recursos anunciados", "Anúncios dos vereadores, com link de cada notícia. Não são dados oficiais."),
]


def _tam(p: Path) -> str:
    n = p.stat().st_size
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


def gerar(saida: Path = SAIDA) -> dict:
    C = K.calcular()
    P = K.bloco_painel(C)
    G = K.bloco_gastos(C)
    R = K.bloco_recursos(C)
    RK = K.bloco_ranking(C)

    env = Environment(loader=FileSystemLoader(MODELOS), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    if saida.exists():
        shutil.rmtree(saida)
    (saida / "vereadores").mkdir(parents=True)
    (saida / "dados").mkdir()

    # muda sempre que o visual muda, para o navegador não usar um estilo velho guardado
    import hashlib
    versao = hashlib.sha256((Path(__file__).parent / "estatico" / "estilo.css").read_bytes()).hexdigest()[:10]
    for v in C["vereadores"]:
        v["pres"] = K.pct(v["presentes"], v["na_lista"]) if v["na_lista"] else "—"
    sess = C["sessoes"]
    anos_sess = sorted({s["data"][:4] for s in sess})
    form_cfg = K._ler_json(config.DADOS / "site" / "formulario.json", {}) or {}
    chave_form = (form_cfg.get("web3forms_access_key") or "").strip()
    raiz_correcao = "{raiz}correcao.html"
    comum = dict(atualizado=P["atualizado"], versao=versao, site_url=SITE_URL,
                 correcao_url=raiz_correcao, total=K.br(C["total"]))

    def escrever(modelo, caminho, **ctx):
        raiz = "../" * caminho.count("/")
        dados_pag = dict(comum, correcao_url=comum["correcao_url"].format(raiz=raiz))
        html = env.get_template(modelo).render(**dados_pag, raiz=raiz, caminho=caminho, **ctx)
        (saida / caminho).parent.mkdir(parents=True, exist_ok=True)
        (saida / caminho).write_text(html, encoding="utf-8")

    termos = [dict(termo=t, def_=d) for t, d in TERMOS]
    for t in termos:
        t["def"] = t.pop("def_")
    escrever("index.html", "index.html", titulo="O que a Câmara de Igrejinha fez desde 2025", menu="painel",
             descricao="Projetos, pedidos, presença, gastos e recursos anunciados dos vereadores de Igrejinha/RS, em palavras simples.",
             P=P, G=G, R=R, vereadores=C["vereadores"], termos=termos)
    cols = [("pres", "#0E6B6B"), ("total", "#5B6670"), ("leis", "#0E6B6B"), ("aprov", "#0B5E4D"), ("rua", "#9AA5AE"),
            ("perg", "#2C7A9E"), ("cons", "#D08A2E"), ("hom", "#9AA5AE"), ("rec", "#C9A54A")]
    escrever("ranking.html", "ranking.html", titulo="Ranking dos vereadores", menu="ranking",
             descricao="Presença, projetos, leis aprovadas, perguntas e pedidos de cada vereador de Igrejinha, lado a lado.",
             K=RK, cols=cols, cores=dict(cols), fotos={v["slug"]: v["cfg"]["foto"] for v in C["vereadores"]})
    escrever("recursos.html", "recursos.html", titulo="Recursos anunciados pelos vereadores", menu="painel",
             descricao="Verbas de deputados e senadores anunciadas pelos vereadores de Igrejinha. Não são dados oficiais.", R=R)
    SS = K.bloco_sessoes(C)
    escrever("sessoes.html", "sessoes.html", titulo="Sessões da Câmara", menu="sessoes", S=SS,
             descricao="Todas as sessões da Câmara de Igrejinha desde 2025: vídeo, presença, pauta, ata e o que foi votado.")
    for s_ in SS["todas"]:
        escrever("sessao.html", f"sessoes/{s_['id']}.html", titulo=f"{s_['titulo']} · {s_['data_br']}", menu="sessoes", s=s_,
                 descricao=f"{s_['titulo']} da Câmara de Igrejinha, {s_['data_br']}: vídeo, presença, pauta, ata e itens apreciados.")
    escrever("papel.html", "papel.html", titulo="O papel do vereador", menu="papel",
             descricao="O que a lei manda o vereador fazer, o que não é função dele e como acompanhar a Câmara de Igrejinha.")
    escrever("termos.html", "termos.html", titulo="Entenda os termos", menu="termos",
             descricao="O que quer dizer cada palavra da Câmara, sem juridiquês.", termos=termos)
    escrever("fontes.html", "fontes.html", titulo="Fontes e método", menu="fontes",
             descricao="De onde vem cada número do Câmara Fácil Igrejinha e como contamos.",
             fontes=[dict(nome=n, desc=d, site=s, status=st, tipo=t) for n, d, s, st, t in FONTES],
             regras=[dict(nome=n, regra=r) for n, r in REGRAS])
    escrever("correcao.html", "correcao.html", titulo="Pedir correção", menu="",
             descricao="Encontrou um erro no Câmara Fácil Igrejinha? Peça a correção.", chave_form=chave_form)
    escrever("correcao-enviada.html", "correcao-enviada.html", titulo="Pedido enviado", menu="",
             descricao="Pedido de correção recebido.")
    escrever("sobre.html", "sobre.html", titulo="Sobre e privacidade", menu="",
             descricao="Projeto cidadão independente. Sem cookies, sem rastreadores.")

    periodo = (f"{anos_sess[0]}–{anos_sess[-1]}" if len(anos_sess) > 1 else (anos_sess[0] if anos_sess else ""))
    for v in [v for v in C["vereadores"] if v["na_lista"] or v["total"]]:
        b = K.bloco_vereador(C, v)
        escrever("vereador.html", f"vereadores/{v['slug']}.html", titulo=v["nome"], menu="vereadores",
                 descricao=f"O que {v['nome']} ({v['partido']}) fez como {b['cargo']} em Igrejinha: projetos, pedidos, presença e recursos anunciados.",
                 periodo_sessoes=periodo, **b)

    # estáticos, fotos e dados para baixar
    shutil.copytree(RAIZ / "site" / "estatico", saida / "estatico")
    (saida / "fotos").mkdir()
    for v in C["vereadores"]:
        f = RAIZ / "site" / "fotos" / v["cfg"]["foto"]
        if f.exists():
            shutil.copy2(f, saida / "fotos" / f.name)
    arquivos = []
    for arq, nome, desc in ARQUIVOS:
        origem = config.PASTA_EXPORT / arq
        if arq == "recursos_anunciados.csv":
            origem = config.DADOS / "recursos" / "recursos_anunciados_2025_2026.csv"
        if origem.exists():
            shutil.copy2(origem, saida / "dados" / arq)
            arquivos.append(dict(arquivo=arq, nome=nome, desc=desc, tamanho=_tam(origem)))
    escrever("dados.html", "dados/index.html", titulo="Baixar os dados", menu="",
             descricao="Planilhas abertas com os dados da Câmara de Igrejinha.", arquivos=arquivos)
    (saida / ".nojekyll").write_text("")
    (saida / "robots.txt").write_text("User-agent: *\nAllow: /\n")
    n = len(list(saida.rglob("*.html")))
    return dict(paginas=n, saida=str(saida), atualizado=P["atualizado"])


if __name__ == "__main__":
    r = gerar()
    print(f"Site gerado: {r['paginas']} páginas em {r['saida']} (dados de {r['atualizado']})")
