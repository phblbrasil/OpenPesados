import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock

from bs4 import BeautifulSoup

from api.coletas import pregoes as api
from openpesados import pregoes as p
from openpesados.origens_leiloes import classificar

HOJE = date(2026, 12, 24)
CAB = "Leilão 72\nData\n16/12/26 09:30 - 23/12/26 15:00\nLista de lotes\n3 lotes encontrados"
LINHAS = [
    ["vendido", "0030", "VOLVO FH 460 6X2T 13/13", "R$ 60.000"],
    ["não vendido", "0031", "SCANIA R460 A6X2 24/25", "R$ 120.300"],
    ["condicional", "0032", "DAF XF FTS 480 24/25", "R$ 130.500,00"],
]

URL = p.MEGA + "/veiculos/caminhoes/ms/campo-grande/caminhao-volkswagen-j100"
LISTA = f"""Página 1 de 549
<div class="card finalized"><div class="message-sold">ARREMATADO</div>
<a class="card-title" href="{URL}">Caminhão Volkswagen</a>
<div class="card-number">J100</div><div class="card-price">R$ 34.000,00</div></div>"""
DETALHE = """<div class="auction-id"><div class="value">ML123</div><div class="value">J100</div></div>
<div class="price"><div class="header">Leilão encerrado</div><div class="value">R$ 73.900,00</div></div>
<div class="batch-type">Judicial</div><div class="bids-count"><div class="value">2</div></div>
<h1>Caminhão Volkswagen</h1><div class="tab-pane active"><div class="content">
Um caminhão marca Volkswagen, modelo 17.210, ano 2003</div></div>
<table><tr><th>Usuário</th><th>Placa</th><th>Automático</th><th>Criado em</th><th>Valor do Lance</th><th>Comissão</th></tr>
<tbody><tr><td>pessoa</td><td></td><td></td><td>16/11/2026 às 14:02</td>
<td>R$ 73.900,00</td><td>R$ 3.695,00</td></tr>
<tr><td></td><td></td><td></td><td>15/11/2026 às 14:00</td><td>R$ 40.000,00</td><td>R$ 2.000,00</td></tr></tbody></table>"""


def html(t):
    return BeautifulSoup(t, "html.parser")


class Pregoes(unittest.TestCase):
    def test_sodre_resultados(self):
        ls = p.sodre("72", CAB, LINHAS, HOJE)
        self.assertEqual([r.arrematacao for _, r in ls], [6000000, None, None])
        self.assertEqual(
            [r.situacao for _, r in ls], ["vendido", "sem_venda", "condicional"]
        )
        self.assertEqual(ls[0][1].data_evento, date(2026, 12, 16))
        self.assertEqual(ls[1][1].atual, 12030000)
        self.assertEqual(ls[0][0].codigo, "0030")

    def test_sodre_nao_aceita_lista_parcial_repetida_ou_outro_evento(self):
        for k, linhas in [("73", LINHAS), ("72", LINHAS[:2]), ("72", [LINHAS[0]] * 3)]:
            with self.assertRaises(ValueError):
                p.sodre(k, CAB, linhas, HOJE)
        self.assertEqual(p.sodre("72", CAB, LINHAS, date(2026, 12, 15)), [])

    def test_mega_ignora_preco_de_praca_e_confere_historico(self):
        abrir = Mock(side_effect=[html(LISTA), html(DETALHE)])
        lote, r = p.mega_pagina(1, abrir, HOJE)[0]
        self.assertEqual(lote.modelo, "VW TRUCK E BUS/17.210")
        self.assertEqual(
            (r.arrematacao, r.comissao_fixa, len(r.lances)), (7390000, 369500, 2)
        )
        self.assertIsNone(r.inicial)
        self.assertEqual(r.prova[0], "alienacao_judicial")
        self.assertNotIn("pessoa", repr(r))
        abrir = Mock(
            side_effect=[html(LISTA.replace("ARREMATADO", "FINALIZADO")), html(DETALHE)]
        )
        self.assertIsNone(p.mega_pagina(1, abrir, HOJE)[0][1].arrematacao)

    def test_mega_recusa_ficha_incompleta_ou_divergente(self):
        for s in [
            DETALHE.replace("J100", "J101"),
            DETALHE.replace(">2<", ">3<"),
            DETALHE.replace("73.900", "72.000", 1),
        ]:
            with self.assertRaises(ValueError):
                p.mega_lote(URL, "J100", True, Mock(return_value=html(s)), HOJE)

    def test_catalogo_nao_confirma_venda_e_limita_origem_ao_lote(self):
        capa = "LEILÃO DE VEÍCULOS\n20.12.26\nàs 10 horas\nVisitação: 18.12.26"
        folha = "1 M.BENZ/ATEGO 1719 CE 22/23\nSINISTRADO / R$ 32.000,00\n2 VOLVO/FH 540 6X4T 20/20\nVENDIDO NO ESTADO"
        ls = p.freitas("15", [capa, folha], HOJE)
        self.assertEqual([r.situacao for _, r in ls], ["catalogado", "catalogado"])
        self.assertTrue(all(r.arrematacao is r.inicial is None for _, r in ls))
        self.assertEqual(ls[0][1].prova[0], "sinistro")
        self.assertIsNone(ls[1][1].prova)
        self.assertTrue(ls[0][1].documento.endswith("#page=2"))
        self.assertEqual(
            p.freitas("15", [capa.replace("12.26", "12.24"), folha], HOJE), []
        )

    def test_origem_exige_indicio_explicito(self):
        for t in (
            "Grupo Bradesco",
            "não sinistrado",
            "Extrajudicial",
            "Banco e seguradoras",
            "Veículos apreendidos e renovação de frota",
        ):
            self.assertIsNone(classificar(t, "evento"))
        self.assertEqual(
            classificar("Recuperado de financiamento", "tipo")[0], "retomada_financeira"
        )
        self.assertEqual(
            classificar("RENOVAÇÃO DE FROTA", "evento")[0], "renovacao_frota"
        )
        self.assertEqual(classificar("Veículos apreendidos", "evento")[0], "apreensao")

    def test_cron_privado(self):
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {"path": "/api/coletas/pregoes", "schedule": "23 * * * *"}, cfg["crons"]
        )
        req = Mock(headers={})
        api.handler.do_GET(req)
        self.assertEqual(req.enviar.call_args.args[0], 401)
