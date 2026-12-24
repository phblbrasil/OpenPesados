import csv
import io
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

from openpesados import canais_norte as norte
from openpesados import descricoes, historico, marcas, top20
from openpesados.geografia import REGIOES

DIA = "2026-12-22"


def ld(d):
    return '<script type="application/ld+json">' + json.dumps(d) + "</script>"


def ler_fonte(fonte, base, fichas):
    chave, url = next(iter(norte.CONSULTAS[fonte].items()))
    ler = {url: base, **fichas}.__getitem__
    return marcas.pesquisar(fonte, chave, set(), ler, ler)


def anuncio(nome="SCANIA R440", quilometragem="125000", cidade="Mossoró"):
    base = next(iter(norte.CONSULTAS["daniel_rn"].values()))
    url = "https://www.danielcaminhoes.com.br/15/DetalhesVeiculo.aspx?&veiculo=880"
    topo = f'<h1 class="search__params">Localizado 1 veículo</h1><a href="{base}&amp;marca=24">SCANIA 1</a>'
    km = (
        f'<strong class="card__technical__information__value">{quilometragem}</strong>'
        if quilometragem
        else ""
    )
    vitrine = f"""<h1 class="search__params">Localizado 1 veículo</h1>
    <a class="card" href="{url}"><h2 class="card__title">{nome} 2022/2023</h2>
    Cavalo 6x2 {km} <span class="card__sell__value">R$ 580.000,00</span></a>"""
    dados = ld(
        {
            "@type": "AutoDealer",
            "address": {
                "addressLocality": "Mossoró",
                "addressRegion": "Rio Grande do Norte",
            },
        }
    )
    km = (
        f"<h2>Quilometragem <strong>{quilometragem}</strong></h2>"
        if quilometragem
        else ""
    )
    dados += f"""<h1 class="vehicle__title">{nome} 2022/2023</h1>
    <h1 class="vehicle__sell__value">R$ 580.000,00</h1>
    <address class="vehicle__store__address">{cidade}/Rio Grande do Norte</address>
    <div class="vehicle__technical__information"><h2>Ano <strong>2022</strong></h2>
    <h2>Ano do Modelo <strong>2023</strong></h2>
    <h2>Tração <strong>Cavalo 6x2</strong></h2>{km}</div>"""
    return ler_fonte("daniel_rn", topo, {base + "&marca=24": vitrine, url: dados})


