"""Amostras sintéticas dos canais públicos do VW 30.320."""

import csv
import io
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from bs4 import BeautifulSoup

from openpesados import (
    alocacao,
    descricoes,
    historico,
    marcas,
    redes,
    top20,
    volksconfia,
)
from openpesados import vw30 as v

CHAVE = v.PREFIXO + "BA"
BASE = v.CONSULTAS["truckradar"][CHAVE]
ID = "11111111-1111-1111-1111-111111111111"
URL = v.RADAR + "/anuncio/volkswagen-vw-30320-" + ID
NOME = "Volkswagen VW 30320"
VITRINE = f"""<link rel="canonical" href="{BASE}"><h1>Caminhões à venda na Bahia</h1>
1 anúncio encontrado
<article><div><h3><a href="{URL.removeprefix(v.RADAR)}">{NOME}</a></h3>
8x2 2024 45.000 km R$ 450.000 Salvador / BA C&amp;C</div></article>"""


def ficha():
    produto = {
        "@type": "Vehicle",
        "name": NOME,
        "brand": {"name": "Volkswagen"},
        "model": "VW 30320",
        "vehicleModelDate": 2024,
        "description": "Veículo revisado",
        "offers": {
            "price": 450000,
            "priceCurrency": "BRL",
            "availability": "https://schema.org/InStock",
        },
        "mileageFromOdometer": {"unitCode": "KMT", "value": 45000},
    }
    return f"""<link rel="canonical" href="{URL}">
    <aside><h1>{NOME}</h1><p>R$ 450.000</p><p>Salvador / BA</p></aside>
    <script type="application/ld+json">{json.dumps(produto, ensure_ascii=False)}</script>
    <script>{{"listingId":"{ID}","source":"caminhoesecarretas","sourceName":null,"url":"https://www.caminhoesecarretas.com.br/veiculo/salvador/ba/caminhao/volkswagen/vw-30320/2024/bitruck-8x2/bau/loja-um/999"}}</script>
    <dl><div><dt>Modelo</dt><dd>VW 30320</dd></div><div><dt>Ano</dt><dd>2024</dd></div>
    <div><dt>Categoria</dt><dd>Caminhão</dd></div><div><dt>Tração</dt><dd>8x2</dd></div>
    <div><dt>Quilometragem</dt><dd>45.000 km</dd></div></dl>"""


def radar(html):
    return marcas.pesquisar(
        "truckradar", CHAVE, set(), {BASE: VITRINE, URL: html}.__getitem__
    )


