import csv
from pathlib import Path

from coletor import coletar, config
from coletor.cliente import Cliente

A = Path(__file__).parent / "amostras"


def test_fluxo_completo(tmp_path, monkeypatch):
    for nome, sub in [("DADOS", ""), ("PASTA_PROPOSICOES", "proposicoes"),
                      ("PASTA_SESSOES", "sessoes"), ("PASTA_EXPORT", "export")]:
        monkeypatch.setattr(config, nome, tmp_path / sub if sub else tmp_path)
    monkeypatch.setattr(config, "anos_da_coleta", lambda: [2025, 2026])

    def falso_get(self, url, **kw):
        self.requisicoes += 1
        assert "page=0" not in url, "page=0 quebra a busca no site real"
        if "nlistaproposicoes" in url:
            html = (A / "lista_2025_p30.html").read_text(encoding="utf-8")
            return html.replace('page=78">78', 'page=1">1').replace('page=2">2', 'page=1">1')  # uma página só
        if "sec=proposicao" in url:
            pid = url.rsplit("=", 1)[1]
            f = A / f"proposicao_{pid}.html"
            return f.read_text(encoding="utf-8") if f.exists() else (A / "proposicao_97082.html").read_text(encoding="utf-8")
        if "plenaria?ano=2026" in url:
            return (A / "plenarias_2026.html").read_text(encoding="utf-8")
        if "plenaria?ano=" in url:
            return "<html></html>"
        if "plenaria/visualizar" in url:
            return (A / "sessao_1432.html").read_text(encoding="utf-8")
        raise AssertionError(url)

    monkeypatch.setattr(Cliente, "get", falso_get)
    from coletor import gastos
    from testes.test_gastos import AMOSTRA, _zip
    monkeypatch.setattr(config, "PAUSA_TCE_SEGUNDOS", 0)
    monkeypatch.setattr(gastos, "_baixar", lambda cli, ano: (_zip(AMOSTRA), "Sat, 06 Dec 2026 09:45:33 GMT"))
    assert coletar.main([]) == 0

    exp = tmp_path / "export"
    nomes = sorted(p.name for p in exp.iterdir())
    assert nomes == ["autorias.csv", "dados_site.json", "gastos_camara.csv", "presencas.csv", "proposicoes.csv",
                     "resumo_vereadores.csv", "sessoes.csv", "tramitacoes.csv"]
    import json
    site = json.loads((exp / "dados_site.json").read_text(encoding="utf-8"))
    assert site["gastos"]["comparacao_mesmos_meses"]["meses"] == [1, 2, 3]
    assert "EMPRESA QUALQUER" not in (exp / "dados_site.json").read_text(encoding="utf-8")
    res = list(csv.DictReader(open(exp / "resumo_vereadores.csv", encoding="utf-8-sig")))
    maxwel = next(r for r in res if r["vereador"].startswith("Maxwel"))
    assert int(maxwel["indicacoes"]) >= 1
    douglas = next(r for r in res if r["vereador"].startswith("Douglas"))
    assert douglas["sessoes_ausente"] == "2"  # duas sessões simuladas, ausente nas duas
    print(open(exp / "resumo_vereadores.csv", encoding="utf-8-sig").read())

    # Segunda execução logo depois: nada para reler (incremental).
    chamadas = []
    monkeypatch.setattr(coletar, "_log", lambda m: chamadas.append(m))
    coletar.main([])
    assert any("Proposições a ler agora: 0" in m for m in chamadas)


def test_paginacao_pede_1_a_78(monkeypatch):
    from coletor import coletar
    pedidas = []

    class Falso:
        ultima_resposta = {}

        def get(self, url):
            pedidas.append(url)
            return (A / "lista_2025_p30.html").read_text(encoding="utf-8")

    monkeypatch.setattr(coletar, "_log", lambda m: None)
    coletar.listar_proposicoes(Falso(), [2025])
    paginas = [int(u.split("page=")[1]) if "page=" in u else 1 for u in pedidas]
    assert paginas == list(range(1, 79))
    assert "page=" not in pedidas[0]
