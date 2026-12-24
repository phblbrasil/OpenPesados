import unittest
from unittest.mock import Mock

from openpesados import direcionada as dr
from openpesados import frotas_regionais as fr
from openpesados.fontes_municipais import Resultado

AXOR, SCANIA = fr.FOCO
ALVOS = [
    {"modelo": m, "uf": "PA", "codigo_ibge": "1501402", "posicao": i, "saldo": 1}
    for i, m in enumerate((*fr.FOCO, "M.BENZ/ACCELO 1117"), 1)
]


def coletar(fonte, *paginas):
    return fr.monitorar(fonte, ALVOS, Mock(side_effect=paginas), Resultado())


NOME = "Transportadora - Renovação de frota caminhões"
AGENDA = f"""<div class="box-leilao"><div class="card-body">
<a href="/leilao/99/lotes">{NOME}</a>Em andamento</div></div>"""
LOCAL = "<p><strong>Local do Leilão:</strong> Rodovia - CANDEIAS - BA</p>"
ABERTO = '<div class="label_lote aberto_lance">Aberto para Lances</div>'
LOTES = f"""<h1>{NOME}</h1>{LOCAL}Total 1 Lotes
<div class="card-body"><a href="/item/45/detalhes?page=1"><h5>Axor 2545 S 6x2</h5></a>
Emplacado em PR {ABERTO} Lance inicial R$ 120.000</div>"""
FICHA = f"""<a href="{fr.GUT}leilao/99/lotes?page=1">Voltar</a>
<h1 class="float-lg-left">Lote 1</h1><h1>MB Axor 2545 S 6x2</h1>
{ABERTO} {NOME} {LOCAL}"""

LEILO = """<span class="lista-cards__resultados">1 lote</span>
<a href="/lote/12345678-abcd-aaaa-bbbb-012345678901/">
<h2>SCANIA/R 560 A (2P)</h2><span class="card-estoque__local-texto">Eusébio/CE</span>
Dar lance</a>"""
DETALHE = """<h1 class="nome-lote">Scania R560 A (2P) 2024</h1>
<div class="informacoes-lote-2026__item">Localização PATIO CE (EUSÉBIO/CE)</div>
<div class="informacoes-lote-2026__item">Tipo Retomada Renovação de Frota</div>
Dar lance"""


