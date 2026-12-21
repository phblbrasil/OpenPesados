import math
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from openpesados import axor, curva, historico
from openpesados.complementares import AXOR
from openpesados.fontes_axor import (
    FONTES,
    avaliar,
    conferir_trucadao,
    consultar,
    versao,
)


def ficha():
    return {
        "codigo": "100",
        "uf": "MG",
        "ano_informado": 2021,
        "km": 210000,
        "tipo_veiculo": "Cavalo mecânico",
        "carroceria": "",
        "tracao": "6x4",
        "exibido_centavos": 25000000,
        "url": "https://exemplo.invalid/100",
    }


class Fichas(unittest.TestCase):
    def test_versao_e_conflitos(self):
        for s in ["AXOR 3344S 6X4", "MB 3344 S 6 x 4", "AXOR 3344 S/33 6X4E5"]:
            self.assertTrue(versao(s))
        for s in [
            "3344 6x4",
            "3344 K 6x4",
            "3344 S",
            "3344 S 6x2",
            "3344 S 6x4 e 6 x 2",
            "3344 S 6x4 / 3344K",
        ]:
            self.assertFalse(versao(s))

    def test_trucadao_exige_descricao_e_ficha_compativeis(self):
        html = BeautifulSoup(
            "<section><pre>AXOR 3344 S 6x4 2020/2021</pre></section>", "html.parser"
        )
        self.assertEqual(conferir_trucadao(ficha(), html, {})["status"], "exploratorio")
        for item in (
            dict(ficha(), tracao="6x2"),
            dict(ficha(), ano_informado=2020),
            dict(ficha(), tipo_veiculo="Caminhão rígido"),
        ):
            self.assertIsNone(conferir_trucadao(item, html, {}))
        html.pre.clear()
        self.assertIsNone(conferir_trucadao(ficha(), html, {}))

    def test_revisoes(self):
        for descricao, motivo in [
            ("Oferta de 5 unidades", "lote"),
            ("com basculante", "com_implemento"),
            ("canavieiro", "condicao_atipica"),
            ("leitura 230.000 km", "km_divergente"),
            ("entrada de R$ 100.000", "entrada_ou_parcelas"),
        ]:
            self.assertEqual(avaliar(ficha(), descricao)["status"], motivo)
        self.assertEqual(
            avaliar(ficha(), "", "fabricacao")["status"], "ano_nao_confirmado"
        )
        self.assertEqual(avaliar(dict(ficha(), uf=""), "")["status"], "sem_uf")

    def test_vitrine_revenda_preco_e_ausencia_de_km(self):
        loja = FONTES["uberlandia"][2]
        titulo = "Mercedes-Benz Axor 3344 S 6x4 2022"
        paginas = {
            loja: f'<article class="produto"><a href="/modelo_p99">{titulo}</a> Preço R$ 330.000</article>',
            "https://www.caminhoesuberlandia.com.br/modelo_p99": f'<h1>{titulo}</h1>Ano do modelo 2022 <div class="preco--ficha">R$ 330.000</div>',
        }
        _, ofertas = consultar({"fonte": "uberlandia"}, paginas.__getitem__)
        self.assertEqual(ofertas[0]["exibido_centavos"], 33000000)
        self.assertEqual(ofertas[0]["status"], "km_ausente")
        self.assertEqual(ofertas[0]["uf"], "")
        paginas[loja] = paginas[loja].replace("330.000", "345.000")
        self.assertEqual(
            consultar({"fonte": "uberlandia"}, paginas.__getitem__)[1][0]["status"],
            "preco_divergente",
        )
        paginas[loja] = paginas[loja].replace(
            "/modelo_p99", "https://exemplo.invalid/99"
        )
        with self.assertRaises(ValueError):
            consultar({"fonte": "uberlandia"}, paginas.__getitem__)

    def test_retomada_sem_misturar_piloto_e_suspeita_de_republicacao(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            closing(historico.conectar(Path(temp) / "teste.sqlite3")) as db,
            patch.dict(axor.FONTES, {"a": None, "b": None}, clear=True),
        ):
            dia = "2026-12-21"

            def confirmar(b, ler):
                return 1, [avaliar(ficha(), "")]

            def falhar(b, ler):
                if b["fonte"] == "a":
                    raise TimeoutError
                return confirmar(b, ler)

            self.assertEqual(axor.local(db, dia, falhar)["a/3344s"], "erro")
            self.assertEqual(axor.local(db, dia, confirmar), {"a/3344s": 1})
            self.assertEqual(axor.local(db, dia, confirmar), {})
            self.assertEqual(
                db.execute("select count(*) from amostra_expandida").fetchone(), (0,)
            )
            self.assertEqual(
                db.execute(
                    "select distinct status,preco_anunciado_brl from amostra_geral"
                ).fetchall(),
                [("possivel_duplicata", None)],
            )
            with self.assertRaises(sqlite3.IntegrityError), db:
                db.execute("update ofertas_axor set uf='' where fonte='b'")


class Curvas(unittest.TestCase):
    @staticmethod
    def amostra():
        linhas = []
        for ano in [2020, 2021, 2022]:
            for uf, regiao, extra in [
                ("SP", "Sudeste", 0),
                ("GO", "Centro-Oeste", 0.03),
            ]:
                for j in range(4):
                    km = 150000 + 20000 * j + (uf == "GO") * 7000
                    preco = math.exp(
                        13 - 0.07 * (2026 - ano) - 0.02 * km / 100000 + extra
                    )
                    linhas.append(
                        dict(
                            ficha(),
                            dia="2026-12-21",
                            uf=uf,
                            regiao=regiao,
                            km=km,
                            ano_informado=ano,
                            valor_exibido_brl=preco,
                            modelo=AXOR,
                            fonte="loja",
                            status="exploratorio",
                            tipo_ano="modelo",
                        )
                    )
        return linhas

    def test_recupera_coeficientes_e_efeito_de_regiao(self):
        a = curva.estimar(self.amostra())
        self.assertEqual(a["n"], 24)
        self.assertAlmostEqual(a["por_ano"], math.expm1(-0.07))
        self.assertAlmostEqual(a["por_100mil"], math.expm1(-0.02))
        self.assertAlmostEqual(
            a["interceptos"]["Centro-Oeste"] - a["interceptos"]["Sudeste"], 0.03
        )
        self.assertAlmostEqual(a["validacao"]["erro"], 0)
        self.assertIsNone(a["recortes"]["Sudeste"][0]["mediana"])

    def test_datas_fontes_duplicatas_e_pouco_suporte(self):
        amostra = self.amostra()
        misturada = amostra + [
            dict(amostra[0], fonte="outra"),
            dict(amostra[1], dia="2026-12-20"),
        ]
        por_dia = curva.curvas(misturada, AXOR)
        self.assertEqual(por_dia["2026-12-21"]["elegiveis"], 23)
        self.assertFalse(por_dia["2026-12-20"]["ajustes"])
        self.assertIsNone(curva.estimar(amostra[:16]))
        self.assertIsNone(curva.estimar([dict(r, km=200000) for r in amostra]))
        self.assertIsNone(curva.estimar([r for r in amostra if r["uf"] == "SP"]))
