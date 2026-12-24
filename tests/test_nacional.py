import json
import unittest
from unittest.mock import Mock
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from openpesados import alocacao, analise, descricoes, marcas, nacional, redes


def pagina(html):
    return BeautifulSoup(html, "html.parser")


TITULO = "Caminhão Volkswagen Constellation 31.320 6x4 2024"
URL = "https://www.maquinalista.com/anuncio/caminhao-volkswagen-31-320-2024-123/"
CARD = f'<a href="{urlsplit(URL).path}?pos=1"><h2>{TITULO}</h2> R$ 500.000</a>'


def ficha(desc="Caçamba, 6x4", loja="revenda", preco=500000, estado="InStock"):
    d = {
        "@type": "Product",
        "name": TITULO,
        "productionDate": "2024",
        "url": URL,
        "description": desc,
        "category": "Caminhões",
        "additionalProperty": [
            {"name": k, "value": v}
            for k, v in [
                ("Ano", "2024"),
                ("Cidade", "Marabá"),
                ("Estado", "PA"),
                ("Horas de Uso", "30000"),
            ]
        ],
        "offers": {
            "availability": "https://schema.org/" + estado,
            "itemCondition": "https://schema.org/UsedCondition",
            "priceCurrency": "BRL",
            "price": preco,
            "url": URL,
            "seller": {
                "@type": "Organization",
                "url": f"https://www.maquinalista.com/{loja}/",
            },
        },
    }
    return f"""<div><h1>{TITULO}</h1>30.000 km Marabá - PA R$ 500.000</div>
      <a href="https://maquinalista.com/{loja}">Loja</a>
      <script type="application/ld+json">{json.dumps(d)}</script>"""


