import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from openpesados import aplicacoes, descricoes, empresas, historico, regional, top20
from openpesados import desmobilizacoes as d
from openpesados import setores as s

DIA = "2026-12-22"
XF = "DAF/XF 480"
FH = "VOLVO/FH 460"
URL = s.FONTES["viadupla"].url
FICHA = URL + "vehicle/abc-321"
LISTA = '<article><a href="/vehicle/abc-321"><h2>DAF XF480 6x2</h2></a></article>'
HTML = f"""
<link rel="canonical" href="{FICHA}">
<article><h1>DAF XF 480 6x2</h1><p>R$ 345.000</p>
<dl><dt>Marca</dt><dd>DAF</dd><dt>Modelo</dt><dd>XF 480</dd>
<dt>Ano</dt><dd>2022/2023</dd><dt>Quilometragem</dt><dd>340.123</dd></dl>
<h2>Descrição</h2><p>Veículo de frota própria. Revisado.</p></article>
<footer>Trabalhou com minério. Araucária/PR</footer>
"""


def pagina(html):
    return BeautifulSoup(html, "html.parser")


def visita(html=HTML):
    return d.pesquisar("viadupla", DIA, {XF}, {URL: LISTA, FICHA: html}.__getitem__)


class Leitura(unittest.TestCase):
    def test_universo(self):
        modelos = aplicacoes.modelos()
        self.assertEqual(len(modelos), 29)
        for m in modelos:
            eixo = "6x2" if m == "M.BENZ/AXOR 2545S" else "6x4"
            self.assertEqual(s.modelo(m + " " + eixo), m)
        self.assertEqual(s.modelo("Volvo FH Globetrotter 460 6x2"), FH)
        self.assertEqual(
            s.modelo("VW Meteor 29-520 6x4"), "VW TRUCK E BUS/METEOR 29.520"
        )
        self.assertEqual(s.modelo("Mercedes Benz Axor 3344 S 6x4"), "M.BENZ/AXOR 3344S")
        for titulo in (
            "VW 29.520",
            "DAF FTS 480",
            "DAF CF 480",
            "MB Axor 3344 6x4",
            "MB Axor 3344 S 6x2",
            "MB Axor 2545 S 6x4",
            "Scania RN450",
            "DAF XF 530 ou 480",
            "Volvo FH 460 e Volvo FH 540",
            "Volvo FMX 540",
        ):
            self.assertIsNone(s.modelo(titulo), titulo)

    def test_via_dupla_ignora_rodape_comercial_e_dados_inconsistentes(self):
        v = visita()
        self.assertEqual(v.cartoes, 1)
        r = v.itens[0]
        self.assertEqual(
            (
                r["uf"],
                r["km"],
                r["tracao"],
                r["ano_informado"],
                r["tipo_ano"],
                r["exibido_centavos"],
            ),
            ("NI", 340123, "6x2", 2023, "modelo", 34500000),
        )
        self.assertNotIn(
            "minério", s.descricao(dict(r, fonte="viadupla"), pagina(HTML))
        )
        self.assertIsNone(visita(HTML.replace("Revisado", "350.000 km")).itens[0]["km"])
        self.assertIsNone(visita(HTML.replace("340.123", "340.12")).itens[0]["km"])
        self.assertEqual(
            visita(HTML.replace("Revisado", "Vendido")).triagem[0][2], "inativa"
        )
        for html in (
            HTML.replace("XF 480", "XF 530"),
            HTML.replace(FICHA, FICHA + "1"),
            HTML.replace("2022/2023", "2020/2023"),
        ):
            self.assertEqual(visita(html).triagem[0][2], "divergente")
        self.assertIsNone(s.preco("Entrada R$ 15.000"))
        self.assertIsNone(s.preco("R$ 120 mil em 12 parcelas"))

    def test_dgranel_exige_familia_no_detalhe_e_usa_preco_vigente(self):
        url = s.FONTES["dgranel"].url.replace("estoque/", "produto/daf-fts-480/")
        cartao = f'<div class="e-loop-item"><h2>DAF FTS 480</h2><a href="{url}">Ver</a></div>'
        html = f"""<link rel="canonical" href="{url}"><div class="product instock">
        <h1 class="product_title">DAF FTS 480 6x2</h1>
        <div class="woocommerce-product-details__short-description"><table>
        <tr><td>Marca</td><td>DAF</td></tr><tr><td>Modelo</td><td>DAF XF FTS 480 6x2</td></tr>
        <tr><td>Ano</td><td>2022</td></tr><tr><td>Filial</td><td>Loja/MG</td></tr>
        </table></div><p class="price"><del><bdi>R$ 400.000</bdi></del><ins><bdi>R$ 380.000</bdi></ins></p></div>"""

        def ler(ficha):
            return d.pesquisar(
                "dgranel", DIA, {XF}, lambda u: ficha if u == url else cartao
            )

        r = ler(html).itens[0]
        self.assertEqual(
            (r["tipo_ano"], r["uf"], r["exibido_centavos"]),
            ("informado", "NI", 38000000),
        )
        self.assertEqual(
            ler(html.replace("XF FTS", "CF FTS")).triagem[0][2], "divergente"
        )
        self.assertEqual(
            ler(html.replace("instock", "outofstock")).triagem[0][2], "inativa"
        )

    def test_lenarge_canonica_e_mil(self):
        links = s.cartoes(
            "lenarge",
            pagina(
                '<section><h3>DAF XF480</h3><a href="/DAFXF480">Ver detalhes</a></section>'
            ),
        )
        url = links["dafxf480"][0]
        html = f'<link rel="canonical" href="{url}"><h1>Cavalo</h1><h1>DAF XF480 6x2</h1><h2>Valor: R$ 350 mil</h2><h2>Ano: 2022</h2>'
        _, r, _ = s.ficha("lenarge", url, "dafxf480", XF, pagina(html), DIA)
        self.assertEqual(
            (r["exibido_centavos"], r["km"], r["uf"]), (35000000, None, "NI")
        )

    def test_klog_confronta_marca_e_ignora_sugestoes(self):
        url = s.FONTES["klog"].url + "carros/cavalo/"

        def campo(t):
            return f'<div class="jet-listing-dynamic-field__content">{t}</div>'

        html = f'<link rel="canonical" href="{url}"><div class="elementor-location-single">'
        html += "".join(
            map(
                campo,
                (
                    "Volvo FH 460 6x2",
                    "Marca: Volvo",
                    "Modelo: Volvo FH 460",
                    "Ano: 2023",
                    "Localização: Chapecó-SC",
                    "KM: 308.00",
                    "Descrição: Revisado",
                    "R$ 470.000,00",
                ),
            )
        )
        html += (
            '<div class="jet-listing-grid__item">'
            + campo("R$ 50.000")
            + campo("Descrição: ex-mineração")
            + "</div></div>"
        )
        _, r, t = s.ficha("klog", url, "cavalo", FH, pagina(html), DIA)
        self.assertEqual(
            (r["uf"], r["km"], r["exibido_centavos"], t),
            ("SC", None, 47000000, "Revisado"),
        )
        with self.assertRaises(ValueError):
            s.ficha(
                "klog",
                url,
                "cavalo",
                FH,
                pagina(html.replace("Marca: Volvo", "Marca: Scania")),
                DIA,
            )

    def test_transmaria_mantem_historia_separada(self):
        url = "https://transmaria.com.br/seminovos/volvo-fh/"
        html = f"""<link rel="canonical" href="{url}"><h1>Volvo FH 460 6×2</h1>
            <meta property="article:modified_time" content="2021-05-24T22:00:00">
            <div class="entry-content"><div class="et-box-content"><h5>Ano Modelo: 2013</h5></div></div>"""

        def ler(data):
            return s.ficha(
                "transmaria",
                url,
                "volvo-fh",
                FH,
                pagina(html.replace("2021-05-24", data)),
                DIA,
            )

        self.assertEqual(ler("2021-05-24"), ("historica", None, None))
        self.assertEqual(ler(DIA)[1]["tracao"], "6x2")

    def test_lista_nao_autoriza_url_ou_codigo_livre(self):
        for caminho in (
            "//outra.invalid/vehicle/a",
            "/vehicle/a?x=1",
            "/vehicle/a#x",
            "/vehicle/ab%2Fcd",
        ):
            with self.assertRaises(ValueError):
                s.cartoes(
                    "viadupla", pagina(LISTA.replace("/vehicle/abc-321", caminho))
                )
        with self.assertRaises(ValueError):
            descricoes.validar_url(
                {"fonte": "viadupla", "codigo": "troca", "url": FICHA}
            )
        with self.assertRaises(ValueError):
            s.cartoes("viadupla", pagina("<html></html>"))

    def test_coleta_isola_falhas_e_respeita_bloqueios(self):
        def ler(url):
            if url == URL:
                raise HTTPError(url, 429, "", {}, None)
            if url == s.FONTES["klog"].url:
                raise TimeoutError
            raise AssertionError("Repetiu uma visita")

        feitas = [(f, d.BUSCA, None) for f in ["dgranel", "transmaria", "lenarge"]]
        visitas = d.coletar(DIA, feitas, ler)
        self.assertEqual([v.erro for v in visitas], ["AcessoRestrito", "TimeoutError"])
        feitas.extend((v.fonte, d.BUSCA, v.erro) for v in visitas)
        self.assertEqual([v.fonte for v in d.coletar(DIA, feitas, ler)], ["klog"])


