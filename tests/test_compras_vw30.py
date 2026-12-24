import csv
import io
import unittest
from pathlib import Path
from unittest.mock import Mock

from openpesados import compradores as c
from openpesados import compras_vw30 as v
from openpesados import historico, lacunas, lotes, redes
from openpesados.aplicacoes import modelos


class ComprasVW30(unittest.TestCase):
    def test_pistas_fora_das_compras(self):
        pistas = [r for r in lotes.regionais() if r["modelo"] == redes.VW_30]
        self.assertEqual(len({x["organizacao"] for x in pistas}), 16)
        self.assertEqual(set(v.UFS), {x["base_ou_operacao"] for x in pistas})
        refs = [r for r in lacunas.referencias(modelos()) if r["modelo"] == redes.VW_30]
        self.assertTrue(refs)
        self.assertFalse(any(r["compra"] or r["lote"] for r in refs))
        (rio,) = [r for r in refs if r["organizacao"] == "Grupo Rio Branco"]
        self.assertFalse(rio["codigo"])
        self.assertEqual(len(v.CANAIS), 26)

    def test_setores_e_municipios(self):
        pistas = {
            r["organizacao"]: r
            for r in lotes.regionais()
            if r["modelo"] == redes.VW_30 and r["segmento"]
        }
        self.assertEqual(
            {r["segmento"] for r in pistas.values()},
            {"alimentos", "frigorificado", "combustiveis"},
        )
        refs = [
            r
            for r in lacunas.referencias(modelos())
            if r["modelo"] == redes.VW_30 and r["organizacao"] in pistas
        ]
        for codigo, n in (("2921005", 2), ("2611606", 5), ("2101202", 3)):
            local = [r for r in refs if r["codigo"] == codigo]
            self.assertEqual(len(local), n)
            self.assertTrue(
                all(
                    r["relacao"] and r["fonte_local"] and not r["compra"] for r in local
                )
            )
        self.assertEqual(
            pistas["TMC Distribuidora de Alimentos"]["situacao"], "atendimento"
        )
        for canal, (empresa, _) in v.SETORIAIS.items():
            self.assertIn(empresa, pistas)
            self.assertEqual(c.CANAIS[canal].empresa, empresa)

    def test_distribuidor_apenas_no_cartao_de_mata(self):
        html = """<title>Onde comprar Friato em Mata de São João</title>
        <article class="ocx-contact"><p class="ocx-contact__name">TMC Distribuidora de Alimentos</p>
        Atende Mata de São João</article>
        <article class="ocx-contact">Outro distribuidor vende frota de VW 30.320</article>"""
        self.assertFalse(c.pesquisar("tmc_friato", lambda _: html))
        for trecho in ("TMC", "Atende Mata de São João"):
            with self.assertRaises(ValueError):
                c.pesquisar("tmc_friato", lambda _, t=trecho: html.replace(t, "Outra"))

    def test_setorial_separa_produtos_noticias_e_seminovos(self):
        html = (
            """<title>Medeiros Distribuidora</title>
        <a href="/venda-direta">Venda direta de congelados</a>
        <a href="/seminovos">Caminhões seminovos</a>
        <p>Distribuidora recebe VW 30.320 8x2</p>
        <p>Distribuidora recebe VW 31.320</p>"""
            + "Alimentos " * 35
        )
        ler = Mock(return_value=html)
        itens = c.pesquisar("medeiros_ma", ler)
        self.assertEqual(
            {(x.modelo, x.sinal, x.centavos) for x in itens.values()},
            {(redes.VW_30, "outro", None), (v.REVISAR, v.SINAL, None)},
        )
        ler.assert_called_once()
        with self.assertRaises(ValueError):
            c.pesquisar("petronac_pe", ler)

    def test_noticia_e_lote_nacionais_com_identidade(self):
        rss = """<rss><channel><title>Transporta Brasil</title>
          <item><title>Distribuidora Medeiros recebe VW 30.320</title></item>
          <item><title>Empresa compra VW 30320</title><description>Leia também sobre a Petronac</description></item>
          <item><title>Deolog Transportes e Petronac anunciam compra de VW 30-320</title></item>
        </channel></rss>"""
        html = """JE Leilões<div class="leilao-item-ajax">Hiper Mata Gás VW TRUCK E BUS/30.320</div>
        <div class="leilao-item-ajax">G Lacerda e Cia Ltda VW 30.320 e VW 31.320</div>"""
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        visitas = [
            (f, c.pesquisar(f, lambda _, s=s: s), None)
            for f, s in (("transporta_brasil", rss), ("je_leiloes", html))
        ]
        c.salvar(db, "2026-12-24", visitas)
        linhas = list(csv.DictReader(io.StringIO(c.relatorio(db, todos=True))))
        pares = [
            (r["empresa"], r["sinal"]) for r in linhas if r["modelo"] == redes.VW_30
        ]
        self.assertCountEqual(
            pares,
            [
                ("Medeiros Distribuidora", "revisar_noticia_de_compra"),
                ("Hiper Mata Gás", "revisar_lote_empresa"),
                (lotes.NACIONAL, "revisar_noticia_de_compra"),
                (lotes.NACIONAL, "revisar_noticia_de_compra"),
            ],
        )

    def test_conferencia_municipal(self):
        with Path("dados/vw30320_municipios.csv").open(encoding="utf-8") as f:
            linhas = list(csv.DictReader(f))
        for uf in v.UFS:
            grupo = [r for r in linhas if r["uf"] == uf]
            self.assertEqual(len(grupo), len({r["codigo_ibge"] for r in grupo}))
            self.assertEqual(
                sum(int(r["frota_final"]) for r in grupo),
                {"BA": 244, "PE": 119, "MT": 95, "MA": 86}[uf],
            )
            for r in grupo:
                self.assertEqual(
                    int(r["frota_dez_2024"])
                    + int(r["saldo_2025"])
                    + int(r["saldo_2026"]),
                    int(r["frota_final"]),
                )
                self.assertLessEqual(
                    int(r["fabricados_2026"]) + int(r["fabricados_2025"]),
                    int(r["frota_final"]),
                )

    def test_leilao_nao_cruza_frotista_e_modelo_de_cartoes_distintos(self):
        html = """<h1>Leilão de caminhões na Bahia</h1>EU Leilão reúne 4 lotes de caminhões
        <a href="/lote/1">Transbahia Transportes VW 26.320 Candeias / BA</a>
        <a href="/lote/2">Volkswagen Constellation 30320 Salvador / BA</a>
        <a href="/lote/3">Transbahia VW 30.320 Salvador / BA dado-privado</a>
        <a href="/lote/4">Veículo VW 31.320 Salvador / BA</a>"""
        canal = "eu_ba"
        itens = c.pesquisar(canal, lambda _: html)
        self.assertEqual(len(itens), 3)
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        visita = [(canal, itens, None)]
        dia = "2026-12-24"
        self.assertEqual(c.salvar(db, dia, visita), {canal: 3})
        self.assertEqual(c.salvar(db, dia, visita), {})
        rows = list(csv.DictReader(io.StringIO(c.relatorio(db, dia, todos=True))))
        self.assertEqual(
            {(r["empresa"], r["modelo"]) for r in rows},
            {
                ("Transbahia Transportes", v.REVISAR),
                ("Transbahia Transportes", redes.VW_30),
                (lotes.NACIONAL, redes.VW_30),
            },
        )
        self.assertNotIn("dado-privado", "".join(db.iterdump()))
        with self.assertRaises(ValueError):
            c.pesquisar(canal, lambda _: html.replace("4 lotes", "7 lotes"))
        with self.assertRaises(ValueError):
            c.pesquisar(canal, lambda _: html.replace(" / BA", " / MT"))

    def test_paginacao_hbx_e_restricao_por_host(self):
        cab = "<h1>Leilões de caminhões em Mato Grosso</h1>31 lotes abertos agora"
        card = '<a class="lei-seo-lote" href="/edital/1">Volvo</a>'
        url = v.CANAIS["hbx_mt"][1]
        html = cab + card * 30
        with self.assertRaises(ValueError):
            c.pesquisar("hbx_mt", lambda _: html)
        pages = {
            url: html + '<a href="/leiloes-de-caminhoes/mt?pagina=2">Próxima</a>',
            url + "?pagina=2": cab
            + card.replace("Volvo", "Rio Branco Energias VW 30-320"),
        }
        (r,) = c.pesquisar("hbx_mt", pages.__getitem__).values()
        self.assertEqual(r.modelo, redes.VW_30)
        pendentes = c.pendentes([("hbx_mt", "compradores/hbx_mt", "AcessoRestrito")])
        self.assertNotIn("hbx_ma", pendentes)
        self.assertIn("eu_ma", pendentes)

    def test_canal_de_venda_nao_e_oferta(self):
        html = (
            """<title>Transoeste Logística</title><a href="https://www.instagram.com/transoeste_vendas/">Ver modelos</a>"""
            + "Sobre a empresa " * 30
        )
        ler = Mock(return_value=html)
        (r,) = c.pesquisar("transoeste_mt", ler).values()
        self.assertEqual((r.modelo, r.centavos), (v.REVISAR, None))
        ler.assert_called_once_with(v.CANAIS["transoeste_mt"][1])

    def test_noticia_e_mapa_nao_seguem_destinos_externos(self):
        html = """<title>Grupo Rio Branco</title><h2><a href="https://gruporiobranco.com/frota/">Grupo adquire VW 30.320</a></h2>
        <h2><a href="https://externo.example/">Venda de ativos</a></h2>"""
        (r,) = c.pesquisar("rio_branco_blog", lambda _: html).values()
        self.assertEqual((r.sinal, r.modelo), ("outro", redes.VW_30))
        xml = """<?xml version="1.0"?><urlset>
        <url><loc>https://www.masterboi.com.br/institucional</loc></url>
        <url><loc>https://www.masterboi.com.br/seminovos</loc></url>
        <url><loc>https://externo.example/veiculos-usados</loc></url></urlset>"""
        ler = Mock(return_value=xml)
        self.assertEqual(len(c.pesquisar("masterboi_mapa", ler)), 1)
        ler.assert_called_once()

    def test_lm_apenas_salvador(self):
        html = """<title>Arquivo | LM Seminovos</title><a class="item-seminovos" href="/veiculos/123" data-car-id="123" data-location="BA - Salvador">
        <div class="brand">Volkswagen</div><div class="name">Constellation</div><div class="version">30.320 8x2</div>
        BA - Salvador R$ 480.000,00</a>"""
        (item,) = c.pesquisar("lm_salvador", lambda _: html).values()
        self.assertEqual(item.centavos, 48000000)
        for base in (
            html.replace("BA - Salvador", "MG - Contagem"),
            html.replace("30.320", "30.280"),
            html.replace("8x2", "ágio"),
        ):
            self.assertFalse(c.pesquisar("lm_salvador", lambda _, s=base: s))
