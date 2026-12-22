import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup

from openpesados import bancos, descricoes, historico, marcas, redes, top20
from openpesados import venda_direta as vd
from openpesados import volksconfia as vw

DIA = "2026-12-22"
AXOR = "Mercedes-Benz Axor 2545 S 6x2"
USADO = "https://schema.org/UsedCondition"
DISPONIVEL = "https://schema.org/InStock"
AD = "https://addianteseminovos.com.br/seminovos/accelo-1117"
CODIGO = "cx123456789abcdef"
LOTE = "https://todosleiloes.com.br/lote/" + CODIGO


def pagina(html):
    return BeautifulSoup(html, "html.parser")


def consulta(fonte, catalogo, fichas, filtro=None):
    busca = filtro or next(iter(vd.CONSULTAS[fonte]))
    ler = {vd.CONSULTAS[fonte][busca]: catalogo, **fichas}.__getitem__
    return marcas.pesquisar(fonte, busca, set(), ler, ler)


def locadora(preco="305000.00", km=35000, moeda="BRL"):
    nome = "Mercedes-Benz Accelo 1117 4x2"
    catalogo = f'1 modelo 2 unidades disponíveis <a href="{AD}"><h3>{nome}</h3>A partir de R$ 290.000</a>'
    grupo = {
        "url": AD,
        "@type": "AggregateOffer",
        "availability": DISPONIVEL,
        "offerCount": 2,
        "lowPrice": 290000,
        "offers": [],
    }
    for valor, leitura in (("290000.00", 0), (preco, km)):
        grupo["offers"].append(
            {
                "itemCondition": USADO,
                "availability": DISPONIVEL,
                "priceCurrency": moeda,
                "price": valor,
                "url": AD,
                "itemOffered": {
                    "productionDate": "2025",
                    "vehicleModelDate": "2026",
                    "mileageFromOdometer": {"value": leitura, "unitCode": "KMT"},
                },
            }
        )
    dados = {
        "@type": ["Vehicle", "Product"],
        "name": nome,
        "url": AD,
        "itemCondition": USADO,
        "driveWheelConfiguration": "4x2",
        "offers": grupo,
    }
    ficha = f"""<script type="application/ld+json">{json.dumps(dados)}</script>
    <h1>{nome}</h1><aside>2025/2026 0 km R$ 290.000</aside>
    <button>2025/2026 0 km R$ 290.000</button><button>2025/2026 35.000 km R$ 305.000</button>"""
    return consulta("addiante", catalogo, {AD: ficha})


def lote(vendedor="Banco Mercedes-Benz S.A."):
    topo = "<h1>Leilão de Mercedes-Benz Axor</h1>"
    base = bancos.TODOS + "mercedes-benz/axor"
    inicio = (
        topo
        + '<a href="/lote/cx123456789abcdef1">Axor 2544</a><a href="?pagina=2">Próxima</a>'
    )
    fim = (
        topo
        + f'<a href="/lote/{CODIGO}?de=1">1/9</a><a href="/lote/{CODIGO}">{AXOR}</a>'
    )
    detalhe = f"""<link rel="canonical" href="{LOTE}"><h1>{AXOR}</h1>
    <dl><dt>Comitente</dt><dd>{vendedor}</dd></dl><footer>Financie com Banco Volkswagen</footer>"""
    return consulta(
        "todosleiloes",
        inicio,
        {base + "?pagina=2": fim, LOTE: detalhe},
        vd.PREFIXO + "axor",
    )


