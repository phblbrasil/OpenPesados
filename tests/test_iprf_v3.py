import csv
import io
import unittest
from datetime import date, timedelta
from unittest.mock import Mock, patch

from openpesados import iprf_v3 as v


def taxa(c="1", m=1, estado=5):
    return [c, m, 0, 20, 2, 12, 100, 3, estado, None]


def dados(estado=5):
    return {
        "mes": "2026-10",
        "modelos": ["A", "B"],
        "substituicao": [taxa(estado=estado), taxa("2", 2, 3)],
    }


class TesteIpRFv3(unittest.TestCase):
    def test_anos_equivalentes_e_exposicao(self):
        self.assertEqual(v.anos("2026-10"), ["2026-10", "2025-10", "2024-10"])
        h = v.persistencia([dados(), dados(2), dados()])
        self.assertEqual(h["1", 1], [1, None, 1])
        self.assertEqual(h["2", 2], [0, 0, 0])
        self.assertEqual(v.atributos(h["1", 1]), [1, 1, 1])
        self.assertEqual(v.atributos([None, 1, 1]), [1, 0, 1])
        self.assertEqual(v.atributos([1, 1, 1]), [1, 1, 2])

    def test_ajuste(self):
        casos = [(0, [1, 0, 0], 0), (0, [1, 1, 0], 1), (0, [1, 1, 1], 1)] * 30
        pesos = v.ajustar(casos)
        self.assertGreater(pesos[1], 0)
        self.assertGreater(pesos[2], 0)
        x = v.notas((20, 0, [1, 1, None]), pesos)
        y = v.notas((20, 0, [1, None, None]), pesos)
        self.assertGreater(x[1], y[1])
        self.assertEqual(x[0], 0.5)
        with self.assertRaises(ValueError):
            v.ajustar([])

    def test_mesmos_pares_sem_selecao_posterior(self):
        params = {"pesos": [0, 1, 1]}
        d = dados()
        pred = {("1", 1): (20, 0, [0, 0, 0]), ("2", 2): (20, 1, [0, 0, 0])}
        d["substituicao"][1][4] = 0
        d["substituicao"][0][8] = 1
        r = v.avaliar(d, pred, params)
        self.assertEqual(r["movimento"][0][:3], [2, 1, 0])
        self.assertEqual(r["acima"][0][:3], [1, 0, 0])
        d["substituicao"][0][3] = 19
        with self.assertRaises(ValueError):
            v.avaliar(d, pred, params)

    def test_coorte_cobre_todos_sem_atribuir_empresa_ao_outro_modelo(self):
        d = {
            "meses": ["2026-10"],
            "dia": "2026-12-22",
            "linhas": [["1", 1, 20]],
            "resumo": [{}, {"modelo": "A"}, {"modelo": "B"}],
        }
        params = {"modelos": ["A", "B"], "pesos": [0, 1, 1]}
        pred = {("1", 1): (20, 0, [1, 1, 0])}
        foto = v.cruzar(
            d,
            dados(),
            pred,
            params,
            {("1", "B"): [["f", "1", "url", "frota", "org"]]},
            {("1", "A"): [["org"]]},
        )
        a, b = foto["linhas"]
        self.assertEqual(a[2], 1)
        self.assertEqual(a[-1], [])
        self.assertEqual(b[2], 0)
        self.assertEqual(b[-2], [])
        self.assertIsNone(b[5])
        self.assertEqual(b[-1][0][3], "frota")

    def test_maturidade_e_deduplicacao(self):
        inicial = date(2026, 1, 1)
        anuncio = ["f", "novo", "url", "frota", "empresa"]
        antigo = ["f", "antigo", "url", "frota", "org"]
        fotos = {}
        for i in range(31):
            foto = {
                "linhas": [
                    ["a", 1, 1, 5, 1, 2, [], [], [anuncio, anuncio] if i else []],
                    ["b", 1, 1, 8, 2, 4, [], [], [antigo]],
                ]
            }
            fotos[inicial + timedelta(days=i)] = v.lacunas.compactar(foto)
        db = Mock()
        db.execute.return_value = [("f", "novo")]
        s = v.seguimento(fotos, db, ["A"])
        self.assertEqual(s["janelas"], 1)
        self.assertEqual(s["oferta"][0][:2], [2, 1])
        self.assertEqual(s["desmobilizacao"][0][:2], [2, 1])
        rel = v.relatorio({"modelos": ["A"], "meses": {}, "seguimento": s}, "v3")
        self.assertEqual(next(csv.DictReader(io.StringIO(rel)))["corte"], "2026-01-01")
        del fotos[inicial + timedelta(days=3)]
        self.assertEqual(v.seguimento(fotos, db, ["A"])["janelas"], 0)

    def test_automatiza_apos_publicar_lacunas(self):
        with (
            patch.object(
                v.lacunas, "atualizar", return_value={"amostra": "aguardando"}
            ) as publicar,
            patch.object(v, "mercado", return_value={"gravadas": 1}) as calcular,
        ):
            v.rotina_mercado("2026-12-23")
            calcular.assert_not_called()
            publicar.return_value = {"mes": "2026-10"}
            self.assertEqual(v.rotina_mercado("2026-12-23")["v3"]["gravadas"], 1)

    def test_anuncio_precisa_mesmo_url_para_herdar_desmobilizacao(self):
        db = Mock()
        db.execute.return_value = [("f", "1", "X", "anterior", "frota", "org")]
        a = {
            "fonte": "f",
            "codigo": "1",
            "modelo": "X",
            "dia": "d",
            "uf": "SP",
            "url": "atual",
            "status": "",
            "codigo_ibge": "1",
        }
        d = {
            "dia": "d",
            "mapa": {"1": ["SP", "C"]},
            "linhas": [["1", 1, 0, 0, 0, 0, 1]],
            "resumo": [{}, {"modelo": "X"}],
        }
        with (
            patch.object(v.lacunas, "linhas_dia", return_value=[]),
            patch.object(v.lacunas, "localizar", return_value=[a, a]),
        ):
            saida = v.ofertas(db, d)
            self.assertEqual(saida["1", "X"], [["f", "1", "atual", "", ""]])
