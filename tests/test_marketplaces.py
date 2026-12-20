"""Cenários sintéticos de páginas e anúncios, sem rede nem dados de vendedores."""

import hashlib
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from openpesados.anuncios import FONTES, extrair
from openpesados.estoques import coletar_fonte
from openpesados.historico import codigo
from openpesados.marketplaces import (
    BUSCAS_TRUCADAO,
    descricao_trucadao,
    listar_trucadao,
)

DIA = "2026-12-20"
URL = "https://www.trucadao.com.br/cavalo-mecanico/volvo/sp/fh-540/123"
VITRINE = """
<div class="item">
  <a class="product-img" href="/veiculo/itu/sp/caminhao/daf/daf-xf-ftt-530/2022/cavalo-6x4/cavalo-mecanico/loja/987"></a>
  <div class="detalhe-modelo">DAF XF FTT 530</div>
  <div class="detalhe-ano">2021/2022</div>
  <div class="detalhe-preco"><span class="price">R$ 420.000,00</span></div>
  <h3 class="caracteristica-seo">Cavalo Mecânico</h3>
  <h3 class="caracteristica-seo">Cavalo 6x4</h3>
</div>"""


def card(identificador=123):
    return f"""<a href="/cavalo-mecanico/volvo/sp/fh-540/{identificador}">
       <h4>Cavalo Mecânico Volvo FH 540 20/21</h4>
       <p class="price">R$ 450.000,00</p></a>"""


def ficha(*, preco="450000.00", km="300000", eixos="6x4", situacao="Usado"):
    props = {"Configuração": eixos, "Ano": "2020", "Quilometragem": km + " km"}
    produto = {
        "@type": "Product",
        "brand": {"name": "Volvo"},
        "model": "FH 540",
        "sku": "123",
        "additionalProperty": [{"name": k, "value": v} for k, v in props.items()],
        "offers": {
            "url": URL,
            "price": preco,
            "priceCurrency": "BRL",
            "availability": "https://schema.org/InStock",
        },
    }
    campos = {
        "Tipo": "Cavalo Mecânico",
        "Configuração": eixos,
        "Marca": "Volvo",
        "Modelo": "Fh 540",
        "Ano": "20/21",
        "Km / Horas": km,
        "Situação": situacao,
    }
    linhas = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in campos.items())
    return f"""<script type="application/ld+json">{json.dumps(produto)}</script>
        <h2 class="price-desktop">R$ 450.000,00</h2>
        <table>{linhas}</table><section><pre>Descrição do vendedor</pre></section>"""


