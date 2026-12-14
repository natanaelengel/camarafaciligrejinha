# Câmara Fácil Igrejinha — coletor de dados (legislatura 2025–2028)

Lê as páginas públicas da Câmara e gera planilhas com o que cada vereador propôs, o que foi aprovado e a presença nas sessões.

## Fontes

| O quê | Onde |
|---|---|
| Proposições (autor, tipo, tramitação, resultado, PDFs) | igrejinha.votacaoeletronica.inf.br |
| Sessões, presença nome a nome, pauta, ata e vídeo | igrejinha.rs.leg.br/site/plenaria |

| Gastos da Câmara por tipo de despesa e mês | dados.tce.rs.gov.br — "Despesa orçamentária por empenhos CM DE IGREJINHA" |

Votos individuais não estão publicados para esta legislatura: o painel de votação nominal vai só até maio de 2021. Isso faz parte do pedido pelo e-SIC.

## Jeito mais fácil (Mac)

- **`testar.command`**: dê dois cliques. Na primeira vez, ele pede o e-mail de contato, instala o que precisa, roda os testes e faz uma coleta pequena (15 páginas de cada tipo). O resultado fica em `teste.log`.
- **`coletar.command`**: dê dois cliques para a coleta completa (a primeira leva 2 a 3 horas; depois, poucos minutos por dia). O registro fica em `coleta.log`.

Se o macOS avisar que não pode abrir o arquivo, clique nele com o botão direito, escolha **Abrir** e confirme.

## Como rodar pelo Terminal

```bash
cd ~/Documents/"Câmra Fácil Igrejinha"
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

1. Crie o arquivo `contato.txt` com um e-mail de contato. Ele vai na identificação do coletor:
   ```bash
   echo "seu-email@exemplo.com" > contato.txt
   ```
2. Faça um teste rápido, com no máximo 20 páginas de cada tipo:
   ```bash
   python -m coletor.coletar --limite 20
   ```
3. Faça a primeira carga completa. São cerca de 3 mil proposições, a uma página a cada ~2,5 s, o que dá umas 2 a 3 horas. Rode à noite, com o Mac ligado na tomada:
   ```bash
   caffeinate -i python -m coletor.coletar
   ```
   Se for interrompida, basta rodar de novo: o coletor continua de onde parou.
4. Depois disso, rode uma vez por dia (o mesmo comando). Ele relê só o que é novo ou ainda está em tramitação, e leva poucos minutos.

## Gastos da Câmara (TCE-RS)

O coletor baixa, no máximo uma vez a cada 30 dias, o arquivo oficial de empenhos da Câmara nos dados abertos do TCE-RS e calcula quanto foi pago por tipo de despesa (salários, subsídios, manutenção, comunicação, diárias e passagens…) e por mês.

- **Nomes de credor não são guardados.** No arquivo do TCE de 2026 eles não conferem com o Portal da Transparência da Câmara (ex.: empenhos 1, 9, 22, 24 e 30/2026). Valores, datas e tipos de despesa conferem.
- O TCE publica com atraso: em dez/2026, o arquivo de 2026 ia só até março. A comparação entre anos usa só os meses que os dois anos têm.
- Rodar só esta parte: `python -m coletor.coletar --so-gastos` (com `--completo` para forçar novo download).

## O que sai em `dados/export/`

| Arquivo | Conteúdo |
|---|---|
| `resumo_vereadores.csv` | Uma linha por vereador: proposições por tipo, projetos aprovados, pedidos de informação respondidos, presença |
| `proposicoes.csv` | Uma linha por proposição: tipo, ementa, autores, situação, datas, link |
| `autorias.csv` | Uma linha por autor de cada proposição (coautorias contam para cada autor) |
| `tramitacoes.csv` | Cada passo da tramitação |
| `sessoes.csv` / `presencas.csv` | Sessões e a presença de cada vereador em cada uma |
| `gastos_camara.csv` | Valor pago pela Câmara por ano, mês e tipo de despesa |
| `numeros_painel.json` | Números do painel (leis, respostas da Prefeitura, presença, por vereador). Gerado com `python -m coletor.numeros_painel` |
| `dados_site.json` | Tudo junto, pronto para alimentar o site |

Os arquivos brutos ficam em `dados/proposicoes/` e `dados/sessoes/` (um JSON por item, com a data da coleta).

## Regras de convivência com o site da Câmara

- Uma requisição por vez, com pausa de ~2,5 s. Se o servidor pedir calma (erro 429/503), o coletor espera minutos.
- O coletor se identifica com nome e contato.
- O robots.txt do sistema de proposições libera coletores comuns e declara `ai-train=no`. Não use estes dados para treinar modelos de IA.
- Coleta só o que é público e não passa por login nem captcha.

## Como ler os números (para o site)

- **Quantidade não é qualidade.** Indicações e pedidos de providência são numerosos e simples. Mostre os tipos separados e evite um ranking único.
- `aprovada` vale também para projetos que depois foram sancionados ou promulgados.
- Presença: o percentual considera as sessões em que o nome aparece na lista. Ausência justificada não conta como presença.
- Para um nome que não for unificado entre os dois sistemas, adicione um apelido em `vereadores.json`.
- Cada linha tem o link para a página original. Mantenha esse link visível no site.

## Testes

```bash
pip install pytest && python -m pytest -q testes
```
Os testes usam cópias de páginas reais (`testes/amostras/`). Se a Câmara mudar o layout e algo quebrar, salve a página nova ali e ajuste `coletor/parsers.py`.


## O site

O site público (camarafaciligrejinha.com) é gerado a partir dos dados, sem servidor nem banco de dados.

- **Ver no seu Mac:** dois cliques em `ver_site.command`. Ele gera o site na pasta `public/` e abre no navegador.
- **Gerar à mão:** `python site/gerar_site.py`.
- **Coleta diária (no Mac):** os sites da Câmara recusam acessos de servidores de fora do Brasil, então a coleta roda no Mac do projeto. Instale uma vez com dois cliques em `automacao/instalar_coleta_automatica.command`. Todo dia às 03:17 (ou quando o Mac acordar) ela coleta, confere (`site/conferir_coleta.py` não deixa enviar se os números caírem de repente) e envia os dados ao GitHub. Se algo falhar, aparece um aviso no Mac e o site continua com a versão anterior. Registro em `~/CamaraFacilColeta/coleta_automatica.log`.
- **Publicação:** `.github/workflows/site.yml` gera e publica o site no GitHub Pages sempre que chegam dados novos ou o site muda.

O que fica para editar à mão, em `dados/site/`:

| Arquivo | Para quê |
|---|---|
| `vereadores.json` | Quem aparece no site, foto, e se está ativo ou licenciado |
| `resumos_leis.json` | Resumos em linguagem simples dos projetos de lei (sem resumo, o site mostra a ementa oficial) |
| `recursos_conferidos.json` | Anúncios de recursos que conferem com dado oficial (selo verde) |

E `dados/recursos/recursos_anunciados_2025_2026.csv`, com os recursos anunciados pelos vereadores (não oficiais).
Mudar qualquer um deles e enviar ao GitHub republica o site sozinho.
