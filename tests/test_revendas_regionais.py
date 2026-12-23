import unittest
from unittest.mock import Mock

from bs4 import BeautifulSoup

from openpesados import direcionada as dr
from openpesados import revendas_regionais as rev
from openpesados.fontes_municipais import Resultado

AXOR, ACCELO, VW, SCANIA = rev.FOCO
ALVOS = [
    {"modelo": m, "uf": "PA", "codigo_ibge": "1501402", "posicao": i, "saldo": 1}
    for i, m in enumerate(rev.FOCO, 1)
]


def html(s):
    return BeautifulSoup(s, "html.parser")


def fendaw(titulo, situacao=""):
    return html(f"""Veículos 1 Implementos 0
    <div>{situacao}<div><h3>{titulo}</h3>
    <a href="/veiculo/truck-2025-1234abcd">Ver Detalhes</a></div></div>""")


def aragao(numero, nome, versao, codigo):
    return html(f"""<main><div>
    <a class="block" href="/caminhoes/mercedes-benz-1/accelo/2025/{codigo}/"></a>
    <div><h3>{nome}</h3></div><p>{versao}</p></div>
    <button class="stock-pagination-page is-active">{numero}</button>
    <button class="stock-pagination-page">{"»" if numero == 1 else "«"}</button>
    </main>""")