class TestMarketplaces(unittest.TestCase):
    def test_dominio_por_sessao(self):
        dominios = [urlsplit(f.url).hostname for f in FONTES.values()]
        self.assertEqual(len(dominios), len(set(dominios)))

    def test_vitrine_sem_visitar_ficha(self):
        ler = Mock(return_value=VITRINE * 2)
        paginas, (r,) = coletar_fonte("carretas", DIA, ler)
        self.assertEqual(paginas, 1)
        ler.assert_called_once_with(FONTES["carretas"].url)
        self.assertEqual(codigo("carretas", r["url"]), "987")
        self.assertEqual(r["modelo"], "DAF/XF 530")
        self.assertEqual(r["valor_exibido_brl"], "420000.00")
        self.assertEqual(
            (r["status"], r["preco_anunciado_brl"], r["km"]), ("sem_ficha", "", "")
        )
        self.assertEqual(
            extrair(
                "carretas", VITRINE.replace("Cavalo 6x4", "Cavalo 8x2"), DIA, self.fail
            ),
            [],
        )

    def test_trucadao_exige_produto_e_ficha_compatíveis(self):
        ler = Mock(return_value=ficha())
        (r,) = extrair("trucadao", card() * 2, DIA, ler)
        ler.assert_called_once_with(URL)
        self.assertEqual(codigo("trucadao", r["url"]), "123")
        self.assertEqual(
            (r["ano_informado"], r["tipo_ano"], r["km"]), ("2021", "modelo", "300000")
        )
        self.assertEqual(r["preco_anunciado_brl"], "450000.00")
        for campo in ("revisao", "descricao", "titulo_estoque"):
            self.assertNotIn(campo, r)
        with self.assertRaises(ValueError):
            extrair("trucadao", card(124), DIA, ler)
        with self.assertRaises(ValueError):
            extrair(
                "trucadao",
                card().replace("/cavalo-mecanico/", "https://example.org/"),
                DIA,
                self.fail,
            )
        with self.assertRaises(ValueError):
            codigo("trucadao", URL.replace("trucadao", "example"))

    def test_revisao_preserva_valor_mas_nao_aprova(self):
        for html, status in [
            (ficha(preco="440000.00"), "preco_divergente"),
            (ficha(situacao="Batido"), "condicao_atipica"),
            (ficha(km=""), "km_ausente"),
            (ficha(km="800"), "km_atipico"),
            (
                ficha().replace("Descrição do vendedor", "R$ 390.000,00"),
                "preco_divergente",
            ),
            (
                ficha().replace("Descrição do vendedor", "Só vende engatado"),
                "com_implemento",
            ),
            (
                ficha().replace("Descrição do vendedor", "Saldo devedor"),
                "entrada_ou_parcelas",
            ),
            (ficha().replace("Descrição do vendedor", ""), "sem_descricao"),
            (ficha().replace("Fh 540", "Fh 460"), "modelo_ou_ano_divergente"),
            (ficha().replace("Descrição do vendedor", "6x2"), "tracao_divergente"),
        ]:
            with self.subTest(status=status):
                (r,) = extrair("trucadao", card(), DIA, Mock(return_value=html))
                self.assertEqual(r["status"], status)
                self.assertEqual(
                    (r["preco_anunciado_brl"], r["valor_exibido_brl"]),
                    ("", "450000.00"),
                )
        for html in (
            ficha(eixos="8x2"),
            ficha(eixos=""),
            ficha().replace("InStock", "SoldOut"),
        ):
            self.assertEqual(
                extrair("trucadao", card(), DIA, Mock(return_value=html)), []
            )

    def test_nao_ignora_descricao_alterada(self):
        rodape = "Versões de catálogo 4x2 e 6x4"
        valor = (len(rodape), hashlib.sha256(rodape.encode()).hexdigest())
        with patch.dict("openpesados.marketplaces.RODAPES", {"VOLVO/FH 540": valor}):
            self.assertEqual(
                descricao_trucadao("VOLVO/FH 540", "Texto " + rodape), "Texto"
            )
            outro = "Texto " + rodape.replace("4x2", "6x2")
            self.assertEqual(descricao_trucadao("VOLVO/FH 540", outro), outro)
            self.assertEqual(descricao_trucadao("VOLVO/FH 540", rodape), "")

    @patch("openpesados.marketplaces.BUSCAS_TRUCADAO", BUSCAS_TRUCADAO[:1])
    def test_segunda_pagina_integral_ou_erro(self):
        primeira = "Produtos: 20 de 21" + "".join(card(i) for i in range(20))
        segunda = "Produtos: 20 de 21" + card(20)
        link = f'<a href="{BUSCAS_TRUCADAO[0]}&amp;page=2">2</a>'
        ler = Mock(side_effect=[primeira + link, segunda])
        paginas, html = listar_trucadao(ler)
        self.assertEqual((paginas, html.count("<h4>")), (2, 21))
        for partes in (
            [primeira],
            [primeira + link, segunda.replace("de 21", "de 22")],
            [primeira + link, "Produtos: 20 de 21" + card(0)],
            [primeira + link, "Produtos: 20 de 21"],
            [primeira.replace("fh-540", "fh-500")],
        ):
            with self.assertRaises(ValueError):
                coletar_fonte("trucadao", DIA, Mock(side_effect=partes))
