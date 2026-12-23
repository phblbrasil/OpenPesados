import json
import re
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from openpesados import historico, servidor
from openpesados.apresentacao import montar_painel


class Apresentacao(unittest.TestCase):
    def conferir_painel(self, html, base):
        self.assertNotRegex(html, r"__[A-Z]+__")
        pagina = BeautifulSoup(html, "html.parser")
        self.assertIn(base, pagina.footer.get_text())
        self.assertTrue(
            pagina.select_one('link[rel="icon"]')["href"].startswith(
                "data:image/svg+xml"
            )
        )
        self.assertEqual(pagina.select_one(".marca")["alt"], "OpenPesados")
        for imagem in pagina.find_all("img"):
            self.assertTrue(imagem["src"].startswith("data:image/svg+xml"))
        self.assertIn("data:font/woff2;base64,", pagina.style.string)
        self.assertFalse(pagina.select('script[src], link[rel="stylesheet"]'))
        self.assertIsNotNone(pagina.select_one("dialog#metodologia"))
        self.assertIsNotNone(pagina.select_one("select#filtroSetor"))
        return {a["href"] for a in pagina.select('a[href*=".csv"],a[href*="?csv="]')}

    def test_relatorio_autonomo_com_csvs_locais(self):
        with TemporaryDirectory() as temp:
            pasta = Path(temp)
            with closing(historico.conectar(pasta / "teste.sqlite3")) as db:
                historico.exportar(db, pasta)
            html = (pasta / "painel.html").read_text(encoding="utf-8")
            links = self.conferir_painel(html, "Base local")
            self.assertIn("historico.csv", links)
            self.assertIn("terceirizadas.csv", links)
            self.assertIn("desmobilizacoes.csv", links)
            self.assertIn("ampliacao_marcas.csv", links)
            self.assertIn("scania_regionais.csv", links)
            self.assertIn("triagem_direta.csv", links)
            self.assertIn("compradores_axor.csv", links)
            for nome in (
                "compradores_23",
                "mapa_compradores",
                "compras_frotas",
                "monitor_regional",
                "prioridades_regionais",
                "frota_polos",
                "canais_polos",
            ):
                self.assertIn(nome + ".csv", links)
            self.assertIn("triagem_setorial.csv", links)
            self.assertIn("amostra_aplicacoes.csv", links)
            self.assertIn("amostra_vinculos.csv", links)
            self.assertIn("perfis_empresas.csv", links)
            self.assertIn("aplicacao_modelos.csv", links)
            self.assertTrue(all((pasta / link).is_file() for link in links))

    @patch("openpesados.servidor.dicionarios", return_value=[])
    def test_nuvem_usa_a_mesma_marca_e_apenas_rotas_permitidas(self, _):
        html = servidor.painel(Mock())
        links = self.conferir_painel(html, "Base na nuvem")
        self.assertIn("/api/painel?csv=historico", links)
        self.assertIn("/api/painel?csv=terceirizadas", links)
        self.assertIn("/api/painel?csv=amostra_aplicacoes", links)
        self.assertIn("/api/painel?csv=amostra_vinculos", links)
        self.assertIn("/api/painel?csv=perfis_empresas", links)
        self.assertIn("/api/painel?csv=aplicacao_modelos", links)
        self.assertIn("/api/painel?csv=desmobilizacoes", links)
        self.assertIn("/api/painel?csv=ampliacao_marcas", links)
        self.assertIn("/api/painel?csv=scania_regionais", links)
        self.assertIn("/api/painel?csv=triagem_direta", links)
        self.assertIn("/api/painel?csv=compradores_axor", links)
        for nome in (
            "compradores_23",
            "mapa_compradores",
            "compras_frotas",
            "monitor_regional",
            "prioridades_regionais",
            "frota_polos",
            "canais_polos",
        ):
            self.assertIn("/api/painel?csv=" + nome, links)
        self.assertIn("/api/painel?csv=triagem_setorial", links)
        permitidas = {
            *historico.VISOES,
            "terceirizadas",
            "aplicacao_modelos",
            "desmobilizacoes",
            "ampliacao_marcas",
            "compradores_axor",
            "compradores_23",
            "mapa_compradores",
            "compras_frotas",
            "monitor_regional",
            "prioridades_regionais",
            "frota_polos",
            "canais_polos",
        }
        self.assertLessEqual(links, {f"/api/painel?csv={v}" for v in permitidas})

    def test_dados_nao_alteram_o_modelo(self):
        texto = "</script><b>__MARCA__</b>"
        html = montar_painel({"historico": [], "teste": texto})
        self.assertNotIn(texto, html)
        conteudo = re.search(r"const dados = (.*);", html).group(1)
        self.assertEqual(json.loads(conteudo)["teste"], texto)
