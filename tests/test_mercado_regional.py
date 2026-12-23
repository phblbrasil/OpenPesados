import unittest
from collections import Counter

from openpesados.complementares import AXOR, MODELOS
from openpesados.frota import catalogo, mercado
from openpesados.geografia import REGIOES
from openpesados.indicadores import ler, panorama
from openpesados.mercado import familias
from openpesados.ranking import ranking


class MercadoRegional(unittest.TestCase):
    def test_renavam_separa_ano_uf_e_soma_23_modelos(self):
        tabela = ler("frota_mercado.csv")
        registros = set()
        oficiais = ranking()
        modelos = {r["modelo"] for r in oficiais} | set(MODELOS)
        self.assertEqual({r["modelo"] for r in tabela}, modelos)
        self.assertEqual(len(modelos), 23)
        for r in tabela:
            chave = r["modelo"], r["tracao"], r["uf"], r["ano_fabricacao"]
            self.assertNotIn(chave, registros)
            registros.add(chave)
            self.assertEqual(r["mes"], "2026-10")
            self.assertEqual(r["regiao"], REGIOES.get(r["uf"], "Sem UF"))
            self.assertIn(r["uf"], set(REGIOES) | {"NI"})
            self.assertGreater(int(r["frota"]), 0)
        self.assertEqual(sum(int(r["frota"]) for r in tabela), 395892)
        visao = panorama(oficiais, MODELOS, ler("serie_top20.csv"), tabela)
        for r in ler("frota.csv"):
            if r["modelo"] in modelos:
                self.assertEqual(
                    visao[r["modelo"]]["frota"][r["tracao"]], int(r["frota"])
                )
        regioes = Counter()
        for r in tabela:
            if r["modelo"] == AXOR:
                regioes[r["regiao"]] += int(r["frota"])
        self.assertEqual(
            regioes,
            {
                "Sudeste": 5607,
                "Centro-Oeste": 1433,
                "Sul": 912,
                "Nordeste": 616,
                "Norte": 531,
                "Sem UF": 1,
            },
        )

    def test_mapeamento_exato(self):
        modelos = mercado(catalogo())
        self.assertEqual(modelos[b"M.BENZ/AXOR 3344S6X4"], (AXOR, "6x4"))
        self.assertNotIn(b"M.BENZ/AXOR 33446X4", modelos)
        self.assertNotIn(b"M.BENZ/AXOR 3344K6X4", modelos)
        self.assertEqual(modelos[b"M.BENZ/ATEGO 1719"][1], "Não informada")
        self.assertNotIn(b"VW/VOLKSBUS 9.180", modelos)

    def test_transferencias_com_lacunas(self):
        t = "Press releases 03 Agosto 2026. Julho. FORD - CARGO M. BENZ - ATEGO 1.557"
        self.assertEqual(familias(t, 7), {"MERCEDES-BENZ ATEGO": 1557})
        with self.assertRaises(ValueError):
            familias(t + " M.Benz Atego 1.200", 7)
        registros = ler("transferencias_familias.csv")
        self.assertEqual(
            [r for r in registros if r["familia"] == "VOLVO FH"],
            ler("transferencias_fh.csv"),
        )
        self.assertEqual(
            [
                (r["mes"][-2:], r["transferencias"])
                for r in registros
                if r["familia"] == "MERCEDES-BENZ AXOR"
            ],
            [
                ("03", "1574"),
                ("04", "1382"),
                ("05", "1461"),
                ("06", "1510"),
                ("10", "1486"),
            ],
        )
        self.assertEqual(
            len({(r["mes"], r["familia"]) for r in registros}), len(registros)
        )