class Canais(unittest.TestCase):
    def test_regioes_e_prioridades(self):
        ufs = {u for u, r in REGIOES.items() if r in {"Norte", "Nordeste"}}
        self.assertEqual(set(norte.UFS), ufs)
        for uf in ufs:
            self.assertIn(norte.PREFIXO + uf, marcas.CONSULTAS["mercadocaminhoes"])
            alvos = set().union(
                *(b["modelos"] for b in norte.FILTROS.values() if b["uf"] == uf)
            )
            self.assertLessEqual(set(norte.PRINCIPAIS), alvos)
        self.assertTrue(set(norte.PRINCIPAIS).isdisjoint(norte.OUTROS))
        for nome, alvo in zip(
            [
                "MB Axor 2545 S 6x2",
                "Mercedes-Benz Accelo 1117",
                "VW 18.260",
                "Scania R460 A 6x2",
                "Scania R560 A 6x4",
                "Scania R420",
                "Scania R450",
                "Scania R540",
                "VW 31.320",
                "VW 30.320",
                "Mercedes Benz Accelo 817",
            ],
            norte.PRINCIPAIS,
            strict=True,
        ):
            self.assertEqual(norte.modelo(nome), alvo)
        for nome in [
            "MB Actros 2545 S",
            "MB Axor 2545",
            "MB Axor 2545S 6x4",
            "Scania R450 ou R460",
            "Scania R124 460",
            "Scania R560 vendido",
        ]:
            self.assertIsNone(norte.modelo(nome))
        self.assertEqual(norte.modelo("Scania RN 500 6x4"), "SCANIA/RN 500")

    def test_unidade_de_venda_da_ficha(self):
        v = anuncio()
        r = v.itens[0]
        self.assertEqual(
            (r["uf"], r["criterio_uf"], r["km"]), ("RN", "loja_da_ficha", 125000)
        )
        self.assertEqual(v.paginas, {})
        self.assertFalse(anuncio(cidade="Natal").itens)
        self.assertIsNone(anuncio(quilometragem="").itens[0]["km"])
        self.assertEqual(anuncio("SCANIA R560").itens[0]["modelo"], "SCANIA/R560")
        self.assertTrue(descricoes.validar_url(dict(r, fonte="daniel_rn")))

    def test_bravo_confere_cidade_preco_ano_e_tracao(self):
        url = norte.BRAVO + "axor/"
        nome = "M.BENZ AXOR 2545 S 6X2"
        base = f'<a href="{url}" class="item"><span>Salvador – BA</span><span>Mercedes Benz</span><span>{nome}</span>2026 21.000 km R$ 620.000,00</a>'
        f = f"""<div class="section-single-content"><div class="container-left">
        <h1>{nome}</h1><div class="single-contato"><h5>Salvador – BA</h5></div>
        <div class="price">R$ 620.000,00</div>
        <div class="text"><h3>Ano / Modelo</h3><p>2026</p></div>
        <div class="text"><h3>Quilometragem</h3><p>21.000 km</p></div>
        </div></div>"""
        self.assertEqual(
            ler_fonte("bravo_ba", base, {url: f}).itens[0]["tracao"], "6x2"
        )
        for token in ("Salvador", "620.000", "21.000", "2026", "6X2"):
            self.assertFalse(
                ler_fonte("bravo_ba", base, {url: f.replace(token, "outro")}).itens
            )
        with self.assertRaises(ValueError):
            ler_fonte(
                "bravo_ba",
                base.replace("seminovos.bravocm.com.br", "externo.invalid"),
                {},
            )

    def test_reche_confronta_loja_anunciada_e_ficha(self):
        nome = "Mercedes-Benz Accelo 1117 4x2"
        loja = "https://recheseminovos.com.br/lojas/loja-1"
        url = "https://recheseminovos.com.br/estoque/accelo-1117-2025-aaaabbbb"
        bloco = "2024 / 2025 33.000 km R$ 350.000"
        lista = (
            ld(
                {
                    "@type": "ItemList",
                    "numberOfItems": 1,
                    "itemListElement": [{"name": nome, "url": url}],
                }
            )
            + f'<a href="{url}">{nome} {bloco}</a>'
        )
        cond = "https://schema.org/UsedCondition"
        item = {
            "@type": "Product",
            "name": nome,
            "brand": {"name": "Mercedes-Benz"},
            "itemCondition": cond,
            "url": url,
            "offers": {
                "price": "350000.00",
                "priceCurrency": "BRL",
                "itemCondition": cond,
                "availability": "https://schema.org/InStock",
            },
            "additionalProperty": [
                {"name": k, "value": v, "unitCode": "KMT"}
                for k, v in {
                    "vehicleModelDate": 2025,
                    "anoFabricacao": 2024,
                    "mileage": 33000,
                    "bodyType": "Caminhão",
                }.items()
            ],
        }
        ficha = (
            ld(item)
            + f"""<main><h1>Accelo 1117 4x2</h1><div>{bloco}
        <div><p>Esse veículo se encontra em</p><p>Loja 1</p></div></div></main><a href="/lojas/loja-1"></a>"""
        )
        info = ld(
            {
                "@type": "AutoDealer",
                "url": loja,
                "address": {
                    "streetAddress": "Loja 1",
                    "addressLocality": "Manaus",
                    "addressRegion": "AM",
                },
            }
        )

        def testar(f=ficha, s=info):
            return ler_fonte("reche_am", lista, {url: f, loja: s}).itens

        self.assertEqual(testar()[0]["modelo"], norte.redes.ACCELO)
        self.assertFalse(testar(s=info.replace("Loja 1", "Loja 2")))
        self.assertFalse(testar(s=info.replace("AM", "PA")))
        self.assertFalse(testar(f=ficha.replace("InStock", "SoldOut")))
        self.assertFalse(testar(f=ficha.replace("350000.00", "450000.00")))

    def test_portal_scania_confere_total_local_e_ficha(self):
        url = "https://www.seminovosscania.com.br/fahrzeug?L1+Scania+R+460&vehicle=777&referrer=fahrzeuge"
        lista = f"""<section data-total="1"><div class="resultlist-item"><a href="{url}"></a>
        <div class="rl-i-title">Scania R 460 6x2</div><div class="rl-i_title_subheadline">Ordem L1</div>
        <div class="vehicle_price">R$ 500.000</div><div class="vd_value">Cavalo Mecânico</div>
        <div class="vd_value">2024</div><div class="vd_value">141.000 km</div>
        <div class="vd_value height-auto">Rovema - Porto Velho</div></div></section>"""
        dados = {
            "Número de ordem": "L1",
            "Marca": "Scania",
            "Modelo": "R 460 6x2",
            "Ano Modelo": "2024",
            "Ano de Produção": "2023",
            "Tipo de estrutura": "Cavalo Mecânico",
            "Quilometragem": "141.000 km",
            "Configuração de eixos": "6x2",
        }
        ficha = '<h2 class="vd-price">Scania R 460 6x2</h2><h2>R$ 500.000</h2><div class="contactdetails"><div class="dealer-name"><span>Rovema - Porto Velho</span></div></div>'
        ficha += "".join(
            f'<div class="th-content">{k}</div><div class="td-content">{v}</div>'
            for k, v in dados.items()
        )
        self.assertEqual(
            ler_fonte("rede_scania", lista, {url: ficha}).itens[0]["uf"], "RO"
        )
        self.assertFalse(
            ler_fonte("rede_scania", lista.replace("Porto Velho", "Curitiba"), {}).itens
        )
        self.assertFalse(
            ler_fonte(
                "rede_scania", lista, {url: ficha.replace("Porto Velho", "Manaus")}
            ).itens
        )
        with self.assertRaises(ValueError):
            ler_fonte("rede_scania", lista.replace('total="1"', 'total="2"'), {})

        def restrita(u):
            if u == url:
                raise HTTPError(u, 429, "", {}, None)
            return lista

        with self.assertRaises(HTTPError):
            marcas.pesquisar(
                "rede_scania", norte.PREFIXO + "cavalos", set(), restrita, restrita
            )

    def test_separacao_e_retomada(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = historico.conectar(Path(temp.name) / "teste.db")
        self.addCleanup(db.close)
        v = anuncio(quilometragem="900")
        origem = {
            "fonte": "maquinas",
            "modelo": "SCANIA/R 460",
            "busca": "01",
            "segmento": "Pesado",
        }
        top20.registrar(db, DIA, origem, 1, [dict(v.itens[0], codigo="1", km=210000)])
        self.assertEqual(sum(marcas.salvar(db, DIA, [v]).values()), 1)
        self.assertEqual(marcas.salvar(db, DIA, [v]), {})
        self.assertEqual(
            db.execute("SELECT modelo,km,situacao_km FROM scania_regionais").fetchone(),
            ("SCANIA/R 440", 900, "revisar"),
        )
        self.assertEqual(
            db.execute("SELECT count(*) FROM amostra_vinculos").fetchone(), (1,)
        )
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE scania_regionais SET modelo='SCANIA/R560'")
        rel = next(csv.DictReader(io.StringIO(marcas.relatorio(db, DIA))))
        self.assertEqual((rel["incluidas"], rel["scania_fora_recorte"]), ("0", "1"))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
