"""Dados sintéticos para região, amostragem, data de publicação e controles de preço."""

import csv
import json
import sqlite3
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from openpesados import analise, historico, maquinas, publicacoes
from openpesados.anuncios import extrair
from openpesados.estoques import coletar_fonte
from openpesados.mercado import familia_fh

DIA = "2026-12-20"
ROTA = "veiculo/vilhena/ro/caminhao/daf/daf-xf-fts-530/202023/cavalo-6x2/cavalo-mecanico/loja/123"
ITEM = {
    "id": 123,
    "modelo": {"dscModelo": "DAF XF FTS 530"},
    "tracao": "Cavalo 6x2",
    "carroceria": "Cavalo Mecânico",
    "anoModelo": "2023",
    "anoFabrica": "2022",
    "siglaEstado": "RO",
    "urlVeiculoPortal": ROTA,
    "vlrPreco": 500000,
    "nroKilometragem": "230000",
    "indAtivo": True,
    "indPublicado": True,
    "combustivel": "DIESEL",
    "dscObservacao": "Revisado, 230.000 km",
}
RODO_URL = "https://rodolatinaseminovos.com.br/produto/daf-xf-530-6x2-2024/"
RODO_API = "https://rodolatinaseminovos.com.br/wp-json/wp/v2/product/98"
CARD = f"""<li class="product instock"><a href="{RODO_URL}"><h2 class="woocommerce-loop-product__title">DAF XF 530 6X2 2024</h2>
<span class="price">R$ 490.000,00</span></a></li>"""
FICHA = f"""<link rel="alternate" type="application/json" href="{RODO_API}">
<div class="et_pb_text_inner">Marca: DAF Modelo: XF 530 6X2 Ano: 2024 REF: A1 KM: 230.000</div>
<div class="et_pb_text_inner">R$ 490 .000,00</div>"""


def bloco(**props):
    texto = json.dumps({"props": {"pageProps": props}})
    return f'<script type="application/json" id="__NEXT_DATA__">{texto}</script>'


def ficha(**mudancas):
    return (
        bloco(veiculo={**ITEM, **mudancas})
        + '<h1>DAF XF FTS 530 2022/2023</h1><p class="ex_preco__0">R$ 500.000,00</p>'
    )


def anuncio(i, fonte):
    return {
        "dia": DIA,
        "fonte": fonte,
        "url": maquinas.BASE + ROTA,
        "modelo": "DAF/XF 530",
        "tracao": "6x2",
        "ano_informado": 2023,
        "tipo_ano": "modelo",
        "km": 150000 + i,
        "preco_anunciado_brl": i * 10000,
        "status": "candidato",
    }


