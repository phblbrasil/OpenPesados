import csv
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from openpesados import compradores as c
from openpesados import historico, redes


def pagina(base, codigo, proxima=""):
    return (
        f"""<div class="jet-listing-grid__item" data-post-id="{codigo}">
    <a href="{base}carros/axor-2545/">Ficha</a>
    <span class="jet-listing-dynamic-field__content">MB AXOR 25.45 S 6×2</span>
    <span class="jet-listing-dynamic-field__content">R$ 529.000,00</span>
    <span class="jet-listing-dynamic-field__content">2025/2026</span>
    <span class="jet-listing-dynamic-field__content">15.000 km</span></div>"""
        + proxima
    )


class Compradores(unittest.TestCase):
    def test_cadastro_e_agenda(self):
        with Path("dados/compradores_axor.csv").open(encoding="utf-8") as arq:
            lotes = list(csv.DictReader(arq))
        self.assertEqual(
            {l["empresa"] for l in lotes}, {v.empresa for v in c.CANAIS.values()}
        )
        for lote in lotes:
            self.assertGreaterEqual(int(lote["unidades_lote"]), 10)
            self.assertLessEqual(
                int(lote["entregues_ou_em_operacao_na_fonte"]),
                int(lote["unidades_lote"]),
            )
        agenda = json.loads(Path("vercel.json").read_text())["crons"]
        self.assertIn(
            {"path": "/api/compradores", "schedule": "10,40 17 * * *"}, agenda
        )

    def test_canais_e_paginacao_fechada(self):
        base = c.CANAIS["4k"].url
        referencia = c.empresas.FONTES["klog"]
        segunda = base + c.PAGINA + "2"
        paginas = {
            base + "vender/": referencia.trecho + " " + referencia.frota,
            base: pagina(base, "10", f'<a rel="next" href="{segunda}"></a>'),
            segunda: pagina(base, "11"),
        }
        itens = c.pesquisar("4k", paginas.__getitem__)
        self.assertEqual(list(itens), ["10", "11"])
        self.assertEqual(itens["10"][2:6], ("axor_2545_s_6x2", 2026, 15000, 52900000))
        paginas[segunda] = pagina(base, "10")
        with self.assertRaises(ValueError):
            c.pesquisar("4k", paginas.__getitem__)
        paginas[base] = pagina(
            base, "1", '<a rel="next" href="https://externo.example/"></a>'
        )
        with self.assertRaises(ValueError):
            c.pesquisar("4k", paginas.__getitem__)
        paginas[base + "vender/"] = "Loja homônima"
        with self.assertRaises(ValueError):
            c.pesquisar("4k", paginas.__getitem__)

    def test_sem_atribuicao_automatica(self):
        self.assertEqual(c.identificar("MB 2544 6x2")[1], "outro")
        self.assertEqual(c.identificar("Actros 2545 S 6x2")[1], "outro")
        self.assertEqual(c.identificar("Axor 2545 6x2")[1], "revisar_2545")
        base = c.CANAIS["gts"].url
        paginas = {base: "GTS Transportes Betim", base + "blog": "Blog GTS Transportes"}
        self.assertEqual(c.pesquisar("gts", paginas.__getitem__), {})
        paginas[base] += '<a href="https://outra.example/">Seminovos</a>'
        sinal = c.pesquisar("gts", paginas.__getitem__)["inicio"]
        self.assertEqual((sinal.sinal, sinal.url), ("possivel_desmobilizacao", base))

    def test_ficha_fora_da_vitrine(self):
        url = c.CAMINHO + c.FICHAS[0]
        self.assertFalse(c.endereco(url + "?loja=outra"))
        self.assertFalse(c.endereco(url.replace("https://", "https://outra.example/")))
        v = {
            "id": url.split("/")[-1],
            "idRevenda": 9752,
            "nomeRevenda": "Seminovos Botuverá",
            "urlRevenda": redes.LOJA + "/veiculo/9752",
            "urlVeiculoPortal": url,
            "indAtivo": True,
            "indPublicado": True,
            "indComercializar": "V",
            "anoModelo": 2022,
            "modelo": {
                "dscModelo": "VOLVO VM 270",
                "marca": {"dscMarca": "VOLVO", "tipo": {"dscTipoVeiculo": "CAMINHAO"}},
            },
            "tracao": "6x2",
            "nroKilometragem": "",
            "vlrPreco": 459000,
        }
        with (
            patch.object(c, "FICHAS", ()),
            patch.object(c.maquinas, "dados", return_value={"veiculo": v}),
        ):
            item = c.fichas_botuvera(lambda u: None, [url, url])[v["id"]]
            self.assertEqual((item.modelo, item.km), ("VOLVO/VM 270", None))
            v["idRevenda"] = 9753
            with self.assertRaises(ValueError):
                c.fichas_botuvera(lambda u: None, [url])

    def test_inativa(self):
        with patch.object(
            redes, "botuvera", return_value=[("MB 2544", "", {"indAtivo": False})]
        ):
            self.assertEqual(c.botuvera(BeautifulSoup("", "html.parser")), {})

    def test_indisponibilidade_nao_remove_cartoes(self):
        db = historico.conectar(Path(":memory:"))
        self.addCleanup(db.close)
        item = c.Item(
            "1", "DAF/XF 480", "outro", 2023, 250000, 50000000, c.CANAIS["4k"].url
        )

        def salvar(n, v=None, erro=None):
            dia = f"2026-12-{n}"
            vis = [("4k", {"1": v} if v else {}, erro)]
            c.salvar(db, dia, vis)
            if not erro:
                self.assertEqual(c.salvar(db, dia, vis), {})
            return list(csv.DictReader(io.StringIO(c.relatorio(db, dia))))

        self.assertEqual(salvar(17, item)[0]["evento"], "inicial")
        self.assertEqual(salvar(18, erro="TimeoutError")[0]["evento"], "falha")
        evento = salvar(19, item._replace(centavos=49900000))[0]
        self.assertEqual(
            (evento["leitura_anterior"], evento["evento"]),
            ("2026-12-17", "mudou_preco"),
        )
        self.assertEqual(salvar(20)[1]["evento"], "deixou_de_aparecer")
        self.assertEqual(salvar(21, item)[0]["evento"], "reapareceu")
        self.assertFalse(db.execute("select * from ofertas_regionais").fetchall())
        self.assertNotIn(
            "gts", c.pendentes([("gts", "compradores/gts", "AcessoRestrito")])
        )
        self.assertIn("gts", c.pendentes([("gts", "compradores/gts", "TimeoutError")]))