class VW30(unittest.TestCase):
    def test_prioridade_por_origens_e_frota(self):
        self.assertEqual(len(v.UFS), 20)
        for f, bs in v.CONSULTAS.items():
            for b, u in bs.items():
                self.assertEqual(marcas.CONSULTAS[f][b], u)
                self.assertEqual(marcas.PLANO_UF[f][b], u)
        frota = Counter(
            {
                (redes.VW_30, "BA"): 244,
                (redes.VW_30, "GO"): 273,
                (redes.VW_30, "MT"): 95,
            }
        )
        linha = {"modelo": redes.VW_30, "uf": "GO", "fonte": "vamos", "codigo": "123"}
        plano = v.priorizar(v.CONSULTAS, [linha, linha], frota)
        self.assertEqual(list(plano["truckradar"])[:2], [CHAVE, v.PREFIXO + "MT"])
        self.assertEqual(list(plano["olx"])[-1], v.PREFIXO + "GO")

    def test_mesma_loja_e_anuncio_original(self):
        visita = radar(ficha())
        (r,) = visita.itens
        registro = dict(r, fonte="truckradar")
        self.assertEqual(
            (r["uf"], r["cidade"], r["exibido_centavos"]), ("BA", "Salvador", 45000000)
        )
        self.assertEqual(alocacao.vendedor(registro), "maquinas/loja-um")
        original = dict(r, fonte="maquinas", codigo="999", km=1001, url="outra")
        self.assertTrue(marcas.repetida("truckradar", r, [original]))
        self.assertTrue(marcas.repetida("maquinas", original, [registro]))
        self.assertTrue(descricoes.validar_url(registro))
        del registro["uf"]
        self.assertEqual(
            descricoes.extrair(registro, BeautifulSoup(ficha(), "html.parser")),
            "Veículo revisado",
        )

    def test_sem_oferta_em_caso_de_divergencia(self):
        for a, b in (
            ("Salvador / BA", "Salvador / GO"),
            ("VW 30320", "VW 26320"),
            ("450.000", "490.000"),
            ("45.000 km", "450 km"),
            ("revisado", "à venda por ágio"),
            ("revisado", "VW 31.320"),
            ("InStock", "SoldOut"),
            ("/ba/", "/go/"),
        ):
            with self.subTest(b=b):
                self.assertEqual(radar(ficha().replace(a, b)).itens, [])

    def test_filtro_externo_truncado_ou_incorreto(self):
        for html in (
            VITRINE.replace(URL.removeprefix(v.RADAR), "/anuncio/../teste"),
            VITRINE.replace("1 anúncio", "2 anúncios"),
            VITRINE.replace("Bahia", "Paraíba"),
        ):
            with self.assertRaises(ValueError):
                v.radar(BASE, "BA", {BASE: html}.__getitem__)

    def test_vamos_municipio_real_e_versao_repetida(self):
        chave = v.PREFIXO + "goiania-go"
        base = v.CONSULTAS["vamos"][chave]
        url = "https://vamos.com.br/seminovo/exemplo-2"
        card = f"""1 veículos encontrados
        <article class="est-card" data-id="{ID}" data-categoria="Caminhões" data-marca="Volkswagen"
        data-modelo="30.320 CONSTEL." data-ano="2024" data-km="45000" data-preco="450000" data-tipo="Seminovo">
        <div class="est-tt"><a href="/seminovo/exemplo-2">Volkswagen 30.320 CONSTEL.</a></div>
        <div class="est-ver">Constellation 30.320 8x2</div><div class="est-loc">Aparecida de Goiânia (GO)</div>
        <span class="i-ano">2023/2024</span><span class="i-km">45.000 km</span>
        <div class="est-preco">R$ 450.000</div><a class="est-cta" href="/seminovo/exemplo-2"></a></article>"""
        html = f"""<link rel="canonical" href="{url}">
        <script type="application/ld+json">{{"@type":"Vehicle","name":"Volkswagen 30.320 8x2","brand":{{"name":"Volkswagen"}},"model":"30.320 CONSTEL.",
        "productionDate":"2023","vehicleModelDate":2024,"offers":{{"price":450000,"priceCurrency":"BRL","availability":"https://schema.org/InStock",
        "availableAtOrFrom":{{"address":{{"addressRegion":"GO"}}}}}},"mileageFromOdometer":{{"unitCode":"KMT","value":45000}}}}</script>
        <h1 class="edt-title">Volkswagen 30.320 8x2</h1><p class="edt-sub">Constellation 30.320 8x2</p>
        <ul class="edt-specs"><li><span>Ano</span><strong>2023/2024</strong></li><li><span>Cidade</span><strong>Aparecida de Goiânia (GO)</strong></li></ul>
        <p class="edt-preco">R$ 450.000,00</p>"""

        def buscar(h):
            return marcas.pesquisar(
                "vamos", chave, set(), {base: card, url: h}.__getitem__
            ).itens

        (r,) = buscar(html)
        self.assertEqual(
            (r["cidade"], r["uf"], r["tipo_ano"]),
            ("Aparecida de Goiânia", "GO", "modelo"),
        )
        self.assertFalse(buscar(html.replace("(GO)", "(BA)")))
        self.assertFalse(buscar(html.replace("InStock", "SoldOut")))

    def test_olx_nao_abre_agio_ou_outra_uf(self):
        html = "<h1>Bitruck na Bahia</h1>"
        for uf, t in (
            ("ba", "Ágio VW 30320"),
            ("go", "VW 30.320"),
            ("ba", "VW 30.280"),
        ):
            html += f'<section class="olx-adcard"><a href="https://{uf}.olx.com.br/local/autos-e-pecas/caminhoes/vw-{len(html)}123456"><h2>{t}</h2></a></section>'
        ler = Mock(return_value=html)
        self.assertFalse(marcas.pesquisar("olx", CHAVE, set(), ler).itens)
        ler.assert_called_once()

    def test_alerta_nao_vira_preco(self):
        codigo = "a" * 24
        vitrine = f"""<title>Belcar Caminhões</title><div class="product-list">
        <a data-car-link-id="{codigo}" href="?view={codigo}"><h2>Volkswagen Caminhões Constellation 30.320 2024/2025</h2>Sob consulta</a></div>"""
        visita = marcas.pesquisar(
            "belcar_go", v.PREFIXO + "alertas", set(), None, lambda _: vitrine
        )
        self.assertEqual((visita.cartoes, visita.itens), (1, []))
        with self.assertRaises(ValueError):
            v.alertas(
                "granfer_ms", BeautifulSoup("<title>Granfer</title>", "html.parser")
            )

    def test_volksconfia_sem_marca_no_cartao(self):
        p = BeautifulSoup(
            '<div class="p-3"><h3>Constellation 30.320</h3><a href="/vehicle/123">Detalhes</a></div>',
            "html.parser",
        )
        self.assertTrue(v.alvo(volksconfia.cartoes(p)["123"][0]))

    def test_salvar_classificar_e_retomar(self):
        dia = "2026-12-24"
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        db = historico.conectar(Path(pasta.name) / "db")
        self.addCleanup(db.close)
        visita = radar(ficha())
        r = dict(
            visita.itens[0],
            codigo="321",
            km=120000,
            url="https://www.maquinasdeconstrucao.com.br/veiculo/go/321",
        )
        top20.registrar(
            db,
            dia,
            {
                "fonte": "maquinas",
                "modelo": redes.VW_30,
                "busca": "1",
                "segmento": "Pesado",
            },
            1,
            [r],
        )
        self.assertEqual(sum(marcas.salvar(db, dia, [visita]).values()), 1)
        self.assertEqual(marcas.salvar(db, dia, [visita]), {})
        linha = next(csv.DictReader(io.StringIO(marcas.relatorio(db, dia))))
        self.assertEqual(linha["vw_30320"], "1")
        self.assertNotIn("Veículo revisado", "".join(db.iterdump()))
