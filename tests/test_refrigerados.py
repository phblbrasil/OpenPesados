import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from openpesados import monaco as m
from openpesados import ofertas_friobom as o
from openpesados import refrigerados as r


def pista(titulo="VW 24.260 6x2 baú refrigerado 21/22", ano="2022", **kwargs):
    return r.pista("olx", "item", titulo, ano, "Bacabal", "MA", **kwargs)


class Rastreio(unittest.TestCase):
    def test_ano_modelo_nao_e_fabricacao(self):
        self.assertEqual(pista()["ano_evidencia"], "fabricacao_declarada")
        self.assertEqual(
            pista("VW 17190 refrigerado baú carrier", "2021")["ano_evidencia"],
            "ano_informado",
        )
        self.assertEqual(
            pista("VW 24280 2020/2021 baú frigorífico", "2021")["prioridade"],
            "excluir_ano",
        )
        self.assertEqual(
            pista(
                "VW 24280 baú refrigerado",
                "2021",
                descricao="VW 24280 2020/21 refrigerado",
            )["prioridade"],
            "excluir_ano",
        )
        self.assertIsNone(pista("VW 24280 baú refrigerado ano 2022"))
        self.assertIsNone(pista("VW 24280 baú refrigerado", "2013"))
        self.assertIsNone(
            pista("VW 24280 baú refrigerado", "2022", descricao="Baú ano 2021/2022")
        )
        self.assertEqual(
            pista("VW 24280 20/21 baú refrigerado", "2021", fabricacao=True)[
                "prioridade"
            ],
            "revisar_ano",
        )

    def test_fabricacao_do_caminhao_e_do_bau(self):
        self.assertIsNone(
            pista("VW 17.190 baú refrigerado", descricao="Baú fabricado em 2021")
        )
        self.assertEqual(
            pista("VW 17.190 baú refrigerado", descricao="Caminhão fabricado em 2021")[
                "ano_evidencia"
            ],
            "fabricacao_declarada",
        )

    def test_carroceria(self):
        for t in (
            "VW 24280 baú seco",
            "VW 24280 sem refrigeração",
            "VW 24280 17190 baú refrigerado",
            "VW 24280 no chassi",
            "VW 24280 sem baú refrigerado",
            "VW 24250 frigorífico",
            "VW 24280 baú vendido separadamente refrigerado",
        ):
            self.assertIsNone(pista(t, "2021"), t)
        self.assertEqual(
            pista("VW 17190 Baú Thermo King", "2021")["carroceria"],
            "conferir_refrigeracao",
        )
        self.assertEqual(
            pista("VW 24280 câmara fria", "2021")["carroceria"], "bau_refrigerado"
        )

    def test_mencao_nao_atribui_origem(self):
        item = pista(vendedor="Grupo Mônaco")
        self.assertEqual(item["mencao"], "Mônaco")
        self.assertEqual(item["prioridade"], "revisar_mencao")
        self.assertEqual(pista()["prioridade"], "revisar_municipio")
        self.assertEqual(
            pista(vendedor="Friobom Transportes")["mencao"],
            "B & M Transportes (Friobom Transportes)",
        )

    def test_duplicata_nao_funde_anuncios(self):
        a = pista("VW 17190 baú refrigerado", "2021")
        a.update(km="399000", preco_brl="379000")
        b = dict(a, url="outro", prioridade="excluir_ano", ano_evidencia="outro_ano")
        c = dict(a, municipio="SAO LUIS")
        r.duplicatas([a, b, c])
        self.assertEqual(a["prioridade"], "revisar_possivel_duplicata")
        self.assertEqual(b["prioridade"], "excluir_ano")
        self.assertEqual(c["prioridade"], "revisar_municipio")

    def test_leilo_local(self):
        p = BeautifulSoup(
            """<h1>VW 17.190 CRM</h1>
        <div class="informacoes-lote-x__item">Ano 2021/2022</div>
        <div class="informacoes-lote-x__section">Descrição LOCAL - BACABAL-MA. Baú refrigerado.</div>
        <div class="x__vendedor"><strong>Mônaco Diesel</strong></div>""",
            "html.parser",
        )
        a = o.lote("u", p)
        self.assertEqual(a["_frio"]["ano_evidencia"], "fabricacao_declarada")
        self.assertEqual(a["_frio"]["prioridade"], "revisar_mencao")

    def test_canais(self):
        self.assertEqual(
            m.classificar("Estoque variado de caminhões novos e seminovos."),
            "seminovos",
        )
        self.assertEqual(
            m.classificar("Programa de recompra garantida"), "revisar_recompra"
        )
        self.assertEqual(
            m.classificar("Aceitamos seu caminhão na troca"), "revisar_troca"
        )
        for s in (
            "troca de óleo",
            "Não fazemos recompra",
            "Não aceitamos usados",
            "caminhões novos",
        ):
            self.assertFalse(m.classificar(s))

    def test_mapa(self):
        urls = [
            *m.LOJAS.values(),
            m.BASE + "/blog/teste",
            m.BASE + "/recompra",
            "https://outra.com.br/recompra",
            m.BASE + "/blog/teste?telefone=123",
        ]
        xml = (
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{u}</loc></url>" for u in urls)
            + "</urlset>"
        )
        self.assertEqual(set(m.paginas(xml)), set(urls[2:4]))
        with self.assertRaises(ValueError):
            list(m.paginas("<xml>"))

    def test_coleta_idempotente_e_falhas(self):
        def ler(url):
            if url.startswith(r.ofertas_uf.OLX):
                return """<section class="olx-adcard"><a href="https://ma.olx.com.br/regiao-de-sao-luis/autos-e-pecas/caminhoes/vw-123456789">
                <h2>VW 24260 21/22 Baú refrigerado</h2></a><div aria-label="Ano 2022">2022</div>
                <p class="olx-adcard__location">São Luís, Centro</p><h3>R$ 355.000</h3></section>"""
            if url == m.LOJAS["bacabal"]:
                return f'<title>VW Mônaco Diesel</title><a href="{url}">Início</a><h2>Recompra garantida</h2>'
            raise HTTPError(url, 403, "indisponível", None, None)

        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            for d in ("2026-12-23", "2026-12-24"):
                resultado = r.monitorar(d, ler=ler, pasta=pasta)
            self.assertEqual(resultado["ofertas"], {"revisar_municipio": 1})
            self.assertEqual(resultado["monaco"], {"revisar_recompra": 1})
            self.assertIn("vanlex", resultado["falhas"])
            with (pasta / "refrigerados.csv").open() as f:
                (a,) = csv.DictReader(f)
            self.assertEqual(
                (a["primeira_observacao"], a["ultima_observacao"]),
                ("2026-12-23", "2026-12-24"),
            )

    def test_rotacao_maquinalista(self):
        self.assertEqual(list(r.paginas(1, "2026-12-24")), [1])
        self.assertEqual(list(r.paginas(4, "2026-12-24")), [1, 2, 3, 4])
        self.assertEqual(list(r.paginas(34, "2026-12-25")), [1, 5, 6, 7])
        self.assertEqual(list(r.paginas(34, "2027-01-04")), [1, 2, 3, 4])

    def test_descricao_maquinalista(self):
        def abrir(url):
            if url == r.MAQUINALISTA:
                return BeautifulSoup(
                    """<a href="/anuncio/caminhao-24260-2021-23/?pos=2">
                <h2>Caminhão Volkswagen 24.260 2021</h2><p>310.000 km • 2021</p>
                <span>São Luís - MA</span></a>""",
                    "html.parser",
                )
            self.assertEqual(
                url, "https://www.maquinalista.com/anuncio/caminhao-24260-2021-23/"
            )
            return BeautifulSoup(
                f"""<link rel="canonical" href="{url}"><h1>VW 24.260</h1>
                <div class="col-md-9">DESCRIÇÃO Baú refrigerado. Ex-frota Friobom.</div>""",
                "html.parser",
            )

        (rastro,) = r.maquinas(abrir, "2026-12-24")
        self.assertEqual(rastro["prioridade"], "revisar_mencao")
        self.assertEqual(rastro["ano_evidencia"], "ano_informado")

    def test_vanlex(self):
        def abrir(url):
            return BeautifulSoup(
                """<a href="DetalhesVeiculo.aspx?&veiculo=123">VW 17190 2020/2021 <strong>399000</strong> Baú Frigorífico R$ 379.000,00</a>""",
                "html.parser",
            )

        (item,) = r.vanlex(abrir)
        self.assertEqual(
            (item["prioridade"], item["km"], item["preco_brl"]),
            ("excluir_ano", "399000", "379000"),
        )
