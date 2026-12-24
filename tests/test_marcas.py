import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from openpesados import aplicacoes, descricoes, historico, marcas, top20
from openpesados import ofertas_marcas as fichas

DIA = "2026-12-22"
NOME = "Mercedes-Benz Axor 2545 S 6x2"
LINK = "https://selectrucks.com.br/caminhao-seminovo-usado/mb-axor-123"
CARD = f"""<p class="est-count">1 veículo encontrado</p>
<article class="est-card" data-tipo="Seminovo" data-preco="500000">
<span class="est-tt">{NOME}</span><span class="est-loc">Goiânia (GO)</span>
<p class="est-specs">2025/2026 42.100 km 6x2</p><a class="est-cta" href="{LINK}">Ver</a></article>"""
HTML = f"""<link rel="canonical" href="{LINK}"><h1 class="ein-h1">{NOME}</h1>
<ul class="ein-meta"><li>Goiânia (GO)</li><li>2025/2026</li><li>42.100 km</li></ul>
<dl class="ein-fg">Ano 2025/2026 KM 42.100 km Cidade Goiânia (GO) Tração 6x2</dl>
<p class="ein-preco-v">R$ 500.000</p>
<div class="ein-sobre"><div class="ein-desc">Revisado na oficina</div></div>
<footer>Renovação da nossa frota de mineração</footer>"""


def consulta(fonte="selectrucks", lista=CARD, url=LINK, html=HTML):
    ler = {marcas.CATALOGOS[fonte]: lista, url: html}.__getitem__
    return marcas.pesquisar(fonte, "marcas/estoque", set(), ler, ler)


def estrutura(objeto):
    return '<script type="application/ld+json">' + json.dumps(objeto) + "</script>"


def proxima(dados):
    return (
        '<script id="__NEXT_DATA__" type="application/json">'
        + json.dumps({"props": {"pageProps": dados}})
        + "</script>"
    )


def oferta(url):
    return {
        "availability": "https://schema.org/InStock",
        "priceCurrency": "BRL",
        "price": 500000,
        "itemCondition": "https://schema.org/UsedCondition",
        "url": url,
    }