class TestFase2(unittest.TestCase):
    def test_mediana_quartis_e_grupos_distintos(self):
        amostra = [anuncio(i, f) for i, f in enumerate("aabbc", 1)]
        (r,) = analise.resumir(amostra)
        self.assertEqual((r["q1"], r["mediana"], r["q3"]), (20000, 30000, 40000))
        amostra[-1]["dia"] = "2026-12-19"
        self.assertTrue(all(r["mediana"] is None for r in analise.resumir(amostra)))

    def test_concentracao_e_km_repetido(self):
        itens = [anuncio(i, f) for i, f in enumerate("aaabcc", 1)]
        self.assertIsNotNone(analise.resumir(itens)[0]["mediana"])
        itens.pop()
        self.assertEqual(analise.resumir(itens)[0]["motivo"], "Origem concentrada")
        itens.append(anuncio(1, "d"))
        itens.extend(
            [
                dict(anuncio(8, "e"), km=200),
                dict(anuncio(7, "e"), tipo_ano="nao_especificado"),
            ]
        )
        (r,) = analise.resumir(itens)
        self.assertEqual((r["ofertas"], r["excluidas"], r["mediana"]), (4, 2, None))
        unicos = [anuncio(i, "maquinas") for i in range(1, 12)]
        self.assertEqual(analise.resumir(unicos)[0]["origens"], 1)

    def test_localidade_nao_inferida_pelo_vendedor(self):
        self.assertEqual(analise.localidade(anuncio(1, "maquinas")), "RO")
        self.assertEqual(analise.localidade(anuncio(1, "treviso")), "")
        self.assertEqual(len(analise.REGIOES), 27)

    @patch("openpesados.maquinas.REGIONAIS", {})
    def test_buscas_sobrepostas_uma_unica_ficha(self):
        filtro = (
            "venda-em-ro/caminhao/daf/caminhao/daf/daf%20xf%20fts%20530/modelo/26656"
        )
        pagina = bloco(veiculos=[ITEM]) + f'<a href="{ROTA}"></a>'
        urls = []

        def ler(url):
            urls.append(url)
            return {
                maquinas.FTS: pagina + f'<a href="{filtro}"></a>',
                maquinas.BASE + filtro: pagina,
                maquinas.BASE + ROTA: ficha(),
            }[url]

        n, (linha,) = coletar_fonte("maquinas", DIA, ler)
        self.assertEqual(
            (n, len(urls), linha["preco_anunciado_brl"]), (2, 3, "500000.00")
        )
        self.assertEqual(historico.codigo("maquinas", linha["url"]), "123")
        self.assertNotIn("descricao", linha)

    @patch("openpesados.maquinas.REGIONAIS", {})
    def test_filtro_fts_compartilhado_com_xf105(self):
        titulo = "DAF XF 530 FTS"
        caminho = ROTA.replace("xf-fts-530", "xf-530-fts")
        fts = dict(ITEM, modelo={"dscModelo": titulo}, urlVeiculoPortal=caminho)
        filtro = "venda-em-ro/caminhao/daf/caminhao/daf/daf%20xf105%20530/modelo/24945"
        nacional = bloco(veiculos=[
            dict(fts, modelo={"dscModelo": "DAF XF105 530"}),
            dict(fts, tracao="Cavalo 6x4"),
            dict(fts, tracao="Truck 6x2"),
        ]) + f'<a href="{filtro}"></a>'
        urls = {
            maquinas.FTS: nacional,
            maquinas.BASE + filtro: bloco(veiculos=[fts]) + f'<a href="{caminho}"></a>',
            maquinas.BASE + caminho: ficha(**fts).replace("DAF XF FTS 530", titulo),
        }
        paginas, (linha,) = coletar_fonte("maquinas", DIA, urls.__getitem__)
        self.assertEqual((paginas, linha["modelo"], linha["tracao"]), (2, "DAF/XF 530", "6x2"))
        self.assertEqual(historico.codigo("maquinas", linha["url"]), "123")
        self.assertEqual(linha["status"], "candidato")
        urls[maquinas.BASE + caminho] = ficha(**fts).replace("DAF XF 530 FTS", "DAF XF105 530")
        _, (linha,) = coletar_fonte("maquinas", DIA, urls.__getitem__)
        self.assertEqual(linha["status"], "modelo_ou_ano_divergente")

    def test_pagina_inicial_nao_e_listagem_vazia(self):
        with self.assertRaisesRegex(ValueError, "Listagem de Máquinas ausente"):
            extrair("maquinas", bloco(), DIA, self.fail)

    @patch("openpesados.maquinas.REGIONAIS", {})
    def test_ficha_inativa_ou_divergente(self):
        pagina = bloco(veiculos=[ITEM]) + f'<a href="{ROTA}"></a>'
        self.assertEqual(
            extrair("maquinas", pagina, DIA, lambda _: ficha(indAtivo=False)), []
        )
        for attrs, esperado in [
            ({"vlrPreco": 420000}, "preco_divergente"),
            ({"nroKilometragem": "250000"}, "km_divergente"),
            ({"tracao": "Cavalo 6x4"}, "tracao_divergente"),
        ]:
            (r,) = extrair("maquinas", pagina, DIA, lambda _, a=attrs: ficha(**a))
            self.assertEqual((r["status"], r["preco_anunciado_brl"]), (esperado, ""))
        with self.assertRaises(ValueError):
            extrair(
                "maquinas", pagina.replace(ROTA, "https://example.org/"), DIA, self.fail
            )

    @patch("openpesados.publicacoes.SICOOB", ())
    def test_data_publicacao_separada_do_preco(self):
        (r,) = extrair("rodolatina", CARD, DIA, lambda _: FICHA)
        self.assertEqual(
            (r["tipo_ano"], r["status"]), ("nao_especificado", "candidato")
        )
        meta = {
            "status": "publish",
            "id": 98,
            "date": "2026-06-05T19:00:00",
            "link": RODO_URL,
        }
        ler = {
            publicacoes.BASE: CARD,
            RODO_URL: FICHA,
            RODO_API: json.dumps(meta),
        }.__getitem__
        (pub,) = publicacoes.publicacoes(ler, date.fromisoformat(DIA))
        self.assertEqual(pub[2:4], ("2026-06-05", DIA))
        self.assertEqual(list(publicacoes.publicacoes(ler, date(2026, 5, 1))), [])
        self.assertEqual(publicacoes.resumo([pub])[0]["mes_publicacao"], "2026-06")

    def test_migracao_local_preserva_visitas(self):
        with TemporaryDirectory() as d:
            banco = Path(d) / "teste.sqlite3"
            db = sqlite3.connect(banco)
            db.executescript(Path("openpesados/historico.sql").read_text())
            db.execute(
                "INSERT INTO coletas VALUES(1,'2026-12-20','treviso','site','data',1,NULL)"
            )
            db.commit()
            db.close()
            novo = historico.conectar(banco)
            self.addCleanup(novo.close)
            self.assertEqual(
                novo.execute("SELECT count(*) FROM coletas").fetchone()[0], 1
            )
            self.assertEqual(
                novo.execute("SELECT count(*) FROM publicacoes").fetchone()[0], 0
            )
            with self.assertRaises(sqlite3.IntegrityError):
                novo.execute(
                    "INSERT INTO publicacoes VALUES('a','b','2026-11-30','2026-11-01','m',null,'c',null,'url')"
                )

    def test_series_mensais(self):
        with open("dados/emplacamentos.csv", encoding="utf-8") as f:
            daf = [
                r
                for r in csv.DictReader(f)
                if r["ate"].startswith("2026") and r["modelo"] == "DAF/XF 530"
            ]
        self.assertEqual(
            [r["ate"] for r in daf], [f"2026-{i:02}" for i in range(1, 12)]
        )
        self.assertEqual(sum(int(r["emplacamentos_mes"]) for r in daf), 2838)
        html = "Press releases 06 Outubro 2026. Setembro, Volvo FH lidera com 3.229 unidades."
        self.assertEqual(familia_fh(html, 9), 3229)
        with self.assertRaises(ValueError):
            familia_fh(html, 8)
