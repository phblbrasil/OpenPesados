import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from bs4 import BeautifulSoup

from openpesados import historico, para, top20
from openpesados import norte_nordeste as n
from openpesados.portais_regionais import FONTES


def html(s):
    return BeautifulSoup(s, "html.parser")


class Para(unittest.TestCase):
    def test_foco_na_versao_e_tracao(self):
        def item(nome):
            return para.oferta(
                "https://teste.invalid/1", "1", nome, "2022/2023", "205.000", 45000000
            )

        for texto, modelo, eixos in (
            ("Mercedes-Benz Axor 3344 S 6x4", para.AXOR, "6x4"),
            ("MB AXOR 3344S 6X4T", para.AXOR, "6x4"),
            ("DAF XF-530 6x2", para.XF, "6x2"),
            ("DAF XF FTT530", para.XF, ""),
            ("VW Meteor 29-520 6X4", para.METEOR, "6x4"),
            ("Volkswagen 29520 Meteor", para.METEOR, ""),
        ):
            with self.subTest(texto):
                r = item(texto)
                self.assertEqual((r["modelo"], r["tracao"]), (modelo, eixos))
        for nome in (
            "Axor 3344 6x4",
            "Axor 3344 K 6x4",
            "Axor 3344 S 6x2",
            "Axor 3344S",
            "Axor 3344S 6x2 6x4",
            "VW 29520 6x4",
            "VW Constellation 29.520",
            "Meteor 29.530",
            "Meteor 28.480",
            "DAF XF 530 vendido",
            "DAF XF 480",
            "DAF XF 530 leilão",
            "Volvo FH 540",
        ):
            with self.subTest(nome):
                self.assertIsNone(item(nome))

    def test_mercado_exige_filtro_ficha_e_local(self):
        filtro = (
            '<select name="state_id"><option selected value="15">Pará</option></select>'
        )
        vazio = (
            filtro
            + '<div class="mob-search-results">0 veículos encontrados Nenhum anúncio encontrado</div>'
        )
        self.assertEqual(para.mercado(html(vazio), None), (0, []))
        for s in (
            "",
            vazio.replace("Pará", "Paraná"),
            vazio.replace("0 veículos", "1 veículo"),
        ):
            with self.assertRaises(ValueError):
                para.mercado(html(s), None)
        pagina = html(
            filtro
            + """
        <div class="mob-search-results">1 veículo encontrado
        <div class="mob-hcard"><a href="/caminhoes/vw/meteor/7">
        <div class="mob-hcard__make">VW</div><h4 class="mob-hcard__model">Meteor 29.520 6x4</h4>
        <div class="mob-hcard__details">2022 • 107.300 km <span>Marabá, Pará</span></div>
        <div class="mob-hcard__price">R$ 305.000,00</div></a></div></div>"""
        )
        ficha = """<link rel="canonical" href="https://mercadocaminhoes.com.br/caminhoes/vw/meteor/7">
        <div><h1 class="vehicle-title">VW Meteor 29.520 6x4</h1>Preço R$ 305.000,00 Ano 2022
        Quilometragem 107.300 km Localização Marabá - Pará Descrição Usado</div>"""
        _, [r] = para.mercado(pagina, lambda _: html(ficha))
        self.assertEqual(
            (r["codigo"], r["modelo"], r["km"], r["tipo_ano"]),
            ("7", para.METEOR, 107300, "informado"),
        )
        for antigo, novo in (
            ("Pará", "Bahia"),
            ("107.300", "107.301"),
            ("305.000", "302.000"),
            ("Usado", "Vendido"),
            ("/7", "/9"),
        ):
            teste = html(ficha.replace(antigo, novo))
            self.assertEqual(para.mercado(pagina, lambda _, t=teste: t), (1, []))

    def test_superpesados_so_consulta_pa_e_reutiliza_a_ficha(self):
        base = para.SUPER + "marca/mercedes-benz"
        url = para.SUPER + "anuncio/axor-2"
        card = f"""<article class="products_item"><a href="{url}" title="Cavalo Mecânico Mercedes Benz Axor 6x4"></a>
        <p>R$ 318.000,00</p><span class="location">Belém/PA</span><span class="year">2019</span>
        <span class="km">325.000 KM</span><span class="condition">Usado</span></article>"""
        pagina = f'<section class="products">{card}</section>'
        ficha = f"""<link rel="canonical" href="{url}"><div class="product_info">
        <h1>Cavalo Mecânico Mercedes Benz Axor 6x4</h1>Axor 3344 S
        ANÚNCIO: M2019-U-00002 VISITAS: 3 QUILOMETRAGEM 325.000 KM ANO/MODELO 2019/AXOR
        LOCALIZAÇÃO Belém/PA Por R$ 318.000,00</div><div>Vendidos em São Paulo</div>"""
        paginas = {
            base: html(
                pagina.replace("Belém/PA", "Vitória/ES").replace("axor-2", "axor-1")
                + f'<div class="paginator"><a href="{base}/2">2</a></div>'
            ),
            base + "/2": html(pagina),
            url: html(ficha),
        }
        abrir = Mock(side_effect=paginas.__getitem__)
        vistos = set()
        qtd, [r] = para.superpesados(base, abrir, vistos)
        self.assertEqual(
            (qtd, r["modelo"], r["uf"], r["codigo"]),
            (2, para.AXOR, "PA", "M2019-U-00002"),
        )
        self.assertEqual(para.superpesados(base, abrir, vistos), (2, []))
        self.assertEqual(abrir.call_count, 5)
        paginas[url] = html(ficha.replace("3344 S", "3344 K"))
        self.assertEqual(para.superpesados(base, abrir, set()), (2, []))

    def test_selectrucks_nao_mistura_marcas_estados_nem_precos(self):
        url = para.ESTOQUE_SELECT + "DAF"
        card = """<article class="est-card" data-marca="DAF" data-tipo="Seminovo" data-preco="405000">
        <h3 class="est-tt">DAF XF 530</h3><p class="est-ver">6X4</p>
        <ul class="est-specs">2021/2022 101.500 km Diesel</ul><p class="est-loc">Marabá (PA)</p>
        <a class="est-cta" href="/caminhao-seminovo-usado/daf-xf-530-123"></a></article>"""
        lista = '<button class="est-achip"><span>DAF</span></button><p class="est-count">2 veículos encontrados</p>'
        pagina = html(
            lista
            + card
            + card.replace("Marabá (PA)", "Betim (MG)")
            + card.replace("DAF", "Volkswagen")
        )
        ficha = """<h1 class="ein-h1">DAF XF 530 6X4</h1><ul class="ein-meta">Marabá (PA) 2021/2022 101.500 km</ul>
        Ficha técnica <dl class="ein-fg">Ano 2021/2022 KM 101.500 km Cidade Marabá (PA) Tração 6X4</dl>
        <p class="ein-preco-v">R$ 405.000</p>"""
        render = Mock(side_effect=[pagina, html(ficha)])
        n_cards, [r] = para.selectrucks(url, render)
        self.assertEqual(
            (
                n_cards,
                r["modelo"],
                r["ano_informado"],
                r["tracao"],
                r["exibido_centavos"],
            ),
            (2, para.XF, 2022, "6x4", 40500000),
        )
        for erro in (
            ficha.replace("(PA)", "(BA)"),
            ficha.replace("405.000", "404.000"),
            ficha.replace("Tração 6X4", "Tração 6X2"),
        ):
            self.assertEqual(
                para.selectrucks(url, Mock(side_effect=[pagina, html(erro)])), (2, [])
            )
        with self.assertRaises(ValueError):
            para.selectrucks(url, Mock(return_value=html(lista + card)))

    def test_revemar_exige_uf_na_descricao_e_contagem_inteira(self):
        url = para.CONSULTAS["revemar", "para/3016"]
        filtros = """<form id="list-filters"><label>Marabá (1)<input name="unit_id[]" checked value="3016"></label>
        <label>XF (1)<input name="brand_model_id[]" data-value="XF"></label></form>
        <p class="vehicleCounterText">1 veículo encontrado</p>"""
        pagina = html(
            filtros
            + """<div id="list-cars"><div class="card">
        <a class="img" href="/seminovo-usado/daf-xf-42?r=2"></a><h5 class="title">DAF XF 530</h5>
        <div class="infos">2022 / 2022 215.000 Km</div><p class="price">R$ 400.000,00</p></div></div>"""
        )
        ficha = """<span class="inline-data-binding">DAF XF 530</span>
        <p><span class="inline-data-binding">Veículo em Marabá/PA</span></p>
        <span class="inline-data-binding">2022 / 2022</span><span class="inline-data-binding">215.000 Km</span>
        <span class="valueFirstPrice">R$ 400.000,00</span><footer>Marabá/PA</footer>"""
        _, [r] = para.revemar(url, Mock(side_effect=[pagina, html(ficha)]))
        self.assertEqual((r["modelo"], r["tracao"], r["codigo"]), (para.XF, "", "42"))
        sem_uf = html(ficha.replace("Veículo em Marabá/PA", "Loja de Marabá/PA"))
        self.assertEqual(para.revemar(url, Mock(side_effect=[pagina, sem_uf])), (1, []))
        for caso in (
            filtros,
            filtros.replace("3016", "3002"),
            filtros.replace("XF (1)", "XF (2)"),
        ):
            with self.assertRaises(ValueError):
                para.revemar(url, Mock(return_value=html(caso)))
        self.assertEqual(
            para.revemar(url, Mock(return_value=html(filtros.replace("XF", "Onix")))),
            (1, []),
        )

    def test_plano_importa_uma_vez_e_somente_pa(self):
        self.assertEqual(
            set(para.CONSULTAS), {k for k in n.plano({}) if k[1].startswith("para/")}
        )
        self.assertEqual(len(para.CONSULTAS), 11)
        self.assertTrue(all(f in FONTES for f, _ in para.CONSULTAS))
        dia = "2026-12-21"
        r = para.oferta(
            "https://teste.invalid/a", "a", "DAF XF 530 6x2", "2022", "202000", 42000000
        )
        with (
            TemporaryDirectory() as pasta,
            closing(historico.conectar(Path(pasta) / "teste.db")) as db,
        ):
            top20.registrar(
                db,
                dia,
                {
                    "fonte": "maquinas",
                    "busca": "1",
                    "modelo": para.XF,
                    "segmento": "Pesado",
                },
                1,
                [dict(r, codigo="b", uf="SP", km=300000)],
            )
            chamadas = [
                (
                    "superpesados",
                    "para/cavalos",
                    2,
                    [r, dict(r, codigo="c", km=210000, uf="MA")],
                ),
                ("selectrucks", "para/daf", 1, [dict(r, codigo="d")]),
            ]
            self.assertEqual(sum(n.importar(db, dia, chamadas).values()), 1)
            self.assertEqual(n.importar(db, dia, chamadas), {})
            self.assertEqual(
                db.execute("SELECT uf,codigo FROM ofertas_regionais").fetchall(),
                [("PA", "a")],
            )
