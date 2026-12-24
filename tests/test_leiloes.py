import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from api import coleta_leiloes, leiloes
from openpesados import historico_leiloes as h
from openpesados import leiloes as l
from openpesados.historico import FUSO

EVENTO = "12345678-1234-1234-1234-123456789abc"
VW = "VW TRUCK E BUS/11.180"
LOTE = l.Lote("gutemberg", "100", VW, "30")
AGORA = datetime(2026, 12, 24, 10, 2, tzinfo=FUSO)
DETALHE = f"""
<div class="detalhes-lote" id="lote_100"></div>
<a href="{l.GUT}leilao/30/lotes?page=2">Voltar a Lista</a>
<h1 class="float-lg-left">LOTE 031</h1><h1>VW/DELIVERY 11.180</h1>
<div id="status_lote">Vendido</div>
<h6>Encerramento: 24/12/2026 10:00</h6>
<h6>Lance Inicial: R$220.000,00</h6>
<h6 id="obs_lance">+ Comissão: 5,5% + Despesas: R$3.000,00</h6>
<div class="maior-lance"><h3 id="valor_lance">R$225.001,90</h3></div>
<div class="ultimos-lances-item tpl-lances"></div>
<div class="ultimos-lances-item"><div class="ult_data_lance">24/12/2026 09:58:12</div>
<div class="ult_valor_lance">R$225.001,90</div><span>identificador-pessoal</span></div>
<div class="ultimos-lances-item"><div class="ult_data_lance">24/12/2026 09:54:00</div>
<div class="ult_valor_lance">R$221.000,00</div></div>
"""
LEILO = f"""<a href="/leilao/evento/teste/?evento={EVENTO}">Ver todos os lotes</a>
<div class="pagina-lote-julho2026__meta">LOTE 15</div>
<div class="cabecalho-leilao-julho2026__status">Aberto para lances</div>
<div class="cabecalho-leilao-julho2026__meta">Terça, 29/12/2026 às 09h30</div>
<h1 class="nome-lote">DAF Xf Ftt 530 2022</h1>
<div class="painel-lances-julho2026__oferta">
<span class="painel-lances-julho2026__label">Lance Inicial</span>
<span class="painel-lances-julho2026__valor">R$ 260.000,00</span></div>
Valor Mercado R$ 490.000,00 Dar lance R$ 261.000,00 VENDIDO NO ESTADO EM QUE SE ENCONTRA
"""


def html(s):
    return BeautifulSoup(s, "html.parser")


