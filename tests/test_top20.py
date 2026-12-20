import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from openpesados import cobertura, historico, top20, vitrines
from openpesados.analise import preparar
from openpesados.normalizacao import tracao
from openpesados.piloto import piloto
from openpesados.ranking import ranking, selecionar

DIA = "2026-12-20"


def pagina(**dados):
    conteudo = json.dumps({"props": {"pageProps": dados}})
    return f'<script id="__NEXT_DATA__" type="application/json">{conteudo}</script>'


class Ranking(unittest.TestCase):
    def test_lista_e_mapa(self):
        lista = ranking()
        self.assertEqual(len(lista), 20)
        self.assertEqual(lista[-1]["emplacamentos_acumulados"], "1456")
        self.assertEqual([r["posicao_geral"] for r in lista[8:11]], ["9", "9", "11"])
        self.assertEqual(len({r["segmento"] for r in lista}), 4)
        b = vitrines.buscas()
        self.assertEqual(len({(r["fonte"], r["busca"]) for r in b}), len(b))
        self.assertEqual(
            {r["modelo"] for r in lista} - {r["modelo"] for r in piloto()},
            {r["modelo"] for r in b},
        )

    def test_lista_truncada_nao_prova_o_vigesimo(self):
        linhas = [
            {
                "modelo": str(i),
                "posicao": i % 10 + 1,
                "emplacamentos_acumulados": 51 - i,
                "segmento": "x",
                "ate": "2026-11",
                "emplacamentos_mes": 1,
            }
            for i in range(50)
        ]
        with self.assertRaisesRegex(ValueError, "inequívoco"):
            selecionar(linhas)
        linhas.sort(key=lambda r: r["emplacamentos_acumulados"], reverse=True)
        for i, r in enumerate(linhas):
            r["posicao"] = i // 5 + 1
        self.assertEqual(len(selecionar(linhas)), 20)
        linhas[20]["emplacamentos_acumulados"] = linhas[19]["emplacamentos_acumulados"]
        with self.assertRaises(ValueError):
            selecionar(linhas)


class Portais(unittest.TestCase):
    def test_categorias_e_tracoes(self):
        self.assertEqual(tracao("BiTruck 8x2"), "")
        self.assertEqual(tracao("BiTruck 8x2", piloto=False), "8x2")
        self.assertEqual(tracao("6x2 ou 4x2", piloto=False), "")
        self.assertEqual(vitrines.tipo_maquinas("Cavalo 4x2", "Baú"), "Em revisão")
        self.assertEqual(vitrines.tipo_maquinas("", ""), "Não informado")
        self.assertEqual(
            vitrines.tipo_maquinas("Truck 6x2", "Chassis"), "Caminhão rígido"
        )
        self.assertEqual(
            vitrines.tipo_maquinas("Cavalo 6x2", "Cavalo Mecânico"), "Cavalo mecânico"
        )

    def test_maquinas_confirma_familia_e_ficha(self):
        b = next(b for b in vitrines.buscas() if b["busca"] == "5365")
        caminho = "veiculo/cidade/sp/caminhao/mercedes-benz/mb-1719/202025/toco-4x2/bau/loja/55"
        v = {
            "id": 55,
            "modelo": {"id": 5365, "dscModelo": "MB 1719"},
            "urlVeiculoPortal": caminho,
            "anoFabrica": "2024",
            "anoModelo": "2025",
            "siglaEstado": "SP",
            "vlrPreco": 345000,
            "nroKilometragem": "12345",
            "tracao": "Toco 4x2",
            "carroceria": "Baú",
            "indAtivo": True,
            "indPublicado": True,
            "indComercializar": "V",
        }
        vitrine = pagina(veiculos=[v]) + f'<a href="{caminho}"></a>'

        def consultar(**campos):
            ficha = (
                pagina(veiculo=dict(v, **campos))
                + '<h1>Mercedes-Benz MB 1719 2024/2025</h1><p class="_preco__a">R$ 345.000,00</p>'
            )
            return vitrines.consultar(b, Mock(side_effect=[vitrine, ficha]))

        n, ok = consultar(dscObservacao="Atego 1719")
        self.assertEqual(
            (n, ok[0]["tracao"], ok[0]["exibido_centavos"]), (1, "4x2", 34500000)
        )
        self.assertEqual(consultar(dscObservacao="Atron 1719"), (1, []))
        self.assertEqual(consultar(dscObservacao="Atego", indAtivo=False), (1, []))
        self.assertEqual(consultar(dscObservacao="Atego", vlrPreco=345), (1, []))
        ler = Mock(
            return_value=vitrine.replace("veiculo/cidade", "https://example.org")
        )
        with self.assertRaises(ValueError):
            vitrines.consultar(b, ler)
        ler.assert_called_once()

    def test_trucadao_confere_ano_e_nao_adivinha_tracao(self):
        b = next(b for b in vitrines.buscas() if b["busca"] == "atego-2429")
        rota = "/caminhao/mercedes-benz/pr/atego-2429/7"
        v = {
            "id": 7,
            "urlAnuncio": rota,
            "estadoSigla": "PR",
            "marcaNome": "Mercedes Benz",
            "modeloNome": "Atego 2429",
            "tipoNome": "Caminhão",
            "ano": "23/24",
        }
        lista = (
            pagina(produtos=[v], totalAnuncios=1, semResultados=False)
            + f'Produtos: 20 de 1 <a href="{rota}"><h4>Teste</h4><i class="price">R$ 510.000,00</i></a>'
        )
        produto = {
            "@type": "Product",
            "sku": "7",
            "model": "Atego 2429",
            "brand": {"name": "Mercedes Benz"},
            "additionalProperty": [{"name": "Ano", "value": 2023}],
            "offers": {
                "url": "https://www.trucadao.com.br" + rota,
                "priceCurrency": "BRL",
                "price": "510000",
                "availability": "https://schema.org/InStock",
            },
        }
        ficha = f'<script type="application/ld+json">{json.dumps(produto)}</script><b class="price-desktop">R$ 510.000,00</b>'
        for nome, valor in [
            ("Tipo", "Caminhão"),
            ("Ano", "23/24"),
            ("Marca", "Mercedes Benz"),
            ("Modelo", "Atego 2429"),
            ("Situação", "Usado"),
            ("Carroceria", "Baú"),
        ]:
            ficha += f"<tr><th>{nome}</th><td>{valor}</td></tr>"
        _, linhas = vitrines.consultar(b, Mock(side_effect=[lista, ficha]))
        self.assertEqual(
            (linhas[0]["ano_informado"], linhas[0]["tracao"], linhas[0]["uf"]),
            (2024, "", "PR"),
        )
        self.assertEqual(
            vitrines.consultar(
                b, Mock(side_effect=[lista, ficha.replace("23/24", "23/26")])
            ),
            (1, []),
        )

    def test_zero_explicito_difere_de_layout_incompleto(self):
        b = next(b for b in vitrines.buscas() if b["busca"] == "axor-2545s")
        zero = pagina(produtos=[], totalAnuncios=0, semResultados=True)
        self.assertEqual(
            vitrines.consultar(b, lambda _: zero + "Produtos: 0 de 0"), (0, [])
        )
        with self.assertRaises(ValueError):
            vitrines.consultar(b, lambda _: zero)