class RevendasRegionais(unittest.TestCase):
    def test_grafias_e_modelos_vizinhos(self):
        for nome, esperado in [
            ("M. Benz Axor 25.45 S 6x2", AXOR),
            ("AXOR 2545S", AXOR),
            ("MB Accelo 11-17", ACCELO),
            ("Mercedes-Benz Accelo1117", ACCELO),
            ("VW Constellation 18-260", VW),
            ("Volkswagen 18260", VW),
            ("Scania R560 A6x4", SCANIA),
            ("Scania R-560", SCANIA),
            ("Actros 2545 S", None),
            ("Axor 2545 LS", None),
            ("Axor 2545", None),
            ("MB Accelo 815", None),
            ("VW 17.260", None),
            ("Scania RN 560", None),
            ("Scania R 560 / R 450", None),
            ("Scania R 560 zero km", None),
        ]:
            with self.subTest(nome=nome):
                self.assertEqual(rev.identificar(nome), esperado)

    def test_fendaw_exige_total_e_descarta_vendido_antes_da_ficha(self):
        render = Mock(return_value=fendaw("Scania R 560", "VENDIDO"))
        r = rev.monitorar("fendaw_to", ALVOS, None, render, Resultado())
        self.assertEqual((r.cartoes, r.pistas, render.call_count), (1, [], 1))
        render.return_value = html("Veículos 12 Implementos 0")
        with self.assertRaises(ValueError):
            rev.monitorar("fendaw_to", ALVOS, None, render, Resultado())

    def test_confronto_de_modelo_tracao_e_disponibilidade(self):
        for detalhe, n in [
            ("Axor 2545 S 6x2", 1),
            ("Axor 2545 S 6x4", 0),
            ("Axor 2545 S 6x2 vendido", 0),
            ("Actros 2545 S", 0),
            ("Axor 2545 S 6 x 4", 0),
            ("Axor 2545 S Sinistrado", 0),
        ]:
            with self.subTest(detalhe=detalhe):
                render = Mock(
                    side_effect=[fendaw("MB Axor 2545 S"), html(f"<h1>{detalhe}</h1>")]
                )
                r = rev.monitorar("fendaw_to", ALVOS, None, render, Resultado())
                self.assertEqual(len(r.pistas), n)
                self.assertEqual(r.ofertas, [])

    def test_aragao_pagina_seguinte_versao_e_ficha(self):
        a = aragao(1, "MERCEDES-BENZ Accelo", "Accelo 815", 1)
        b = aragao(2, "MERCEDES-BENZ Accelo", "Accelo 1117", 2)
        ficha = html("<main><h1>MERCEDES-BENZ Accelo</h1><p>Accelo 1117</p></main>")
        render = Mock(side_effect=[a, b, ficha])
        r = rev.monitorar("aragao_ce", ALVOS, None, render, Resultado())
        self.assertEqual(r.cartoes, 2)
        self.assertTrue(r.paginas[1].endswith("?pagina=2"))
        self.assertEqual(r.pistas[0][0], ACCELO)
        self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            rev.monitorar(
                "aragao_ce", ALVOS, None, Mock(side_effect=[a, a]), Resultado()
            )

    def test_aragao_confere_disponibilidade_estruturada(self):
        doc = """<script type="application/ld+json">
        {"@type":"Vehicle", "name":"Mercedes-Benz Accelo 1117",
         "offers":{"availability":"https://schema.org/InStock"}}</script>"""
        self.assertTrue(rev.conferir_aragao(html(doc), ACCELO))
        self.assertFalse(rev.conferir_aragao(html(doc), AXOR))
        self.assertFalse(
            rev.conferir_aragao(html(doc.replace("InStock", "OutOfStock")), ACCELO)
        )

    def test_renatruck_origem_e_link_controlados(self):
        cartao = """<div class="jet-listing-grid__item">
        <div class="jet-listing-dynamic-field__content">VW 18.260</div>
        <a href="/caminhoes/vw-18260/">Ver detalhes</a></div>"""
        ler = Mock(side_effect=[cartao, "<h1>Volks 18-260</h1>"])
        r = rev.monitorar("renatruck_ne", ALVOS, ler, None, Resultado())
        self.assertEqual(r.pistas[0][0], VW)
        self.assertEqual(r.ofertas, [])
        for prefixo in ("https://outro.invalid", "//outro.invalid"):
            ler = Mock(
                return_value=cartao.replace("/caminhoes/", prefixo + "/caminhoes/")
            )
            with self.assertRaises(ValueError):
                rev.monitorar("renatruck_ne", ALVOS, ler, None, Resultado())
            self.assertEqual(ler.call_count, 1)

    def test_rezende_distingue_estoque_vazio_de_mudanca_de_pagina(self):
        ler = Mock(
            return_value='<main><div role="status">Nenhum seminovo publicado neste momento.</div></main>'
        )
        r = rev.monitorar("rezende_norte", ALVOS, ler, None, Resultado())
        self.assertEqual((r.cartoes, len(r.avisos)), (0, 1))
        ler.return_value = "<main>Carregando...</main>"
        with self.assertRaises(ValueError):
            rev.monitorar("rezende_norte", ALVOS, ler, None, Resultado())
        ler.side_effect = [
            '<main><a href="/seminovos/scania-r560"><h2>Scania R 560</h2></a></main>',
            "<h1>Scania R560</h1>",
        ]
        r = rev.monitorar("rezende_norte", ALVOS, ler, None, Resultado())
        self.assertEqual(r.pistas[0][0], SCANIA)

    def test_fila_diaria_retomada_e_restricao(self):
        def novas(feitas):
            return [t for t in dr.fila(ALVOS, feitas, set()) if t.fonte in rev.CANAIS]

        tarefas = novas([])
        self.assertEqual(len(tarefas), 4)
        self.assertEqual({t.fonte for t in tarefas}, set(rev.CANAIS))
        self.assertTrue(
            all({a["modelo"] for a in t.alvos} == set(rev.FOCO) for t in tarefas)
        )
        self.assertFalse(novas([(*t.id, None) for t in tarefas]))
        visitas = dr.coletar(
            tarefas,
            set(),
            ler=Mock(side_effect=PermissionError),
            render=Mock(side_effect=PermissionError),
        )
        self.assertEqual(len(visitas), 4)
        self.assertTrue(all(e == "AcessoRestrito" for _, _, e in visitas))
        self.assertFalse(novas([(*t.id, e) for t, _, e in visitas]))