class Leiloes(unittest.TestCase):
    def test_catalogo_29_e_grafias_das_fontes(self):
        self.assertEqual(len(l.catalogo()), 29)
        for m in l.catalogo():
            self.assertEqual(l.identificar(m), m)
        for rotulo, esperado in [
            ("VOLVO/VM 360 R", "VOLVO/VM 360"),
            ("DAF/XF FTT 530", "DAF/XF 530"),
            ("VW/DELIVERY 11.180", VW),
            ("Scania R560 A6X4", "SCANIA/R560"),
            ("M.BENZ/AXOR 2545 S 6x2", "M.BENZ/AXOR 2545S"),
            ("M.BENZ/ACCELO 817 CE", "M.BENZ/ACCELO 817"),
            ("Actros 2545 S", None),
            ("Volvo FH 540 / FH 500", None),
            ("Scania R 450", "SCANIA/R 450"),
            ("Scania R540 A6X4 XT", "SCANIA/R 540"),
            ("SCANIA/R420 A4X2", "SCANIA/R 420"),
            ("VW 31320 6X4", "VW TRUCK E BUS/31.320"),
            ("VW 30-320 CRM 8X2", "VW TRUCK E BUS/30.320"),
            ("Accelo 817", None),
            ("Scania R450 ou R540", None),
            ("Scania RN450", None),
            ("VW 31.320 / 30.320", None),
        ]:
            self.assertEqual(l.identificar(rotulo), esperado)

    def test_venda_historico_e_taxa_sem_usuario(self):
        r = l.gutemberg(LOTE, html(DETALHE))
        self.assertEqual(
            (r.inicial, r.atual, r.arrematacao), (22000000, 22500190, 22500190)
        )
        self.assertEqual((r.comissao_pct, r.despesas), (Decimal("5.5"), 300000))
        self.assertEqual(len(r.lances), 2)
        self.assertNotIn("identificador-pessoal", repr(r))
        self.assertEqual(max(r.lances)[0].tzinfo, FUSO)
        self.assertEqual(l.reais("R$ 1.000,01"), 100001)
        with self.assertRaises(ValueError):
            l.reais("R$ 100.00")

    def test_nao_inferir_arrematacao(self):
        for status in [
            "Sem Licitante",
            "Aberto para Lances",
            "Vendido condicional",
            "Encerrado",
            "Retirado",
        ]:
            r = l.gutemberg(LOTE, html(DETALHE.replace("Vendido", status)))
            self.assertIsNone(r.arrematacao)
        divergente = DETALHE.replace("225.001,90", "224.000,00", 1)
        self.assertIsNone(l.gutemberg(LOTE, html(divergente)).arrematacao)
        for ficha in [
            DETALHE.replace("lote_100", "lote_89"),
            DETALHE.replace("30/lotes", "99/lotes"),
            DETALHE.replace("11.180", "9.180"),
        ]:
            with self.assertRaises(ValueError):
                l.gutemberg(LOTE, html(ficha))

    def test_leilo_inicial_nao_e_lance_e_valor_de_mercado_nao_e_venda(self):
        lote = l.Lote("leilo", EVENTO, "DAF/XF 530")
        r = l.leilo(lote, html(LEILO))
        self.assertEqual(r.inicial, 26000000)
        self.assertIsNone(r.atual)
        self.assertIsNone(r.comissao_pct)
        self.assertIsNone(r.arrematacao)
        self.assertEqual(r.data_evento.isoformat(), "2026-12-29")
        r = l.leilo(
            lote,
            html(
                LEILO.replace("Lance Inicial", "Maior lance").replace(
                    "Aberto para lances", "Vendido"
                )
            ),
        )
        self.assertEqual(r.atual, 26000000)
        self.assertIsNone(r.arrematacao)
        r = l.leilo(lote, html(LEILO.replace("Lance Inicial", "Valor de arrematação")))
        self.assertEqual(r.arrematacao, 26000000)

    def test_leilo_separa_patios_e_detecta_catalogo_parcial(self):
        pagina = f"""<div class="lista-cards__resultados">1 lote · 2 em estoque</div>
        <a href="/veiculos/{EVENTO}/"><h2>Scania R 560</h2></a>
        <a href="/lote/{EVENTO}/"><h2>Volvo/VM 360 R</h2></a>"""
        lotes = list(l.descobrir_leilo(lambda _: html(pagina)))
        self.assertEqual([x.modelo for x in lotes], ["VOLVO/VM 360"])
        with self.assertRaises(ValueError):
            list(l.descobrir_leilo(lambda _: html(pagina.replace("1 lote", "2 lotes"))))

    def test_gutemberg_pagina_e_rejeita_dominio_externo(self):
        url = l.GUT + "leilao/30/lotes"
        agenda = f'<div class="box-leilao"><div class="card-body"><a href="{url}">Frota</a></div></div>'
        itens = '<div class="card-body"><a href="/item/100/detalhes?page=1"><h5>VW/DELIVERY 11.180</h5></a></div>Total 2 Lotes'
        primeira = itens + f'<a href="{url}?page=2">2</a>'
        abrir = Mock(
            side_effect=[
                html(agenda),
                html(primeira),
                html(itens.replace("100", "101")),
            ]
        )
        self.assertEqual(
            [x.codigo for x in l.descobrir_gutemberg(abrir)], ["100", "101"]
        )
        for ruim in (
            itens,
            primeira.replace("/item/", "https://exemplo.invalid/item/"),
        ):
            with self.assertRaises(ValueError):
                list(
                    l.descobrir_gutemberg(Mock(side_effect=[html(agenda), html(ruim)]))
                )

    def test_proxima_e_encerramento(self):
        r = l.gutemberg(LOTE, html(DETALHE))
        intervalo = lambda: h.proxima(r, AGORA, AGORA, True) - h.janela_atual(AGORA)
        self.assertEqual(intervalo(), timedelta(days=1))
        self.assertIsNone(h.proxima(r, AGORA, AGORA, False))
        r.situacao = "aberto"
        self.assertEqual(intervalo(), timedelta(minutes=15))
        r.data_evento = None
        self.assertEqual(intervalo(), timedelta(hours=2))
        self.assertIsNone(h.proxima(r, AGORA + timedelta(days=15), AGORA, False))

    @patch.object(h, "transacao")
    def test_revisitar_sem_catalogo_e_respeitar_bloqueio(self, conexao):
        fila = {str(n): l.Lote("gutemberg", str(n), VW, "30") for n in (100, 101)}
        ler = Mock(side_effect=PermissionError)
        with patch.object(h, "preparar", return_value=(fila, set(), False, False)):
            res = h.visitar("gutemberg", AGORA, float("inf"), ler)
        ler.assert_called_once_with(LOTE.url)
        self.assertEqual(res["falhas"], 1)
        with patch.object(h, "preparar", return_value=None):
            self.assertTrue(
                h.visitar("gutemberg", AGORA, float("inf"), ler)["repetida"]
            )

    def test_agenda_e_relatorios(self):
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {"path": "/api/coleta_leiloes", "schedule": "2,17,32,47 * * * *"},
            cfg["crons"],
        )
        with self.assertRaises(ValueError):
            h.consulta("outro")

    def test_endpoints_privados(self):
        for modulo in [coleta_leiloes, leiloes]:
            req = Mock(headers={})
            modulo.handler.do_GET(req)
            self.assertEqual(req.enviar.call_args.args[0], 401)

    def test_restricao_sql_aceita_nulo_e_valor_so_na_venda(self):
        # Executa o DDL da tabela, sem depender de credenciais no CI.
        sql = Path("supabase/migrations/20261224000100_leiloes.sql").read_text()
        ddl = "CREATE TABLE leilao_observacoes"
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(ddl + sql.split(ddl)[1].split(";")[0])
            comando = """INSERT INTO leilao_observacoes
              (fonte,evento,codigo,observado_em,situacao,arrematacao)
              VALUES ('gutemberg','1','2',?,?,?)"""
            for status in ("aberto", "condicional", "sem_venda", "vendido"):
                db.execute(comando, (status, status, None))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(comando, ("outro", "condicional", 100))
            db.execute(comando, ("final", "vendido", 100))
