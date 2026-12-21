import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openpesados import norte_nordeste as n
from openpesados import pracas
from openpesados.top20 import FimDaJanela


class Agendamento(unittest.TestCase):
    def test_ordem_e_paginacao(self):
        plano = list(
            n.plano({("querotruck", "uf/BA/1"): 24, ("querotruck", "uf/PA/1"): 18})
        )
        qt = [b for f, b in plano if f == "querotruck"]
        self.assertEqual(qt[:4], ["uf/BA/1", "uf/BA/2", "uf/PA/1", "uf/MA/1"])
        self.assertEqual(len([b for b in qt if b.startswith("modelo/")]), 23)
        self.assertEqual(len([b for b in qt if b.endswith("/1")]), 16)
        self.assertEqual(len([b for _, b in plano if b.startswith("catalogo/")]), 9)
        self.assertEqual(len(plano), len(set(plano)))

    def test_retoma_sem_repetir_fichas_ou_iniciar_browser_sem_pendencias(self):
        historico = []

        def gravar(f, b, k, itens, erro):
            historico.append((f, b, k, erro))
            return len(itens)

        def consultar(f, b, ler, render, vistos):
            return (24 if b == "uf/BA/1" else 3), []

        n.coletar(historico, gravar, consulta=consultar)
        self.assertIn(("querotruck", "uf/BA/2", 3, None), historico)
        with patch("openpesados.chromium.navegador") as abrir:
            self.assertEqual(n.coletar(historico, gravar), {})
            abrir.assert_not_called()
        historico.remove(("querotruck", "uf/BA/2", 3, None))
        self.assertEqual(
            n.coletar(historico, gravar, consulta=consultar), {"querotruck/uf/BA/2": 0}
        )

    def test_limite_de_tempo_nao_grava_sucesso_vazio(self):
        gravar = Mock()
        consulta = Mock(side_effect=FimDaJanela)
        self.assertEqual(
            n.coletar([], gravar, consulta=consulta), {"avanthy/seminovos": "pendente"}
        )
        gravar.assert_not_called()

    def test_erro_fica_isolado_e_restricao_suspende_dominio(self):
        feitos = []

        def gravar(f, b, k, itens, erro):
            feitos.append((f, b, k, erro))
            return len(itens)

        def consultar(f, b, *_):
            if f == "querotruck":
                raise PermissionError()
            if f == "tracbel":
                raise TimeoutError()
            return 0, []

        resultado = n.coletar([], gravar, consulta=consultar)
        self.assertEqual(resultado["tracbel/FH 540"], "erro")
        self.assertEqual(resultado["querotruck/uf/BA/1"], "restrito")
        self.assertIn(("querotruck", "uf/BA/1", 0, "AcessoRestrito"), feitos)
        self.assertIn("scvirtual/Norte e Nordeste", resultado)
        self.assertEqual(sum(f == "querotruck" for f, _, _, _ in feitos), 1)
        self.assertEqual(
            n.coletar(feitos, gravar, consulta=lambda *_: (0, [])),
            {"tracbel/FH 540": 0},
        )

    def test_uma_ficha_incompleta_nao_some_de_outro_filtro(self):
        def consultar(f, b, ler, render, vistos):
            if b == "uf/PA/1":
                vistos.add("abc")
                raise ValueError("rede")
            if b == "uf/MA/1":
                return 1, [] if "abc" in vistos else ["abc"]
            return 1, []

        resultado = n.coletar(
            [], lambda f, b, k, itens, e: len(itens), consulta=consultar
        )
        self.assertEqual(resultado["querotruck/uf/MA/1"], 1)

    def test_funcao_privada_e_agendamento(self):
        from api.coletas.portais import handler
        from openpesados.servidor import Rotina

        self.assertTrue(issubclass(handler, Rotina))
        self.assertIs(handler.executar, n.nuvem)
        cfg = json.loads((Path(__file__).parents[1] / "vercel.json").read_text())
        agenda = {r["path"]: r["schedule"] for r in cfg["crons"]}
        self.assertEqual(
            agenda["/api/coletas/portais"], "0,7,14,21,28,35,42,49 14 * * *"
        )
        self.assertIn(
            "navegador", cfg["functions"]["api/coletas/portais.py"]["includeFiles"]
        )


class Catalogos(unittest.TestCase):
    def test_catalogo_ausente_nao_gera_sucesso(self):
        with self.assertRaises(ValueError):
            pracas.tiao("BA", lambda _: "<title>Bahia (BA)</title>10 resultados")
        self.assertEqual(
            pracas.tiao("BA", lambda _: "<title>Bahia (BA)</title>0 resultados"),
            (0, []),
        )

    def test_tiao_confere_ano_local_e_km(self):
        vitrine = pracas.TIAO + "maquinas/caminhao/ma"
        rota = "maquina/caminhao-atego-1719-sao-luis-ma-ffffffff"
        nome = "Caminhão Mercedes-Benz Atego 1719"
        paginas = {
            vitrine: f"""<title>Usados (MA)</title><div><a href="/{rota}">{nome}</a>
        Caminhão São Luís / MA Ano Fabricação: 2018 Horas trabalhadas: 20.000 hrs
        R$ 415.000,00 R$ 369.000,00 Ver ficha completa</div>""",
            pracas.TIAO
            + rota: f"""<h1>{nome}</h1>Sobre o equipamento ATEGO 1719 4x2 Ano: 2018/2018
        Horímetro: 20.000h KM: 78.956 km Local: São Luís/MA Por R$ 369.000,00
        Ver descrição completa Caminhão · Usado {nome} 2018 Código TM123 São Luís / MA
        R$ 415.000 R$ 369.000 Tenho interesse""",
        }
        r = pracas.tiao("MA", paginas.__getitem__)[1][0]
        self.assertEqual(
            (r["km"], r["modelo"], r["uf"], r["exibido_centavos"]),
            (78956, "M.BENZ/ATEGO 1719", "MA", 36900000),
        )
        for campo in ("KM:", "Local: São Luís/MA", "2018/2018", "TM123"):
            self.assertEqual(
                pracas.tiao("MA", lambda u, campo=campo: paginas[u].replace(campo, "")),
                (1, []),
            )

    def test_popagro_isola_valor_do_caminhao(self):
        nome = "Caminhão Volvo FH 540 ano 2018"
        vitrine = pracas.POP + "produtos/caminhoes-e-carretas/caminhoes/ba"
        rota = "/loja/caminhoes/volvo/detalhe/fh-540/" + "a" * 24
        card = f'<a href="{rota}">{nome} R$ 470.000 Para comprar 2018 BA Tenho interesse</a>'

        def ler(desc):
            return pracas.popagro(
                "BA",
                lambda u: (
                    card
                    if u == vitrine
                    else f"""<h1>{nome}</h1>
            Para comprar R$ 470.000 Enviar mensagem Localização BA Marca Volvo Modelo FH 540 Ano 2018
            Condição Usado Descrição {desc} Veja também"""
                ),
            )[1]

        item = ler(nome + " De R$ 500.000,00 Por R$ 470 mil Carreta por R$ 140 mil")[0]
        self.assertIsNone(item["km"])
        self.assertEqual(item["exibido_centavos"], 47000000)
        self.assertEqual(ler("Cavalo + carreta. Tudo por R$ 470.000"), [])
        self.assertEqual(ler("Caminhão e equipamentos, preço na ficha"), [])
        self.assertEqual(ler("veículo vendido"), [])