class Leitura(unittest.TestCase):
    def test_recorte_e_prioridade(self):
        self.assertEqual(len(marcas.MODELOS), 17)
        self.assertLessEqual(marcas.MODELOS, set(aplicacoes.modelos()))
        self.assertEqual(set(marcas.CATALOGOS), set(fichas.ROTAS))
        self.assertTrue(all("2545" in k for k in list(marcas.FILTROS)[:2]))
        for nome in (NOME, "MB AXOR 2545S 6x2T", "M.Benz Axor 2545 S 6×2"):
            self.assertEqual(fichas.modelo(nome), fichas.AXOR)
        for nome in (
            "MB Axor 2545",
            "MB Axor 2545 LS",
            "MB Actros 2545 S",
            NOME + " ou 2544",
            NOME + " 6x4",
            "Mercedes Axor 2545S 6x4T",
            "Axor 2545 S",
        ):
            self.assertIsNone(fichas.modelo(nome), nome)
        for nome in marcas.MODELOS:
            self.assertEqual(fichas.modelo(nome), nome)

    def test_selectrucks_confere_ficha_individual_e_tracao(self):
        r = consulta().itens[0]
        self.assertEqual(
            (
                r["modelo"],
                r["tracao"],
                r["ano_informado"],
                r["km"],
                r["exibido_centavos"],
                r["uf"],
            ),
            (fichas.AXOR, "6x2", 2026, 42100, 50000000, "GO"),
        )
        self.assertTrue(descricoes.validar_url(dict(r, fonte="selectrucks")))
        for antes, depois in (
            ("Tração 6x2", "Tração 6x4"),
            ("500.000", "555.000"),
            ("Revisado", "Reservado"),
            ("2545 S", "2545"),
            ("GO", "MT"),
            (LINK, LINK + "4"),
        ):
            self.assertFalse(consulta(html=HTML.replace(antes, depois)).itens)
        for antes, depois in [("6x2", ""), ("42.100", "1"), ("2025/2026", "2022/2026")]:
            self.assertFalse(
                consulta(
                    lista=CARD.replace(antes, depois), html=HTML.replace(antes, depois)
                ).itens
            )
        with self.assertRaises(ValueError):
            consulta(lista=CARD.replace("1 veículo", "2 veículos"))
        with self.assertRaises(ValueError):
            consulta(lista=CARD.replace("selectrucks.com.br", "externo.invalid"))

    def test_napista_confere_termo_estado_e_condicao(self):
        filtro = next(iter(marcas.FILTROS))
        busca = "marcas/" + filtro
        codigo = "aaaa1111-bb22-cc33-dd44-eeeeee555555"
        url = "https://napista.com.br/anuncios/" + codigo
        v = {
            "id": codigo,
            "versionName": NOME,
            "makeName": "Mercedes-Benz",
            "modelName": "Axor",
            "mileage": 42100,
            "newVehicle": False,
            "price": 500000,
            "manufacturedYear": 2025,
            "modelYear": 2026,
            "location": {"city": "Goiânia", "uf": "GO"},
        }

        def testar(termo=marcas.FILTROS[filtro], vistos=None, **alteracoes):
            vitrine = proxima(
                {"searchResult": {"nlTerms": termo, "offersTotal": 1, "offers": [v]}}
            )
            vitrine += f'<a href="/anuncios/{codigo}">{NOME} Goiânia, GO R$ 500.000</a>'
            detalhe = dict(v, status="PUBLISHED", category={"code": "TRUCK"})
            detalhe.update(alteracoes)
            dados = proxima({"offer": {"offer": detalhe}}) + f"<h1>{NOME}</h1>"
            ler = {marcas.CONSULTAS["napista"][busca]: vitrine, url: dados}.__getitem__
            return marcas.pesquisar(
                "napista", busca, vistos if vistos is not None else set(), ler
            )

        vistos = set()
        r = testar(vistos=vistos).itens[0]
        self.assertEqual((r["modelo"], r["uf"], r["km"]), (fichas.AXOR, "GO", 42100))
        self.assertEqual(testar(vistos=vistos).itens, [])
        for alteracoes in (
            {"status": "SOLD"},
            {"location": {"city": "Goiânia", "uf": "MT"}},
            {"newVehicle": True},
            {"price": 1},
        ):
            self.assertFalse(testar(**alteracoes).itens)
        with self.assertRaises(ValueError):
            testar(termo="pesados")
        v["mileage"] = 0
        self.assertFalse(testar().itens)

    def test_napista_complementos_por_versao_e_retomada(self):
        for filtro, modelos in marcas.COMPLEMENTOS.items():
            self.assertIn("marcas/" + filtro, marcas.CONSULTAS["napista"])
            self.assertLessEqual(set(modelos), set(aplicacoes.modelos()))
        nome = "Daf Xf Ftt530 6x4 Space Cab"
        self.assertEqual(fichas.modelo("Daf Xf Fts480 6x2"), "DAF/XF 480")
        for invalido in ("Daf Xf Ftt530 6x2", "Daf Xf Fts 480 6x4", nome + " 480"):
            self.assertIsNone(fichas.modelo(invalido))
        codigo = "aaaa1111-bb22-cc33-dd44-eeeeee555555"
        oferta = {
            "id": codigo,
            "versionName": nome,
            "makeName": "Daf",
            "modelName": "XF",
            "mileage": 84000,
            "newVehicle": False,
            "price": 420000,
            "manufacturedYear": 2023,
            "modelYear": 2024,
            "location": {"city": "Brasília", "uf": "DF"},
        }
        consulta = "marcas/daf/xf/530"
        prontas = [
            (f, b, None)
            for f, buscas in marcas.CONSULTAS.items()
            for b in buscas
            if b != consulta
        ]
        abertas = []

        def ler(url):
            if url.startswith("https://napista.com.br/busca/"):
                termo = "daf xf " + url[-3:]
                itens = {"nlTerms": termo, "offersTotal": 1, "offers": [oferta]}
                return proxima({"searchResult": itens}) + (
                    f'<a href="/anuncios/{codigo}">{nome} Brasília, DF R$ 420.000</a>'
                )
            abertas.append(url)
            item = dict(oferta, status="PUBLISHED", category={"code": "TRUCK"})
            return proxima({"offer": {"offer": item}}) + f"<h1>{nome}</h1>"

        # O portal também sugere um 530 na busca do 480.
        outra = marcas.pesquisar("napista", "marcas/daf/xf/480", set(), ler)
        self.assertEqual(outra.itens, [])
        salvo = [("napista", codigo)]
        repetida = marcas.coletar(prontas, ler, existentes=salvo)[0]
        self.assertEqual((repetida.cartoes, repetida.itens, abertas), (1, [], []))
        novo = marcas.coletar(prontas, ler, existentes=[("outra", codigo)])[0]
        self.assertEqual(len(abertas), 1)
        item = novo.itens[0]
        self.assertEqual(
            (item["modelo"], item["tipo_veiculo"], item["tracao"]),
            ("DAF/XF 530", "Cavalo mecânico", "6x4"),
        )

        def removida(url):
            if "/anuncios/" in url:
                raise HTTPError(url, 410, "", {}, None)
            return ler(url)

        retirada = marcas.coletar(prontas, removida)[0]
        self.assertEqual((retirada.erro, retirada.itens), (None, []))

    def test_fim_da_janela_deixa_filtro_incompleto_pendente(self):
        alvo = {"selectrucks": marcas.CONSULTAS["selectrucks"]}
        ler = {marcas.CATALOGOS["selectrucks"]: CARD, LINK: HTML}.__getitem__
        with patch.object(marcas, "CONSULTAS", alvo):
            with patch.object(marcas, "monotonic", side_effect=[0, 0, 2]):
                self.assertEqual(marcas.coletar([], ler, janela=1), [])
            self.assertEqual(len(marcas.coletar([], ler)[0].itens), 1)

    def test_frota_sem_local_ou_quilometragem_e_republicacao(self):
        url = "https://www.rodoevertonseminovos.com.br/19/DetalhesVeiculo.aspx?veiculo=123"
        card = f"""<div class="cards"><div class="card"><a class="card-link" href="{url}"></a>
          <h3 class="card-title">SCANIA SCANIA R460</h3><p class="card-price">R$ 500.000</p></div></div>"""
        html = f"""<link rel="canonical" href="{url}"><h1 class="product-model">Scania R460 2023/2024</h1>
         <div class="product-specs"><p><strong>Ano</strong> 2023</p><p><strong>Ano do Modelo</strong> 2024</p>
         <p><strong>Tração</strong> 6x2</p></div><div class="price-current">R$ 500.000</div>"""
        r = consulta("rodoeverton", card, url, html).itens[0]
        self.assertEqual((r["modelo"], r["uf"], r["km"]), ("SCANIA/R 460", "NI", None))
        outro = dict(
            r,
            fonte="maquinas",
            url="https://www.maquinasdeconstrucao.com.br/veiculo/sc/rodoeverton-seminovos/123",
        )
        self.assertTrue(marcas.repetida("rodoeverton", r, [outro]))
        self.assertFalse(marcas.repetida("rodoeverton", r, [dict(outro, codigo="456")]))

    def test_g10_exige_estoque_ativo(self):
        url = "https://www.g10seminovos.com.br/produtos/axor-123/"
        card = f'<div class="js-item-product"><a class="js-item-name" href="{url}?ordem=2">{NOME}</a></div>'
        html = f"""<link rel="canonical" href="{url}"><h1 class="product-name">{NOME}</h1>
            <div class="product-description">Ano de fabricação 2025 Ano do modelo 2026 Quilometragem 42100 km</div>"""
        dados = estrutura(
            {
                "@type": "WebPage",
                "mainEntity": {"@type": "Product", "offers": oferta(url), "name": NOME},
            }
        )
        self.assertEqual(consulta("g10", card, url, html + dados).itens[0]["km"], 42100)
        self.assertFalse(
            consulta(
                "g10", card, url, html + dados.replace("InStock", "OutOfStock")
            ).itens
        )

    def test_codema_exige_serie_r_da_ficha(self):
        url = "https://www.codemaseminovos.com.br/estoque/scania-r460-123"
        card = f"""1 resultado <a class="c-stock-card__body-vdp-link" href="{url}">
            <div class="c-stock-card__title">RH460 6x2</div><div class="c-stock-card__year">2022/2023</div>
            <p class="c-stock-card__km">240.000 km</p><p class="c-stock-card__price">R$ 500.000</p>
            <p class="c-stock-card__location">Lages</p></a>"""
        dados = {
            "@type": ["Car"],
            "offers": oferta(url),
            "name": "Scania R460 6x2",
            "brand": {"name": "Scania"},
            "url": url,
            "model": "R460",
            "vehicleConfiguration": "6x2",
            "mileageFromOdometer": {"unitCode": "KMT", "value": 240000},
            "productionDate": 2022,
            "vehicleModelDate": 2023,
            "description": "Veículo localizado Lages SC",
        }
        html = f'<link rel="canonical" href="{url}"><h1 class="vehicle-detail-version">RH460 6x2</h1>'
        self.assertEqual(
            consulta("codema", card, url, html + estrutura(dados)).itens[0]["uf"], "SC"
        )
        dados["model"] = "G460"
        self.assertFalse(consulta("codema", card, url, html + estrutura(dados)).itens)

    def test_carrosp_colapsa_dois_links_da_mesma_oferta(self):
        url = "https://www.carrosp.com.br/comprar/mercedes-benz/accelo/1117/2025/123/"
        nome = "Mercedes-Benz Accelo 1117"
        card = f'<a href="{url}">{nome}</a>' * 2
        dados = {
            "@type": "Vehicle",
            "offers": oferta(url),
            "name": nome,
            "mileageFromOdometer": {"unitCode": "KMT", "value": 24000},
            "vehicleModelDate": 2025,
        }
        html = f"""<link rel="canonical" href="{url}"><h1 class="desktop">{nome}</h1>
            <p class="mb-0">R$ 500.000</p><p class="mb-0">2025</p>
            <p class="mb-0">24.000 km</p><p class="mb-0">Franca/SP</p>""" + estrutura(
            dados
        )
        v = consulta("carrosp", card, url, html)
        self.assertEqual(
            (v.cartoes, len(v.itens), v.itens[0]["tipo_ano"]), (1, 1, "informado")
        )
        self.assertFalse(
            consulta("carrosp", card, url, html.replace("24.000", "25.000")).itens
        )

    def test_retomada_isola_falha_e_interrompe_bloqueio(self):
        feitas = [
            (f, b, None)
            for f, consultas in marcas.CONSULTAS.items()
            for b in consultas
            if f not in ("napista", "g10")
        ]

        def ler(url):
            if url == marcas.CATALOGOS["g10"]:
                raise TimeoutError
            raise HTTPError(url, 429, "", {}, None)

        vs = marcas.coletar(feitas, ler)
        self.assertEqual([v.erro for v in vs], ["TimeoutError", "AcessoRestrito"])
        feitas.extend((v.fonte, v.busca, v.erro) for v in vs)
        self.assertEqual([v.fonte for v in marcas.coletar(feitas, ler)], ["g10"])
        self.assertEqual(marcas.coletar([], ler, janela=0), [])


