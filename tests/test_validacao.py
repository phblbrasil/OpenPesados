import csv
import io
import unittest
from unittest.mock import Mock, patch

from openpesados import iprf
from openpesados import validacao as v

CHAVE = ("123", 1)
BASE = iprf.Registro("123", 1, 30, 30, 240, 18, 20, 6, 5, 40, 1, 50, 57.5)
FIM = BASE._replace(frota=32, validos=32, cinco=15, dois_ou_menos=11, pontos=99.9)


def observar(base=BASE, inicio=BASE, fim=FIM, novos=6):
    return list(
        v.observar(
            {CHAVE: base},
            {CHAVE: inicio},
            {CHAVE: fim} if fim else {},
            {CHAVE: novos},
            {"123"},
            {"123"},
        )
    )


class Validacao(unittest.TestCase):
    def test_fixa_previsores_e_compara_mesmas_safras(self):
        r = observar(inicio=BASE._replace(pontos=64))[0]
        self.assertEqual(r.pontos, 57.5)
        self.assertEqual((r.frota, r.idade), (30, 8))
        self.assertEqual((r.antigos_inicio, r.antigos_fim, r.renovacao), (20, 15, 5))
        self.assertEqual(r.substituicao, 4)
        self.assertEqual(
            observar(fim=FIM._replace(dois_ou_menos=5), novos=1)[0].renovacao, 0
        )
        self.assertEqual(observar(fim=FIM._replace(cinco=21))[0].renovacao, 0)

    def test_ausencia_nao_e_zero(self):
        self.assertEqual(observar(base=BASE._replace(pontos=None)), [])
        self.assertIsNone(observar(inicio=BASE._replace(quatro=0))[0].renovacao)
        self.assertEqual(observar(inicio=BASE._replace(quatro=0))[0].substituicao, 4)
        self.assertEqual(
            observar(fim=FIM._replace(validos=31))[0].motivo, "ano_incompleto"
        )
        self.assertEqual(observar(fim=None, novos=0)[0].renovacao, 0)
        r = next(v.observar({CHAVE: BASE}, {CHAVE: BASE}, {}, {}, set(), {"123"}))
        self.assertEqual(r.motivo, "sem_municipio")
        self.assertIsNone(r.substituicao)

    def test_empate_inversao_e_media(self):
        amostra = [("1", 3, 1), ("2", 2, 1), ("3", 2, 0), ("4", 1, 0)]
        nota, inf = v.auc(amostra, 1)
        self.assertEqual(nota, 0.875)
        self.assertAlmostEqual(sum(inf.values()), 0)
        self.assertEqual(v.auc([(c, -s, b) for c, s, b in amostra], 1)[0], 0.125)
        empate = [("1", 5, 1), ("2", 5, 0)]
        self.assertEqual(v.auc(empate, 1)[0], 0.5)
        self.assertEqual(v.topo(empate, 1), 0.5)
        self.assertEqual(v.auc(empate[:1], 1), (None, {}))

    def test_pareamento_por_municipio_e_base_insuficiente(self):
        item = observar()[0]
        casos = [
            item._replace(codigo=str(i), pontos=i, frota=i, renovacao=i % 2)
            for i in range(24)
        ]
        a = v.resumo(casos + [item._replace(modelo=2)], "renovacao", ["X", "Y", "Z"])
        self.assertEqual(a["geral"]["modelos"], 1)
        self.assertEqual(a["geral"]["inferior"], 0)
        self.assertEqual(a["geral"]["superior"], 0)
        self.assertEqual(a["modelos"][1]["estado"], "classe_unica")
        self.assertEqual(a["modelos"][2]["estado"], "sem_nota")
        self.assertEqual(v.avaliar(casos[:4], "renovacao")[0]["estado"], "poucos_casos")
        self.assertEqual(
            v.avaliar([item._replace(renovacao=None)], "renovacao")[0]["estado"],
            "sem_exposicao",
        )
        invertido = [x._replace(frota=30 - x.frota) for x in casos]
        simples = v.resumo(invertido, "renovacao", ["X"])["geral"]
        duplo = v.resumo(
            invertido + [x._replace(modelo=2) for x in invertido],
            "renovacao",
            ["X", "Y"],
        )["geral"]
        self.assertEqual(simples["inferior"], duplo["inferior"])
        self.assertEqual(duplo["municipios"], 24)

    def test_pendencias_e_idempotencia(self):
        db = Mock()
        rows = [
            (m, False, list(range(23)), None) for m in v.renavam.sequencia("2025-02")
        ]
        db.execute.return_value.fetchall.return_value = rows
        self.assertEqual(v.pendentes(db)[1], ["2025-01", "2025-02"])
        rows[-1] = ("2025-02", True, list(range(23)), None)
        with self.assertRaises(ValueError):
            v.pendentes(db)
        rows.pop()
        rows.pop(2)
        with self.assertRaises(ValueError):
            v.pendentes(db)

    def test_automacao(self):
        with (
            patch.object(iprf, "atualizar", return_value={"processadas": 0}),
            patch.object(v, "atualizar", return_value={"novas": 0}) as atualizar,
            patch("openpesados.iprf_v3.atualizar", return_value={"novas": 0}) as v3,
            patch("openpesados.taxas.atualizar", return_value={"novas": 0}) as taxas,
            patch("openpesados.iprf_v2.atualizar", return_value={"novas": 0}) as v2,
        ):
            self.assertEqual(iprf.nuvem("2026-12-22")["validacao"]["novas"], 0)
            atualizar.assert_called_once_with(3)
            v2.assert_called_once_with(3)
            taxas.assert_called_once_with(3)
            v3.assert_called_once_with(3)

    def test_csv_nao_omite_modelos_sem_nota(self):
        d = {
            "mes": "2025-12",
            "inicio": v.CORTE,
            "corte": v.CORTE,
            "catalogo": ["x", "y"],
        }
        for t in v.TESTES:
            d[t] = v.resumo(observar(), t, d["catalogo"])
        rows = list(csv.DictReader(io.StringIO(v.relatorio({"2025-12": d}))))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[-1]["situacao"], "sem_nota")
        self.assertEqual(rows[-1]["auc_iprf"], "")
