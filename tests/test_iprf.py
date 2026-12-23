import csv
import io
import unittest
from unittest.mock import Mock

from openpesados import direcionada, iprf, lacunas
from openpesados import iprf_painel as painel


def perfil(i=1):
    return iprf.Registro("A", i, 60, 60, 405, 30, 40, 15, 10, 0, 0, 0, 40.0)


def calcular(jovens=13, ant=None):
    chave = ("A", 1)
    return iprf.calcular(
        {"A": [60, 60]},
        {chave: [60, 410, 35, 18], ("A", 0): [60, 410, 35, 18]},
        {chave: [385, 38, jovens, 9], ("A", 0): [385, 38, jovens, 9]},
        ant or {},
        {chave: perfil()},
    )


class IPRF(unittest.TestCase):
    def test_comparar_as_mesmas_safras(self):
        total, r = calcular()
        self.assertEqual((r.exposicao, r.coincidencias, r.janelas), (40, 3, 1))
        self.assertEqual(total.pontos, r.pontos)
        self.assertEqual(calcular(10)[1].coincidencias, 0)
        self.assertEqual(calcular(22)[1].coincidencias, 5)
        self.assertGreater(r.pontos, calcular(10)[1].pontos)
        atual = calcular(12, {("A", 1): r})[1]
        self.assertEqual(
            (atual.exposicao, atual.coincidencias, atual.janelas), (80, 5, 2)
        )

    def test_sem_cruzar_modelos(self):
        res = iprf.calcular(
            {"A": [90, 40, 50]},
            {
                ("A", 1): [40, 0, 15, 0],
                ("A", 2): [50, 0, 40, 0],
                ("A", 0): [90, 0, 55, 0],
            },
            {("A", 1): [0, 15, 0, 0], ("A", 2): [0, 40, 20, 15]},
            {},
            {("A", 1): perfil(), ("A", 2): perfil(2)},
        )
        self.assertEqual(res[0].coincidencias, 0)
        self.assertEqual(res[0].janelas, 1)

    def test_sem_ano_zero_e_limite(self):
        res = iprf.calcular(
            {"A": [4, 4]}, {("A", 1): [0] * 4}, {}, {}, {("A", 1): perfil()}
        )
        self.assertIsNone(res[0].pontos)
        self.assertEqual(res[0].exposicao, 0)
        self.assertEqual(sum(iprf.componentes(1, 0, 0, 0, 0)), 0)
        self.assertLess(sum(iprf.componentes(10000, 100000, 10000, 99999, 100000)), 100)

    def test_serie_duplicada_e_lacuna(self):
        db = Mock()
        rows = [(m, "h", m, None) for m in iprf.renavam.sequencia("2021-03")]
        rows[1] = ("2020-02", "h", "2020-01", None)
        db.execute.return_value.fetchall.return_value = rows
        f = iprf.faltantes(db)
        self.assertTrue(f[1][-1])
        self.assertEqual([r[2] for r in f[-3:]], ["2020-01", None, "2020-03"])
        rows.pop(4)
        with self.assertRaises(ValueError):
            iprf.faltantes(db)

    def test_reexecucao_e_revisao(self):
        db = Mock()
        db.execute.return_value.fetchall.return_value = [("2020-01", "h", "c", "h")]
        self.assertEqual(iprf.faltantes(db), [])
        db.execute.return_value.fetchall.return_value = [("2020-01", "h", "c", "x")]
        with self.assertRaises(ValueError):
            iprf.faltantes(db)
        self.assertEqual(iprf.ler(lacunas.compactar([perfil()])), {("A", 1): perfil()})

    def test_setor_sem_presumir_propriedade(self):
        ref = {
            "codigo": "A",
            "modelo": "M",
            "organizacao": "Org",
            "tipo": "empresa",
            "fonte": "fonte",
        }
        d = {
            "refs": [ref, dict(ref, codigo=""), dict(ref, tipo="canal_local")],
            "mapa": {"A": ["SP", "Teste"]},
        }
        setores = {"Org": "Transporte"}
        a = {
            "fonte": "portal",
            "codigo": "1",
            "modelo": "M",
            "url": "url",
            "uf": "SP",
            "status": "lote",
            "codigo_ibge": "A",
        }
        v = {("portal", "1", "M", "url"): ("Setor", "Nome", "frota", "url")}
        self.assertEqual(len(painel.evidencias(d, [a], v, setores)), 1)
        self.assertEqual(
            len(painel.evidencias(d, [dict(a, status="ativo")], v, setores)), 2
        )

    def test_mediana_deduplica_pares(self):
        d = {
            "dia": "2026-12-22",
            "meses": ["2026-10"],
            "mapa": {"A": ["SP", "Teste"], "B": ["MG", "Teste"]},
            "resumo": [{}, {"modelo": "M"}],
            "linhas": [
                [c, 1, 20, 2, 1, 0, 0, True, 20, 0, 3, 0, n]
                for c, n in [("A", 36.43), ("B", 63.92)]
            ],
            "setores": [
                [c, "M", "S", empresa, "tipo", "url"]
                for c, empresa in [("A", "x"), ("A", "y"), ("B", "z")]
            ],
        }
        linha = next(csv.DictReader(io.StringIO(painel.setores(d, resumo=True))))
        self.assertEqual(
            (linha["pares_distintos"], linha["iprf_mediano"]), ("2", "50.18")
        )

    def test_fila_prioriza_iprf_e_preserva_cota(self):
        d = {
            "mapa": {str(i): ["SP", str(i)] for i in range(15)},
            "resumo": [{}, {"modelo": "M", "localizados": 2}],
            "linhas": [
                [str(i), 1, 50, 2, i, 0, 0, i != 14, 50, 180, 15, 2, i]
                for i in range(15)
            ],
        }
        fila = direcionada.alvos(d)
        self.assertEqual((fila[0]["origem"], fila[0]["codigo_ibge"]), ("iprf", "13"))
        self.assertEqual(len({a["codigo_ibge"] for a in fila}), 10)
        self.assertFalse(any(a["iprf"] == 14 for a in fila))
