import json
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

    def test_gs_ignora_rodape_e_veiculos_relacionados(self):
        vitrine = """1 veículo disponível
        <a href="/veiculo/11"><h3>Axor 2545S</h3></a>"""
        ficha = """<main><div class="grid"><aside><h1>Axor 2545 S 6x2</h1>
        </aside></div>Outro caminhão 6x4</main><footer>Direitos reservados</footer>"""
        r = rev.monitorar(
            "gs_recife", ALVOS, Mock(side_effect=[vitrine, ficha]), None, Resultado()
        )
        self.assertEqual(r.pistas[0][0], AXOR)
        self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            rev.monitorar(
                "gs_recife",
                ALVOS,
                Mock(return_value=vitrine.replace("1 veículo", "2 veículos")),
                None,
                Resultado(),
            )

    def test_novo_mundo_confere_versao_na_ficha(self):
        vitrine = """<div class="car_product_item"><h3>
        <a href="usado/12">CONSTELLATION 18-260</a></h3></div>"""
        for modelo, n in [("18.260", 1), ("17.260", 0)]:
            ficha = f"""<section class="product_details_area"><div class="product_list_right">
            <h3>VW {modelo}</h3></div></section>"""
            r = rev.monitorar(
                "novo_mundo",
                ALVOS,
                Mock(side_effect=[vitrine, ficha]),
                None,
                Resultado(),
            )
            self.assertEqual(len(r.pistas), n)
            self.assertTrue(r.paginas[-1].endswith("/usado/12"))

    def test_comtrasil_ignora_placa_e_exige_disponibilidade(self):
        self.assertIsNone(rev.identificar("Mercedes Accelo PLACA 1117"))
        vitrine = """<div class="maso-item"><h3><a href="/portfolio/accelo-1117/">
        MERCEDES BENS ACCELO 1117 PLACA 2545</a></h3></div>"""
        for status, n in [("Vendido", 0), ("", 1)]:
            ficha = f"""<div><div class="header-base"><h1>MB Accelo 1117</h1></div>
            <div class="section-item">{status}</div></div>"""
            r = rev.monitorar(
                "comtrasil",
                ALVOS,
                Mock(side_effect=[vitrine, ficha]),
                None,
                Resultado(),
            )
            self.assertEqual(len(r.pistas), n)
            self.assertFalse(r.ofertas)

    def test_wlm_paginacao_filial_e_total(self):
        def pagina(local, codigo):
            return f"""Localizados 2 resultados
            <div class="vehicles-container"><div class="card">
            <h3>SCANIA R560 A6X4</h3><p class="text-capitalize">Trukados {local}</p>
            <a href="/estoque/scania-r560-{codigo}">Mais informações</a></div></div>"""

        sp = pagina("Sumaré (SP)", 1)
        pa = pagina("Marabá (PA)", 2)
        ficha = """<div class="vehicle-stock-details"><h1>Scania R 560</h1>
            <h2>Trukados Marabá (PA)</h2></div>"""
        r = rev.monitorar(
            "wlm_trukados", ALVOS, Mock(side_effect=[sp, pa, ficha]), None, Resultado()
        )
        self.assertEqual((r.cartoes, len(r.pistas), len(r.paginas)), (2, 1, 3))
        self.assertTrue(r.paginas[1].endswith("?page=2"))
        self.assertEqual(r.pistas[0][0], SCANIA)
        self.assertTrue(r.pistas[0][1].endswith("-2"))
        for segunda in (sp, pa.replace("2 resultados", "3 resultados")):
            with self.assertRaises(ValueError):
                rev.monitorar(
                    "wlm_trukados",
                    ALVOS,
                    Mock(side_effect=[sp, segunda]),
                    None,
                    Resultado(),
                )

    def test_portal_confere_ibge_uf_e_categoria_antes_da_ficha(self):
        def item(i, cidade, uf, tipo="Caminhão"):
            return {
                "id": str(i).zfill(10),
                "titulo": "Accelo 1117",
                "tipo": tipo,
                "cidade": cidade,
                "uf": uf,
            }

        primeira = json.dumps(
            {
                "itens": [
                    item(1, "Sumaré", "SP"),
                    item(2, "Manaus", "PA"),
                    item(3, "Manaus", "AM", "Carreta"),
                    item(4, "", None),
                ],
                "temMais": True,
            }
        )
        segunda = json.dumps({"itens": [item(5, "Pedreiras", "MA")], "temMais": False})
        for municipio, n in [
            ("Pedreiras/MA", 1),
            ("Teresina/PI", 0),
            ("São Luís/MA", 0),
            ("", 0),
        ]:
            ficha = f"""<article id="corpo"><h1>MB Accelo 1117</h1>
            <p>Caminhão 2025 em {municipio}. Preço a combinar.</p></article>"""
            r = rev.monitorar(
                "portal_caminhoneiro",
                ALVOS,
                Mock(side_effect=[primeira, segunda, ficha]),
                None,
                Resultado(),
            )
            self.assertEqual((r.cartoes, len(r.pistas)), (5, n))
            self.assertTrue(r.paginas[1].endswith("pagina=2"))
            self.assertTrue(r.paginas[-1].endswith("/0000000005"))
            self.assertFalse(r.ofertas)
        with self.assertRaises(ValueError):
            rev.monitorar(
                "portal_caminhoneiro",
                ALVOS,
                Mock(return_value='{"itens":[]}'),
                None,
                Resultado(),
            )

    def test_agroads_percorre_os_dois_estados_e_confronta_local(self):
        def pagina(codigo, cidade, modelo):
            return f"""<div class="lista"><ul><li><div class="flexi">
                <a class="titulo" href="/caminhao_{codigo}.html">{modelo}</a>
                <div class="adicional">{cidade}</div></div></li></ul></div>Página 1 de 1"""

        ba = pagina(1, "Teodoro Sampaio - Bahia", "VW Saveiro")
        pa = pagina(2, "Paragominas - Pará (PA)", "VW 18-260")
        for cidade, n in [("Paragominas", 1), ("Belém", 0)]:
            ficha = f"""<div id="producto_datos"><h1>VW 18.260</h1>
                <dl><dt>Localização:</dt><dd>{cidade}, Pará (PA)</dd></dl></div>"""
            ler = Mock(side_effect=[ba, pa, ficha])
            r = rev.monitorar("agroads", ALVOS, ler, None, Resultado())
            self.assertEqual((r.cartoes, len(r.pistas)), (2, n))
            self.assertTrue(r.paginas[1].endswith("para-(pa)-brasil/"))
        with self.assertRaises(ValueError):
            rev.monitorar("agroads", ALVOS, Mock(return_value=pa), None, Resultado())

    def test_portal_distingue_estoque_vazio_e_pagina_incompleta(self):
        ler = Mock(return_value='{"itens":[],"temMais":false}')
        r = rev.monitorar("portal_caminhoneiro", ALVOS, ler, None, Resultado())
        self.assertEqual((r.cartoes, len(r.avisos)), (0, 1))
        ler.return_value = '{"itens":[],"temMais":true}'
        with self.assertRaises(ValueError):
            rev.monitorar("portal_caminhoneiro", ALVOS, ler, None, Resultado())

    def test_fila_diaria_retomada_e_restricao(self):
        def novas(feitas):
            return [t for t in dr.fila(ALVOS, feitas, set()) if t.fonte in rev.CANAIS]

        tarefas = novas([])
        self.assertEqual(len(tarefas), len(rev.CANAIS))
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
        self.assertEqual(len(visitas), len(rev.CANAIS))
        self.assertTrue(all(e == "AcessoRestrito" for _, _, e in visitas))
        self.assertFalse(novas([(*t.id, e) for t, _, e in visitas]))
