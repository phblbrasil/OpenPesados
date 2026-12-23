import csv
import gzip
import io
import unittest
from unittest.mock import Mock, patch

from openpesados import compradores as c
from openpesados import direcionada as d
from openpesados import renovacao as r
from openpesados.renavam import CAMPOS

MES = "2026-10"
COD = "1302603"
M = "VOLVO/VM 360"


def mensal(anos):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(CAMPOS)
    for ano, n in anos:
        w.writerow([MES, "AM", "MANAUS", M, "6x2", ano, n])
    w.writerow([MES, "NI", "Sem Informação", M, "6x2", 2012, 100])
    return gzip.compress(out.getvalue().encode())


def base():
    return {
        "dia": "2026-12-22",
        "meses": [MES],
        "resumo": [{}, {"modelo": M, "localizados": 5}],
        "mapa": {x: ["AM", x] for x in "ABCDE"},
        "linhas": [
            ["A", 1, 25, 26, 30, 35, 0, True, 25, 180, 15, 10],
            ["B", 1, 30, 0, 0, 0, 1, True, 30, 47, 1, 0],
            ["C", 1, 65, 65, 30, 30, 8, False, 65, 650, 65, 65],
            ["D", 1, 20, 20, None, None, 0, True, 20, 150, 15, 9],
            ["E", 1, 5, 2, 1, 1, 0, True, 5, 5, 0, 0],
        ],
    }


class Renovacao(unittest.TestCase):
    def test_ponderacao_faixas_desconhecidos_sem_uf(self):
        blob = mensal(
            [
                (2026, 2),
                (2022, 1),
                (2021, 4),
                (2017, 1),
                (2016, 2),
                ("Sem Informação", 3),
                (1973, 1),
                (2027, 1),
            ]
        )
        perfis = r.perfis(MES, [M], blob, {COD: [15, 15]})
        self.assertEqual(perfis, {(COD, 0): [10, 53, 7, 2], (COD, 1): [10, 53, 7, 2]})
        self.assertEqual(r.valores(15, *perfis[COD, 0]), (10, 5, 5.3, 3, 5, 2, 7, 70))
        self.assertEqual(r.valores(3), (0, 3, "", 0, 0, 0, 0, ""))

    def test_divergencia_bloqueia(self):
        for mes, matriz in [
            (MES, {COD: [1, 1]}),
            (MES, {COD: [2, 2], "x": [1, 1]}),
            ("2026-09", {COD: [2, 2]}),
        ]:
            with self.assertRaises(ValueError):
                r.perfis(mes, [M], mensal([(2021, 2)]), matriz)

    def test_rank_distingue_estoque_de_lacuna(self):
        dados = base()
        self.assertEqual([x[0] for x in r.ordenar(dados)], list("CADB"))
        alvos = d.alvos(dados)
        self.assertEqual([x["codigo_ibge"] for x in alvos], list("ABDE"))
        self.assertEqual(
            [x["origem"] for x in alvos], ["idade", "saldo", "idade", "saldo"]
        )
        self.assertIsNone(alvos[2]["saldo"])
        self.assertEqual(alvos[0]["saldo"], -5)
        self.assertIn("idade", d.simulacao(dados))

    def test_agrega_sem_duplicar(self):
        dados = base()
        perfis = {(x[0], 1): x[8:] for x in dados["linhas"]}
        dados["linhas"] = [x[:8] for x in dados["linhas"]]
        r.incorporar(dados, perfis)
        self.assertEqual(
            dados["resumo"][1]["regioes"]["Norte"], [145, 145, 1032, 96, 84]
        )

    def test_vinculo_exato_sem_atribuir_compra(self):
        ref = {
            "codigo": COD,
            "modelo": M,
            "organizacao": "Reche Gestão de Frotas",
            "compra": False,
            "tipo": "canal_local",
            "fonte": "x",
        }
        refs = [
            ref,
            dict(ref, codigo=""),
            dict(ref, modelo="X"),
            dict(ref, codigo="123"),
        ]
        self.assertEqual(
            list(r.canais(refs, {(COD, M): (20, 15)}, c.CANAIS)),
            [("reche_polos", ref, 20, 15)],
        )
        db = Mock()
        db.execute.return_value = [
            ("reche_polos", "TimeoutError", None, None),
            ("reche_polos", None, "X", "possivel_desmobilizacao"),
            ("gutemberg", None, ref["organizacao"], "possivel_desmobilizacao"),
        ]
        dados = base()
        dados["refs"] = [dict(ref, codigo="A")]
        linha = next(csv.DictReader(io.StringIO(r.empresas(db, dados))))
        self.assertEqual(linha["consulta"], "concluida")
        self.assertEqual(linha["compra_quantificada"], "0")
        self.assertEqual(linha["sinais_do_modelo"], "0")
        self.assertIn("gutemberg", linha["fontes_com_mencao_da_organizacao"])

    def test_automacao_canal_indireto_e_direto(self):
        db = Mock()
        matriz = gzip.compress(f"mes,uf,municipio,{M}\n{MES},AM,MANAUS,2\n".encode())
        db.execute.return_value.fetchone.return_value = (
            MES,
            [M],
            matriz,
            mensal([(2021, 2)]),
        )
        ref = {
            "codigo": COD,
            "modelo": M,
            "organizacao": "Reche Gestão de Frotas",
            "compra": True,
        }
        with (
            patch("openpesados.iprf.carregar", return_value={}),
            patch(
                "openpesados.lacunas.referencias",
                return_value=[ref, ref, dict(ref, organizacao="Outra", compra=False)],
            ),
        ):
            ordem = c.priorizar(db)
        self.assertEqual(ordem[0], "reche_polos")
        self.assertIn("gutemberg", ordem)
        self.assertNotIn("rodomano", ordem)
        self.assertEqual(len(ordem), len(set(ordem)))

    def test_portal_nao_contorna_restricao(self):
        with (
            patch.object(c, "pendentes", return_value=["maquinas", "hungaro", "gts"]),
            patch.object(c, "pesquisar", side_effect=PermissionError),
        ):
            visitas = c.coletar([], prioridades=["hungaro"])
        self.assertEqual([v[0] for v in visitas], ["hungaro", "gts"])
