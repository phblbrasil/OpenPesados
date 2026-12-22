import csv
import io
import json
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from bs4 import BeautifulSoup

from openpesados import analise, historico, localizacao, regional
from openpesados import norte_nordeste as norte
from openpesados.amostragem import linhas_dia
from openpesados.maquinas import BASE

DIA = "2026-12-21"
MODELO = "VOLVO/FH 540"
URL = "https://trevisoseminovos.com.br/15/DetalhesVeiculo.aspx?veiculo=123"
PORTAL = (
    BASE
    + "veiculo/belem/pa/caminhao/volvo/volvo-fh-540/2022/azul/cavalo-mecanico/teste/123"
)


def html(s):
    return BeautifulSoup(s, "html.parser")


class Conferencia(unittest.TestCase):
    def setUp(self):
        self.r = {
            "fonte": "treviso",
            "url": URL,
            "codigo": "123",
            "modelo": MODELO,
            "dia": DIA,
            "tracao": "6x4",
            "ano_informado": 2022,
            "km": 123400,
            "valor_exibido_brl": 400000,
        }
        self.loja = """<h1>VOLVO FH 540 2021/2022</h1><meta property="og:image" content="foto">
            <script type="application/ld+json">{"@type":"AutoDealer","address":{"addressRegion":"Minas Gerais"}}</script>"""
        self.ficha = {
            "id": 123,
            "indPublicado": True,
            "indAtivo": True,
            "indComercializar": "V",
            "urlVeiculoPortal": PORTAL,
            "siglaEstado": "PA",
            "modelo": {"dscModelo": "VOLVO FH 540"},
            "anoModelo": 2022,
            "tracao": "Cavalo 6x4",
            "nroKilometragem": 123400,
            "vlrPreco": 400000,
            "urlFotoPrincipal": "foto",
        }

    def avaliar(self, local="", ref=PORTAL, **valores):
        dados = json.dumps(
            {"props": {"pageProps": {"veiculo": dict(self.ficha, **valores)}}}
        )
        paginas = {
            URL: self.loja + f'<div id="body_divDetalhes">{local}</div>',
            PORTAL: f'<script id="__NEXT_DATA__" type="application/json">{dados}</script>',
        }
        return localizacao.avaliar(self.r, ref, paginas.__getitem__)

    def test_exige_mesma_ficha(self):
        self.assertEqual(self.avaliar(), ("PA", "MG", "mesma_ficha", PORTAL))
        for k, v in (
            ("id", 456),
            ("anoModelo", 2021),
            ("nroKilometragem", 123401),
            ("indPublicado", False),
            ("tracao", "6x2"),
            ("urlFotoPrincipal", "outra"),
            ("siglaEstado", "BA"),
            ("vlrPreco", 450000),
        ):
            with self.subTest(k=k):
                self.assertEqual(self.avaliar(**{k: v}), ("", "MG", "revenda", URL))
        self.assertEqual(self.avaliar(ref="https://example.org/")[0], "")

    def test_loja_local_explicito_e_conflito(self):
        self.assertEqual(
            self.avaliar("Local: Goiânia - GO", None),
            ("GO", "MG", "local_explicito", URL),
        )
        self.assertEqual(self.avaliar("Local: Goiânia - GO")[2], "conflito")
        self.assertEqual(
            self.avaliar("Local: Recife/PE LOCAL: Natal/RN", None)[2], "conflito"
        )
        self.assertEqual(analise.localidade(dict(self.r, uf_comercial="MG")), "")
        self.assertEqual(
            analise.localidade(dict(self.r, uf_fonte="BA", uf_confirmada="PA")), "BA"
        )

    def test_falha_nao_vira_verificacao(self):
        registrar = Mock()
        res = localizacao.verificar(
            [self.r], {}, registrar, leitor=lambda: Mock(side_effect=PermissionError())
        )
        self.assertIn("erro", res.values())
        registrar.assert_not_called()

    def test_exportacao_com_regiao(self):
        arquivo = io.StringIO()
        analise.escrever_amostra(
            csv.writer(arquivo),
            ["fonte", "uf_confirmada", "uf_comercial"],
            [("treviso", "PA", "MG"), ("treviso", "", "MG")],
        )
        a, b = list(csv.DictReader(io.StringIO(arquivo.getvalue())))
        self.assertEqual((a["uf"], a["regiao"]), ("PA", "Norte"))
        self.assertEqual((b["uf"], b["regiao"]), ("", ""))


