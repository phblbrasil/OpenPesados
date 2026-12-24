import csv
import hashlib
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from bs4 import BeautifulSoup

from openpesados import ofertas_friobom as o
from openpesados import saidas_friobom as s


def pagina(html):
    return BeautifulSoup(html, "html.parser")


REGISTRO = "VW/24.260 CRM 6X2"
ALVO = "VW TRUCK E BUS/24.260"
QUEDA = {
    "municipio": "BACABAL",
    "registro": REGISTRO,
    "modelo": ALVO,
    "fabricacao": 2021,
}


class Saidas(unittest.TestCase):
    def test_recorte_confere_arquivo_ano_e_municipio(self):
        with TemporaryDirectory() as tmp:
            arq = Path(tmp) / "mes.zip"
            cab = "UF;Município;Marca Modelo;Ano Fabricação Veículo CRV;Qtd. Veículos\n"
            with ZipFile(arq, "w") as z:
                z.writestr(
                    "frota.csv",
                    cab
                    + "".join(
                        f"MARANHAO;{c};{REGISTRO};{ano}; 2.0\r\n"
                        for c in (*s.CIDADES, "BACABAL DO SUL")
                        for ano in ("2021", "2025", "Sem Informação")
                    ),
                )
            with self.assertRaises(ValueError):
                s.extrair(arq, "errado", s.catalogo())
            dados = s.extrair(
                arq, hashlib.sha256(arq.read_bytes()).hexdigest(), s.catalogo()
            )
            self.assertCountEqual(dados, [(c, REGISTRO, 2021, 2) for c in s.CIDADES])

    def test_queda_liquida_sem_somar_recuos_nem_compensar_outra_cidade(self):
        serie = {}
        for i, n in enumerate([17, 14, 15, 6, 6, 17]):
            mes = ("2025-09", "2025-10", "2025-11", "2025-12", "2026-01", "2026-02")[i]
            serie[mes] = Counter(
                {("BACABAL", REGISTRO, 2021): n, ("SAO LUIS", REGISTRO, 2021): i}
            )
        (r,) = s.comparar(serie, s.catalogo())
        self.assertEqual(
            (r["saldo_jan26_menos_set25"], r["saldo_sao_luis"], r["2026-02"]),
            (-11, 4, 17),
        )
        del serie["2025-11"]
        with self.assertRaises(ValueError):
            list(s.comparar(serie, s.catalogo()))

    def test_retrato_publicado(self):
        with Path("dados/variacoes_friobom.csv").open(encoding="utf-8") as f:
            linhas = list(csv.DictReader(f))
        self.assertEqual(
            len({(r["municipio"], r["registro"], r["fabricacao"]) for r in linhas}),
            len(linhas),
        )
        self.assertEqual({r["municipio"] for r in linhas}, set(s.CIDADES))
        for r in linhas:
            self.assertLess(int(r["fabricacao"]), 2025)
            saldo = int(r["2026-01"]) - int(r["2025-09"])
            self.assertLess(saldo, 0)
            self.assertEqual(saldo, int(r["saldo_jan26_menos_set25"]))
        self.assertIn(
            (REGISTRO, "BACABAL", "2021", "17", "6"),
            [
                (
                    r["registro"],
                    r["municipio"],
                    r["fabricacao"],
                    r["2025-09"],
                    r["2026-01"],
                )
                for r in linhas
            ],
        )

    def test_identificacao(self):
        for titulo in ["VW 24260", "Constellation 24-260 6x2", "24.260 Volkswagen"]:
            self.assertEqual(o.modelo(titulo), ALVO)
        for titulo in [
            "ônibus VW 17.190",
            "R$ 24.260",
            "VW 24.260 e VW 24.280",
            "sucata VW 24260",
        ]:
            self.assertFalse(o.modelo(titulo))
        self.assertTrue(o.modelo("Scania R 540"))
        self.assertTrue(o.modelo("Volvo FH 540"))
        self.assertTrue(o.modelo("Atego 1719"))
        self.assertIsNone(o.oferta("olx", "u", "BACABAL", "VW 24260", "2025"))

    def test_cruzamento(self):
        r = o.oferta(
            "eu", "u", "BACABAL", "VW 24.260 6x2", "2021", "fabricacao", "2025-11-25"
        )
        self.assertEqual(o.cruzar(r, [QUEDA])["sinal"], "coincidencia_municipal")
        for diff in (
            {"municipio": "IMPERATRIZ"},
            {"versao": "6x4"},
            {"fabricacao_ou_ano": "2022"},
        ):
            self.assertEqual(o.cruzar(r | diff, [QUEDA])["sinal"], "sem_par")
        self.assertEqual(
            o.cruzar(dict(r, evento="2026-03-01"), [QUEDA])["sinal"], "fora_da_janela"
        )
        self.assertEqual(
            o.cruzar(dict(r, evento="", tipo_ano="informado"), [QUEDA])["sinal"],
            "conferir_ano",
        )

    def test_leilo_local_do_bem_e_vendedor(self):
        html = """<h1>Volkswagen 24.260 6x2</h1>
        <p class="cabecalho-leilao-x__meta">25/11/2025</p>
        <div class="informacoes-lote-x__item">Ano 2021/2022</div>
        <div class="informacoes-lote-x__section">Descrição LOCAL - BACABAL-MA</div>
        <div class="informacoes-lote-x__vendedor"><strong>Outra empresa</strong></div>
        <span>Friobom Distribuidora, São Luís/MA</span>"""
        r = o.lote("u", pagina(html))
        self.assertEqual(
            (r["municipio"], r["fabricacao_ou_ano"], r["evento"]),
            ("BACABAL", "2021", "2025-11-25"),
        )
        self.assertEqual(o.cruzar(r, [QUEDA])["sinal"], "outro_vendedor")
        citado = o.lote(
            "u", pagina(html.replace("Outra empresa", "Friobom Transportes"))
        )
        self.assertEqual(o.cruzar(citado, [QUEDA])["sinal"], "revisar_mencao")
        self.assertIn("B & M", citado["origem"])

    def test_olx_separa_regiao_e_municipio_e_isola_falha(self):
        def ler(url):
            if url != o.OLX:
                raise PermissionError()
            return "".join(
                f"""<section class="olx-adcard">
            <a href="https://ma.olx.com.br/regiao-de-imperatriz-e-caxias/autos-e-pecas/caminhoes/vw-1547339006"><h2>24 250 costellatio</h2></a>
            <p class="olx-adcard__location">{c}, Centro</p>
            <div aria-label="Ano 2008">2008</div></section>"""
                for c in ("Imperatriz", "Buriti Bravo")
            )

        (r,), estado = o.coletar(ler)
        self.assertEqual(r["municipio"], "IMPERATRIZ")
        self.assertEqual(estado["olx"], {"cartoes": 2, "erro": ""})
        self.assertEqual(estado["eu_ma"]["erro"], "PermissionError")

    def test_popagro_e_eu(self):
        pop = pagina("""<title>Caminhões em São Luís - MA</title>1 produto encontrados
        <a href="/loja/caminhoes/detalhe/vw/1"><h2>VW 24.260 ano 2021</h2><span>São Luís / MA</span></a>""")
        (r,) = o.pop(lambda _: pop, "SAO LUIS")
        self.assertEqual(r["tipo_ano"], "informado")
        eu = pagina("""<h1>Leilões no Maranhão</h1>EU Leilão reúne 1 lote de caminhão
        <a href="/lote/12-vw"><h3>VW 24.260 6x2</h3><span>São Luís / MA · 2021/2022</span></a>""")
        (r,) = o.eu(lambda _: eu)
        self.assertEqual((r["municipio"], r["fabricacao_ou_ano"]), ("SAO LUIS", "2021"))

    def test_historico_idempotente(self):
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            r = o.oferta("olx", "u", "BACABAL", "VW 24.260", "2021")
            o.historico(pasta, [r, r], "2026-01-01", [])
            o.historico(pasta, [r], "2026-01-02", [QUEDA])
            (linha,) = o.historico(pasta, [], "2026-01-03", [QUEDA])
            self.assertEqual(
                (
                    linha["primeira_observacao"],
                    linha["ultima_observacao"],
                    linha["sinal"],
                ),
                ("2026-01-01", "2026-01-02", "conferir_ano"),
            )
