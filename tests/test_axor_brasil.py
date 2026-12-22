import unittest
from urllib.error import HTTPError

from openpesados import axor2545, descricoes, frotistas, marcas, ofertas_marcas, redes
from openpesados import axor_brasil as br

NOME = "Mercedes-Benz 2545S/36 AXOR 6x2T"
URL = "https://blustar.com.br/seminovo/mb-axor-123456ab"
VITRINE = f"""<p class="est-count">1 veículo encontrado</p>
<article class="est-card" data-preco="520000">MB 25.45
<a class="est-cta" href="{URL}">Ver</a></article>"""
FICHA = f"""<link rel="canonical" href="{URL}"><h1>{NOME}</h1>
<ul class="edt-specs"><li>Cidade Salvador (BA)</li>
<li>Ano 2025/2026</li><li>Km 35.900 km</li></ul>
<p class="edt-preco">R$ 520.000</p><footer>Axor 2544 S 6x4</footer>"""


def consultar(fonte, lista, fichas=None):
    chave, base = next(iter(br.CONSULTAS[fonte].items()))
    ler = {base: lista, **(fichas or {})}.__getitem__
    return marcas.pesquisar(fonte, chave, set(), ler)


class AxorBrasil(unittest.TestCase):
    def test_grafias(self):
        for nome in (
            NOME,
            "MB Axor 25.45 S 6 × 2",
            "MBAXOR2545S6X2",
            "M. Benz 2545-S AXOR 6 X 2",
            "M.Benz/Axor 2545S 6x2",
            "Cavalo mecânico MB AXOR-2545-S 6x2",
            "Mercedes Benz AXOR 25 45 S 6x2T",
        ):
            with self.subTest(nome=nome):
                self.assertTrue(axor2545.confirmar(nome))
                self.assertEqual(ofertas_marcas.modelo(nome), redes.AXOR)
                self.assertEqual(
                    frotistas.identificar("Mercedes-Benz", nome, {redes.AXOR}),
                    redes.AXOR,
                )
        for nome in (
            "Axor 2545 S",
            "Axor 2545 6x2",
            "Actros 2545 S 6x2",
            "Axor 2545 LS 6x2",
            "Axor 2545 S 6x4",
            "Axor 2545 S 6x2 e 6x4",
            "Axor 2544 S 6x2",
            "Axor 2545 S 6x2 ou 3344S",
            "MB 2545 S 6x2",
            "Axor 12545S 6x2",
            "Axor 2545S 6x2R",
            "Axor 2545S 6x2 e Actros",
        ):
            self.assertFalse(axor2545.confirmar(nome), nome)
        self.assertTrue(axor2545.candidato("MB 25.45 6x2"))

    def test_blustar_exige_ficha_da_unidade(self):
        v = consultar("blustar", VITRINE, {URL: FICHA})
        self.assertEqual(v.cartoes, 1)
        r = v.itens[0]
        self.assertEqual(
            (
                r["modelo"],
                r["tracao"],
                r["ano_informado"],
                r["uf"],
                r["km"],
                r["exibido_centavos"],
            ),
            (redes.AXOR, "6x2", 2026, "BA", 35900, 52000000),
        )
        self.assertTrue(descricoes.validar_url(dict(r, fonte="blustar")))
        for de, para in (
            ("2545S", "2544S"),
            ("2545S", "2545"),
            ("6x2T", "6x4"),
            ("35.900", "0"),
            ("520.000", "500.000"),
        ):
            self.assertFalse(
                consultar("blustar", VITRINE, {URL: FICHA.replace(de, para)}).itens
            )
        with self.assertRaises(ValueError):
            consultar("blustar", VITRINE.replace("blustar.com.br", "externo.invalid"))
        with self.assertRaises(ValueError):
            consultar(
                "blustar",
                VITRINE.replace("1 veículo encontrado", "2 veículos encontrados"),
            )

    def test_mardisa_exige_vazio_explicito(self):
        self.assertEqual(
            consultar("mardisa", "<h2>Nenhum item disponível</h2>").cartoes, 0
        )
        with self.assertRaises(ValueError):
            consultar("mardisa", "<p>Carregando...</p>")

    def test_sta_nao_usa_outros_produtos(self):
        url = "https://stacaminhoes.com.br/produto/mb-2545/"
        lista = f'<div class="elementor-widget-wrap"><a href="{url}">MB Axor 2545</a> R$ 550.000</div>'
        ficha = f"""<link rel="canonical" href="{url}"><div class="product"><h2>{NOME}</h2>
        <h3>Ano</h3><h2>2026</h2><h3>Quilometragem</h3><h2>41000</h2><p class="price">R$ 550.000</p></div>"""
        v = consultar("sta_mb", lista * 2, {url: ficha})
        self.assertEqual((v.cartoes, len(v.itens), v.itens[0]["km"]), (1, 1, 41000))
        self.assertFalse(
            consultar(
                "sta_mb", lista, {url: ficha.replace(NOME, "MB 2545") + NOME}
            ).itens
        )

    def test_blocos_distintos_e_preco_sob_consulta(self):
        a = f'<div class="cc">{NOME} Ano 2025 KM 82000 Frota própria</div>'
        b = a.replace("82000", "85000")
        html = (
            f'<div class="gs">{a}{a}{b}<div class="cc">MB Actros 2545 6x2</div></div>'
        )
        v = consultar("joanini", html)
        self.assertEqual((v.cartoes, len(v.itens)), (3, 2))
        self.assertEqual(len({x["codigo"] for x in v.itens}), 2)
        self.assertIsNone(v.itens[0]["exibido_centavos"])
        d = consultar(
            "del_rico", f'<div class="card-usado">{NOME} Ano 2025 Consulte-nos</div>'
        )
        self.assertIsNone(d.itens[0]["km"])
        self.assertIsNone(d.itens[0]["exibido_centavos"])

    def test_revendas_e_loja_oficial(self):
        dados = "Ano 2025/2026 Quilometragem 50.000 km"
        preco = "R$ 450.000"
        for f, rota, lista, ficha in (
            (
                "fcv",
                "/anuncio/caminhão/mercedes-benz-axor/2026/234",
                '<div class="car-listing">{a}</div>',
                f'<div class="car_single_content_wrapper">{NOME}</div><ul class="list-group">{dados}</ul><h5 class="price">{preco}</h5>',
            ),
            (
                "br_ourinhos",
                "/veiculo/mercedes-axor-2545",
                "{a}",
                f"<div><div><h1>{NOME}</h1></div>{preco}</div><div><h3>Sobre o veículo</h3>{dados}</div>",
            ),
            (
                "carga_pesada",
                "/estoque/detalhes/43/mercedes_axor-2545",
                '<div class="txtDestaquesHome">{a}</div>',
                f'<div><h2>{NOME}</h2>{dados}<p class="price">{preco}</p></div>',
            ),
            (
                "mugen",
                "/estoque/caminhoes/mb-axor",
                '<article class="truck-card">{a}</article>',
                f"<article><h1>{NOME}</h1>{dados} {preco}</article>",
            ),
            (
                "mfrural",
                "/detalhe/1234/axor-2545",
                '<h1>GTS Comércio de Seminovos</h1><li class="products__container-item">{a}</li>',
                f'<h1>{NOME}</h1><div class="descricao-texto">{dados}</div><div class="preco-produto__item__preco__cheio__desconto">{preco}</div>',
            ),
        ):
            with self.subTest(f=f):
                url, _ = br.endereco(f, rota)
                topo = lista.format(a=f'<a href="{rota}">{NOME} {preco}</a>')
                v = consultar(
                    f, topo, {url: f'<link rel="canonical" href="{url}">' + ficha}
                )
                self.assertEqual(v.itens[0]["km"], 50000)
                self.assertTrue(descricoes.validar_url(dict(v.itens[0], fonte=f)))

    def test_janela_e_bloqueio(self):
        chave, base = next(iter(br.CONSULTAS["blustar"].items()))

        def ler(url):
            if url == base:
                return VITRINE
            raise HTTPError(url, 403, "", {}, None)

        with self.assertRaises(HTTPError):
            marcas.pesquisar("blustar", chave, set(), ler)
        with self.assertRaises(marcas.JanelaEncerrada):
            marcas.pesquisar("blustar", chave, set(), ler, limite=0)
