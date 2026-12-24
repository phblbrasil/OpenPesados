import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from openpesados import (
    alocacao,
    descricoes,
    historico,
    marcas,
    redes,
)
from openpesados import compradores as co
from openpesados import ofertas_uf as o


def mapa(url):
    return f"<urlset><url><loc>{url}</loc></url></urlset>"


class Direta(unittest.TestCase):
    def test_kothe_verifica_ficha_e_nao_guarda_slug(self):
        base = co.CANAIS["4k"].url
        canal = co.CANAIS["4k_fichas"]
        ref = co.empresas.FONTES["klog"]
        url = base + "carros/veiculo-privado/"
        campos = [
            "",
            "Mercedes-Benz Axor 2545",
            "KM: 45.678",
            "Ano: 2025/2026",
            "Modelo: Axor 2545 S",
            "Descrição: 6x2",
            "R$ 590.000",
        ]
        dados = "".join(
            f'<div class="jet-listing-dynamic-field__content">{x}</div>' for x in campos
        )
        html = f"""<link rel="canonical" href="{url}"><body class="postid-72">
        <div data-elementor-type="single-post">{dados}<div class="jet-listing-grid__item">
        <div class="jet-listing-dynamic-field__content">Descrição: 6x4</div></div></div></body>"""
        paginas = {
            base + "vender/": ref.trecho + " " + ref.frota,
            canal.url: mapa(url),
            url: html,
        }

        def ler():
            return co.pesquisar("4k_fichas", paginas.__getitem__)

        item = ler()["72"]
        self.assertEqual(
            (item.sinal, item.ano, item.km, item.centavos),
            ("axor_2545_s_6x2", 2026, 45678, 59000000),
        )
        self.assertNotIn("privado", str(item))
        paginas[url] = html.replace("6x2", "6x4")
        self.assertEqual(ler()["72"].sinal, "revisar_2545")
        paginas[url] = html.replace("Descrição: 6x2", "Descrição: vendido")
        self.assertEqual(ler(), {})
        paginas[canal.url] = mapa("https://externo.example/carros/axor-2545/")
        with self.assertRaises(ValueError):
            ler()

    def test_mudanca_de_grafia_mesma_loja_e_codigo(self):
        url = (
            co.CAMINHO
            + "daf/daf-xf-ftt-530/202025/cavalo-6x4/cavalo-mecanico/seminovos-botuvera/77"
        )
        atual = url.replace("xf-ftt-530", "xf-530-ftt")
        v = {
            "id": 77,
            "idRevenda": 9752,
            "nomeRevenda": "Seminovos Botuverá",
            "urlRevenda": redes.LOJA + "/veiculo/9752",
            "urlVeiculoPortal": atual,
            "modelo": {
                "marca": {"tipo": {"dscTipoVeiculo": "CAMINHAO"}, "dscMarca": "DAF"},
                "dscModelo": "DAF XF 530 FTT",
            },
            "indAtivo": True,
            "indPublicado": True,
            "indComercializar": "V",
            "tracao": "Cavalo 6x4",
            "anoModelo": 2025,
            "nroKilometragem": "60000",
            "vlrPreco": 610000,
        }
        with (
            patch.object(co, "FICHAS", ()),
            patch.object(co.maquinas, "dados", return_value={"veiculo": v}),
        ):
            itens = co.fichas_botuvera(Mock(), [url, atual])
            self.assertEqual(list(itens), ["77"])
            self.assertEqual(itens["77"].url, atual)
            v["urlVeiculoPortal"] = atual.replace("530", "480")
            with self.assertRaises(ValueError):
                co.fichas_botuvera(Mock(), [url])

    def test_gts_somente_sinal_editorial(self):
        url = co.CANAIS["gts"].url + "post/edicao-1"
        paginas = {
            co.CANAIS["gts_publicacoes"].url: mapa(url),
            url: "<main><article><h1>Compra de Axor 2545 S 6x2</h1></article></main>",
        }
        self.assertFalse(co.pesquisar("gts_publicacoes", paginas.__getitem__))
        paginas[url] = paginas[url].replace("Compra", "Renovação de frota e compra")
        item = co.pesquisar("gts_publicacoes", paginas.__getitem__)["edicao-1"]
        self.assertEqual(item.sinal, "possivel_desmobilizacao")
        self.assertIsNone(item.centavos)

    def test_cartoes_nao_duplicados_e_bloqueio_por_dominio(self):
        self.assertNotIn(
            "klog_fichas",
            co.pendentes([("klog", "compradores/klog", "AcessoRestrito")]),
        )
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        item = co.Item("3", "Outro", "outro", 2024, None, None, co.CANAIS["4k"].url)
        visitas = [("4k", {"3": item}, None), ("4k_fichas", {"3": item}, None)]
        self.assertEqual(
            co.salvar(db, "2026-12-24", visitas), {"4k": 1, "4k_fichas": 0}
        )
        self.assertEqual(co.salvar(db, "2026-12-24", visitas), {})
        self.assertEqual(
            db.execute("select count(*) from monitor_frotas").fetchone()[0], 1
        )
        self.assertEqual(
            db.execute("select count(*) from ofertas_regionais").fetchone()[0], 0
        )


