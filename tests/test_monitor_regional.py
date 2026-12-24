import csv
import io
import unittest
from collections import Counter
from pathlib import Path

from openpesados import compradores, historico, lotes, servidor
from openpesados.ranking import EXPANSAO


def ler(relatorio):
    return list(csv.DictReader(io.StringIO(relatorio)))


class MonitorRegional(unittest.TestCase):
    def test_separacao(self):
        pistas = ler(servidor.relatorio(None, "monitor_regional"))
        mapa = ler(lotes.mapa())
        lacunas = {x["modelo"] for x in mapa if not x["total_mapeado"]}
        self.assertEqual(len(lacunas), 15)
        self.assertEqual(lacunas, {x["modelo"] for x in pistas} | set(EXPANSAO))
        self.assertEqual(sum(int(x["total_mapeado"] or 0) for x in mapa), 1166)
        for r in pistas:
            self.assertTrue(r["fonte"].startswith("https://"))
            self.assertIn(r["organizacao"], lotes.empresas())
            if r["canal_direto"]:
                self.assertEqual(
                    compradores.CANAIS[r["canal_direto"]].empresa, r["organizacao"]
                )
        with self.assertRaises(ValueError):
            servidor.relatorio(None, "monitor_regional", "2026-12-22")

    def test_regioes_conferem_com_mercado(self):
        dados = ler(servidor.relatorio(None, "prioridades_regionais"))
        frota = Counter()
        with Path("dados/frota_mercado.csv").open(encoding="utf-8") as arq:
            for r in csv.DictReader(arq):
                chave = r["modelo"], r["regiao"]
                frota[chave] += int(r["frota"])
                frota[chave + (r["ano_fabricacao"],)] += int(r["frota"])
        self.assertEqual(
            {(r["modelo"], r["regiao"]) for r in dados},
            {
                (m, g)
                for m in lotes.alvos()
                for g in ("Norte", "Nordeste", "Centro-Oeste")
            },
        )
        self.assertEqual(len(dados), 27)
        for r in dados:
            chave = r["modelo"], r["regiao"]
            self.assertEqual(int(r["frota"]), frota[chave])
            for ano in ("2025", "2026"):
                self.assertEqual(int(r["fabricados_" + ano]), frota[chave + (ano,)])

    def test_lotes_separados_e_entrega(self):
        leiloes = """Lance Leilões <div class="lote">Imóvel da Canadá Transportes</div>
        <div class="lote">Caminhão Volvo VM360</div>
        <div class="lote">Caminhões da Risa S.A.</div>
        <div class="lote">VW Meteor 29.530</div>"""
        entregas = """Satisfação Rodomano
        <div class="box-destaque">Safra Verde Transportes</div>
        <div class="box-destaque">Pessoa física VW 29.520</div>
        <div class="box-destaque">Obrigado BOM Transportes e Logística, VW 29.520 Meteor</div>"""
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        visitas = [
            (fonte, compradores.pesquisar(fonte, lambda _, html=html: html), None)
            for fonte, html in (("lance_leiloes", leiloes), ("rodomano", entregas))
        ]
        compradores.salvar(db, "2026-12-22", visitas)
        self.assertEqual(compradores.salvar(db, "2026-12-22", visitas), {})
        resultado = ler(compradores.relatorio(db, todos=True))
        self.assertEqual(len(resultado), 3)
        self.assertEqual(
            {(x["empresa"], x["modelo"], x["sinal"]) for x in resultado},
            {
                (
                    "BOM Transportes e Logística",
                    "VW TRUCK E BUS/METEOR 29.520",
                    "revisar_entrega",
                ),
                ("GEES S/A", "", "possivel_desmobilizacao"),
                (lotes.NACIONAL, "VOLVO/VM 360", "revisar_lote_sem_vinculo"),
            },
        )
        self.assertFalse(db.execute("select * from ofertas_regionais").fetchall())
        self.assertNotIn("Pessoa física", str(resultado))

    def test_avisos(self):
        def buscar(canal, corpo):
            html = " ".join(
                [
                    lotes.INSTITUCIONAIS[canal][2],
                    '<a href="/">Início</a>',
                    "conteúdo " * 30,
                    corpo,
                ]
            )
            return compradores.pesquisar(canal, lambda _, html=html: html)

        self.assertFalse(
            buscar("rodojunior", "Direto da nossa frota. Nenhum veículo à venda")
        )
        self.assertTrue(buscar("rodojunior", "Direto da nossa frota. Scania 560 R 6x4"))
        evento = '<a href="/lote">Leilão de vendas até 12/11/2020</a>'
        self.assertFalse(buscar("amaggi", evento))
        self.assertTrue(buscar("amaggi", evento.replace("2020", "2099")))
        with self.assertRaises(ValueError):
            buscar("costa_rica", "Leilão de veículos")
        self.assertFalse(
            buscar("aracati", 'Leilão <article class="card__article">Obras</article>')
        )
        self.assertTrue(
            buscar("costa_rica", '<div class="ed_edital">Leilão de veículos</div>')
        )
