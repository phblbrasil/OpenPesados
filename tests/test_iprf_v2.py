import csv
import io
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from openpesados import iprf
from openpesados import iprf_v2 as v2
from openpesados import treinar_iprf as tr
from openpesados import validacao as v


def par(i):
    return v.Par(str(i), 1, 50, 4, 2, 4, 4, 1, 0, 0, 1, 1, i % 2, i % 2, "")


class TesteV2(unittest.TestCase):
    def test_mesmas_observacoes_e_empates(self):
        pares = [par(i) for i in range(20)]
        scores = {
            "locais": [[r.codigo, 1, "A"] for r in reversed(pares)],
            "renovacao": [
                [0, r.renovacao, 1 - r.renovacao, 1] for r in reversed(pares)
            ],
        }
        resultado = v2.agrupar(pares, "renovacao", scores, 23)
        self.assertEqual(resultado[v2.TODOS], resultado["A"])
        geral, um, *outros = resultado["A"]
        self.assertEqual(geral, um)
        self.assertEqual(geral[:3], [20, 10, 1])
        self.assertEqual([r[0] for r in geral[3]], [0.5, 0.5, 0.5, 1, 0, 0.5])
        self.assertEqual(geral[3][3], [1, 1, 0.5, 0.5, 0.5])
        self.assertEqual(len(outros), 22)
        self.assertEqual(outros[0], [0, 0, 0, []])
        scores["locais"][1] = scores["locais"][0]
        with self.assertRaises(ValueError):
            v2.agrupar(pares, "renovacao", scores, 23)

    def test_exclusoes_por_teste_e_perfil(self):
        pares = [par(i) for i in range(21)]
        pares[-1] = pares[-1]._replace(renovacao=None)
        scores = {
            "locais": [[r.codigo, 1, "A" if int(r.codigo) < 10 else "B"] for r in pares]
        }
        for teste in v.TESTES:
            scores[teste] = [[0.1] * 4] * len(pares)
            grupos = v2.agrupar(pares, teste, scores, 1)
            self.assertEqual(grupos["A"][0], [10, 5, 0, []])
            self.assertEqual(
                grupos[v2.TODOS][0][:3], [20 if teste == "renovacao" else 21, 10, 1]
            )

    def test_corte(self):
        reg = iprf.Registro("1", 1, 5, 5, 10, 1, 1, 1, 0, 0, 0, 0, 0)
        with (
            patch.object(iprf, "carregar", return_value={("1", 1): reg}) as ler,
            patch.object(v, "edicao", return_value=({"1"}, b"")),
            patch.object(v, "fabricados", return_value={}),
        ):
            treino, base = tr.historico(None, ["A"])
        self.assertEqual([a for a, r, p in treino], [2021, 2022, 2023, 2024])
        self.assertEqual(
            [args[0][1] for args in ler.call_args_list],
            [str(a) + "-12" for a in range(2020, 2025)],
        )
        self.assertEqual(base, [reg])
        self.assertEqual(len(tr.atributos(reg)), len(v2.CAMPOS))

    def test_fim_da_fila(self):
        with patch.object(v2, "transacao") as con:
            con.return_value.__enter__.return_value.execute.return_value = []
            self.assertEqual(v2.atualizar(3), {"novas": 0, "pendentes": 0})

    def test_sem_casos_csv(self):
        d = {
            "corte": v.CORTE,
            "modelos": ["A"],
            "meses": {"2025-01": {"renovacao": {"B": v2.avaliar([[]])}}},
        }
        linhas = list(csv.DictReader(io.StringIO(v2.relatorio(d))))
        self.assertEqual(len(linhas), 2 * len(v2.METODOS))
        self.assertTrue(all(not r["auc"] and not r["ic_sup"] for r in linhas))

    @unittest.skipUnless(shutil.which("node"), "Node ausente")
    def test_javascript(self):
        js = (
            (Path(__file__).resolve().parents[1] / "openpesados/validacao.html")
            .read_text()
            .split("<script>")[1]
            .split("</script>")[0]
        )
        subprocess.run(["node", "--check"], input=js, text=True, check=True)
