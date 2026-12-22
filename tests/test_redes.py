import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup

from openpesados import descricoes, historico, marcas, redes, top20

DIA = "2026-12-22"
NOME = "Caminhão MERCEDES BENZ MB 1117 Baú ANO 2026"
LINK = "https://vendatruck.com.br/carros/caminhao-mercedes-benz-1117/"
CARDS = (
    f"""<div class="jet-listing-grid__item" data-post-id="123">
<a href="{LINK}" class="elementor-element">"""
    + " ".join(
        f'<b class="jet-listing-dynamic-field__content">{v}</b>'
        for v in ["Loja", NOME, "R$ 399.000", "Ano: 2026", "Km: 52.033", "Londrina -"]
    )
    + " PR</a></div>"
)
FICHA = f"""<link rel="canonical" href="{LINK}">
<link rel="shortlink" href="https://vendatruck.com.br/?p=123">
<div class="vdp"><aside class="buybox"><h1 class="bb-title">{NOME}</h1>
<div class="bb-brand">MERCEDES BENZ MB 1117</div><div class="bb-price">R$ 399.000</div>
<div class="bb-quick">Ano 2026 Km 52.033 Câmbio Manual</div>
<div class="bb-loc">Londrina - PR</div></aside>
<div class="specs"><p class="spec">Ano 2026</p><p class="spec">Km 52.033</p>
<p class="spec">Tração Caminhão 4x2</p><p class="spec">Localização Londrina - PR</p></div>
<div class="about">Acello 1117 revisado</div></div><footer>Renovação da nossa frota</footer>"""


def pagina(html):
    return BeautifulSoup(html, "html.parser")


def dados(**campos):
    j = json.dumps({"props": {"pageProps": campos}})
    return f'<script type="application/json" id="__NEXT_DATA__">{j}</script>'


def visitar(
    f="vendatruck", catalogo=CARDS, url=LINK, ficha=FICHA, vistos=None, outras=None
):
    busca, base = next(iter(redes.CONSULTAS[f].items()))
    ler = {base: catalogo, url: ficha, **(outras or {})}.__getitem__
    return marcas.pesquisar(f, busca, set() if vistos is None else vistos, ler, ler)


