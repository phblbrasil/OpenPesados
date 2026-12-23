import csv
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from openpesados import carajas as c
from openpesados import historico, para, top20
from openpesados import norte_nordeste as n
from openpesados import terceirizadas as t


def html(s):
    return BeautifulSoup(s, "html.parser")


def pagina(url, corpo):
    return f'<link rel="canonical" href="{url}">{corpo}'


def consulta(fonte, ler):
    chave = next(k for k in t.CONSULTAS if k[0] == fonte)
    return n.pesquisar(*chave, ler, Mock(), set())


def ficha_lote(
    titulo,
    empresa="RENTAF EQUIPAMENTOS E TRANSPORTES — Makro",
    local="Marabá - PA/Pará",
    status="Agendado",
):
    return html(f"""<h1>{titulo}</h1><dl><dt>Comitente</dt><dd>{empresa}</dd>
        <dt>Leiloeiro</dt><dd>SOLD Leilões</dd><dt>Situação</dt><dd>{status}</dd>
        <dt>Localização</dt><dd>{local}</dd></dl><span>Lance R$ 100.000,00</span>""")


class TestTerceirizadas(TestCase):
    def test_uem_nao_inventa_versao_nem_converte_horas_em_km(self):
        url = t.CONSULTAS["uem", t.PREFIXO + "uem"]
        link = "https://www.uem.com.br/seminovo/exemplo/"
        nome = "CAVALO MECÂNICO AXOR 3344S6X4"
        lista = pagina(
            url,
            f"""<h3>Seminovos U&amp;M</h3><div class="elementor-loop-container">
        <div class="e-loop-item seminovo"><h2><a href="{link}">{nome}</a></h2>
        Ano: 2015 Horas: 11.270 R$ 300.000,00<h2>Parauapebas - PA</h2></div></div>""",
        )
        ficha = pagina(
            link,
            f"""<h2>{nome}</h2>Ano/Year/Año: 2015 Horas/Hours/Horas: 11.270
            <h2>Parauapebas - PA</h2>Status: OPERACIONAL R$ 300.000,00 Português""",
        )

        def ler(f, cartao=lista):
            return consulta("uem", Mock(side_effect=[cartao, f]))

        _, [r] = ler(ficha)
        self.assertEqual(
            (r["motivo"], r["tracao"], r["municipio"]),
            ("ficha_incompleta", "6x4", c.PARAUAPEBAS),
        )
        self.assertNotIn("km", r)
        _, [r] = ler(ficha.replace("Status:", "Km: 183.425 Status:"))
        self.assertEqual(
            (r["km"], r["modelo"], r["exibido_centavos"]), (183425, para.AXOR, 30000000)
        )
        self.assertEqual(
            ler(ficha.replace("Parauapebas - PA", "Matias Barbosa - MG")), (1, [])
        )
        for outro in ("MERCEDes BENZ 3344S", "AXOR 3344S 6x2", "AXOR 3344K6X4"):
            self.assertEqual(
                ler(ficha.replace(nome, outro), lista.replace(nome, outro)), (1, [])
            )

    def test_mills_verifica_data_local_e_preco(self):
        url = t.CONSULTAS["mills", t.PREFIXO + "mills"]
        link = "https://seminovos.mills.com.br/products/xf"
        lista = pagina(
            url,
            """<main><h1>Caminhões</h1>Filtros 1 item<product-card>
        <a class="product-card__link" href="/products/xf?variant=236"></a><h3>DAF XF 530</h3>
        Ano: 2021 Local: Canaã dos Carajás / PA R$ 400.000,00</product-card></main>""",
        )
        ficha = pagina(
            link,
            """<main><h1>DAF XF 530</h1>Ano: 2021 Local: Canaã dos Carajás / PA
        Km: 210.000 Horímetro: 3.000 R$ 400.000,00 Fale com um vendedor</main>""",
        )
        ler = Mock(side_effect=[lista, ficha])
        _, [r] = consulta("mills", ler)
        self.assertEqual(
            (r["modelo"], r["municipio"], r["km"]), (para.XF, c.CANAA, 210000)
        )
        ler.assert_called_with(link)
        for erro in (ficha.replace("2021", "2022"), ficha.replace(" / PA", " / SP")):
            self.assertEqual(
                consulta("mills", Mock(side_effect=[lista, erro])), (1, [])
            )
        _, [r] = consulta(
            "mills", Mock(side_effect=[lista, ficha.replace("400.000", "444.000")])
        )
        self.assertEqual(r["motivo"], "ficha_incompleta")
        with self.assertRaises(ValueError):
            consulta("mills", Mock(return_value=lista.replace("1 item", "2 itens")))

    def test_mf_rural_confere_o_vinculo_da_ficha_com_a_loja(self):
        url = t.CONSULTAS["mfrural", t.PREFIXO + "vix"]
        link = "https://www.mfrural.com.br/detalhe/424/meteor"
        nome = "Meteor 29.520 Ano 2022"
        lista = pagina(
            url,
            f"""<h1>VIX Seminovos</h1><div class="categorias__produtos__section">
        <li class="products__container-item"><a href="{link}"><div class="products__container-link">
        <h2 class="card-imagem-text">{nome}</h2><span>Marabá - PA</span>R$ 390.000</div></a></li></div>""",
        )
        ficha = pagina(
            link,
            f"""<h1>{nome}</h1><a href="{url}">Loja Oficial</a>
        <p class="tipo-cidade">Tipo: Usado Marabá/PA</p><div class="descricao-texto">150.000 km</div>
        <strong>R$ 390.000</strong> Fale com o anunciante""",
        )
        _, [r] = consulta("mfrural", Mock(side_effect=[lista, ficha]))
        self.assertEqual((r["modelo"], r["municipio"]), (para.METEOR, c.MARABA))
        self.assertEqual(
            consulta(
                "mfrural",
                Mock(side_effect=[lista, ficha.replace("vixseminovos", "outra")]),
            ),
            (1, []),
        )
        with self.assertRaises(ValueError):
            consulta("mfrural", Mock(return_value=lista.replace("VIX", "Outra")))

    def test_rxmaq_sede_nao_prova_local_do_veiculo(self):
        loja = urlsplit(t.CONSULTAS["rxmaq", t.PREFIXO + "vix"]).path
        lista = """<h1>Vix Seminovos</h1><a href="/listings/new">Anunciar</a>
          <a href="/listings/abc"><h3>DAF XF 530</h3><span>R$ 401.000</span><span>MARABÁ , PA</span></a>"""
        ficha = f"""<h1>DAF XF 530</h1>VIX LOGÍSTICA S/A MARABÁ , PA Fale com o anunciante
        <a href="{loja}">Acessar página da loja</a>Descrição Ano: 2021/2022 Status: Operacional
        Contador: 201.123 Km Preço: R$ 401.000,00 Análise de crédito"""

        def rodar(obs):
            return consulta(
                "rxmaq",
                Mock(
                    side_effect=[lista, ficha.replace("Descrição", "Descrição " + obs)]
                ),
            )

        _, [pendente] = rodar("")
        self.assertEqual(
            (pendente["municipio"], pendente["motivo"]), ("", "verificar_local")
        )
        self.assertEqual(rodar("Veículo em São Luís/MA"), (1, []))
        _, [r] = rodar("Veículo em Marabá/PA")
        self.assertEqual(
            (r["km"], r["ano_informado"], r["tipo_ano"]), (201123, 2022, "modelo")
        )
        self.assertEqual(
            consulta(
                "rxmaq", Mock(side_effect=[lista, ficha.replace(loja, "/stores/outra")])
            ),
            (1, []),
        )

    def test_locar_nao_conta_modelos_ilustrativos(self):
        lista = "<main>Equipamentos a Venda Fotos meramente ilustrativas. Cavalo Mecânico modelos similares</main>"
        self.assertEqual(consulta("locar", Mock(return_value=lista)), (0, []))
        for alteracao in ("Cavalo Mecânico 3344S", "Cavalo Mecânico R$ 320.000", ""):
            with self.assertRaises(ValueError):
                consulta(
                    "locar",
                    Mock(return_value=lista.replace("Cavalo Mecânico", alteracao)),
                )

    def test_sold_obriga_comitente_local_e_status(self):
        link = t.SOLD + "/123"
        titulo = "Cavalo mecânico Axor 3344S6X4"

        def abrir(**dados):
            return t.lote(link, titulo, Mock(return_value=ficha_lote(titulo, **dados)))

        r = abrir()
        self.assertEqual(
            (r["modelo"], r["tracao"], r["motivo"], r["codigo"]),
            (para.AXOR, "6x4", "lote", "makro-123"),
        )
        self.assertNotIn("exibido_centavos", r)
        self.assertEqual(abrir(local="")["motivo"], "verificar_local")
        self.assertEqual(
            abrir(
                empresa="VIX LOGÍSTICA S/A", local="Canaã dos Carajás - PA - PA/Pará"
            )["municipio"],
            c.CANAA,
        )
        for caso in (
            {"empresa": "Outra — Makro"},
            {"status": "Vendido"},
            {"local": "Pompéu - MG/Minas Gerais"},
            {"local": "Marabá - SP/São Paulo"},
            {"empresa": ""},
        ):
            self.assertIsNone(abrir(**caso))
        for nome in (
            "AXOR 3344K6X4",
            "AXOR 3344S",
            "Mercedes 3344S6X4",
            "Axor 3344 S 6x2",
            "Sucata VW Meteor 29.520",
        ):
            self.assertIsNone(t.lote(link, nome, Mock(side_effect=AssertionError)))

    def test_sold_cruza_lotes_e_links_e_confere_paginacao(self):
        def parte(i, codigo, nome):
            return f"""<h1>SOLD Leilões: leilões de veículos</h1>Filtrando por SOLD Leilões × 2 lotes · página {i} de 2
              <article id="lote-{codigo}"></article>
              <a class="line-clamp-2" href="/lote/{codigo}?de=voltar">{nome}</a>"""

        nome = "VW Meteor 29.520 6x4"
        primeira = (
            parte(1, "a", "Motor avulso DAF XF 530")
            + '<a href="/veiculos/leiloeiro/sold?pagina=2">Próxima</a>'
        )
        segunda = parte(2, "b", nome)
        abrir = Mock(side_effect=[html(primeira), html(segunda), ficha_lote(nome)])
        total, [r] = t.sold(abrir)
        self.assertEqual(
            (total, r["modelo"], r["url"]),
            (2, para.METEOR, "https://todosleiloes.com.br/lote/b"),
        )
        self.assertEqual(abrir.call_args_list[1].args, (t.SOLD + "?pagina=2",))
        for erro in (
            parte(2, "a", nome),
            segunda.replace("2 lotes", "3 lotes"),
            segunda.replace("lote-b", "lote-c"),
            segunda.replace("SOLD", "Outro"),
            segunda.replace("/lote/b", "https://outra.invalid/lote/b"),
        ):
            with self.assertRaises(ValueError):
                t.sold(Mock(side_effect=[html(primeira), html(erro)]))

    def test_proxima_janela_retomada_e_limite_de_acesso(self):
        feitas = [
            (f, b, 0, None) for f, b in n.CARAJAS if f not in ("locar", "todosleiloes")
        ]
        gravar = Mock(return_value=0)
        pesquisar = Mock(return_value=(0, []))
        with patch("time.monotonic", side_effect=[0, 1, 88]):
            r = n.coletar(
                feitas, gravar, consulta=pesquisar, janela=165, somente_carajas=True
            )
        self.assertEqual(r["todosleiloes/" + t.PREFIXO + "sold"], "pendente")
        pesquisar.assert_called_once()
        feitas.append(("locar", t.PREFIXO + "locar", 0, None))
        proibida = Mock(side_effect=PermissionError)
        r = n.coletar(
            feitas, gravar, consulta=proibida, janela=165, somente_carajas=True
        )
        self.assertEqual(r["todosleiloes/" + t.PREFIXO + "sold"], "restrito")
        gravar.assert_called_with(
            "todosleiloes", t.PREFIXO + "sold", 0, [], "AcessoRestrito"
        )
        feitas.append(("todosleiloes", t.PREFIXO + "sold", 0, "AcessoRestrito"))
        self.assertEqual(
            n.coletar(feitas, gravar, consulta=proibida, somente_carajas=True), {}
        )
        proibida.assert_called_once()

    def test_relatorio_somente_das_terceirizadas_e_leilao_nunca_vira_preco(self):
        dia = "2026-12-22"
        with (
            TemporaryDirectory() as pasta,
            closing(historico.conectar(Path(pasta) / "base.db")) as db,
        ):
            r = c.venda(
                "https://teste.invalid/x",
                "x",
                "DAF XF 530",
                "2023",
                "144000",
                34000000,
                "Veículo em Marabá/PA",
            )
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
                [dict(r, codigo="outro", uf="SP", km=200000)],
            )
            n.salvar(db, dia, "mills", t.PREFIXO + "mills", 0, [], "TimeoutError")
            chamadas = [
                (
                    "todosleiloes",
                    t.PREFIXO + "sold",
                    2,
                    [r, dict(r, codigo="uem-1", motivo="lote")],
                ),
                ("mills", t.PREFIXO + "mills", 1, [r]),
                ("locar", t.PREFIXO + "locar", 0, []),
                ("tora", "carajas/frota", 0, []),
            ]
            self.assertEqual(sum(n.importar(db, dia, chamadas).values()), 1)
            self.assertEqual(n.importar(db, dia, chamadas), {})
            self.assertEqual(
                db.execute("select fonte from ofertas_regionais").fetchall(),
                [("mills",)],
            )
            linhas = list(csv.DictReader(t.relatorio(db, dia).splitlines()))
            self.assertEqual(len(linhas), 4)
            self.assertEqual(
                [a["registros_examinados"] for a in linhas], ["", "", "1", "2"]
            )
            self.assertEqual(linhas[-1]["lotes_locais"], "1")
            self.assertEqual(linhas[-1]["novos_anuncios"], "0")
            self.assertEqual(len(t.relatorio(db, "2026-12-23").splitlines()), 1)
