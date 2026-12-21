import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from openpesados import (
    analise,
    cobertura,
    frotistas,
    historico,
    indicadores,
    inventario,
    ranking,
)
from openpesados import complementares as c

DIA = "2026-12-21"


def oferta(numero=1, titulo="MB AXOR 3344S - 6x4 - 2022"):
    return frotistas.montar(
        str(numero),
        f"https://seminovospesados.unidas.com.br/pesados/exemplo-{numero}",
        "Caminhão",
        "Mercedes Benz",
        titulo,
        "",
        "SP",
        "2021/2022",
        "245000",
        "km",
        32000000,
        titulo,
    )


def detalhe(r):
    return f"""<h1>{r["titulo"]}</h1>
     <div class="div-grid-veiculo-infos">
      <div class="div-veiculo-info">2021/2022</div><div class="div-veiculo-info">245000KM</div>
     </div><div class="div-preco">R$ 320.000,00</div>"""


class Fichas(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.db = historico.conectar(Path(pasta.name) / "inventario.sqlite3")
        self.addCleanup(self.db.close)

    def incluir(self, *itens):
        with self.db:
            inventario.registrar(self.db, DIA, "unidas", 1, itens)

    def test_modelo_e_versao(self):
        for marca, nome, modelo in [
            ("Mercedes Benz", "Axor 3344S - 6x4", c.AXOR),
            ("Mercedes-Benz", "Axor 3344 S (6X4)", c.AXOR),
            ("Mercedes-Benz", "Axor 3344 6X4", c.SEM_SUFIXO),
            ("Mercedes-Benz", "Axor 3344K 6x4", None),
            ("Mercedes-Benz", "Axor 2545 S", None),
            ("Volkswagen", "25.420 Constellation", c.CONSTELLATION),
            ("Volkswagen", "Meteor 29-520", c.METEOR),
            ("Volkswagen", "29.520 METEOR 6X4", c.METEOR),
            ("Volkswagen", "29.520", None),
            ("Volkswagen", "METEOR 25.420", None),
            ("Volkswagen", "25.420 24.260", None),
            ("Volvo", "Meteor 29.520", None),
        ]:
            with self.subTest(nome=nome):
                self.assertEqual(c.identificar(marca, nome), modelo)

    def test_somente_axor_s_6x4_aceito(self):
        itens = [
            oferta(),
            oferta(2, "MB AXOR 3344 - 6x4"),
            oferta(3, "MB AXOR 3344 S - 6x2"),
            oferta(4),
        ]
        self.incluir(*itens)
        html = {r["url"]: detalhe(r) for r in itens}
        html[itens[-1]["url"]] = html[itens[-1]["url"]].replace("320.000", "450.000")
        self.assertEqual(c.local(self.db, DIA, html.__getitem__)["pendentes"], 0)
        self.assertEqual(
            self.db.execute(
                "SELECT resultado FROM complementares ORDER BY codigo"
            ).fetchall(),
            [
                ("confirmado",),
                ("sem_sufixo",),
                ("tracao_divergente",),
                ("ficha_divergente",),
            ],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT modelo,tracao,status,preco_anunciado_brl FROM amostra_expandida"
            ).fetchall(),
            [(c.AXOR, "6x4", "tipo_nao_confirmado", None)],
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM amostra").fetchone()[0], 0
        )
        self.assertEqual(sum(r["no_top20"] for r in cobertura.frotistas(self.db)), 0)
        self.assertEqual(sum(r["fichas"] for r in cobertura.complementares(self.db)), 4)
        self.assertFalse(
            any("codigo" in r or "url" in r for r in cobertura.complementares(self.db))
        )

    def test_vw_tracao_da_ficha_preserva_cartao(self):
        r = dict(
            oferta(),
            marca="Volkswagen",
            titulo="Volkswagen 25.420",
            versao="Constellation",
            tracao="",
            categoria="Cavalo mecânico",
            url="https://vamos.com.br/seminovo/veiculo-123",
        )
        with self.db:
            inventario.registrar(self.db, DIA, "vamos", 1, [r])

        def parser(item, _):
            item["tracao"] = "6x2"
            return True

        with patch("openpesados.frotistas.ficha_vamos", side_effect=parser):
            c.local(
                self.db,
                DIA,
                lambda _: '<h1 class="edt-title">Volkswagen 25.420 6x2 2022</h1>',
            )
        self.assertEqual(
            self.db.execute("SELECT tracao FROM estoque_frotistas").fetchone(), ("",)
        )
        self.assertEqual(
            self.db.execute(
                "SELECT modelo,tracao,status FROM amostra_expandida"
            ).fetchone(),
            (c.CONSTELLATION, "6x2", "exploratorio"),
        )

    def test_repeticao_falha_retomada_e_prazo(self):
        r = oferta()
        self.incluir(r)
        ler = Mock(side_effect=[TimeoutError("não gravar mensagem"), detalhe(r)])
        self.assertEqual(
            c.coletar(c.pendentes(self.db, DIA), self.fail, ler, janela=0)["estado"],
            "pendente",
        )
        ler.assert_not_called()
        self.assertEqual(c.local(self.db, DIA, ler)["estado"], "erro")
        self.assertEqual(c.local(self.db, DIA, ler)["fichas"], 1)
        self.assertEqual(c.local(self.db, DIA, ler)["fichas"], 0)
        self.assertEqual(ler.call_count, 2)
        self.assertEqual(
            self.db.execute(
                "SELECT erro FROM fichas_complementares WHERE erro IS NOT NULL"
            ).fetchone(),
            ("TimeoutError",),
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM complementares").fetchone(), (1,)
        )

    def test_rejeita_url_e_resultado_incompativeis(self):
        r = oferta()
        with self.assertRaises(ValueError):
            c.validar(dict(r, fonte="vamos"), self.fail)
        self.incluir(r)
        with self.assertRaises(sqlite3.IntegrityError), self.db:
            self.db.execute(
                c.inserir("?"),
                (DIA, "unidas", "1", DIA, c.AXOR, "6x2", "confirmado", None),
            )

    def test_preserva_duplicatas_e_exclui_km_atipico(self):
        itens = [dict(oferta(i), categoria="Cavalo mecânico") for i in range(1, 5)]
        itens[-2]["leitura"] = 1
        itens[-1]["leitura"] = 9000
        self.incluir(*itens)
        with self.db:
            for r in itens:
                self.db.execute(
                    c.inserir("?"),
                    (
                        DIA,
                        "unidas",
                        r["codigo"],
                        DIA,
                        c.AXOR,
                        "6x4",
                        "confirmado",
                        None,
                    ),
                )
        self.assertEqual(
            self.db.execute(
                "SELECT status,count(*) FROM amostra_expandida GROUP BY status ORDER BY status"
            ).fetchall(),
            [("km_atipico", 2), ("possivel_duplicata", 2)],
        )


