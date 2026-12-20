"""Cenários sintéticos de vários dias. Não usam a rede nem o banco do usuário."""

import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from openpesados.anuncios import CAMINHO, FONTES, TREVISO
from openpesados.cobertura import agregar
from openpesados.estoques import coletar_fonte
from openpesados.historico import (
    VISOES,
    codigo,
    coletar,
    conectar,
    exportar,
    importar,
    registrar,
)


def oferta(n, dia="2026-12-01", preco="500000.00", fonte="treviso"):
    if fonte == "caminho":
        url = f"{CAMINHO}/xf-530-abc{n}"
    else:
        host = (
            TREVISO
            if fonte == "treviso"
            else "https://www.caminhoesusadosseminovos.com.br/15/estoque.aspx"
        )
        url = host.rsplit("/", 1)[0] + f"/DetalhesVeiculo.aspx?&veiculo={n}"
    return {
        "data_coleta": dia,
        "fonte": fonte,
        "modelo": "VOLVO/FH 540",
        "tracao": "6x4",
        "ano_informado": "2022",
        "tipo_ano": "modelo",
        "km": "345678",
        "url": url,
        "status": "candidato" if preco else "sem_preco",
        "valor_exibido_brl": preco,
        "preco_anunciado_brl": preco,
    }


class TestHistorico(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.db = conectar(self.raiz / "dados.sqlite3")
        self.addCleanup(self.db.close)

    def linhas(self, sql):
        return self.db.execute(sql).fetchall()

    def dia(self, n, ids, preco="500000.00", origem="site"):
        data = f"2026-12-{n:02d}"
        registrar(
            self.db, data, "treviso", origem, 1, [oferta(i, data, preco) for i in ids]
        )

    def test_csv_preservado_e_sem_dupla_contagem(self):
        r = oferta(1)
        with (self.raiz / "2026-12-01.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=r.keys())
            w.writeheader()
            w.writerow(r)
        self.assertEqual(importar(self.db, self.raiz), 1)
        self.assertEqual(importar(self.db, self.raiz), 0)
        self.dia(1, [1, 2])
        self.assertEqual(self.linhas("select count(*) from observacoes"), [(3,)])
        self.assertEqual(self.linhas("select count(*) from historico"), [(2,)])
        self.assertEqual(self.linhas("select * from variacoes"), [])

    def test_preco_em_centavos_e_lacuna_sem_preco(self):
        self.dia(1, [1])
        self.dia(2, [1], "")
        self.dia(3, [1], "479999.99")
        self.dia(4, [1], "479999.99")
        self.assertEqual(
            self.linhas("select dia_anterior,dia,variacao_brl from variacoes"),
            [("2026-12-01", "2026-12-03", -20000.01)],
        )
        self.assertEqual(
            self.linhas("select preco_centavos from observacoes order by coleta_id"),
            [(50000000,), (None,), (47999999,), (47999999,)],
        )

    def test_falha_e_amostra_parcial_nao_sao_ausencia(self):
        self.dia(1, [1])
        registrar(self.db, "2026-12-02", "treviso", "site", 0, [], erro="TimeoutError")
        self.dia(3, [2], origem="csv")
        self.assertEqual(self.linhas("select * from movimentos"), [])
        self.dia(4, [2])
        self.dia(5, [2])
        self.dia(6, [1, 2])
        self.assertEqual(
            self.linhas("select dia,evento from movimentos order by dia"),
            [("2026-12-04", "nao_observado"), ("2026-12-06", "reapareceu")],
        )
        self.assertEqual(
            self.linhas(
                "select dias_observados,janela_dias from anuncios where codigo='1'"
            ),
            [(2, 6)],
        )

    def test_republicacao_e_duplicata_nao_unificam_anuncios(self):
        self.dia(1, [1, 2])
        self.dia(2, [3])
        self.assertEqual(
            self.linhas(
                "select motivo,count(*) from possiveis_republicacoes group by motivo order by motivo"
            ),
            [("possivel_duplicata", 1), ("possivel_republicacao", 2)],
        )
        self.assertEqual(self.linhas("select count(*) from anuncios"), [(3,)])

    def test_erro_na_segunda_linha_reverte_a_fonte(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.dia(1, [1, 1])
        self.assertEqual(self.linhas("select count(*) from coletas"), [(0,)])
        with self.assertRaises(sqlite3.IntegrityError):
            registrar(
                self.db,
                "2026-12-01",
                "treviso",
                "site",
                1,
                [dict(oferta(1), status="entrada_ou_parcelas")],
            )
        self.assertEqual(self.linhas("select count(*) from observacoes"), [(0,)])

    @patch(
        "openpesados.historico.FONTES",
        {k: FONTES[k] for k in ("treviso", "campo_mourao", "caminho")},
    )
    def test_retoma_so_a_loja_pendente(self):
        tentativas = []

        def ler(fonte, dia):
            tentativas.append(fonte)
            if fonte == "treviso" and tentativas.count(fonte) == 1:
                raise TimeoutError
            return 1, [oferta(1, dia, fonte=fonte)]

        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(coletar(self.db, "2026-12-01", ler), ["treviso"])
            self.assertEqual(coletar(self.db, "2026-12-01", ler), [])
            self.assertEqual(coletar(self.db, "2026-12-01", ler), [])
        self.assertEqual(tentativas, ["treviso", "campo_mourao", "caminho", "treviso"])
        self.assertEqual(self.linhas("select count(*) from historico"), [(3,)])
        self.assertEqual(
            self.linhas("select count(*) from coletas where erro is not null"), [(1,)]
        )

    def test_exportacao_inclui_cabecalhos_sem_eventos(self):
        self.dia(1, [1])
        exportar(self.db, self.raiz)
        for nome in VISOES:
            self.assertTrue((self.raiz / f"{nome}.csv").read_text())
        self.assertEqual(
            len((self.raiz / "movimentos.csv").read_text().splitlines()), 1
        )

    def test_cobertura_publica_sem_anuncios_individuais(self):
        self.dia(1, [1], origem="csv")
        self.dia(1, [1, 2])
        sem_preco = oferta(3, preco="", fonte="caminho")
        registrar(self.db, "2026-12-01", "caminho", "site", 1, [sem_preco])
        self.assertEqual(
            agregar(self.db),
            [
                {
                    "dia": "2026-12-01",
                    "canal": "Concessionária",
                    "modelo": "VOLVO/FH 540",
                    "tracao": "6x4",
                    "fontes": 2,
                    "anuncios": 3,
                    "candidatos": 2,
                    "sem_preco": 1,
                    "revisao": 0,
                }
            ],
        )

    def test_chave_por_anuncio_independe_de_slug(self):
        self.assertEqual(codigo("caminho", CAMINHO + "/slug-antigo-A1b2"), "A1b2")
        self.assertEqual(
            codigo("caminho", CAMINHO + "/slug-novo-A1b2?ref=site"), "A1b2"
        )
        with self.assertRaises(ValueError):
            codigo("treviso", "https://example.com/15/DetalhesVeiculo.aspx?veiculo=1")


def pagina(i, total=2):
    return f"""<form>Exibindo {i} - {i} de {total}
    <a class="card" href="DetalhesVeiculo.aspx?veiculo={i}">
      <h2 class="card__title">VOLVO FH 460 2020/2021</h2>
      <strong>Cavalo 6x2</strong><strong>200000</strong><strong>Cavalo Mecânico</strong>
    </a>
    <input type="hidden" name="__VIEWSTATE" value="abc">
    <a href="javascript:__doPostBack('ctl00$body$DataPager2$ctl02$ctl00','')">Próxima</a>
    </form>"""


class TestEstoques(unittest.TestCase):
    def test_duas_paginas(self):
        def ler(url, post=None):
            if post:
                self.assertIn(b"__VIEWSTATE=abc", post)
                self.assertIn(b"__EVENTTARGET=", post)
            return pagina(2 if post else 1)

        n, loja = coletar_fonte("treviso", "2026-12-01", ler)
        self.assertEqual((n, len(loja)), (2, 2))

    def test_paginacao_incompleta_ou_instavel(self):
        for html in [
            pagina(1),
            pagina(2, 3),
            "<html/>",
            pagina(2).replace("veiculo=2", "veiculo=1"),
        ]:
            with self.assertRaises(ValueError):
                coletar_fonte(
                    "treviso",
                    "2026-12-01",
                    lambda url, post=None, html=html: html if post else pagina(1),
                )
