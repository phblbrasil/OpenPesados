import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from api.coletas import arquivos_leiloes as api
from openpesados import arquivos_leiloes as a
from openpesados import leiloes as l


def html(s):
    return BeautifulSoup(s, "html.parser")


HOJE = date(2026, 12, 24)
ROTA = "81/leilao-teste"
EVENTO = """<div class="v2-seo-snapshot"><dl>
<dt>Status</dt><dd>encerrado</dd><dt>Data</dt><dd>30/04/2025 20:00</dd>
<dt>Lotes</dt><dd>1</dd></dl><a href="/lote/293/caminhao">Caminhão VOLVO FH 540 6X4T</a></div>"""
FICHA = f"""<link rel="canonical" href="{l.JUSTO}lote/293/caminhao">
<div class="v2-seo-snapshot"><h1>Lance Justo Leilões - Caminhão VOLVO FH 540 6X4T</h1>
<dl><dt>Status</dt><dd>vendido</dd><dt>Avaliação</dt><dd>R$ 350000.00</dd>
<dt>Lance atual</dt><dd>R$ 352000.00</dd></dl><a href="/leilao/{ROTA}">Evento</a></div>"""
RESULTADO = """Leilão 81
Lote 1
Caminhão VOLVO FH 540 6X4T
ÚNICO LEILÃO
Qua. 30/04/2025 - 17:00h
Valor inicial:
R$ 175.000,00
ENCERRADO
Comissão do leiloeiro
5% sobre o valor de arrematação
Total de lances
145 lances
VENDIDO
MAIOR LANCE (1º LEILÃO)
por participante
R$ 352.000,00
Avaliação: R$ 350.000,00
"""


class Arquivos(unittest.TestCase):
    def resultado(self, ficha=FICHA, pagina=RESULTADO):
        abrir = Mock(side_effect=[html(EVENTO), html(ficha)])
        return a.evento("lance_justo", ROTA, abrir, HOJE, lambda _: pagina)[0]

    def test_ficha_renderizada_e_resumo_concordam(self):
        lote, r = self.resultado()
        self.assertEqual(lote.url, l.JUSTO + "lote/293")
        self.assertEqual(
            (r.inicial, r.arrematacao, r.comissao_pct), (17500000, 35200000, 5)
        )
        self.assertEqual((r.total_lances, r.lances), (145, set()))
        self.assertNotIn("participante", repr(r))

    def test_faltou_confirmacao_na_ficha(self):
        for ficha, pagina in [
            (FICHA.replace("vendido", "condicional"), RESULTADO),
            (FICHA.replace("352000", "350000"), RESULTADO),
            (FICHA, RESULTADO.replace("145 lances", "0 lances")),
            (FICHA, RESULTADO.replace("2025", "2024")),
            (FICHA, RESULTADO.replace("VENDIDO", "Outros lotes deste leilão\nVENDIDO")),
        ]:
            self.assertIsNone(self.resultado(ficha, pagina)[1].arrematacao)
        with self.assertRaises(ValueError):
            self.resultado(FICHA.replace("/293/", "/292/"))

    def test_retirado_sem_contador_de_lances(self):
        tela = RESULTADO.partition("ÚNICO LEILÃO")[0] + "RETIRADO"
        _, r = self.resultado(FICHA.replace("vendido", "retirado"), tela)
        self.assertEqual(r.situacao, "suspenso")
        self.assertIsNone(r.total_lances)
        self.assertIsNone(r.arrematacao)
        with self.assertRaises(ValueError):
            self.resultado(FICHA, tela)

    def test_corte_por_data(self):
        for dia in ["30/04/2024", "25/12/2026", "01/01/2027"]:
            abrir = Mock(return_value=html(EVENTO.replace("30/04/2025", dia)))
            self.assertEqual(a.evento("lance_justo", ROTA, abrir, HOJE), [])
            abrir.assert_called_once()

    def test_agenda_paginada_com_publicidade(self):
        b = l.BASES["sn"]
        bloco = """<div class="box-leilao"><div class="card-body">
        <a href="/leilao/2/lotes">Caminhões</a>Data: 01/01/2025</div></div>"""
        abrir = Mock(
            side_effect=[
                html(
                    bloco
                    + bloco.replace("/leilao/", "https://externo.invalid/leilao/")
                    + f'<a href="{b}leiloes/encerrados?page=2">2</a>'
                ),
                html(bloco.replace("2025", "2024")),
            ]
        )
        self.assertEqual(a.agenda("sn", abrir, HOJE), {"2": 0})
        self.assertEqual(abrir.call_count, 2)

    def test_joao_emilio_sem_resultado(self):
        b = l.BASES["joao_emilio"]
        lote = l.Lote("joao_emilio", "5", "M.BENZ/ATEGO 1719", "11")
        ficha = f"""<div class="detalhes-lote" id="lote_5">
        <a href="{b}leilao/11/lotes">Voltar</a>
        <h1 class="float-lg-left">LOTE 03</h1><h1>M.BENZ/ATEGO 1719</h1>
        <h6>Data do Leilão: 01/02/2026</h6><h6>Lance Inicial: R$161.000,00</h6>
        <div class="btn-block"><strong>ENCERRADO</strong></div></div>"""
        r = l.gutemberg(lote, html(ficha))
        self.assertEqual(
            (r.situacao, r.inicial, r.arrematacao), ("encerrado", 16100000, None)
        )
        self.assertEqual(r.data_evento, date(2026, 2, 1))
        self.assertIsNone(l.identificar("VW 17.210/Comil Versatile I ônibus"))
        with self.assertRaises(ValueError):
            l.gutemberg(lote, html(ficha.replace(b, l.GUT)))

    def test_limite_e_repeticao_da_janela(self):
        db = Mock()
        db.execute.return_value.fetchone.return_value = None
        with patch.object(a, "transacao") as t:
            t.return_value.__enter__.return_value = db
            ler = Mock()
            self.assertTrue(a.coletar("sn", a.datetime.now(a.FUSO), 0, ler)["repetida"])
            ler.assert_not_called()

    def test_cron_privado(self):
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {"path": "/api/coletas/arquivos_leiloes", "schedule": "39 * * * *"},
            cfg["crons"],
        )
        req = Mock(headers={})
        api.handler.do_GET(req)
        self.assertEqual(req.enviar.call_args.args[0], 401)

    def test_catalogo_vazio_explicito_e_desativados(self):
        vazio = html("NENHUM LOTE ENCONTRADO NO MOMENTO")
        self.assertEqual(list(l.catalogo_evento("lance", "23", lambda _: vazio)), [])
        desativado = """Total 1 Lote<div class="card-body"><h4>Lote 99</h4>
            <a href="#"><h5>Automóvel</h5></a></div>"""
        self.assertEqual(
            list(l.catalogo_evento("joao_emilio", "5", lambda _: html(desativado))), []
        )
        with self.assertRaises(ValueError):
            list(
                l.catalogo_evento(
                    "joao_emilio",
                    "5",
                    lambda _: html(desativado.replace("Automóvel", "VOLVO FH 540")),
                )
            )

    def test_relatorio_restringe_periodo_e_resultado(self):
        sql = a.h.consulta("arrematacoes")
        self.assertIn("pos=1", sql)
        self.assertIn("arrematacao_brl IS NOT NULL", sql)
        self.assertIn("DATE '2025-01-01'", sql)
        self.assertIn("DATE '2027-01-01'", sql)