class Direta(unittest.TestCase):
    def test_grupo_por_unidade_sem_menor_preco_nem_zero_km(self):
        v = locadora()
        self.assertEqual((v.cartoes, len(v.itens)), (2, 1))
        r = v.itens[0]
        self.assertEqual(
            (r["modelo"], r["ano_informado"], r["km"], r["exibido_centavos"], r["uf"]),
            (redes.ACCELO, 2026, 35000, 30500000, "NI"),
        )
        self.assertTrue(descricoes.validar_url(dict(r, fonte="addiante")))
        for visita in (locadora("290000"), locadora(km=42000), locadora(moeda="USD")):
            self.assertFalse(visita.itens)

    def test_volksconfia_exige_marca_ano_preco_e_modelo_da_ficha(self):
        card = pagina("""<div class="p-3"><h3>18-260 Constellation 4x2</h3><p>R$ 420.000</p>
                      Ano do Modelo 2023<a href="/vehicle/15">Detalhes</a></div>""")
        valores = (
            ("Marca", "Volkswagen"),
            ("Ano de Fabricação", "2023"),
            ("Ano do Modelo", "2024"),
            ("Distância Percorrida", "40.000 km"),
        )
        spec = "".join(
            f'<div class="flex"><span>{k}</span><span>{v}</span></div>'
            for k, v in valores
        )
        html = f"<div><h1>18-260 Constellation 4x2</h1>R$ 420.000</div><div><h2>Ficha Técnica</h2>{spec}</div>"
        dados = vw.cartoes(card)["15"]
        r = vw.ficha("15", *dados, pagina(html))
        self.assertEqual(
            (r["modelo"], r["ano_cartao"], r["ano_informado"]), (redes.VW, 2023, 2024)
        )
        for dado, novo in (
            ("Volkswagen", "Scania"),
            ("18-260", "17-260"),
            ("420.000", "400.000"),
            ("2024", "2026"),
        ):
            with self.assertRaises(ValueError):
                vw.ficha("15", *dados, pagina(html.replace(dado, novo)))

    def test_cosmar_axor_sem_misturar_actros_nem_outro_anuncio(self):
        url = "https://www.cosmar.com.br/seminovos/axor-232-41"
        topo = f'<a href="{url}"><h3>Axor 2545 S 6x2</h3>Por R$ 480.000</a>'
        html = f"""<link rel="canonical" href="{url}"><h2>Axor 2545 S 6x2</h2>
        Km rodados 19.000 Ano de fabricação 2025 Ano do modelo 2026
        <h2>Observações do vendedor</h2><div>Revisado</div><h3>Vendido</h3>"""
        v = consulta("cosmar", topo, {url: html})
        self.assertEqual(v.itens[0]["modelo"], redes.AXOR)
        for outro in ("Actros 2545 S 6x2", "Axor 2545 6x2", "Axor 2545 S 6x4"):
            self.assertFalse(
                consulta(
                    "cosmar", topo, {url: html.replace("Axor 2545 S 6x2", outro)}
                ).itens
            )
        with self.assertRaises(ValueError):
            consulta("cosmar", topo.replace("www.cosmar.com.br", "fora.invalid"), {})

    def test_tiete_confere_valores_e_km(self):
        url = "https://www.tiete.com.br/seminovos/vw-18-260-1234"
        topo = f'<li class="used-models-card"><a href="{url}"></a><div class="card__title">Caminhão VW 18.260</div>R$ 390.000</li>'
        campos = (
            ("Marca", "Volkswagen"),
            ("Modelo", "Constellation 18.260 4x2"),
            ("Ano/Modelo", "2023/2024"),
            ("Quilometragem", "60.100 km"),
        )
        html = (
            '<div class="used-vehicles-showcase__price-value">R$ 390.000</div>'
            + "".join(
                f'<li class="used-vehicles-showcase__content-info-list-item"><span>{k}</span><strong>{v}</strong></li>'
                for k, v in campos
            )
        )
        self.assertEqual(consulta("tiete", topo, {url: html}).itens[0]["km"], 60100)
        self.assertFalse(
            consulta("tiete", topo, {url: html.replace("390.000", "395.000")}).itens
        )

    def test_sulpasso_exige_vitrine_e_odometro(self):
        url = "https://www.sulpassocaminhoes.com.br/seminovos/16-seminovos/produtos/42-vw.html"
        topo = f'<div class="uk-card-body"><h3>VW 18.260</h3>R$: 300.000<a href="{url}">Ver</a></div>'
        campos = (
            ("Modelo", "VW Constellation 18.260 2024"),
            ("Preço", "R$: 300.000"),
            ("Quilometragem", "55.000 km"),
        )
        html = "".join(
            f'<div class="el-title">{k}</div><div class="el-content">{v}</div>'
            for k, v in campos
        )
        self.assertEqual(
            consulta("sulpasso", topo, {url: html}).itens[0]["tipo_ano"], "informado"
        )
        self.assertFalse(
            consulta(
                "sulpasso", topo, {url: html.replace("Quilometragem", "Contato")}
            ).itens
        )
        self.assertFalse(
            consulta("sulpasso", topo.replace("18.260", "17.260"), {}).itens
        )

    def test_peres_diesel(self):
        url = (
            "https://www.peresdieselseminovos.com.br/19/DetalhesVeiculo.aspx?veiculo=43"
        )
        topo = """<div class="cards"><div class="card"><a class="card-link" href="DetalhesVeiculo.aspx?veiculo=43">
         <div class="card-title">Mercedes-Benz MB 1117</div><div class="card-price">R$ 360.000</div></a></div></div>"""
        html = f"""<link rel="canonical" href="{url}"><h1 class="product-model">Mercedes-Benz Accelo 1117 2025/2025</h1>
         <div class="product-specs"><p><strong>Ano</strong>2025</p><p><strong>Ano do Modelo</strong>2025</p>
         <p><strong>Quilometragem</strong>51000</p><p><strong>Tração</strong>4x2</p></div>
         <p class="price-current">R$ 360.000</p>"""
        self.assertEqual(
            consulta("peres_diesel", topo, {url: html}).itens[0]["codigo"], "43"
        )

    def test_separa_banco_vendedor_de_financiamento(self):
        v = lote()
        self.assertEqual((v.cartoes, v.itens, v.paginas), (2, [], {}))
        self.assertEqual(v.lotes[0]["banco"], "Banco Mercedes-Benz")
        self.assertFalse(lote("Outro anunciante").lotes)
        for nome in (
            "Actros 2545 S",
            "Accelo 1017",
            "VW 17.260",
            "MB 1117",
            "Axor 2545 S 6x4",
        ):
            self.assertIsNone(bancos.alvo(nome))
        self.assertEqual(bancos.alvo("Volkswagen Constellation 18.260"), redes.VW)
        self.assertEqual(bancos.alvo("MB Accelo 1117"), redes.ACCELO)
        html = '<div class="lote__vendedor"><strong>Banco Volkswagen S/A</strong></div>'
        self.assertEqual(bancos.vendedor("leilo", pagina(html)), "Banco Volkswagen")
        with self.assertRaises(ValueError):
            consulta("leilo", "<h1>Leilão de Pesados</h1>39 lotes 53 em estoque", {})

    def test_quilometragem_baixa_exige_proximidade_de_preco_e_ano(self):
        item = dict(locadora().itens[0], km=4070)
        outro = dict(item, km=4030, exibido_centavos=30502000)
        self.assertEqual(vd.situacao(item, [outro], False), "revisar")
        for diferente in (
            dict(outro, km=8000),
            dict(outro, ano_informado=2025),
            dict(outro, exibido_centavos=30200000),
        ):
            self.assertEqual(vd.situacao(item, [diferente], False), "incluida")

    def test_nao_conta_republicacao_ou_leilao_na_amostra(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = historico.conectar(Path(temp.name) / "amostra.db")
        self.addCleanup(db.close)
        v = locadora()
        origem = {
            "fonte": "maquinas",
            "modelo": redes.ACCELO,
            "busca": "01",
            "segmento": "Médio",
        }
        top20.registrar(db, DIA, origem, 1, [dict(v.itens[0], codigo="1")])
        visitas = [v, lote()]
        self.assertEqual(sum(marcas.salvar(db, DIA, visitas).values()), 0)
        self.assertEqual(marcas.salvar(db, DIA, visitas), {})
        self.assertEqual(
            db.execute("SELECT COUNT(*) FROM amostra_regional").fetchone(), (1,)
        )
        self.assertEqual(
            db.execute(
                "SELECT situacao,exibido_centavos FROM triagem_direta ORDER BY 1"
            ).fetchall(),
            [("leilao_banco", None), ("republicacao_provavel", 30500000)],
        )
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute(
                "UPDATE triagem_direta SET exibido_centavos=1 WHERE banco IS NOT NULL"
            )
        self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