class Estoques(unittest.TestCase):
    def test_modelos_e_versoes(self):
        for titulo, esperado in [
            ("Volkswagen VW 18260", redes.VW),
            ("Volkswagen 18260 18.260", redes.VW),
            ("Volkswagen Constellation 18-260 4x2", redes.VW),
            ("MB Accelo 1117", redes.ACCELO),
            ("Mercedes-Benz AXOR 2545S 6x2", redes.AXOR),
            ("MB Axor 2545", None),
            ("MB Actros 2545 S", None),
            ("MB Axor 2545 LS", None),
            ("MB Axor 2544 LS", None),
            ("MB Axor 2545 S 6x4", None),
            ("VW 26.260", None),
            ("Mercedes-Benz 817 421117 km", None),
        ]:
            self.assertEqual(redes.modelo(titulo), esperado, titulo)

    def test_venda_vincula_codigo_preco_uf_e_familia(self):
        vistos = set()
        v = visitar(vistos=vistos)
        self.assertEqual(len(v.itens), 1)
        r = v.itens[0]
        self.assertEqual(
            (r["modelo"], r["uf"], r["km"], r["exibido_centavos"], r["tipo_ano"]),
            (redes.ACCELO, "PR", 52033, 39900000, "informado"),
        )
        self.assertTrue(descricoes.validar_url(dict(r, fonte="vendatruck")))
        self.assertFalse(visitar(vistos=vistos).itens)
        for a, b in [
            ("Acello 1117", "Atron 1117"),
            ("Acello 1117", "1117"),
            ("123", "789"),
            ("399.000", "309.000"),
            ("52.033", "52.039"),
            ("PR", "SP"),
            ("revisado", "vendido"),
            ("revisado", "zero km"),
        ]:
            self.assertEqual(visitar(ficha=FICHA.replace(a, b)).itens, [], a)
        with self.assertRaises(ValueError):
            visitar(catalogo=CARDS.replace("vendatruck.com.br", "exemplo.invalid"))

    def test_denigris_paginacao_e_axor(self):
        slug = "mercedes-benz-axor-2545-s-300-uQx"
        url = redes.DENIGRIS + "/" + slug
        v = {
            "slug": slug,
            "name": "Axor 2545 S 6x2",
            "kind": "Caminhões",
            "model": "Axor 2545",
            "brand": "MB",
            "km": 75000,
            "price": 499000,
            "zero-km": False,
            "fabrication-year": 2025,
            "model-year": 2026,
        }

        def estoque(n):
            info = {"page": n, "pageCount": 2, "total": 2}
            return (
                dados(dynamicContentsData={"abc": [v], "abc_pagination": info})
                + f'<a href="{url}"><h3>{v["name"]}</h3> Ano de fabricação 2025 Ano do modelo 2026 Quilometragem 75000 POR R$ 499.000</a>'
            )

        def ler():
            ficha = f'<link rel="canonical" href="{url}"><h2>{v["name"]}</h2>' + dados(
                dynamicPageContent=v
            )
            return visitar(
                "denigris",
                estoque(1),
                url,
                ficha,
                outras={redes.DENIGRIS + "?abc%5Bpage%5D=2": estoque(2)},
            )

        self.assertEqual(ler().cartoes, 1)
        self.assertEqual(ler().itens[0]["modelo"], redes.AXOR)
        v["zero-km"] = True
        self.assertFalse(ler().itens)
        v["zero-km"] = False
        v["name"] = "Axor 2545 S"
        self.assertFalse(ler().itens)
        with self.assertRaises(ValueError):
            redes.denigris(pagina(estoque(1)), lambda _: estoque(1))

    def test_ab_verifica_identificador_e_campos_repetidos(self):
        url = redes.AB + "veiculo-500-volkswagen-18260-2024/"
        lista = f"""1 caminhão encontrado<div class="gab-seminovos-explorer_results"><div class="gab-pcp">
          <a class="gab-pcp_title" href="{url}">Volkswagen 18260 18.260</a> 53000 Km 2024 R$ 350.000</div></div>"""
        dados = {
            "Marca": "Volkswagen",
            "Modelo": "18260 18.260",
            "Ano": "2024",
            "Km": "53000",
            "Preço": "R$ 350.000",
        }
        html = '<main><h1>Volkswagen 18260 18.260</h1><img class="gtc_main_img" src="/seminovos_fotos/500_abc.jpg"></main>'
        html += "".join(
            f'<div class="gab-vehicle-specs_row"><b class="gab-vehicle-specs_label">{k}</b><i class="gab-vehicle-specs_value">{v}</i></div>'
            for k, v in dados.items()
        )
        self.assertEqual(
            visitar("ab_vw", lista, url, html).itens[0]["modelo"], redes.VW
        )
        self.assertFalse(
            visitar("ab_vw", lista, url, html.replace("500_", "700_")).itens
        )

    def test_savar_estoque_completo_sem_usar_odometro_como_codigo(self):
        slug = "/mercedes-benz-accelo-1117-4x2-900"
        url = redes.SAVAR + slug
        lista = f"""<h3>Encontramos 1 caminhão usado</h3><div><a href="/seminovos{slug}"></a><h5>Accelo 1117</h5>
          <h4>4x2</h4>2025 / 2026 421117km R$ 235.000<a href="/seminovos{slug}">Detalhes</a></div>"""
        v = {
            "id": "900",
            "slug": slug,
            "marca": "Mercedes-Benz",
            "modelo": "Accelo 1117",
            "versao": "4x2",
            "titulo": "Mercedes-Benz Accelo 1117 4x2",
            "ano_versao": "2025",
            "ano_modelo": "2026",
            "is_new": 0,
            "condition": "USED",
            "km": "421117",
            "preco": "235000",
        }
        html = (
            f'<link rel="canonical" href="{url}"><div><div><h1>Accelo 1117</h1></div>2025 / 2026 421117 km R$ 235.000</div>'
            + dados(modules=[{"name": "Seminovos", "content": [v]}])
        )
        self.assertEqual(visitar("savar", lista, url, html).itens[0]["km"], 421117)
        with self.assertRaises(ValueError):
            visitar("savar", lista.replace("1 caminhão", "2 caminhões"), url, html)
        self.assertFalse(
            visitar(
                "savar", lista.replace("Accelo 1117", "Accelo 817"), url, html
            ).itens
        )

    def test_vuc_usa_valor_da_oferta_e_isola_bloco(self):
        html = f"""<link rel="canonical" href="{redes.VUC}"><div class="sppb-column">
          <div id="sppb-addon-789"><div class="sppb-addon-text-block">
          <h2 class="sppb-addon-title">VW 18.260</h2><p><strong>Marca:</strong> VW<br>
          <strong>Modelo:</strong> 18.260<br><strong>Ano:</strong> 2023/2024<br>
          <strong>Quilometragem:</strong> 94.000<br><strong>Carroceria:</strong> Baú</p></div></div>
          <h2 class="sppb-addon-title">R$ 300.000</h2>FIPE R$ 310.000</div><aside>Mineração</aside>"""
        v = visitar("vuc", html)
        r = dict(v.itens[0], fonte="vuc")
        self.assertEqual(
            (r["exibido_centavos"], r["uf"], r["codigo"]), (30000000, "NI", "789")
        )
        self.assertTrue(descricoes.validar_url(r))
        self.assertEqual(descricoes.extrair(r, pagina(html)), "Baú")
        with self.assertRaises(ValueError):
            descricoes.validar_url(dict(r, codigo="123"))

    def test_botuvera_exige_loja_e_ficha_publicada(self):
        caminho = "veiculo/rondonopolis/mt/caminhao/mercedes-benz/mb-2545-s/202526/cavalo-6x2/cavalo-mecanico/seminovos-botuvera/111"
        url = "https://www.maquinasdeconstrucao.com.br/" + caminho
        marca = {"dscMarca": "MERCEDES-BENZ", "tipo": {"dscTipoVeiculo": "CAMINHAO"}}
        modelo = {"marca": marca, "dscModelo": "MB 2545 S"}
        loja = {"id": 9752, "nomLogo": "Seminovos Botuverá"}
        v = {
            "modelo": modelo,
            "id": 111,
            "idRevenda": 9752,
            "nomeRevenda": loja["nomLogo"],
            "urlRevenda": redes.LOJA + "/veiculo/9752",
            "siglaEstado": "MT",
            "urlVeiculoPortal": caminho,
            "anoFabrica": 2025,
            "anoModelo": 2026,
            "indAtivo": True,
            "indPublicado": True,
            "indComercializar": "V",
            "vlrPreco": 590000,
            "nroKilometragem": 30800,
            "dscObservacao": "Axor 2545 S de frota própria",
            "tracao": "Cavalo 6x2",
        }

        def ler():
            html = f'<h1>Mercedes-Benz MB 2545 S 2025/2026</h1><p class="x_preco__a">R$ 590.000</p><a href="{redes.BOTUVERA}">Loja</a>'
            return visitar(
                "maquinas", dados(loja=loja, veiculo=[v]), url, html + dados(veiculo=v)
            )

        self.assertEqual(ler().itens[0]["tracao"], "6x2")
        v["indPublicado"] = False
        self.assertFalse(ler().itens)
        loja["id"] = 9751
        with self.assertRaises(ValueError):
            ler()

    def test_salvar_e_repetir_sem_contar_duas_vezes(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = historico.conectar(Path(tmp.name) / "rede.db")
        self.addCleanup(db.close)
        v = visitar()
        base = {
            "fonte": "maquinas",
            "modelo": redes.ACCELO,
            "busca": "1",
            "segmento": "Pesado",
        }
        r = dict(
            v.itens[0],
            codigo="456",
            km=88900,
            url="https://www.maquinasdeconstrucao.com.br/veiculo/pr/456",
        )
        top20.registrar(db, DIA, base, 1, [r])
        self.assertEqual(sum(marcas.salvar(db, DIA, [v]).values()), 1)
        self.assertEqual(marcas.salvar(db, DIA, [v]), {})
        row = next(csv.DictReader(io.StringIO(marcas.relatorio(db, DIA))))
        self.assertEqual(
            (row["accelo_1117"], row["axor_2545s"], row["vw_18260"]), ("1", "0", "0")
        )
        self.assertNotIn("Acello 1117 revisado", "".join(db.iterdump()))
        self.assertEqual(
            db.execute(
                "SELECT count(preco_anunciado_brl) FROM amostra_vinculos WHERE fonte='vendatruck'"
            ).fetchone()[0],
            0,
        )
