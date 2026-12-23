import csv
import gzip
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from openpesados import lacunas as l
from openpesados import locais_anuncios as g

DIA = "2026-12-22"
MESES = ["2026-10", "2026-09", "2025-10", "2024-10"]
AM, BA = "1302603", "2927408"


def anuncio(i, uf="AM", cod=AM, **it):
    return {
        "dia": DIA,
        "codigo": str(i),
        "fonte": "maquinas",
        "modelo": "M",
        "uf": uf,
        "codigo_ibge": cod,
        "status": "exploratorio",
        **it,
    }


def base(ads):
    return l.cruzar(
        DIA,
        MESES,
        ["M", "X"],
        [
            {AM: [95, 90, 5], BA: [10, 10, 0]},
            {AM: [70, 70, 0], BA: [8, 8, 0]},
            {AM: [20, 20, 0], BA: [0, 0, 0]},
            {BA: [2, 2, 0]},
        ],
        ads,
        [],
    )


class Cruzamento(unittest.TestCase):
    def test_periodos_e_normalizacao(self):
        self.assertEqual(l.periodos("2026-10"), MESES)
        self.assertEqual(l.periodos("2027-01")[1], "2026-12")
        self.assertEqual(g.ibge("SP", "Embu"), g.ibge("SP", "Embu das Artes"))
        self.assertEqual(g.ibge("PR", "maringa"), "4115200")
        self.assertIsNone(g.ibge("SP", "maringa"))

    def test_matriz_sem_ni(self):
        bruto = "mes,uf,municipio,M\n2026-10,AM,MANAUS,3\n2026-10,NI,Sem Informação,8\n"
        z = gzip.compress(bruto.encode())
        self.assertEqual(l.matriz("2026-10", z, ["M"]), {AM: [3, 3]})
        with self.assertRaises(ValueError):
            l.matriz("2025-10", z, ["M"])

    def test_amostra_e_filtros(self):
        d = base(
            [
                anuncio(1),
                anuncio(1),
                anuncio(2, status="possivel_duplicata"),
                anuncio(3, status="lote"),
                anuncio(4, dia="2026-12-21"),
                anuncio(5, "BA", AM),
            ]
        )
        s = d["resumo"][1]
        self.assertEqual((s["brutos"], s["validos"], s["localizados"]), (4, 2, 1))
        self.assertEqual(s["sem_cidade"], {"BA": 1})
        self.assertEqual([x[0] for x in l.ordenar(d) if x[1] == 1 and x[-1]], [BA])
        self.assertFalse(any(x[-1] for x in l.ordenar(d) if x[1] == 2))
        self.assertEqual([x[0] for x in l.ordenar(d, 24) if x[1] == 1], [BA])
        with self.assertRaises(ValueError):
            base([])

    def test_limite_de_ofertas_e_crescimento_sem_base(self):
        d = base([anuncio(1), anuncio(2, "BA", BA)])
        self.assertEqual([x[0] for x in l.ordenar(d) if x[1] == 1 and x[-1]], [AM])
        d = base([anuncio(1), anuncio(2), anuncio(3, "BA", BA)])
        self.assertFalse(any(x[-1] for x in d["linhas"]))
        rows = list(
            csv.DictReader(io.StringIO(l.tabela(d, prioridades=True, limite=10)))
        )
        self.assertEqual(rows[0]["prioridade_12m"], "sem_amostra")
        self.assertEqual(rows[0]["saldo_24m"], "")

    def test_vinculos_nao_rateiam_lote(self):
        modelos = list(
            dict.fromkeys(
                x["modelo"] for x in l.ler("compras_frotas") + l.ler("monitor_regional")
            )
        )
        self.assertEqual(len(modelos), 23)
        refs = l.referencias(modelos)
        self.assertEqual(len({r["organizacao"] for r in refs if r["compra"]}), 19)
        self.assertEqual(len({r["modelo"] for r in refs if r["compra"]}), 14)
        self.assertFalse(
            any(
                r["compra"]
                for r in refs
                if r["organizacao"] in ("AMAGGI", "Grupo Multilixo")
            )
        )
        self.assertFalse(
            any(r["codigo"] for r in refs if r["organizacao"] == "DHL Supply Chain")
        )
        self.assertEqual(
            {r["lote"] for r in refs if r["organizacao"] == "Grupo Kothe"}, {"210"}
        )

    def test_portais_e_identidade(self):
        url = "https://www.maquinasdeconstrucao.com.br/veiculo/manaus/am/caminhao/123"
        self.assertEqual(g.via_url(url, "AM", "123"), AM)
        self.assertIsNone(g.via_url(url, "AM", "999"))
        self.assertIsNone(g.via_url(url, "PA", "123"))
        self.assertEqual(g.cidade_vamos("AM", "Manaus (AM)"), AM)
        self.assertIsNone(g.cidade_vamos("AM", "Manaus (PA)"))
        self.assertEqual(g.cidade_trucadao("BA", "Salvador, Bahia"), BA)
        self.assertIsNone(g.cidade_trucadao("BA", "Salvador, Goiás"))

    @patch("openpesados.locais_anuncios.por_ficha")
    def test_cache_e_falha_isolada(self, p):
        a = [anuncio(i, fonte="napista", url=str(i)) for i in range(3)]
        p.side_effect = [OSError(), AM]
        novas, n = g.pesquisar("napista", a, {g.chave(a[0]): AM}, float("inf"))
        self.assertEqual((n, novas), (1, {g.chave(a[2]): AM}))
        self.assertEqual(p.call_count, 2)

    def test_cron_e_painel(self):
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {"path": "/api/atualizar_lacunas", "schedule": "5,35 18,19 * * *"},
            cfg["crons"],
        )
        d = base([anuncio(1)])
        self.assertNotIn("__BLOCO__", l.html(l.compactar(d)))