class Estatisticas(unittest.TestCase):
    def linha(self, i, **extras):
        r = {
            "dia": DIA,
            "modelo": c.AXOR,
            "fonte": "vamos",
            "origem": "complementar",
            "tracao": "6x4",
            "tipo_veiculo": "Cavalo mecânico",
            "carroceria": "",
            "tipo_ano": "modelo",
            "ano_informado": 2022,
            "km": 100000 + i,
            "status": "exploratorio",
            "valor_exibido_brl": 300000 if i < 4 else 310000,
        }
        return dict(r, **extras)

    def test_rede_quartis_mediana_e_concentracao(self):
        itens = [self.linha(i) for i in range(5)]
        grupos = indicadores.por_rede(
            itens + [self.linha(8, status="km_atipico"), self.linha(7, km=1)]
        )
        self.assertEqual(len(grupos), 1)
        g = grupos[0]
        self.assertEqual(
            [
                g[k]
                for k in (
                    "n",
                    "q1",
                    "mediana",
                    "q3",
                    "km",
                    "precos_distintos",
                    "frequencia_maxima",
                )
            ],
            [5, 300000, 300000, 300000, 100002, 2, 4],
        )
        self.assertEqual(analise.resumir(itens), [])

    def test_dia_modelo_tracao_ano_e_rede_separados(self):
        itens = [self.linha(i) for i in range(4)]
        itens.extend(
            [
                self.linha(6, fonte="unidas"),
                self.linha(7, dia="2026-12-20"),
                self.linha(8, modelo=c.METEOR),
                self.linha(9, tracao="6x2"),
                self.linha(10, ano_informado=2023),
                self.linha(0),
            ]
        )
        grupos = indicadores.por_rede(itens)
        self.assertEqual(len(grupos), 6)
        self.assertEqual(sum(r["n"] for r in grupos), 8)
        self.assertTrue(
            all(r["mediana"] is None and r["frequencia_maxima"] is None for r in grupos)
        )

    def test_serie_23_modelos_e_lacunas(self):
        serie = indicadores.ler("serie_top20.csv")
        oficiais = ranking.ranking()
        dados = indicadores.panorama(
            oficiais, c.MODELOS, serie, indicadores.ler("frota.csv")
        )
        self.assertEqual(len(dados), 23)
        self.assertEqual(len(serie), 208)
        self.assertEqual(dados[c.AXOR]["frota"], {"6x4": 9100})
        self.assertEqual(dados[c.AXOR]["mensais"], [None] * 11)
        self.assertEqual(dados["SCANIA/R560"]["mensais"].count(None), 6)
        for linha in oficiais:
            self.assertEqual(
                dados[linha["modelo"]]["mensais"][-1], int(linha["emplacamentos_mes"])
            )
        self.assertAlmostEqual(dados["DAF/XF 530"]["variacao"], 215 / 279 - 1)
        with self.assertRaises(ValueError):
            indicadores.panorama(oficiais, {}, serie + serie[:1], [])

    def test_zero_publicado_nao_e_lacuna(self):
        serie = [
            {"modelo": "X", "ate": "2026-10", "emplacamentos_mes": "0"},
            {"modelo": "X", "ate": "2026-11", "emplacamentos_mes": "3"},
        ]
        dados = indicadores.panorama([], {"X": "X"}, serie, [])["X"]
        self.assertEqual(dados["mensais"][-3:], [None, 0, 3])
        self.assertIsNone(dados["variacao"])
