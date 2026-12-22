from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from bs4 import BeautifulSoup

from openpesados import carajas as c
from openpesados import historico, para, top20
from openpesados import norte_nordeste as n
from openpesados.portais_regionais import FONTES


def html(s):
    return BeautifulSoup(s, "html.parser")


def oferta(descricao, nome="DAF XF 530 6x2", *, loja=None):
    return c.venda(
        "https://teste.invalid/a",
        "a",
        nome,
        "2021/2022",
        "201.000",
        40000000,
        descricao,
        loja=loja,
    )


class TestCarajas(TestCase):
    def test_versao_e_municipio_do_veiculo(self):
        for nome in (
            "Axor 3344 6x4",
            "Axor 3344 K 6x4",
            "Axor 3344 S",
            "Axor 3344 S 6x2",
            "Motor para DAF XF 530",
            "DAF XF 480",
            "VW 29.520",
            "Meteor 29.530",
            "Meteor 29.520 vendido",
        ):
            self.assertIsNone(c.alvo(nome), nome)
        for nome, modelo in (
            ("Axor 3344 S 6x4T", para.AXOR),
            ("XF 530 DAF 6x4", para.XF),
            ("VW Meteor 29520", para.METEOR),
        ):
            r = oferta("Local do veículo: Canaa dos Carajas/PA", nome)
            self.assertEqual(
                (r["modelo"], r["municipio"], r["uf"]), (modelo, c.CANAA, "PA")
            )
        for texto in (
            "Sede Marabá/PA",
            "Veículo em Marabá/MA",
            "Retirada em Belém/PA",
            "Veículo em Marabá/PA, retirada em Parauapebas/PA",
            "Reservado. Veículo em Marabá/PA",
        ):
            self.assertIsNone(oferta(texto), texto)
        pendente = oferta("Sede Marabá/PA", loja=c.MARABA)
        self.assertEqual(
            (pendente["municipio"], pendente["motivo"]), ("", "verificar_local")
        )
        self.assertNotIn("uf", pendente)

    def test_revenda_cruza_valores_e_ficha(self):
        url = c.CONSULTAS["primecar", "carajas/estoque"]
        link = "/Veiculo/xf-530/42/detalhes"
        lista = html(f"""<h1>Estoque em Marabá/PA</h1>1 veículo encontrado
           <div class="result-item"><a href="{link}"><b class="vehicle-brand-text">XF 530 DAF</b>
           <span class="result-item-sub-title">6x4</span>2021/2022 201.000 km R$ 400.000</a></div>""")
        ficha = """<link rel="canonical" href="https://primecarveiculos.com.br/Veiculo/xf-530/42/detalhes">
            <div><h1 class="vd-title">DAF XF 530</h1>6x4</div>
            Ano 2021/2022 Câmbio automático Km 201.000
            <b class="precoVeiculo">R$ 400.000</b>
            <p class="observacoes">Veículo em Marabá/PA</p>"""
        _, [r] = c.revenda("primecar", url, Mock(side_effect=[lista, html(ficha)]))
        self.assertEqual(
            (r["codigo"], r["municipio"], r["km"]), ("42", c.MARABA, 201000)
        )
        for fora in (
            ficha.replace("400.000", "401.000"),
            ficha.replace("Marabá", "Belém"),
        ):
            self.assertEqual(
                c.revenda("primecar", url, Mock(side_effect=[lista, html(fora)])),
                (1, []),
            )

    def test_carroquente_nao_aproveita_sugestoes(self):
        url = c.CONSULTAS["carroquente", "carajas/serranaveiculos"]
        topo = "<h1>Serrana_Veiculos</h1>Parauapebas - PA Código da loja: 42 "
        card = """<div class="car zoom"><a href="/caminhoes/daf/xf-530">
        <span class="cq-search-card-title">DAF XF 530 6x2</span>2022 201000 km
        <h3>R$ 400.000</h3></a></div>"""
        vazio = html(topo + "0 veículos no estoque ofertas selecionadas" + card)
        abrir = Mock(return_value=vazio)
        self.assertEqual(c.carroquente(url, abrir), (0, []))
        abrir.assert_called_once_with(url)
        ficha = html("""<h1>DAF XF 530 6x2 em Parauapebas</h1>
           <p id="ad-price">R$ 400.000</p>Ano Modelo 2022 Diesel Quilometragem 201.000 km
           Sobre este veículo Localização: location_on Centro - Parauapebas - PA Carregando mapa""")
        lista = html(topo + "1 veículo no estoque ESTOQUE DA REVENDA" + card)
        _, [r] = c.carroquente(url, Mock(side_effect=[lista, ficha]))
        self.assertEqual((r["tipo_ano"], r["municipio"]), ("modelo", c.PARAUAPEBAS))

    def test_umuarama_confere_paginacao_e_filtro(self):
        url = c.CONSULTAS["umuarama", "carajas/canaa-dos-carajas"]
        cabecalho = "Estoque de seminovos 2 veículos encontrados "
        s = f"""{cabecalho}<article class="ds-vcard"><a href="{url}/teste-1">Veículo</a>
             <span class="ds-vcard__location">Canaã dos Carajás · PA</span></article>"""
        pagina = html(s + '<a href="?page=2">2</a>')
        ler = Mock(side_effect=[pagina, html(s.replace("teste-1", "teste-2"))])
        self.assertEqual(c.umuarama(url, c.CANAA, ler), (2, []))
        ler.assert_called_with(url + "?page=2")
        for texto in (s, s.replace(c.CANAA, c.MARABA), cabecalho.replace("2", "0")):
            with self.assertRaises(ValueError):
                c.umuarama(url, c.CANAA, Mock(return_value=html(texto)))
        vazio = html(
            cabecalho.replace("2", "0") + "Não encontramos veículos com esses filtros"
        )
        self.assertEqual(c.umuarama(url, c.CANAA, Mock(return_value=vazio)), (0, []))

    def test_frotas_nacionais_exigem_local_do_bem(self):
        for fonte, lista, ficha in [
            (
                "tora",
                """<div class="row"><h3 class="title"><a href="/seminovos/xf/">DAF XF 530</a></h3>
                2021/2022 201.000 km Valor: 400.000</div>""",
                """<h3 class="price-box-3">DAF XF 530</h3>Ficha Técnica Ano 2021/2022 Diesel Km 201.000
                R$ 400.000 Descrição Veículo em Marabá/PA Relacionados""",
            ),
            (
                "lenarge",
                """<section>DAF XF 530 2021/2022 R$ 400.000<div><div><div>
               <a href="/xf/">Ver detalhes</a></div></div></div></section>""",
                """Tenho interesse DAF XF 530 Retornar ao catálogo Ano: 2021/2022 Km: 201.000
                Investimento R$ 400 mil Descrição Veículo em Marabá/PA Quer saber mais""",
            ),
        ]:
            url = c.CONSULTAS[fonte, "carajas/frota"]
            _, [r] = c.transportadora(
                fonte, url, Mock(side_effect=[html(lista), html(ficha)])
            )
            self.assertEqual(
                (r["municipio"], r["exibido_centavos"]), (c.MARABA, 40000000)
            )
            fora = html(ficha.replace("Veículo em", "Atendimento em"))
            self.assertEqual(
                c.transportadora(fonte, url, Mock(side_effect=[html(lista), fora])),
                (1, []),
            )
            incompleta = html(ficha.replace("201.000", "-"))
            _, [r] = c.transportadora(
                fonte, url, Mock(side_effect=[html(lista), incompleta])
            )
            self.assertEqual(r["motivo"], "ficha_incompleta")

    def test_vitrine_sem_ficha_so_gera_pendencias(self):
        url = c.CONSULTAS["schindler", "carajas/frota"]
        card = (
            '<div class="dslc-project">DAF XF 530 6x2 Consultar<img src="/a.jpg"></div>'
        )
        pagina = html(
            "<title>Seminovos</title>" + card * 2 + card.replace("a.jpg", "b.jpg")
        )
        total, rs = c.sem_ficha("schindler", url, Mock(return_value=pagina))
        self.assertEqual((total, len(rs)), (2, 2))
        self.assertNotEqual(rs[0]["codigo"], rs[1]["codigo"])
        for r in rs:
            self.assertEqual(
                (r["motivo"], r["tracao"], r["url"]), ("verificar_local", "6x2", url)
            )
            self.assertNotIn("exibido_centavos", r)
        vazio = html(
            '<title>Seminovos</title><div class="elementor-top-column elementor-col-25">NOME . Contato</div>'
        )
        with self.assertRaises(ValueError):
            c.sem_ficha(
                "sidertrans",
                c.CONSULTAS["sidertrans", "carajas/frota"],
                Mock(return_value=vazio),
            )

    def test_mapa_lotes_nao_sao_ofertas_e_municipio_precisa_bater(self):
        url = c.CONSULTAS["mapadoleilao", "carajas/maraba"]
        topo = "<h1>Leilões em Marabá - Pará</h1>"

        def ler(categoria):
            return html(topo + f'<a href="/cidade/maraba-pa/{categoria}">Ver</a>')

        self.assertEqual(
            c.mapa(url, c.MARABA, Mock(return_value=ler("imoveis"))), (0, [])
        )
        with self.assertRaises(ValueError):
            c.mapa(url, c.MARABA, Mock(return_value=ler("outros")))
        lista = f"""<h1>Leilões de veículos em Marabá (PA)</h1>2 Leilões disponíveis
        <div><h3><a href="/leilao/xf-{"a" * 32}">Lote 12 - DAF XF 530</a></h3>R$ 120.000 Marabá / PA</div>
        <div><h3><a href="/leilao/pecas-{"b" * 32}">Peças para DAF XF 530</a></h3>Marabá / PA</div>"""
        _, [r] = c.mapa(url, c.MARABA, Mock(side_effect=[ler("veiculos"), html(lista)]))
        self.assertEqual((r["municipio"], r["motivo"]), (c.MARABA, "lote"))
        self.assertNotIn("exibido_centavos", r)
        for erro in (
            lista.replace("2 Leilões", "3 Leilões"),
            lista.replace("Marabá /", "Belém /"),
        ):
            with self.assertRaises(ValueError):
                c.mapa(url, c.MARABA, Mock(side_effect=[ler("veiculos"), html(erro)]))

    def test_rede_vale_nao_atribui_uf_a_lotes_nacionais(self):
        def artigo(i, titulo):
            return f'<article><a href="/api/search/open/{i}" aria-label="Ver detalhes de {titulo}">Ver</a></article>'

        lista = (
            'Filtros Rede de Ativos Vale SA 3 lotes encontrados <div class="search-grid">'
            + artigo(1, "Axor 3344 S 6x4 Canaã dos Carajás/PA")
            + artigo(2, "VW Meteor 29.520 Marabá Paulista/SP")
            + artigo(3, "Axor 3344 K 6x4")
            + "</div>"
        )
        total, rs = c.vale(html(lista))
        self.assertEqual(total, 3)
        self.assertEqual(
            [(r["municipio"], r["motivo"]) for r in rs],
            [(c.CANAA, "lote"), ("", "verificar_local")],
        )
        for erro in (
            lista.replace("3 lotes", "4 lotes"),
            lista.replace("Vale", "Outra"),
            lista.replace("open/1", "open/2"),
        ):
            with self.assertRaises(ValueError):
                c.vale(html(erro))

    def test_plano_independente_e_retomada(self):
        self.assertEqual(
            set(n.CARAJAS), {k for k in n.plano({}) if k[1].startswith("carajas/")}
        )
        self.assertEqual(len(c.CONSULTAS), 24)
        self.assertEqual(len(n.CARAJAS), 30)
        self.assertTrue(all(f in FONTES for f, _ in n.CARAJAS))
        realizadas = [(f, b, 0, None) for f, b in n.CARAJAS]
        consultar = Mock(return_value=(0, []))
        gravar = Mock(return_value=0)
        self.assertEqual(
            n.coletar(realizadas, gravar, consulta=consultar, somente_carajas=True), {}
        )
        consultar.assert_not_called()
        f, b, _, _ = realizadas.pop()
        n.coletar(
            [*realizadas, (f, b, 0, "TimeoutError")],
            gravar,
            consulta=consultar,
            somente_carajas=True,
        )
        gravar.assert_called_once_with(f, b, 0, [], None)
        self.assertEqual(
            n.coletar(
                [*realizadas, (f, b, 0, "AcessoRestrito")],
                gravar,
                consulta=consultar,
                somente_carajas=True,
            ),
            {},
        )

    def test_gravacao_deduplica_e_isola_leiloes_e_pendencias(self):
        dia = "2026-12-22"
        r = oferta("Veículo em Marabá/PA")
        with (
            TemporaryDirectory() as pasta,
            closing(historico.conectar(Path(pasta) / "teste.db")) as db,
        ):
            top20.registrar(
                db,
                dia,
                {
                    "fonte": "maquinas",
                    "busca": "1",
                    "modelo": para.XF,
                    "segmento": "Pesado",
                },
                1,
                [dict(r, codigo="outro", uf="SP", km=300000)],
            )
            consultas = [
                (
                    "primecar",
                    "carajas/estoque",
                    2,
                    [r, dict(r, codigo="z", municipio="Belém")],
                ),
                ("novaveiculos", "carajas/estoque", 1, [dict(r, codigo="b")]),
                ("schindler", "carajas/frota", 1, [oferta("", loja=c.MARABA)]),
                (
                    "ativosvale",
                    "carajas/mineracao",
                    2,
                    [dict(r, motivo="lote"), dict(r, codigo="c", km=150000)],
                ),
            ]
            self.assertEqual(sum(n.importar(db, dia, consultas).values()), 1)
            self.assertEqual(n.importar(db, dia, consultas), {})
            self.assertEqual(
                db.execute("SELECT fonte,uf,codigo FROM ofertas_regionais").fetchall(),
                [("primecar", "PA", "a")],
            )
            self.assertEqual(
                db.execute(
                    "SELECT motivo FROM triagem_carajas ORDER BY motivo"
                ).fetchall(),
                [("incluido",), ("lote",), ("repetido",), ("verificar_local",)],
            )
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_booscar_confere_unidade_e_mantem_apenas_pista(self):
        url = c.CONSULTAS["booscar", "carajas/canaa-veiculos"]
        pagina = """<title>Canaa Veiculos em Canaã dos Carajás, PA: 1 carro usado | Booscar</title>
            <h1>Canaa Veiculos . 1 carro no ar.</h1><article>Ver detalhes DAF XF 530 6x2 R$ 420.000</article>"""
        _, [r] = c.sem_ficha("booscar", url, Mock(return_value=html(pagina)))
        self.assertEqual((r["motivo"], r["municipio"]), ("verificar_local", ""))
        for erro in (
            pagina.replace("Canaã dos Carajás", "Belém"),
            pagina.replace("1 carro", "2 carros"),
        ):
            with self.assertRaises(ValueError):
                c.sem_ficha("booscar", url, Mock(return_value=html(erro)))

    def test_mf_rural_confirma_cidade_na_ficha_e_ignora_depoimentos(self):
        url = c.CONSULTAS["mfrural", "carajas/parauapebas"]
        link = "https://www.mfrural.com.br/detalhe/461/meteor"
        nome = "VW METEOR 29.520 6X4, ANO 2022"
        bloco = '<div class="categorias__produtos__section">Filtrar <h1>Caminhões em Parauapebas - PA</h1>'
        lista = html(f"""Caminhões em Parauapebas (1) {bloco}
        <li class="products__container-item"><a href="{link}"><div class="products__container-link">
        <p class="card-imagem-text">{nome}</p><span>Parauapebas - PA</span>
        R$ 390.000,00</div></a></li></div>Depoimentos Vendido""")
        ficha = f"""<link rel="canonical" href="{link}"><h1>{nome}</h1>
            <span class="tipo-cidade">Tipo: Usado Parauapebas/PA</span>
            <p class="descricao-texto">201.000 km</p>
            <strong>R$ 390.000,00</strong>Fale com o anunciante"""

        def rodar(detalhe):
            return c.mfrural(
                url, c.PARAUAPEBAS, Mock(side_effect=[lista, html(detalhe)])
            )

        _, [r] = rodar(ficha)
        self.assertEqual(
            (r["modelo"], r["km"], r["tipo_ano"]), (para.METEOR, 201000, "informado")
        )
        self.assertEqual(rodar(ficha.replace("Parauapebas", "Belém")), (1, []))
        _, [r] = rodar(ficha.replace("390.000", "329.000"))
        self.assertEqual(r["motivo"], "ficha_incompleta")
        vazio = html(
            "Caminhões por cidade "
            + bloco
            + '</div><a href="/detalhe/123">Depoimentos</a>'
        )
        self.assertEqual(
            c.mfrural(url, c.PARAUAPEBAS, Mock(return_value=vazio)), (0, [])
        )
