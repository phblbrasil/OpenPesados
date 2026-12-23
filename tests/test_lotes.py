import csv
import io
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from openpesados import compradores, historico, lotes, servidor


def linhas(s):
    return list(csv.DictReader(io.StringIO(s)))


class Mapa(unittest.TestCase):
    def test_cadastro(self):
        registros = lotes.registros()
        self.assertEqual(len(lotes.padroes()), 23)
        self.assertEqual(
            ({v.empresa for v in compradores.CANAIS.values()} - {lotes.NACIONAL})
            | {
                r["organizacao"]
                for r in lotes.regionais() + lotes.polos()
                if not r["canal_direto"]
            },
            lotes.empresas().keys(),
        )
        unicos = set()
        for r in registros:
            self.assertIn(r["modelo"], lotes.padroes())
            self.assertIn(r["ano_referencia"], ("2025", "2026"))
            self.assertIn(date.fromisoformat(r["publicado_em"]).year, (2025, 2026))
            self.assertTrue(r["fonte"].startswith("https://"))
            self.assertIn(r["tipo"], ("empresa", "publico", "operador", "misto"))
            if r["tipo"] == "misto":
                self.assertFalse(r["unidades"])
            else:
                self.assertGreaterEqual(int(r["unidades"]), 10)
            chave = r["modelo"], r["organizacao"], r["fonte"]
            self.assertNotIn(chave, unicos)
            unicos.add(chave)
        with Path("dados/compradores_axor.csv").open(encoding="utf-8") as arq:
            self.assertEqual(
                {
                    (r["empresa"], r["unidades_lote"], r["publicacao"])
                    for r in csv.DictReader(arq)
                },
                {
                    (r["organizacao"], r["unidades"], r["publicado_em"])
                    for r in registros
                    if r["modelo"] == "M.BENZ/AXOR 2545S"
                },
            )

    def test_mapa_separa_operador_e_lote_misto(self):
        mapa = {
            r["modelo"]: r for r in linhas(servidor.relatorio(None, "mapa_compradores"))
        }
        self.assertEqual(mapa.keys(), lotes.padroes().keys())
        vw = mapa["VW TRUCK E BUS/26.260"]
        self.assertIn("operador", vw["outros_vinculos"])
        self.assertIn("misto", vw["outros_vinculos"])
        self.assertEqual(vw["total_mapeado"], "38")
        self.assertEqual(mapa["M.BENZ/ACCELO 1117"]["unidades_2025"], "10")
        self.assertEqual(mapa["M.BENZ/AXOR 2545S"]["total_mapeado"], "291")
        self.assertEqual(mapa["VOLVO/VM 360"]["total_mapeado"], "")
        self.assertEqual(
            linhas(servidor.relatorio(None, "compras_frotas")), list(lotes.registros())
        )

    def test_vinte_e_tres_grafias(self):
        for modelo, padrao in lotes.padroes().items():
            nome = modelo.split("/")[1]
            if modelo.startswith("VW"):
                nome = "VW " + nome
            self.assertRegex(lotes.normalizar(nome), padrao)
        for v in (
            "scania g 460",
            "meteor 29 530",
            "volvo vm",
            "axor 2544",
            "delivery 11 170",
        ):
            self.assertFalse(any(p.search(v) for p in lotes.padroes().values()))

    def test_leilao_exige_mesmo_lote(self):
        html = """JE Leilões<div class="leilao-item-ajax">Imóvel da Braspress</div>
        <div class="leilao-item-ajax">Caminhão Volvo FH 460 de outra empresa</div>"""
        buscar = lambda s: compradores.pesquisar("je_leiloes", lambda _: s)
        self.assertFalse(buscar(html))
        html += '<div class="leilao-item-ajax">Caminhões da Reiterlog</div>'
        (sinal,) = buscar(html).values()
        self.assertEqual(sinal.modelo, "Reiter Log")
        self.assertEqual(sinal.sinal, "possivel_desmobilizacao")
        with self.assertRaises(ValueError):
            buscar("JE Leilões")

    def test_noticia_e_estoque_nao_se_misturam(self):
        rss = """<?xml version="1.0"?><rss><channel><title>Transporta Brasil</title>
         <item><title>Transportadora compra 12 caminhões VM 290</title>
         <link>https://www.transportabrasil.com.br/2026/12/novo-lote/</link></item>
         <item><title>Leilão de caminhões da Braspress</title>
         <link>https://fora.example/2026/12/leilao/</link></item></channel></rss>"""
        fonte = "transporta_brasil"
        itens = compradores.pesquisar(fonte, lambda _: rss)
        self.assertEqual(len(itens), 2)
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        compradores.salvar(db, "2026-12-21", [(fonte, itens, None)])
        self.assertEqual(linhas(compradores.relatorio(db)), [])
        compras, evento = sorted(
            linhas(compradores.relatorio(db, todos=True)),
            key=lambda x: x["modelo"],
            reverse=True,
        )
        self.assertEqual(compras["sinal"], "revisar_noticia_de_compra")
        self.assertTrue(compras["pagina"].endswith("/novo-lote/"))
        self.assertEqual(evento["empresa"], "Braspress")
        self.assertEqual(evento["pagina"], compradores.CANAIS[fonte].url)
        self.assertFalse(db.execute("SELECT * FROM ofertas_regionais").fetchall())

    def test_galeria_e_restricao(self):
        html = """Procedentes da própria frota Joanini <div id="gal"><div class="cc">
        <div class="cb">Disponível</div><img class="main-img" src="https://joaniniseminovos.com.br/foto.webp">
        <div class="cnome">Volvo FH 500 6x2</div><div class="csp">Ano 2020 KM 584.000</div></div></div>"""
        (item,) = compradores.pesquisar("joanini", lambda _: html).values()
        self.assertEqual((item.modelo, item.km), ("VOLVO/FH 500", 584000))
        self.assertEqual(
            compradores.pesquisar(
                "joanini", lambda _: html.replace("Disponível", "Vendido")
            ),
            {},
        )
        self.assertNotIn(
            "hungaro", compradores.pendentes([("maquinas", "outra", "AcessoRestrito")])
        )
        with (
            patch.object(
                compradores.maquinas,
                "dados",
                return_value={"loja": {"nomLogo": "Seminovos Hungaro", "id": 0}},
            ),
            self.assertRaises(ValueError),
        ):
            compradores.hungaro(lambda _: None)