class Importacao(unittest.TestCase):
    def test_gravacao_idempotente_uso_e_relatorio(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = historico.conectar(Path(tmp.name) / "base.db")
        self.addCleanup(db.close)
        v = consulta()
        base = {
            "fonte": "maquinas",
            "modelo": fichas.AXOR,
            "busca": "1",
            "segmento": "Pesado",
        }
        r = dict(
            v.itens[0],
            codigo="456",
            km=200000,
            url="https://www.maquinasdeconstrucao.com.br/veiculo/go/456",
        )
        top20.registrar(db, DIA, base, 1, [r])
        self.assertEqual(marcas.salvar(db, DIA, [v]), {"selectrucks/marcas/estoque": 1})
        self.assertEqual(marcas.salvar(db, DIA, [v]), {})
        linha = db.execute(
            "SELECT vinculo,situacao_uso,preco_anunciado_brl FROM amostra_vinculos WHERE fonte='selectrucks'"
        ).fetchone()
        self.assertEqual(linha, ("sem_vinculo", "sem_evidencia", None))
        self.assertNotIn("Revisado na oficina", "".join(db.iterdump()))
        resumo = list(csv.DictReader(io.StringIO(marcas.relatorio(db, DIA))))
        self.assertEqual((len(resumo), resumo[0]["axor_2545s"]), (1, "1"))
        self.assertEqual(resumo[0]["revisao_km"], "0")
        self.assertEqual(len(marcas.relatorio(db, "2026-12-23").splitlines()), 1)
        outro = "2026-12-23"
        top20.registrar(db, outro, base, 1, [dict(r, km=42100)])
        self.assertEqual(
            marcas.salvar(db, outro, [v]), {"selectrucks/marcas/estoque": 0}
        )
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_complementar_fora_do_top20_preserva_km_e_sinaliza_revisao(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = historico.conectar(Path(tmp.name) / "base.db")
        self.addCleanup(db.close)
        v = consulta()
        base = {
            "fonte": "maquinas",
            "modelo": fichas.AXOR,
            "busca": "1",
            "segmento": "Pesado",
        }
        top20.registrar(db, DIA, base, 1, [dict(v.itens[0], codigo="456")])
        v.itens[0].update(
            modelo="M.BENZ/AXOR 3344S", tracao="6x4", ano_informado=2023, km=340
        )
        marcas.salvar(db, DIA, [v])
        self.assertEqual(
            db.execute("SELECT segmento,km FROM ofertas_regionais").fetchone(),
            ("Pesado", 340),
        )
        relatorio = next(csv.DictReader(io.StringIO(marcas.relatorio(db, DIA))))
        self.assertEqual(relatorio["revisao_km"], "1")