class Historico(unittest.TestCase):
    def test_falha_retomada_preco_e_categorias(self):
        a, b = vitrines.buscas()[:2]
        item = vitrines.registro(
            "https://example.org/1",
            "1",
            "SP",
            vitrines.RIGIDO,
            "Baú",
            "4x2",
            2024,
            30000,
            "400.00",
        )
        ler = Mock(side_effect=[TimeoutError(), (0, []), (1, [item])])
        with (
            TemporaryDirectory() as temp,
            closing(historico.conectar(Path(temp) / "db")) as db,
            patch.object(top20, "buscas", return_value=[a, b]),
        ):
            for _ in range(3):
                top20.local(db, DIA, ler)
            self.assertEqual(ler.call_count, 3)
            self.assertEqual(
                db.execute("SELECT count(*) FROM buscas_top20").fetchone()[0], 3
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM historico").fetchone()[0], 0
            )
            self.assertEqual(
                db.execute(
                    "SELECT segmento,status,preco_anunciado_brl FROM amostra"
                ).fetchone(),
                ("Médio", "preco_atipico", None),
            )
            self.assertEqual(
                cobertura.categorias(db)[0]["tipo_veiculo"], vitrines.RIGIDO
            )
            with self.assertRaises(sqlite3.IntegrityError), db:
                top20.registrar(db, "2026-12-21", a, 2, [item, item])
            self.assertEqual(
                db.execute("SELECT count(*) FROM buscas_top20").fetchone()[0], 3
            )
            self.assertEqual(
                preparar({"historico": [{"origem": "top20", "fonte": "teste"}]})[
                    "analise"
                ],
                [],
            )

    def test_ausencia_de_busca_falha_e_zero(self):
        alvos = [b for b in vitrines.buscas() if b["modelo"] == "M.BENZ/AXOR 2545S"]
        with (
            TemporaryDirectory() as temp,
            closing(historico.conectar(Path(temp) / "hist")) as db,
        ):
            top20.registrar(db, DIA, alvos[0], 0, [], "TimeoutError")
            linhas = {r["modelo"]: r for r in cobertura.top20(db)}
            self.assertIsNone(linhas["M.BENZ/AXOR 2545S"]["anuncios"])
            self.assertIsNone(linhas["M.BENZ/ATEGO 1719"]["anuncios"])
            for b in alvos:
                top20.registrar(db, DIA, b, 0, [])
            axor = next(
                r for r in cobertura.top20(db) if r["modelo"] == "M.BENZ/AXOR 2545S"
            )
            self.assertEqual(axor["anuncios"], 0)
            self.assertEqual(axor["buscas_pendentes_ampliacao"], 0)
            self.assertIsNone(axor["candidatos_piloto"])

    def test_tempo_esgotado_nao_publica_busca_incompleta(self):
        alvo = vitrines.buscas()[0]
        gravar = Mock()

        def demorada(b, ler):
            return ler(vitrines.endereco(b))

        with (
            patch.object(top20, "buscas", return_value=[alvo]),
            patch.object(top20, "sessao") as sessao,
            patch.object(top20, "monotonic", side_effect=[0, 10, 201]),
        ):
            res = top20.coletar(DIA, [], gravar, demorada, janela=165)
            self.assertEqual(list(res.values()), ["pendente"])
            gravar.assert_not_called()
            sessao.return_value.assert_not_called()

    def test_coleta_completa_nao_refaz_consultas(self):
        feitas = [(b["fonte"], b["busca"], None) for b in vitrines.buscas()]
        with patch.object(top20, "sessao") as sessao:
            self.assertEqual(top20.coletar(DIA, feitas, Mock(), janela=165), {})
            sessao.assert_not_called()
