import json
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bs4 import BeautifulSoup

from openpesados import amostragem, historico, regional, top20
from openpesados.buscas_regionais import confirmar, modelo_rural, plano, rede
from openpesados.geografia import REGIOES
from openpesados.indicadores import ler
from openpesados.portais_regionais import identificar, napista

DIA = "2026-12-21"
MODELO = "VW TRUCK E BUS/11.180"


def oferta(modelo, uf, codigo):
    return {
        "dia": DIA,
        "modelo": modelo,
        "uf": uf,
        "codigo": codigo,
        "fonte": "maquinas",
        "origem": "top20",
        "ano_informado": 2022,
        "valor_exibido_brl": 100000,
        "status": "exploratorio",
        "url": "https://teste.invalid/" + codigo,
        "km": 100000,
        "tipo_veiculo": "Caminhão rígido",
        "carroceria": "",
        "tracao": "4x2",
        "tipo_ano": "modelo",
        "exibido_centavos": 10000000,
        "segmento": "Médio",
    }


class Amostragem(unittest.TestCase):
    def test_distribuicao_de_cada_modelo_sem_duplicar_ou_ratear_uf_desconhecida(self):
        frota = {
            ("A", "SP"): 75,
            ("A", "BA"): 25,
            ("A", "NI"): 150,
            ("B", "BA"): 10,
            ("C", "PA"): 10,
        }
        a = oferta("A", "SP", "1")
        linhas = [
            a,
            a,
            dict(a, dia="2026-12-20", codigo="9"),
            oferta("A", "SP", "2"),
            oferta("A", "", "3"),
            oferta("A", "XX", "4"),
            oferta("B", "BA", "5"),
            oferta("fora", "AM", "6"),
        ]
        tabela = amostragem.cruzar(linhas, DIA, frota)
        uf = {(r["modelo"], r["uf"]): r for r in tabela if r["uf"]}
        self.assertEqual(uf["A", "BA"]["esperados"], 0.5)
        self.assertEqual(uf["A", "BA"]["saldo"], -0.5)
        self.assertEqual(uf["A", "SP"]["pct_anuncios"], 100)
        self.assertEqual(uf["A", "SP"]["anuncios"], 2)
        self.assertEqual(uf["A", "NI"]["anuncios"], 2)
        self.assertIsNone(uf["A", "NI"]["esperados"])
        self.assertIsNone(uf["A", "NI"]["prioridade"])
        self.assertEqual(uf["C", "PA"]["esperados"], 0)
        self.assertEqual(uf["C", "PA"]["prioridade"], 1)
        self.assertIsNone(uf["C", "PA"]["pct_anuncios"])
        nordeste = [r for r in tabela if not r["uf"] and r["regiao"] == "Nordeste"]
        self.assertEqual(sum(r["esperados"] for r in nordeste), 1.5)
        self.assertEqual(sum(r["anuncios"] for r in nordeste), 1)

    def test_csvs_publicos_fecham_por_modelo_e_regiao(self):
        ufs = ler("amostra_uf.csv")
        regioes = ler("amostra_regiao.csv")
        self.assertEqual(len(ufs), 23 * 28)
        self.assertEqual(len(regioes), 23 * 6)
        self.assertEqual(len({(r["modelo"], r["uf"]) for r in ufs}), len(ufs))
        self.assertEqual(len({r["dia"] for r in ufs + regioes}), 1)
        self.assertFalse(
            set(ufs[0])
            & {"codigo", "url", "km", "valor_exibido_brl", "preco_anunciado_brl"}
        )
        self.assertEqual(sum(int(r["frota"]) for r in ufs), 395892)
        for r in regioes:
            linhas = [
                a
                for a in ufs
                if a["modelo"] == r["modelo"] and a["regiao"] == r["regiao"]
            ]
            for k in (
                "frota",
                "anuncios",
                "novos_regionais",
                "com_preco",
                "candidatos_ou_exploratorios",
            ):
                self.assertEqual(sum(int(a[k]) for a in linhas), int(r[k]))
            self.assertAlmostEqual(
                sum(float(a["esperados"] or 0) for a in linhas),
                float(r["esperados"] or 0),
                places=3,
            )
        for m in {r["modelo"] for r in ufs}:
            self.assertAlmostEqual(
                sum(
                    float(r["saldo"])
                    for r in ufs
                    if r["uf"] in REGIOES and r["modelo"] == m
                ),
                0,
                places=3,
            )

    def test_planilha_de_rotas_sem_uf_acima_da_referencia(self):
        tabela = amostragem.cruzar([oferta(MODELO, "BA", "1")], DIA)
        rotas = plano(tabela)
        self.assertTrue(rotas)
        self.assertEqual(len(rotas), len({(r["fonte"], r["chave"]) for r in rotas}))
        self.assertTrue(all(v > 0 for r in rotas for v in r["alvos"].values()))
        for r in rotas:
            if r["uf"] == "BA":
                self.assertNotEqual(r.get("modelo"), MODELO)
                self.assertNotIn(MODELO, r.get("modelos", {}))

    def test_ampliacao_respeita_cota_retomada_e_precos(self):
        with (
            TemporaryDirectory() as pasta,
            closing(historico.conectar(Path(pasta) / "base.sqlite3")) as db,
        ):
            b = {
                "fonte": "maquinas",
                "busca": "abc",
                "modelo": MODELO,
                "segmento": "Médio",
            }
            top20.registrar(db, DIA, b, 1, [oferta(MODELO, "SP", "1")])
            db.commit()

            def buscar(filtro, ler, vistos):
                self.assertIn(("maquinas", "1"), vistos)
                return 4, [
                    dict(oferta(MODELO, "BA", cod), km=km)
                    for cod, km in [
                        ("1", 151000),
                        ("2", 100000),
                        ("3", 123000),
                        ("4", 170000),
                    ]
                ]

            rotas = [dict(b, chave="abc/BA"), dict(b, chave="outro/BA")]
            with patch.object(regional, "plano", return_value=rotas):
                self.assertEqual(sum(regional.local(db, DIA, buscar).values()), 1)
                self.assertEqual(regional.local(db, DIA, buscar), {})
            self.assertEqual(
                db.execute("SELECT count(*) FROM amostra_geral").fetchone()[0], 1
            )
            self.assertEqual(
                db.execute(
                    "SELECT codigo,uf_fonte,status,preco_anunciado_brl FROM amostra_regional WHERE origem='regional'"
                ).fetchone(),
                ("3", "BA", "exploratorio", None),
            )
            self.assertEqual(
                db.execute("select sum(novas) from buscas_regionais").fetchone()[0], 1
            )
            self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])

    def test_evitar_versoes_ambiguas(self):
        self.assertEqual(
            identificar("Mercedes-Benz 3344 S Axor 6x4"), "M.BENZ/AXOR 3344S"
        )
        self.assertIsNone(identificar("Mercedes-Benz 3344 K Axor 6x4"))
        self.assertIsNone(identificar("Mercedes-Benz Actros 2545 S 6x2"))
        self.assertIsNone(identificar("Volkswagen 29.520 Constellation"))
        self.assertIsNone(identificar("Volvo FH 290"))
        self.assertIsNone(modelo_rural("Volvo FH 540 + carreta"))
        self.assertFalse(
            confirmar("VW TRUCK E BUS/METEOR 29.520", {"dscObservacao": "VW 29520"})
        )
        self.assertEqual(
            rede("revenda", "https://teste.invalid/15/DetalhesVeiculo.aspx?veiculo=5"),
            "maquinas",
        )

    def test_napista_confere_ficha_uf_e_preco(self):
        def pagina(obj, elemento):
            dados = json.dumps({"props": {"pageProps": obj}})
            return f'<script id="__NEXT_DATA__" type="application/json">{dados}</script>{elemento}'

        v = {
            "id": "aaaa0000-0000-0000-0000-000000000001",
            "makeName": "Volkswagen",
            "modelName": "DELIVERY 11.180",
            "versionName": "Volkswagen Delivery 11.180 4x2",
            "location": {"city": "Salvador", "uf": "BA"},
            "newVehicle": False,
            "modelYear": 2022,
            "manufacturedYear": 2021,
            "price": 250000,
            "mileage": 111111,
        }
        b = {"uf": "BA", "modelos": {MODELO: 1}}
        card = f'<a href="/anuncios/{v["id"]}">{v["versionName"]} R$ 250.000 Salvador, BA</a>'
        vitrine = BeautifulSoup(
            pagina({"searchResult": {"offers": [v], "nlTerms": "pesados em BA"}}, card),
            "html.parser",
        )
        ficha = dict(v, status="PUBLISHED", category={"code": "TRUCK"})

        def baixar(_url):
            return pagina({"offer": {"offer": ficha}}, f"<h1>{v['versionName']}</h1>")

        self.assertEqual(napista(b, vitrine, baixar, set())[1][0]["modelo"], MODELO)
        self.assertFalse(napista(b, vitrine, baixar, {("napista", v["id"])})[1])
        for campo, valor in (
            ("location", {"uf": "ES", "city": "Vitória"}),
            ("price", 280000),
            ("status", "EXPIRED"),
        ):
            with patch.dict(ficha, {campo: valor}):
                self.assertFalse(napista(b, vitrine, baixar, set())[1])
