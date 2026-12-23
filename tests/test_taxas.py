import csv
import io
import unittest
from unittest.mock import patch

from openpesados import taxas as t


class TaxasTest(unittest.TestCase):
    def test_referencia_ponderada_sem_propria_cidade(self):
        lista = [("a", 1, 0, 20, 4), ("b", 1, 0, 91, 1)]
        lista.extend((str(i), 1, 0, 1, 0) for i in range(9))
        lista.extend([("z", 2, 0, 30, 10), ("x", 1, 1, 30, 10), ("y", 1, 0, 40, None)])
        r, *resto = t.comparar(lista, {("a", 1): 5})
        self.assertEqual((r.pares, r.cidades, r.soma), (100, 10, 1))
        self.assertEqual(r.estado, 5)
        self.assertAlmostEqual(r.taxa, 0.20)
        self.assertAlmostEqual(r.referencia, 0.01)
        self.assertAlmostEqual(r.margem, 0.095)
        self.assertTrue(r.acima)
        self.assertEqual(resto[-1].estado, 0)
        self.assertIsNone(resto[-1].taxa)
        self.assertIsNone(resto[-2].acima)
        self.assertEqual(resto[-2].estado, 1)
        self.assertTrue(resto[-2].taxa > 0)
        self.assertEqual(t.resumo([r])[0][-3:], [1, 1, 1])

    def test_nao_destacar_bases_frageis(self):
        self.assertEqual(t.classificar(1, 1, 11, 101, 1), 2)
        self.assertEqual(t.classificar(100, 3, 9, 149, 1), 1)
        self.assertEqual(t.classificar(11, 5, 11, 99, 1), 1)
        self.assertEqual(t.classificar(10, 1, 10, 100, 1), 4)
        self.assertEqual(t.classificar(10, 2, 10, 100, 0), 4)
        self.assertEqual(t.classificar(10, 2, 10, 100, 20), 3)
        self.assertEqual(t.classificar(10, 2, 10, 100, 19), 5)
        with self.assertRaises(ValueError):
            t.classificar(10, 11, 10, 100, 1)

    def test_perfil_ausente(self):
        r = t.comparar([("c", 1, -1, 50, 3)], {})[0]
        self.assertEqual(r.estado, 1)
        self.assertIsNone(r.referencia)
        self.assertIsNone(r.anterior)
        self.assertIsNone(r.margem)

    def test_cruzamento_por_porte(self):
        anteriores = []
        atuais = []

        def incluir(porte, destaque, acima):
            codigo = str(len(atuais))
            anteriores.append([codigo, 1, 0, porte])
            atuais.append(
                t.Linha(
                    codigo,
                    1,
                    0,
                    50,
                    2 if acima else 0,
                    20,
                    250,
                    1,
                    5 if acima else 3,
                    5 if destaque else 3,
                )
            )

        incluir(10, True, True)
        for i in range(3):
            incluir(24, False, i == 0)
        incluir(25, True, False)
        incluir(25, True, True)
        for i in range(4):
            incluir(49, False, True)
        # O estrato 50–99 tem só dois controles.
        incluir(50, True, False)
        incluir(70, False, False)
        incluir(99, False, False)
        grupos = t.parear(atuais, anteriores)
        self.assertEqual(grupos["0/-1"], grupos["1/0"])
        n, y, k, prop, ref = grupos["0/-1"]
        self.assertEqual((n, y, k), (3, 2, 7))
        self.assertAlmostEqual(prop, 2 / 3)
        self.assertAlmostEqual(ref, (1 / 3 + 2) / 3)
        self.assertEqual(t.parear([], []), {})

    def test_datas(self):
        self.assertEqual(t.periodo("2026-10"), ("2025-12", "2025-10"))
        self.assertEqual(t.periodo("2021-01"), ("2020-12", "2020-01"))

    def test_csv_distingue_nulo_zero_e_destaque(self):
        dados = {
            "mes": "2026-10",
            "perfis": ["A"],
            "modelos": ["M"],
            "substituicao": [
                t.Linha("a", 1, 0, 20, 3, 11, 120, 2, 5, 4),
                t.Linha("b", 1, 0, 20, 0, 11, 120, 5, 3, 5),
                t.Linha("c", 1, 0, 20, None, 0, 0, 0, 0, None),
            ],
        }
        with patch.object(
            t, "geografia", return_value={("MT", c): (c, c) for c in "abc"}
        ):
            linhas = list(
                csv.DictReader(io.StringIO(t.municipais(dados, "substituicao")))
            )
            self.assertEqual([r["acima"] for r in linhas], ["1", "0", ""])
            self.assertEqual(
                len(t.municipais(dados, "substituicao", destaques=True).splitlines()), 2
            )
            with self.assertRaises(ValueError):
                t.municipais(dados, "inexistente")
            with self.assertRaises(ValueError):
                t.municipais(dados, "substituicao", selecionado=24)

    def test_segunda_execucao(self):
        with (
            patch.object(t, "transacao") as conn,
            patch.object(t.v, "pendentes", return_value=([], [])),
        ):
            db = conn.return_value.__enter__.return_value
            db.execute.return_value.fetchone.return_value = None
            self.assertEqual(t.atualizar(3), {"novas": 0, "pendentes": 0})
