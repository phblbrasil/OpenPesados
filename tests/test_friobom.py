import csv
import io
import unittest
from pathlib import Path
from unittest.mock import Mock

from openpesados import compradores as co
from openpesados import friobom as f
from openpesados import (
    historico,
    redes,
    vinculos,
)
from openpesados import serie_friobom as sf

DIA = "2026-12-24"


class Friobom(unittest.TestCase):
    def relatorio(self, fonte, html):
        itens = co.pesquisar(fonte, lambda _: html)
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        co.salvar(db, DIA, [(fonte, itens, None)])
        return list(csv.DictReader(io.StringIO(co.relatorio(db, todos=True))))

    def test_77_nao_e_versao_nem_venda(self):
        html = """<title>Friobom - Maranhão Hoje</title><h1>Resultados Friobom</h1>
        <article class="grid-post"><h2 class="post-title"><a href="https://mahoje.com.br/entrega/">Grupo Mônaco entrega 77 caminhões à Friobom</a></h2> novembro de 2025 </article>
        <article class="grid-post"><h2 class="post-title"><a href="https://mahoje.com.br/leilao/">Leilão de VW 30.320</a></h2></article>"""
        (r,) = self.relatorio("mahoje_friobom", html)
        self.assertEqual(
            (r["modelo"], r["sinal"]), (f.INDEFINIDO, "revisar_entrega_77")
        )
        self.assertEqual(sf.triagem([r], [])[0][1], "entrega")
        self.assertTrue(r["pagina"].endswith("/entrega/"))
        self.assertFalse(
            co.pesquisar(
                "mahoje_friobom",
                lambda _: html.replace("mahoje.com.br", "fora.example"),
            )
        )
        with self.assertRaises(ValueError):
            co.pesquisar("mahoje_friobom", lambda _: html.replace("grid-post", "outro"))

    def test_coorte_exige_indicios_explicitos(self):
        def blog(t):
            return f"""<h1>Blog VW Mônaco Diesel</h1><div class="card"><a href="https://www.monacodiesel.com.br/blog/venda"><div class="card-body"><h2>{t}</h2></div></a></div>"""

        anuncio = "Friobom vende Constellation 17.210 do lote de 77 veículos da Mônaco de 2025"
        (r,) = self.relatorio("monaco_blog", blog(anuncio))
        self.assertEqual(r["sinal"], "revisar_desmobilizacao_menciona_lote_77")
        self.assertTrue(r["modelo"].endswith("17.210"))
        ler = Mock(return_value=blog("Friobom vende VW 30.320 por 77 mil"))
        (item,) = co.pesquisar("monaco_blog", ler).values()
        self.assertTrue(item.codigo.startswith("fr-m-v-"))
        self.assertIsNone(item.centavos)
        ler.assert_called_once()

    def test_leilao_separa_transportadora_e_distribuidora(self):
        html = """<h1>Leilão de caminhões no Maranhão</h1>EU Leilão reúne 4 lotes de caminhões
        <a href="/lote/1">Friobom Transportes VW 26.260 / MA</a>
        <a href="/lote/2">Basto Mesquita Distribuição e Logística VW 30320 / MA</a>
        <a href="/lote/3">VW 30.320 / MA</a>
        <a href="/lote/4">Friobom VW 30.320 e VW 31.320 / MA</a>"""
        itens = self.relatorio("eu_ma", html)
        fila = sf.triagem(itens, [])
        self.assertEqual(len(fila), 3)
        self.assertEqual(fila[0][2:4], (redes.VW_30, f.EMPRESAS["d"]))
        self.assertIn(
            ("VW TRUCK E BUS/26.260", f.EMPRESAS["t"]), [r[2:4] for r in fila]
        )
        self.assertIn((f.INDEFINIDO, f.EMPRESAS["m"]), [r[2:4] for r in fila])

    def test_portal_nacional_sem_copiar_identificadores(self):
        html = """JE Leilões<div class="leilao-item-ajax">12.464.051/0001-53 VW 30-320</div>
        <div class="leilao-item-ajax">51.462.874/0001-00 Volkswagen 17.210</div>"""
        itens = self.relatorio("je_leiloes", html)
        self.assertEqual(
            {x["empresa"] for x in itens}, {f.EMPRESAS["d"], f.EMPRESAS["t"]}
        )
        self.assertNotIn("0001", str(itens))
        self.assertIn(redes.VW_30, [x["modelo"] for x in itens])

    def test_site_proprio_e_descricao(self):
        site = (
            "<title>Friobom</title><p>Frota própria e entrega ágil</p>"
            + "alimentos " * 34
            + '<a href="/venda">Venda direta de congelados</a>'
        )
        self.assertFalse(co.pesquisar("friobom_ma", lambda _: site))
        (item,) = co.pesquisar(
            "friobom_ma", lambda _: site + '<a href="/seminovos">Seminovos</a>'
        ).values()
        self.assertEqual(item.sinal, "possivel_desmobilizacao")
        self.assertFalse(
            vinculos.identificar("Nunca pertenceu à Friobom Distribuidora").empresa
        )
        self.assertFalse(
            vinculos.identificar("Prestava serviço para a Friobom").empresa
        )
        self.assertFalse(
            vinculos.identificar("Ex-frota da Friobom Transportes").empresa
        )
        self.assertEqual(
            vinculos.identificar(
                "Ex-frota da Basto Mesquita Distribuição e Logística"
            ).empresa,
            "friobom",
        )

    def test_triagem_prioriza_modelo_sem_repetir_permanencias(self):
        entrega = {
            "dia": DIA,
            "modelo": f.INDEFINIDO,
            "codigo": "fr-m-h-teste",
            "empresa": "Friobom",
            "canal": "monaco_blog",
            "sinal": "revisar_entrega_77",
            "evento": "inicial",
            "pagina": "https://example.org/",
        }
        fila = sf.triagem(
            [entrega, dict(entrega, evento="permanece")],
            [(DIA, redes.VW_30, "Friobom", "portal", "https://example.org/vw")],
        )
        self.assertEqual([x[1] for x in fila], ["possivel_desmobilizacao", "entrega"])

    def test_serie(self):
        with Path("dados/municipios_friobom.csv").open(encoding="utf-8") as arquivo:
            dados = list(csv.DictReader(arquivo))
        anterior = {}
        for r in dados:
            k = r["codigo_ibge"], r["modelo"]
            n = int(r["fabricados_2025"])
            self.assertLessEqual(n, int(r["estoque_total"]))
            self.assertEqual(
                str(n - anterior[k]) if k in anterior else "",
                r["saldo_fabricados_2025"],
            )
            anterior[k] = n
        self.assertEqual(len(anterior), 12)
        self.assertEqual(
            [
                int(r["fabricados_2025"])
                for r in dados
                if r["municipio"] == "Bacabal"
                and r["modelo"] == redes.VW_30
                and r["mes"] in ("2025-10", "2025-11", "2025-12")
            ],
            [4, 4, 4],
        )