class FrotasRegionais(unittest.TestCase):
    def test_baggeto_csv_confere_id_status_e_tracao(self):
        csv = """marca,modelo,tracao,status,id
Scania,R540,6x4,venda,scania-1
Scania,R560,6x4,vendido,scania-2
Mercedes-Benz,Axor 2545 S,6x4,venda,axor
Scania,R560,6x4,venda,scania-3
"""
        r = coletar("baggeto", csv)
        self.assertEqual((r.cartoes, len(r.pistas)), (4, 1))
        self.assertTrue(r.pistas[0][1].endswith("?veiculo=scania-3"))
        self.assertFalse(r.ofertas)
        for ruim in (
            csv.replace("scania-3", "scania-2"),
            csv.replace("status", "campo"),
            csv.replace("scania-3", "a&b"),
        ):
            with self.assertRaises(ValueError):
                coletar("baggeto", ruim)

    def test_fila_dois_modelos_retomada_e_restricao(self):
        def fila(alvos, feitas):
            return [t for t in dr.fila(alvos, feitas, set()) if t.fonte in fr.CANAIS]

        tarefas = fila(ALVOS, [])
        self.assertEqual({t.fonte for t in tarefas}, set(fr.CANAIS))
        self.assertEqual(len(tarefas), len(fr.CANAIS))
        self.assertTrue(
            all({a["modelo"] for a in t.alvos} == set(fr.FOCO) for t in tarefas)
        )
        self.assertFalse(fila(ALVOS[2:], []))
        self.assertFalse(fila(ALVOS, [(*t.id, None) for t in tarefas]))
        visitas = dr.coletar(tarefas, set(), ler=Mock(side_effect=PermissionError))
        self.assertEqual(len(visitas), len(tarefas))
        self.assertFalse(fila(ALVOS, [(*t.id, e) for t, _, e in visitas]))
        self.assertTrue(all(e == "AcessoRestrito" for _, _, e in visitas))

    def test_agenda_so_renovacao_em_andamento(self):
        for outro in (
            AGENDA.replace(NOME, "Venda judicial"),
            AGENDA.replace("Em andamento", "Encerrado"),
        ):
            self.assertEqual(coletar("gutemberg_frota", outro).cartoes, 0)
        r = coletar("gutemberg_frota", AGENDA, LOTES, FICHA)
        self.assertEqual(r.cartoes, 1)
        self.assertEqual(r.pistas[0][:2], [AXOR, fr.GUT + "item/45/detalhes"])
        self.assertIn("CANDEIAS/BA", r.pistas[0][2])
        self.assertIn("confirmar pátio", r.pistas[0][2])
        self.assertFalse(r.ofertas)

    def test_leilao_confere_vinculo_uf_tracao_e_status(self):
        for ficha in (
            FICHA.replace("99/", "100/"),
            FICHA.replace("6x2", "6x4"),
            FICHA.replace(ABERTO, "Encerrado"),
            FICHA.replace("CANDEIAS - BA", "BELEM - PA"),
            FICHA.replace("Axor", "Actros"),
        ):
            r = coletar("gutemberg_frota", AGENDA, LOTES, ficha)
            self.assertFalse(r.pistas)
        self.assertFalse(
            coletar("gutemberg_frota", AGENDA, LOTES.replace(ABERTO, "Vendido")).pistas
        )
        self.assertFalse(
            coletar(
                "gutemberg_frota",
                AGENDA,
                LOTES.replace("CANDEIAS - BA", "CAMPINAS - SP"),
                FICHA.replace("CANDEIAS - BA", "CAMPINAS - SP"),
            ).pistas
        )

    def test_paginacao_leilao_total_repeticao_e_dominio(self):
        inicio = LOTES.replace("1 Lotes", "2 Lotes").replace(
            "Axor 2545 S", "Actros 2545 S"
        )
        proxima = f'<a href="{fr.GUT}leilao/99/lotes?page=2">2</a>'
        fim = inicio.replace("/45/", "/49/")
        r = coletar("gutemberg_frota", AGENDA, inicio + proxima, fim)
        self.assertEqual(r.cartoes, 2)
        self.assertTrue(r.paginas[-1].endswith("?page=2"))
        for paginas in [
            (inicio,),
            (inicio + proxima, inicio),
            (LOTES.replace("/item/", "//outro.invalid/item/"),),
        ]:
            with self.assertRaises(ValueError):
                coletar("gutemberg_frota", AGENDA, *paginas)

    def test_leilo_recusa_seguradora_estoque_e_lote_sem_renovacao(self):
        for link, ficha, n in [
            (LEILO, DETALHE, 1),
            (LEILO.replace("/lote/", "/veiculos/"), DETALHE, 0),
            (
                LEILO,
                DETALHE.replace("Renovação de Frota", "Recuperado de Seguradora"),
                0,
            ),
            (LEILO, DETALHE.replace("Renovação de Frota", "Venda extrajudicial"), 0),
            (LEILO, DETALHE.replace("EUSÉBIO/CE", "Fortaleza/CE"), 0),
            (LEILO, DETALHE.replace("Dar lance", "Encerrado"), 0),
            (
                LEILO.replace("Eusébio/CE", "Sumaré/SP"),
                DETALHE.replace("EUSÉBIO/CE", "SUMARÉ/SP"),
                0,
            ),
        ]:
            r = coletar("leilo_nne", link, ficha, link)
            self.assertEqual((r.cartoes, len(r.pistas)), (1, n))
            self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            coletar("leilo_nne", LEILO.replace("1 lote", "2 lotes"))

    def test_fichas_das_transportadoras(self):
        for f, cartao, ficha in [
            (
                "brambila",
                '<a href="seminovo/scania"><p class="seminovos_title">Scania R 560</p></a>',
                '<div class="col-lg-8"><p class="seminovos_title">Scania R560</p></div>',
            ),
            (
                "veronese",
                """Exibindo 1 - 1 de 1 <a class="card" href="DetalhesVeiculo.aspx?&veiculo=55">
            <div class="card__features">Scania</div><h2 class="card__title">R 560</h2></a>""",
                '<main class="content"><h1 class="vehicle__title">Scania R 560</h1></main>',
            ),
            (
                "pra_frente",
                """<li class="product"><a href="/produto/scania/" class="woocommerce-loop-product__link">
            <h2>Scania R560</h2></a></li>""",
                '<div class="product type-product"><h1 class="product_title">Scania R 560</h1></div>',
            ),
        ]:
            with self.subTest(fonte=f):
                r = coletar(f, cartao, ficha)
                self.assertEqual(r.pistas[0][0], SCANIA)
                self.assertFalse(r.ofertas)
                self.assertFalse(coletar(f, cartao, ficha.replace("560", "540")).pistas)

    def test_combustiveis_sem_inferir_origem(self):
        card = '<a class="postinho-seminovo" href="/seminovos/axor/"><h6>MB Axor 2545S</h6></a>'
        ficha = '<div class="seminovos-single"><h3 class="subtitulo">Axor 2545 S</h3> %s</div>'
        for situacao, n in [
            ("6x2", 1),
            ("6x4", 0),
            ("Vendido", 0),
            ("Localização: Sumaré/SP", 0),
            ("Pátio: Marabá/PA", 1),
        ]:
            r = coletar("fribon", card, ficha % situacao)
            self.assertEqual(len(r.pistas), n)
            self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            coletar("fribon", card.replace("/seminovos/", "//outro.invalid/seminovos/"))

    def test_rodorental_paginas_faixa_e_ficha(self):
        pagina = """Exibindo {i}–{i} de 2 resultados
        <li class="product"><a class="woocommerce-loop-product__link" href="/produto/cacamba-{i}-m%c2%b3/">
        <h3>Scania R{modelo}</h3></a></li>"""
        a = pagina.format(i=1, modelo=450)
        b = pagina.format(i=2, modelo=560)
        ficha = '<div class="summary"><h1 class="product_title">Scania R560</h1></div>'
        r = coletar("rodorental", a, b, ficha)
        self.assertTrue(r.paginas[1].endswith("page/2/"))
        self.assertEqual((r.cartoes, len(r.pistas)), (2, 1))
        self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            coletar("rodorental", a, a)

    def test_paginas_sem_ficha(self):
        pagina = '<section id="seminovos"><article class="seminovo-card"><h3>Axor 2545 S</h3>6x2</article></section>'
        r = coletar("sudoeste", pagina)
        self.assertIn("ficha individual", r.pistas[0][2])
        self.assertFalse(coletar("sudoeste", pagina.replace("6x2", "6x4")).pistas)
        r = coletar("ph_intralog", "<h2>Venda de seminovos pesados</h2>")
        self.assertFalse(r.pistas)
        self.assertIn("sem inventário", r.avisos[0])
        with self.assertRaises(ValueError):
            coletar("ph_intralog", "Erro de carregamento")
