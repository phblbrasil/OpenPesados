import csv
import unittest
from collections import Counter, defaultdict
from unittest.mock import Mock

from openpesados import amostragem, frotistas, leiloes, marcas, ranking, renavam


class Ampliacao(unittest.TestCase):
    def test_serie_completa_e_catalogo(self):
        modelos = leiloes.catalogo()
        self.assertEqual(len(modelos), 29)
        self.assertEqual(len(ranking.ranking()), 20)
        self.assertEqual(modelos, {m for m, _ in renavam.catalogo().values()})
        self.assertTrue(set(ranking.EXPANSAO) <= modelos)
        self.assertNotIn("SCANIA/R420", modelos)
        meses = defaultdict(Counter)
        with (ranking.DADOS / "renavam_nacional.csv").open(encoding="utf-8") as arq:
            for r in csv.DictReader(arq):
                serie = meses[r["mes"]]
                self.assertNotIn(r["modelo"], serie)
                self.assertLessEqual(int(r["sem_uf"]), int(r["frota"]))
                serie[r["modelo"]] = int(r["frota"])
        self.assertEqual(list(meses), list(renavam.sequencia("2026-10")))
        with (ranking.DADOS / "renavam_fontes.csv").open(encoding="utf-8") as arq:
            for r in csv.DictReader(arq):
                serie = meses[r["mes"]]
                self.assertEqual(set(serie), modelos)
                self.assertEqual(sum(serie.values()), int(r["frota"]))
        frota = amostragem.base_frota()
        for m, n in meses["2026-10"].items():
            self.assertEqual(
                n, sum(v for (modelo, _), v in frota.items() if modelo == m)
            )
        self.assertEqual(sum(meses["2026-10"][m] for m in ranking.EXPANSAO), 72255)

    def test_buscas_individuais_retomaveis(self):
        plano = marcas.expansao()
        rotas = plano["napista"]
        self.assertEqual(len(rotas), 9)
        self.assertEqual(
            {marcas.COMPLEMENTOS[b.removeprefix("marcas/")][0] for b in rotas},
            set(ranking.EXPANSAO),
        )
        ler = Mock()
        feitas = [("napista", b, None) for b in rotas]
        self.assertEqual(marcas.coletar(feitas, ler, plano=plano), [])
        ler.assert_not_called()

    def test_segmentos_e_estoque(self):
        segmentos = ranking.segmentos_mercado()
        for marca, nome, m, segmento in [
            (
                "Volkswagen",
                "Constellation 31320",
                "VW TRUCK E BUS/31.320",
                "Semi-Pesado",
            ),
            ("Volkswagen", "30.320", "VW TRUCK E BUS/30.320", "Semi-Pesado"),
            ("Mercedes-Benz", "Accelo 817 CE", "M.BENZ/ACCELO 817", "Leve"),
            ("Scania", "R 450", "SCANIA/R 450", "Pesado"),
            ("Scania", "R540", "SCANIA/R 540", "Pesado"),
            ("Scania", "R-420", "SCANIA/R 420", "Pesado"),
        ]:
            self.assertEqual(frotistas.identificar(marca, nome, segmentos), m)
            self.assertEqual(segmentos[m], segmento)
        self.assertIsNone(
            frotistas.identificar("Mercedes-Benz", "Atego 817", segmentos)
        )
        self.assertIsNone(frotistas.identificar("Scania", "R 420 / G 450", segmentos))