class Ampliacao(unittest.TestCase):
    def test_consulta_sem_preco_e_local_divergente(self):
        url = norte.QT + "anuncio/daf-00012345"
        cartao = "DAF XF FTT530 6x4 00012345 98.500 km Sob consulta Mossoró - RN"
        ficha = html("""<h1>DAF XF FTT530 6x4 • 2023</h1> Código : 00012345 Usado Sob consulta
            Características Ano 2023 Quilometragem 98.500 km Endereço Mossoró/RN""")
        r = norte.conferir_qt(url, cartao, ficha)
        self.assertEqual(
            (r["uf"], r["modelo"], r["exibido_centavos"]), ("RN", "DAF/XF 530", None)
        )
        self.assertIsNone(norte.conferir_qt(url, cartao.replace("RN", "CE"), ficha))
        self.assertIsNone(
            norte.conferir_qt(url, cartao.replace("Sob consulta", "R$ 340.000"), ficha)
        )

    def test_versao_da_descricao(self):
        self.assertEqual(
            norte.modelo_qt("MERCEDES-BENZ ATEGO", "Atego 1719"), "M.BENZ/ATEGO 1719"
        )
        self.assertIsNone(
            norte.modelo_qt("MERCEDES-BENZ ATEGO", "Atego 1719 ou Atego 2429")
        )
        self.assertIsNone(norte.modelo_qt("MERCEDES-BENZ AXOR", "AXOR 2544"))

    def test_scv_titulo_preco_e_status(self):
        url = norte.SCV + "caminhao/itaitinga/ce/volvo/fh-540/2020/cavalo/azul/loja/xyz"
        xml = f"<urlset><url><loc>{url}</loc></url></urlset>"
        ficha = """<title>Itaitinga/CE R$ 400.000</title><h1>VOLVO FH-540 6x4</h1>
            Salvar 2020 · 315.000 km · Itaitinga/CE Tração: 6x4 R$ 400.000 Fale com a revenda"""
        self.assertEqual(norte.scv(xml, lambda _: html(ficha))[1][0]["uf"], "CE")
        self.assertEqual(
            norte.scv(xml, lambda _: html(ficha + " Veículo vendido")), (1, [])
        )
        self.assertEqual(
            norte.scv(xml, lambda _: html(ficha.replace("400.000", "399.000", 1))),
            (1, []),
        )

    def test_republicacao(self):
        r = norte.item("url", "123", MODELO, "CE", "6x4", 2020, 414000, 50000000)
        a = dict(r, fonte="maquinas", codigo="456", km=414029)
        self.assertTrue(norte.repetida("tracbel", r, [a]))
        self.assertFalse(norte.repetida("tracbel", r, [dict(a, uf="BA")]))
        self.assertFalse(norte.repetida("scvirtual", r, [a]))
        self.assertTrue(norte.repetida("scvirtual", r, [dict(a, km=414000)]))

    def test_importacao_uma_vez_e_auditoria_da_revenda(self):
        with (
            TemporaryDirectory() as pasta,
            closing(historico.conectar(Path(pasta) / "db")) as db,
        ):
            base = norte.item("url", "abc", MODELO, "SP", "6x4", 2020, 431234, 40000000)
            regional.registrar(
                db,
                DIA,
                {"fonte": "maquinas", "busca": "SP"},
                1,
                [dict(base, segmento="Pesado")],
                None,
            )
            loja = dict(base, km=515000, codigo="id", uf="NI")
            pesquisa = [
                ("avanthy", "seminovos", 1, [loja]),
                ("querotruck", "geral", 2, [dict(base, uf="PA"), dict(loja, uf="RJ")]),
            ]
            self.assertEqual(
                norte.importar(db, DIA, pesquisa), {"avanthy": 1, "querotruck": 0}
            )
            self.assertEqual(norte.importar(db, DIA, pesquisa), {})
            ofertas = list(linhas_dia(db, DIA))
            self.assertEqual(len(ofertas), 2)
            a = next(i for i in ofertas if i["fonte"] == "avanthy")
            self.assertEqual(
                (a["uf"], a["uf_comercial"], a["criterio_uf"]), ("", "PA", "revenda")
            )
            self.assertEqual(localizacao.pendentes(db, DIA)[0], [])
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 13)
