import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from openpesados.home import MARCA, gerar, modelos_publicos


class HomeTest(unittest.TestCase):
    def test_navegacao_e_colaboracao(self):
        for painel in ("/painel", "https://openpesados.pedrobrasil.com.br/painel"):
            with self.subTest(painel=painel), tempfile.TemporaryDirectory() as pasta:
                destino = Path(pasta)
                gerar(destino, painel=painel)
                html = (destino / "index.html").read_text()
                self.assertNotRegex(html, r"__[A-Z_]+__")
                pagina = BeautifulSoup(html, "html.parser")
                self.assertEqual(pagina.select_one(".acesso")["href"], painel)
                for link in pagina.select('a[href^="#"]'):
                    self.assertIsNotNone(pagina.find(id=link["href"][1:]))
                for link in pagina.select("a[download]"):
                    self.assertTrue((destino / link["href"]).is_file())
                for aba in ("mercado", "ofertas", "analise", "renovacao", "frotistas"):
                    self.assertIsNotNone(pagina.find("a", href=f"{painel}#{aba}"))
                self.assertIn("Índice de Potencial de Renovação de Frota", pagina.get_text())
                self.assertEqual(len(pagina.select('#participar a[href*="/issues/new?"]')), 2)
                self.assertIn("pull request", pagina.select_one("#participar").get_text())

    def test_ranking_e_lacunas(self):
        modelos = modelos_publicos()
        self.assertEqual(len(modelos), 20)
        self.assertEqual(modelos["DAF/XF 530"]["acumulado"], 2838)
        self.assertEqual(modelos["VOLVO/FH 540"]["mensais"][-1], 360)
        self.assertTrue(all(len(m["mensais"]) == 11 for m in modelos.values()))
        self.assertTrue(any(None in m["mensais"] for m in modelos.values()))

    def test_apenas_arquivos_publicos(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta)
            gerar(destino)
            self.assertEqual(
                {
                    str(f.relative_to(destino))
                    for f in destino.rglob("*")
                    if f.is_file()
                },
                {
                    "index.html",
                    "mercado.js",
                    "estilo.css",
                    "serie_top20.csv",
                    "frota_mercado.csv",
                    "amostra_uf.csv",
                    "amostra_regiao.csv",
                }
                | {"marca/" + nome for nome in MARCA},
            )
            self.assertNotIn("__MODELOS__", (destino / "mercado.js").read_text())
