import json
import unittest

from openpesados.anuncios import CAMINHO, extrair, preco_brl, tracao, triagem

DIA = "2026-12-19"
CARD = """
<a class="card" href="DetalhesVeiculo.aspx?veiculo=1">
  <h2 class="card__title">VOLVO FH 460 2020/2021</h2>
  <strong>Cavalo 6x2</strong><strong>200000</strong><strong>Cavalo Mecânico</strong>
  <div class="card__sell__value">R$ 400.000,00</div>
</a>"""
FICHA = """
<h1 class="vehicle__title">VOLVO FH 460 2020/2021</h1>
<h1 class="vehicle__sell__value">R$ 400.000,00</h1>
<div class="vehicle__details__content">FH460 com 200.000 km</div>"""


class TestAnuncios(unittest.TestCase):
    def test_normalizacao(self):
        self.assertEqual(preco_brl("R$\xa0123.456,78"), "123456.78")
        for valor in ("consultar", "R$ 0,00", "Entrada R$ 80.000,00", "R$ 34.99,00"):
            self.assertEqual(preco_brl(valor), "")
        self.assertEqual(tracao("6 × 4 ou 6X4"), "6x4")
        for eixos in ("6x2 ou 6x4", "8x2", "4x2", ""):
            self.assertEqual(tracao(eixos), "")

    def test_ano_modelo_e_duplicata(self):
        (r,) = extrair("treviso", CARD * 2, DIA, lambda _: FICHA)
        self.assertEqual((r["tipo_ano"], r["ano_informado"]), ("modelo", "2021"))
        self.assertEqual(r["preco_anunciado_brl"], "400000.00")
        self.assertNotIn("descricao", r)

    def test_entrada_na_ficha(self):
        ficha = FICHA.replace(
            "FH460 com 200.000 km", "Valor de entrada mais 30 parcelas"
        )
        (r,) = extrair("campo_mourao", CARD, DIA, lambda _: ficha)
        self.assertEqual(r["status"], "entrada_ou_parcelas")
        self.assertEqual(r["preco_anunciado_brl"], "")

    def test_sigla_daf_deve_conferir_com_a_tracao(self):
        for sigla, tracao_certa in [("FTS", "6x2"), ("FTT", "6x4")]:
            titulo = f"DAF XF {sigla} 530"
            card = CARD.replace("VOLVO FH 460", titulo).replace("6x2", tracao_certa)
            ficha = FICHA.replace("VOLVO FH 460", titulo).replace("FH460", "XF 530")
            (r,) = extrair("artur", card, DIA, lambda _, ficha=ficha: ficha)
            self.assertEqual((r["modelo"], r["status"]), ("DAF/XF 530", "candidato"))
            errada = "6x4" if tracao_certa == "6x2" else "6x2"
            (r,) = extrair("artur", card.replace(tracao_certa, errada), DIA, self.fail)
            self.assertEqual(r["status"], "tracao_divergente")
            self.assertFalse(r["preco_anunciado_brl"])
            (r,) = extrair(
                "artur",
                card,
                DIA,
                lambda _, ficha=ficha: ficha.replace("2020/", "2021/"),
            )
            self.assertEqual(r["status"], "modelo_ou_ano_divergente")

    def test_combustivel_suspeito_nao_vira_preco_candidato(self):
        (r,) = extrair("dipesul", CARD, DIA, lambda _: FICHA)
        self.assertEqual(r["status"], "candidato")
        card = CARD.replace("</a>", "<strong>GASOLINA</strong></a>")
        (r,) = extrair("dipesul", card, DIA, self.fail)
        self.assertEqual(r["status"], "combustivel_divergente")
        self.assertFalse(r["preco_anunciado_brl"])

    def test_sem_preco_ou_fora_do_recorte(self):
        card = CARD.replace("R$ 400.000,00", "(consultar)")
        (r,) = extrair("treviso", card, DIA, self.fail)
        self.assertEqual(r["status"], "sem_preco")
        for trecho, novo in [
            ("Cavalo Mecânico", "Graneleiro"),
            ("6x2", "4x2"),
            ("FH 460", "FH 440"),
        ]:
            self.assertEqual(
                extrair("treviso", CARD.replace(trecho, novo), DIA, self.fail), []
            )

    def test_inconsistencias(self):
        base = {"modelo": "VOLVO/FH 460", "tracao": "6x2", "km": "200000"}
        self.assertEqual(triagem(base, "FH 560"), "modelo_divergente")
        self.assertEqual(triagem(base, "com 215.000 KM"), "km_divergente")
        self.assertEqual(triagem(base, "6X4"), "tracao_divergente")
        (r,) = extrair(
            "treviso", CARD, DIA, lambda _: FICHA.replace("400.000", "401.000")
        )
        self.assertEqual(r["status"], "preco_divergente")

    def test_json_ld_por_url(self):
        item = {
            "@type": "Product",
            "url": CAMINHO + "/1",
            "name": "XF 530",
            "model": "XF 530",
            "category": "Cavalo mecânico",
            "brand": {"name": "DAF"},
            "description": "6x4, 200.000 km",
            "offers": {
                "availability": "https://schema.org/InStock",
                "priceCurrency": "BRL",
                "price": 400000,
            },
        }
        bloco = json.dumps({"@graph": [item]})
        html = f"""<script type="application/ld+json">{bloco}</script>
        <a href="/seminovos/1">R$ 400.000,00 Quilometragem 200000 Ano 2022</a>"""
        (r,) = extrair("caminho", html, DIA, self.fail)
        self.assertEqual(r["status"], "candidato")
        self.assertEqual(r["tipo_ano"], "nao_especificado")
        self.assertEqual(r["tracao"], "6x4")

    def test_url_externa_e_layout(self):
        with self.assertRaises(ValueError):
            extrair(
                "treviso",
                CARD.replace("Detalhes", "https://example.org/Detalhes"),
                DIA,
                self.fail,
            )
        with self.assertRaises(ValueError):
            extrair("caminho", "<html></html>", DIA, self.fail)