class Nacional(unittest.TestCase):
    def vitrine(self, html, card=CARD):
        busca = nacional.PREFIXO + "volkswagen/1"
        base = marcas.CONSULTAS["maquinalista"][busca]
        return marcas.pesquisar(
            "maquinalista", busca, set(), {base: card, URL: html}.__getitem__
        )

    def test_loja_validada_e_cartoes_repetidos(self):
        html = ficha()
        v = self.vitrine(html, CARD + CARD)
        self.assertEqual(v.cartoes, 1)
        (r,) = v.itens
        self.assertEqual(
            (r["modelo"], r["tipo_ano"], r["uf"], r["cidade"], r["km"]),
            (redes.VW_31, "informado", "PA", "Marabá", 30000),
        )
        self.assertEqual(alocacao.vendedor(r), "maquinalista/revenda")
        self.assertEqual(analise.origem(r), alocacao.vendedor(r))
        self.assertEqual(descricoes.extrair(r, pagina(html)), "Caçamba, 6x4")
        with self.assertRaises(ValueError):
            descricoes.extrair(r, pagina(ficha(loja="outra")))
        self.assertTrue(marcas.repetida(v.fonte, r, [dict(r, codigo="123:outra")]))

    def test_exclusoes(self):
        for html in (
            ficha("30.000 horas"),
            ficha("Vendido"),
            ficha("zero km"),
            ficha("tração 8x4"),
            ficha("VW 26.320"),
            ficha(preco=500001),
            ficha(estado="SoldOut"),
            ficha(TITULO),
        ):
            with self.subTest(html=html[:60]):
                self.assertFalse(self.vitrine(html).itens)

    def test_rota_externa_nao_e_aberta(self):
        with self.assertRaises(ValueError):
            nacional.codigo("maquinalista", URL.replace(".com/", ".com.exemplo/"))
        with self.assertRaises(ValueError):
            nacional.codigo(
                "acv", "https://acvcaminhoes.com.br/?estoque=teste&url=outro"
            )

    def test_axor(self):
        alvo = redes.AXOR
        self.assertTrue(nacional.compativel(alvo, "MB Axor 2545 S", "6x2"))
        for texto in [
            "Actros 2545 LS 6x2",
            "Axor 2545 6x2",
            "Axor 2545 S 6x4",
            "Axor 2545 S",
        ]:
            self.assertFalse(nacional.compativel(alvo, "MB " + texto, ""))
        self.assertEqual(redes.modelo("Mercedes-Benz Accelo 817 Baú"), redes.ACCELO_817)
        self.assertEqual(redes.modelo("Volkswagen VW 30320"), redes.VW_30)

    def test_paginacao_com_proxima_incorreta(self):
        base = nacional.ML + "volkswagen/"
        html = CARD + '<a href="?page=2">Próxima</a><a href="?page=9">Última página</a>'
        ler = Mock(return_value=html)
        cards = list(
            nacional.catalogo("maquinalista", base + "?page=8", pagina(html), ler)
        )
        self.assertEqual(len(cards), 2)
        ler.assert_called_once_with(base + "?page=9")

    def test_frota_sem_uf_e_sem_sede_inferida(self):
        slug = "volkswagen/30320-constellation/8x2/2024/33"
        url = nacional.MAGGI + "/" + slug
        card = f'<a href="/seminovos/{slug}">CAMINHAO VW/30.320 CRM 8X2 2023/2024 111347 km PREÇO À VISTA R$ 518.000,00</a>'
        html = f"""<div class="vehicle-price-box"><div><h1>VOLKSWAGEN</h1><p>30.320 8X2</p></div>
        R$ 518.000,00 Ano 2023/2024 KM 111347</div>
        <p class="vehicle-description__text">Carroceria</p>
        <script>["slug","{slug}","c"]</script><footer>Sede em Curitiba/PR</footer>"""

        def extrair(detalhe):
            return nacional.pesquisar(
                "maggi", nacional.PREFIXO + "maggi", card, {url: detalhe}.__getitem__
            )[1]

        (r,) = extrair(html)
        self.assertEqual((r["uf"], r["tracao"], r["tipo_ano"]), ("NI", "8x2", "modelo"))
        self.assertFalse(extrair(html.replace("111347", "111348")))
        self.assertFalse(extrair(html.replace(slug, slug + "4")))

    def test_republicacao_da_concessionaria_nas_duas_ordens(self):
        a = {
            "fonte": "denigris",
            "codigo": "a",
            "modelo": redes.ACCELO_817,
            "ano_informado": 2023,
            "km": 103000,
            "valor_exibido_brl": 290000,
            "url": "https://www.denigris.com.br/seminovos/accelo-817-ab",
        }
        b = dict(
            a,
            fonte="maquinas",
            codigo="42",
            km=103100,
            exibido_centavos=29000000,
            url="https://www.maquinasdeconstrucao.com.br/veiculo/sp/sp/caminhao/mercedes-benz/mb-817/2023/bau/de-nigris---mb/42",
        )
        self.assertTrue(marcas.repetida("maquinas", b, [a]))
        self.assertTrue(
            marcas.repetida("denigris", dict(a, exibido_centavos=29000000), [b])
        )
        self.assertFalse(marcas.repetida("maquinas", dict(b, km=107000), [a]))
        self.assertFalse(
            marcas.repetida("maquinas", dict(b, exibido_centavos=30000000), [a])
        )

    def test_retomada_sem_requisicoes(self):
        plano = nacional.CONSULTAS
        self.assertTrue(
            all(
                marcas.CONSULTAS[f][k] == url
                for f, b in plano.items()
                for k, url in b.items()
            )
        )
        ler = Mock()
        prontas = [(f, b, None) for f, bs in plano.items() for b in bs]
        self.assertEqual(marcas.coletar(prontas, ler, ler, plano=plano), [])
        ler.assert_not_called()

    def test_rodorental_grupo_e_republicacao(self):
        url = "https://rodorental.com.br/produto/vw-31320/"
        card = f"""<li class="product"><a href="{url}" class="woocommerce-LoopProduct-link">
        <h3>VW 31.320 Basculante</h3><span class="price">R$ 300.000,00</span></a></li>"""
        html = f"""<link rel="canonical" href="{url}"><div class="product instock">
        <div class="summary"><h1>VW 31.320 Basculante</h1><span class="price">R$ 300.000,00</span>
        <div class="woocommerce-product-details__short-description">Usado, ano 2010.
        Disponíveis 4 unidades. Valor por unidade. Inspeção em Ipatinga/MG.</div></div></div>"""

        def obter(detalhe):
            return nacional.pesquisar(
                "rodorental",
                nacional.PREFIXO + "rodorental",
                card,
                {url: detalhe}.__getitem__,
            )[1]

        (r,) = obter(html)
        self.assertEqual(
            (r["cidade"], r["uf"], r["exibido_centavos"]), ("Ipatinga", "MG", 30000000)
        )
        self.assertFalse(obter(html.replace("por unidade", "do grupo")))
        outro = dict(
            r, codigo="123:rodorental-maquinas-pesadas", url=URL, fonte="maquinalista"
        )
        self.assertTrue(marcas.repetida("maquinalista", outro, [r]))
        self.assertFalse(marcas.repetida("maquinalista", dict(outro, uf="PR"), [r]))

    def test_querotruck_identifica_versao_pela_descricao(self):
        href = "/anuncio/truck-vuc-mercedes-benz-accelo-2025-00012345"
        url = "https://querotruck.com.br" + href
        titulo = "MERCEDES-BENZ ACCELO 2025 4X2"
        card = pagina(
            f'<a href="{href}">{titulo} 32.242 km R$ 340.000 00012345 Feira de Santana - BA</a>'
        )
        produto = {
            "@type": "Product",
            "url": url,
            "name": titulo,
            "sku": "00012345",
            "offers": {
                "availability": "https://schema.org/InStock",
                "itemCondition": "https://schema.org/UsedCondition",
                "priceCurrency": "BRL",
                "price": 340000,
            },
        }
        html = f"""<h1>{titulo} • 2025</h1>Código : 00012345 Seminovo Características Ano 2025
        Quilometragem 32.242 km Descrição do vendedor Mercedes-Benz Accelo 817 4x2
        Endereço Feira de Santana/BA<script type="application/ld+json">{json.dumps(produto)}</script>"""

        def obter(detalhe):
            return nacional.querotruck(card, {url: detalhe}.__getitem__)[1]

        (r,) = obter(html)
        self.assertEqual((r["modelo"], r["uf"]), (redes.ACCELO_817, "BA"))
        self.assertFalse(obter(html.replace("817", "1117")))
        self.assertFalse(obter(html.replace("UsedCondition", "NewCondition")))
