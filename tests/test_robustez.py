import unittest

from openpesados.analise import resumir
from openpesados.robustez import diagnosticar


def amostra(fontes):
    return [
        dict(
            dia="2026-12-23", modelo="DAF/XF 530", tracao="6x2",
            ano_informado="2022", tipo_ano="modelo", status="candidato",
            km=str(100000 + i), preco_anunciado_brl=str(100000 + 10000 * i),
            fonte=fonte, codigo=str(i),
        )
        for i, fonte in enumerate(fontes)
    ]


class RobustezTest(unittest.TestCase):
    def test_todas_as_retiradas_validas(self):
        (g,) = diagnosticar(amostra("abcdef"))
        self.assertEqual(g["retiradas_testadas"], 6)
        self.assertEqual(g["retiradas_com_mediana"], 6)
        self.assertEqual(g["variacao_max_abs_pct"], 4.0)

    def test_no_limite_de_tres_origens(self):
        (g,) = diagnosticar(amostra("aaabbc"))
        self.assertEqual(g["faltam_no_minimo"], 0)
        self.assertEqual(g["retiradas_testadas"], 3)
        self.assertEqual(g["retiradas_com_mediana"], 0)
        self.assertIsNone(g["variacao_max_abs_pct"])

    def test_concentracao_e_tamanho(self):
        for fontes, faltam in [("a" * 11 + "b", 10), ("abcd", 1), ("aab", 2)]:
            with self.subTest(fontes=fontes):
                (g,) = diagnosticar(amostra(fontes))
                self.assertEqual(g["faltam_no_minimo"], faltam)
                self.assertEqual(g["retiradas_testadas"], 0)
                self.assertIsNone(resumir(amostra(fontes))[0]["mediana"])
                novas = "cdefghijklmnop"[-faltam:]
                self.assertIsNotNone(resumir(amostra(fontes + novas))[0]["mediana"])

    def test_retirar_origem_nao_readmite_km_repetido(self):
        linhas = amostra("abcdeab")
        linhas[-1]["km"] = linhas[-2]["km"]
        (g,) = diagnosticar(linhas)
        self.assertEqual(g["excluidas_km_repetido"], 2)
        self.assertEqual(g["ofertas"], 5)
        self.assertEqual(g["retiradas_testadas"], 5)
        self.assertEqual(g["retiradas_com_mediana"], 0)

    def test_conserva_recorte_e_elegibilidade_do_painel(self):
        linhas = amostra("abcdeaab")
        linhas[0]["dia"] = "2026-12-22"
        linhas[1]["tracao"] = "6x4"
        linhas[2]["status"] = "exploratorio"
        linhas[3]["tipo_ano"] = "fabricacao"
        linhas[4]["km"] = "500"
        grupos = list(diagnosticar(linhas))
        self.assertEqual(sorted(g["ofertas"] for g in grupos), [1, 1, 3])
        for grupo, painel in zip(grupos, resumir(linhas), strict=True):
            for campo in ("dia", "modelo", "tracao", "ano", "ofertas", "motivo"):
                self.assertEqual(grupo[campo], painel[campo])