class Vitrines(unittest.TestCase):
    def test_distribuicao_pelas_ufs(self):
        for uf in o.ESTADOS:
            for rota in (
                uf.lower() + "/volkswagen",
                "pesados/" + uf.lower() + "/mercedes-benz-accelo",
            ):
                self.assertIn("marcas/" + rota, marcas.PLANO_UF["napista"])
                self.assertTrue(marcas.FILTROS[rota].endswith(" em " + uf))
        plano = marcas.PLANO_UF
        feitas = [(f, b, None) for f, bs in plano.items() for b in bs]
        ler = Mock()
        self.assertFalse(marcas.coletar(feitas, ler, plano=plano))
        ler.assert_not_called()

    def test_olx_compara_cartao_ficha_e_vendedor(self):
        url = "https://ce.olx.com.br/fortaleza/autos-e-pecas/caminhoes/accelo-817-1234567890"
        titulo = "MB Accelo 817 4x2"
        card = f"""<section class="olx-adcard"><a href="{url}"><h2>{titulo}</h2></a>
        70.000 km 2024 <h3 class="olx-adcard__price">R$ 300.000</h3>Fortaleza</section>"""
        a = {
            "listId": 1234567890,
            "subject": titulo,
            "body": "Accelo 817. Temos outros modelos Accelo 915",
            "category": 2040,
            "location": {"municipality": "Fortaleza", "uf": "CE"},
            "showPrice": True,
            "priceValue": "R$ 300.000",
            "professionalAd": True,
            "user": {"publicAccountId": "loja-exemplo"},
            "properties": [
                {"name": "regdate", "value": "2024"},
                {"name": "mileage", "value": "70000"},
            ],
        }
        d = {
            "@type": "Product",
            "identifier": a["listId"],
            "name": titulo,
            "url": url,
            "offers": {"price": 300000, "priceCurrency": "BRL"},
        }
        estado = {"queries": [{"queryKey": ["ad"], "state": {"data": a}}]}
        html = f"""<link rel="canonical" href="{url}">{titulo} R$ 300.000
        <script type="application/ld+json">{json.dumps(d)}</script>
        <script id="__ADVIEW_STATE__">{json.dumps(estado)}</script>"""

        def busca(h=html, c=card):
            base = o.CONSULTAS["olx"][o.PREFIXO + "817"]
            return marcas.pesquisar(
                "olx", o.PREFIXO + "817", set(), {base: c, url: h}.__getitem__
            ).itens

        (r,) = busca()
        self.assertTrue(descricoes.validar_url(dict(r, fonte="olx")))
        self.assertEqual(
            (r["cidade"], r["uf"], r["km"], r["tipo_ano"]),
            ("Fortaleza", "CE", 70000, "informado"),
        )
        self.assertNotIn("loja-exemplo", str(r))
        self.assertTrue(alocacao.vendedor(dict(r, fonte="olx")).startswith("olx/"))
        self.assertFalse(busca(c=card.replace("70.000", "60.000")))
        self.assertFalse(busca(html.replace('"CE"', '"PE"')))
        self.assertFalse(busca(html.replace("300000", "310000")))
        self.assertFalse(busca(html.replace("Accelo 817.", "Ágio Accelo 817.")))
        self.assertFalse(busca(c=card.replace("70.000", "1")))

    def test_ml_exige_oferta_ativa_e_preco_integral(self):
        url = o.ML + "MLB-1111-vw-30320-_JM"
        titulo = "Caminhão Bitruck 8x2 VW 30.320"
        d = {
            "@type": "Vehicle",
            "sku": "MLB1111",
            "productID": "MLB1111",
            "brand": "Volkswagen",
            "itemCondition": "https://schema.org/UsedCondition",
            "name": titulo,
            "offers": {
                "price": 490000,
                "priceCurrency": "BRL",
                "url": url,
                "availability": "https://schema.org/InStock",
            },
        }
        campos = {
            "Marca": "Volkswagen",
            "Modelo": "VW 30320",
            "Ano": "2025",
            "Quilômetros": "15.000 km",
        }
        linhas = "".join(
            f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in campos.items()
        )
        html = f"""<link rel="canonical" href="{url}"><main><h1>{titulo}</h1>
        <div class="ui-pdp-subtitle">2025 | 15.000 km</div>
        <div class="ui-pdp-price__second-line">R$ 490.000</div>
        <div class="ui-pdp-media__title--plain">Goiânia, Goiás</div>
        <table>{linhas}</table><p class="ui-pdp-description__content">VW 30.320, 8x2 ano 2025</p>
        </main><script type="application/ld+json">{json.dumps(d)}</script>"""

        def ficha(h):
            return o.ficha("mercadolivre", url, BeautifulSoup(h, "html.parser"))

        r = ficha(html)
        self.assertEqual((r["uf"], r["km"], r["tracao"]), ("GO", 15000, "8x2"))
        for extra in [
            "Anúncio pausado",
            "Anúncio finalizado",
            "Ágio",
            "VW 26.320",
            "R$ 30.000 e R$ 50.000",
        ]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                ficha(html.replace("ano 2025", extra))
        with self.assertRaises(ValueError):
            o.codigo("mercadolivre", url.replace(".br/", ".br.externo/"))
