import csv
import io
import unittest
from unittest.mock import MagicMock

from openpesados import alocacao, lacunas
from openpesados import direcionada as dr

MODELO = "VOLVO/FH 460"
DIA = "2026-12-23"


def dados():
    return {
        "dia": DIA,
        "meses": ["2026-10"],
        "mapa": {f"{i:07d}": ("PR" if i < 13 else "PA", str(i)) for i in range(18)},
        "resumo": [
            {"validos": 20, "frota": 200},
            {
                "modelo": MODELO,
                "localizados": 8,
                "frota": 180,
                "regioes": {"Sul": [130], "Norte": [50]},
            },
        ],
        "linhas": [
            [f"{i:07d}", 1, 10, 9, 1, 0, 0, True, 10, 60, 5, 0, 70 - i]
            for i in range(18)
        ],
        "cobertura": {MODELO: {"Brasil": [20, 6, 5, ""], "Sul": [20, 6, 5, ""]}},
    }


class Alocacao(unittest.TestCase):
    def test_rodizio_mais_reforco_regional(self):
        d = dados()
        antes = dr.alvos({k: v for k, v in d.items() if k != "cobertura"})
        fila = dr.alvos(d)
        self.assertEqual(len(fila), 11)
        self.assertEqual(
            {a["codigo_ibge"] for a in antes},
            {a["codigo_ibge"] for a in fila if not a["reforco"]},
        )
        self.assertEqual(fila[0]["regiao"], "Norte")
        self.assertEqual(fila[0]["esperado_regiao"], 5.56)
        self.assertTrue(fila[0]["reforco"])
        self.assertEqual(fila[0]["iprf"], 57)
        self.assertEqual(list(range(1, 12)), [a["posicao"] for a in fila])
        self.assertEqual(len({a["codigo_ibge"] for a in fila}), 11)
        csvs = list(csv.DictReader(io.StringIO(dr.simulacao(d))))
        self.assertEqual(csvs[0]["posicao_rodizio"], "14")
        self.assertNotIn(None, csvs[0])

    def test_volume_e_diversidade_alteram_cota(self):
        d = dados()
        for n, origens, maior, vagas in [
            (20, 4, 10, 0),
            (20, 4, 11, 1),
            (20, 2, 10, 1),
            (12, 4, 4, 1),
        ]:
            b = d["cobertura"][MODELO]
            b["Brasil"] = [n, origens, maior, ""]
            b["Sul"] = [n, 4, n // 2, ""]
            perfis = dict(alocacao.perfis(d, d["resumo"][1]))
            self.assertEqual(perfis["Sul"][2], vagas)
            self.assertEqual(perfis["Norte"][2], vagas + 1)

    def test_modelo_sem_amostra_nao_perde_a_vez(self):
        d = dados()
        d["resumo"][1]["localizados"] = 0
        d["cobertura"] = {}
        for r in d["linhas"]:
            r[7], r[12] = False, None
        fila = dr.alvos(d)
        self.assertEqual(len(fila), 14)
        self.assertTrue(
            all(
                a["criterio"] == "sem_amostra" and a["esperado_regiao"] is None
                for a in fila
            )
        )

    def test_uf_desconhecida_duplicatas_e_lojas(self):
        def anuncio(i, loja, uf="PR", status="exploratorio"):
            return {
                "fonte": "maquinas",
                "codigo": str(i),
                "modelo": MODELO,
                "dia": DIA,
                "status": status,
                "uf": uf,
                "codigo_ibge": "",
                "url": f"https://www.maquinasdeconstrucao.com.br/veiculo/curitiba/pr/caminhao/volvo/fh/2023/cavalo/loja-{loja}/{i}",
            }

        anuncios = [
            anuncio(1, 1),
            anuncio(1, 1),
            anuncio(2, 1),
            anuncio(3, 2, ""),
            anuncio(4, 3, status="possivel_duplicata"),
        ]
        d = lacunas.cruzar(DIA, [], [MODELO], [{"4106902": [10, 10]}] * 4, anuncios, [])
        b = d["cobertura"][MODELO]
        self.assertEqual(b["Brasil"], [3, 2, 2, "maquinas"])
        self.assertEqual(b["Sul"], [2, 1, 2, "maquinas"])
        self.assertEqual(len(b), 2)
        self.assertEqual(
            alocacao.vendedor(dict(anuncios[0], url="https://outro/1")), "maquinas"
        )

    def test_outras_fontes_primeiro_e_ampliacao_idempotente(self):
        lista = dr.alvos(dados())
        for a in lista:
            a["canal_dominante"] = "napista"
        tarefas = dr.fila(lista, [], set())
        self.assertEqual(tarefas[-1].fonte, "napista")
        extras = dr.fila(
            lista, [("napista", "PA", None)], {"maquinas"}, anteriores=lista[1:]
        )
        self.assertIn(("napista", "adicional/PA"), [t.id for t in extras])
        self.assertTrue(
            all(t.alvos == lista[:1] and t.fonte != "maquinas" for t in extras)
        )
        self.assertEqual(
            dr.fila(
                lista,
                [(*t.id, None) for t in extras],
                {"maquinas"},
                anteriores=lista[1:],
            ),
            [],
        )

    def test_relatorios_preservam_alvos_da_ampliacao(self):
        lista = dr.alvos(dados())
        extra = lista[0]
        m, c = extra["modelo"], extra["codigo_ibge"]
        r = {"alvos_adicionais": [extra], "novas": [[m, c, "url"]], "pistas": []}
        for modo in ("fila", "resultados", "buscas"):
            db = MagicMock()
            db.execute.return_value.fetchone.return_value = (DIA, "2026-10", lista[1:])
            db.execute.return_value.__iter__.return_value = [
                ("napista", "adicional/PA", r, None)
            ]
            linhas = list(csv.DictReader(io.StringIO(dr.relatorio(db, modo))))
            self.assertTrue(all(None not in x for x in linhas))
            if modo == "fila":
                self.assertEqual(len(linhas), len(lista))
                self.assertEqual(linhas[-1]["rodada"], "adicional")
                self.assertEqual(linhas[-1]["novas"], "1")
            elif modo == "resultados":
                self.assertEqual(linhas[0]["codigo_ibge"], c)
            else:
                self.assertEqual(linhas[-1]["busca"], "adicional/PA")
