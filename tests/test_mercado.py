import csv
import unittest
from collections import Counter
from io import BytesIO

from openpesados.frota import catalogo, contar
from openpesados.mercado import emplacamentos, transferencias
from openpesados.piloto import piloto, selecionar


class TestMercado(unittest.TestCase):
    def test_acumulado_so_pesados(self):
        texto = "acumulado até Novembro/2026\nSemi-Pesado\n1º VOLVO/VM 290 324 290 3.276 10,06%\nPesado\n"
        texto += "".join(
            f"{i}º MARCA/TESTE {i} 100 122 1.000 2,36%\n" for i in range(1, 11)
        )
        linhas = emplacamentos(texto, "2026-11")
        self.assertEqual(linhas[0]["modelo"], "MARCA/TESTE 1")
        self.assertEqual(linhas[-1]["emplacamentos_acumulados"], 1000)
        with self.assertRaises(ValueError):
            emplacamentos(texto.replace("2,36%", "1,10%"), "2026-11")
        with self.assertRaises(ValueError):
            emplacamentos(texto.split("10º")[0], "2026-11")

    def test_transferencias_por_familia(self):
        html = "<p>novembro de 2026</p><p>Comerciais Pesados</p><ol>"
        html += "".join(
            f"<li><b>Família {i}</b>: 1.234 unidades</li>" for i in range(3)
        )
        linhas = transferencias(html + "</ol>")
        self.assertEqual(linhas[0]["familia"], "Família 0")
        self.assertEqual(linhas[0]["transferencias"], 1234)

    def test_soma_quantidades_sem_rigido_ou_4x2(self):
        amostra = """UF;Município;Marca Modelo;Ano Fabricação Veículo CRV;Qtd. Veículos
ACRE;A;VOLVO/FH 540 6X4T;2022; 3.0
ACRE;B;VOLVO/FH 540 6X4T SUSP;2020; 2.0
ACRE;A;VOLVO/FH 540 6X4R;2022; 5.0
ACRE;A;VOLVO/FH 540 4X2T;2022; 6.0
ACRE;A;DAF/XF FTT 530;2021; 4.0
ACRE;A;DAF/XF FTS 530;2021; 3.0
"""
        self.assertEqual(
            contar(BytesIO(amostra.encode()), catalogo()),
            {
                ("VOLVO/FH 540", "6x4", "ACRE"): 5,
                ("DAF/XF 530", "6x4", "ACRE"): 4,
                ("DAF/XF 530", "6x2", "ACRE"): 3,
            },
        )

    def test_nao_somar_estoques_de_meses_diferentes(self):
        ranking = [{"ate": "2026-11", "posicao": "1", "modelo": "VOLVO/FH 540"}]
        frota = [
            {"mes": mes, "modelo": "VOLVO/FH 540", "tracao": "6x4", "frota": "1"}
            for mes in ("2026-09", "2026-10")
        ]
        with self.assertRaisesRegex(ValueError, "único mês"):
            selecionar(ranking, frota)

    def test_agregados_e_recorte_publicados(self):
        por_uf = Counter()
        with open("dados/frota_uf.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                por_uf[r["modelo"], r["tracao"]] += int(r["frota"])
        with open("dados/frota.csv", encoding="utf-8") as f:
            nacional = {
                (r["modelo"], r["tracao"]): int(r["frota"]) for r in csv.DictReader(f)
            }
        self.assertEqual(por_uf, nacional)
        with open("dados/piloto.csv", encoding="utf-8") as f:
            self.assertEqual(
                list(csv.DictReader(f)),
                [{k: str(v) for k, v in r.items()} for r in piloto()],
            )
        self.assertEqual([r["posicao"] for r in piloto()], [1, 2, 3, 8])