class Importacao(unittest.TestCase):
    def test_idempotencia_e_classificacao_com_ficha_em_memoria(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = historico.conectar(Path(tmp.name) / "base.db")
        self.addCleanup(db.close)
        v = visita()
        base = {"fonte": "maquinas", "modelo": XF, "busca": "1", "segmento": "Pesado"}
        r = dict(
            v.itens[0],
            codigo="123",
            uf="SP",
            km=123456,
            url="https://www.maquinasdeconstrucao.com.br/veiculo/sp/123",
        )
        top20.registrar(db, DIA, base, 1, [r])
        self.assertEqual(d.salvar(db, DIA, [v]), {"viadupla": 1})
        self.assertEqual(d.salvar(db, DIA, [v]), {})
        self.assertEqual(
            d.coletar(
                DIA,
                regional.anteriores(db, DIA)
                + [(f, d.BUSCA, None) for f in s.FONTES if f != "viadupla"],
            ),
            [],
        )
        row = db.execute(
            "SELECT vinculo,situacao_uso,aplicacao,preco_anunciado_brl FROM amostra_vinculos WHERE fonte='viadupla'"
        ).fetchone()
        self.assertEqual(row, ("frota", "sem_evidencia", "", None))
        self.assertEqual(
            db.execute("SELECT motivo FROM triagem_setorial").fetchall(),
            [("incluida",)],
        )
        self.assertEqual(
            len(list(csv.DictReader(io.StringIO(d.relatorio(db, DIA))))), 1
        )
        self.assertNotIn("Revisado", "".join(db.iterdump()))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        outra = "2026-12-23"
        top20.registrar(db, outra, base, 1, [dict(r, km=v.itens[0]["km"])])
        self.assertEqual(d.salvar(db, outra, [v]), {"viadupla": 0})
        self.assertEqual(
            next(iter(csv.DictReader(io.StringIO(d.relatorio(db, outra)))))[
                "repetidas"
            ],
            "1",
        )

    def test_declaracao_da_transportadora_exige_perfil_conferido(self):
        for f in ["klog", "lenarge", "transmaria"]:
            e = empresas.FONTES[f]
            self.assertEqual(empresas.consultar(f, DIA, lambda u, e=e: e.trecho)[-1], 0)
            self.assertEqual(
                empresas.consultar(f, DIA, lambda u, e=e: e.trecho + " " + e.frota)[-1],
                1,
            )
        self.assertEqual(empresas.FONTES["dgranel"].frota, "")
