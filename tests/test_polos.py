import csv
import io
import unittest
from collections import Counter
from pathlib import Path

from openpesados import compradores, historico, lotes, polos, servidor


class Polos(unittest.TestCase):
    def test_serie(self):
        linhas = list(
            csv.DictReader(io.StringIO(servidor.relatorio(None, "frota_polos")))
        )
        self.assertEqual(len(linhas), 21)
        totais = Counter()
        saldos = {}
        for r in linhas:
            polo = r["modelo"], r["uf"], r["municipio"]
            self.assertIn(polo, polos.POLOS)
            n = int(r["frota"])
            totais[r["mes"]] += n
            self.assertEqual(
                r["saldo_desde_edicao_anterior"],
                str(n - saldos[polo]) if polo in saldos else "",
            )
            saldos[polo] = n
        self.assertEqual(totais, {"2024-12": 443, "2025-12": 806, "2026-10": 1052})
        self.assertEqual(
            sum(
                int(x["fabricados_2025"]) + int(x["fabricados_2026"])
                for x in linhas
                if x["mes"] == "2026-10"
            ),
            501,
        )
        with self.assertRaises(ValueError):
            polos.resumir({})
        with self.assertRaises(ValueError):
            servidor.relatorio(None, "canais_polos", "2026-12-22")

    def test_canais(self):
        self.assertEqual(
            {(r["modelo_procurado"], r["uf"], r["municipio"]) for r in lotes.polos()},
            set(polos.POLOS),
        )
        for r in lotes.polos():
            self.assertIn(r["organizacao"], lotes.empresas())
            if r["canal_direto"]:
                self.assertEqual(
                    compradores.CANAIS[r["canal_direto"]].empresa, r["organizacao"]
                )
        self.assertNotIn(
            "Usina Vale do Verdão", {r["organizacao"] for r in lotes.registros()}
        )

    def test_agromen_e_cartoes_distintos(self):
        html = """Leilão de caminhões
        <a class="card-lote-leilao" href="/lote/10">Agromen, colhedora</a>
        <a class="card-lote-leilao" href="/lote/20">Caminhão Axor 3344 S, R$ 250.000</a>"""

        def ler(h):
            return compradores.pesquisar("judiciais_caminhoes", lambda _: h)

        (item,) = ler(html).values()
        self.assertEqual(item.sinal, "outro")
        self.assertEqual(ler(html), ler(html.replace("250", "255")))
        (item,) = ler(html.replace("Caminhão", "Caminhão da Agromen")).values()
        self.assertEqual(item.modelo, "Usina Vale do Verdão")
        self.assertEqual(item.sinal, "possivel_desmobilizacao")

    def test_vitrine(self):
        html = (
            """Transpanorama Seminovos <a href="/">Home</a><div class="js-item-product">
        <a href="/produtos/caminhao/"><span class="js-item-name">Scania R560</span></a>
        <span class="js-stock-label">Esgotado</span></div>"""
            + "texto " * 38
        )

        def ler(h):
            return compradores.pesquisar("transpanorama", lambda _: h)

        self.assertFalse(ler(html))
        self.assertTrue(ler(html.replace("Esgotado", "")))
        self.assertFalse(ler(html.replace("Esgotado", "").replace("R560", "G560")))
        with self.assertRaises(ValueError):
            ler(html.replace("js-item-product", "removido"))

    def test_axor_estoque(self):
        html = """Vamos Seminovos<div class="est-grid"><article class="est-card"
        data-id="12345678-abcd-abcd-abcd-123456789abc" data-categoria="Cavalos mecânicos"
        data-marca="Mercedes-Benz" data-modelo="Axor" data-ano="2021" data-km="100000"
        data-preco="300000" data-tipo="Seminovo">
        <div class="est-tt"><a href="/seminovo/exemplo-2">Mercedes-Benz Axor</a></div>
        <div class="est-ver">Axor 3344 S (6X4)</div><div class="est-loc">Parauapebas (PA)</div>
        <span class="i-ano">2021/2021</span><span class="i-km">100.000 km</span>
        <div class="est-preco">R$ 300.000</div><a class="est-cta" href="/seminovo/exemplo-2"></a>
        </article></div>"""

        def ler(h):
            return compradores.pesquisar("vamos_parauapebas", lambda _: h)

        (item,) = ler(html).values()
        self.assertEqual((item.ano, item.km, item.centavos), (2021, 100000, 30000000))
        for termo, subst in (
            ("3344 S", "3344 K"),
            ("3344 S", "3344"),
            ("6X4", "6X2"),
            ("Parauapebas", "Marabá"),
        ):
            self.assertFalse(ler(html.replace(termo, subst)))
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        visitas = [("vamos_parauapebas", ler(html), None)]
        compradores.salvar(db, "2026-12-22", visitas)
        self.assertFalse(compradores.salvar(db, "2026-12-22", visitas))
        self.assertFalse(db.execute("select * from ofertas_regionais").fetchall())
