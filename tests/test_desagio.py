import json
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from api import desagio_leiloes, leiloes
from openpesados import desagio as d
from openpesados.configuracao_leiloes import CAVALO, RIGIDO, extrair

DIA = date(2026, 12, 10)
VENDA = {
    "fonte": "sodre",
    "evento": "7",
    "codigo": "020",
    "numero": "020",
    "modelo": "VOLVO/FH 460",
    "ano_modelo": 2013,
    "ano_informado": None,
    "tipo_veiculo": CAVALO,
    "tracao": "6x2",
    "carroceria": None,
    "situacao": "vendido",
    "data_evento": DIA,
    "origem": "nao_identificada",
    "arrematacao_brl": Decimal(60000),
    "comissao_fixa_brl": None,
    "comissao_calculada_brl": None,
    "despesas_brl": None,
    "documento": "https://example.org/lote",
}


def oferta(i, dias=-1, **campos):
    r = {
        "fonte": f"portal{i % 3}",
        "codigo": str(i),
        "dia": DIA + timedelta(days=dias),
        "ano_informado": 2013,
        "tipo_ano": "modelo",
        "tracao": "6x2",
        "tipo_veiculo": CAVALO,
        "carroceria": "",
        "modelo": VENDA["modelo"],
        "status": "candidato",
        "km": 100000 + i,
        "valor_exibido_brl": Decimal(98000 + 1000 * i),
        "desmobilizacao": 0,
        "vinculo_posterior": 0,
        "url": "https://example.org",
    }
    r.update(campos)
    return r


class Desagio(unittest.TestCase):
    def test_ano_e_tracao_do_lote(self):
        cfg = extrair("VOLVO FH 460 6X2T 13/13", DIA, abreviado=True)
        self.assertEqual(
            (cfg.ano_modelo, cfg.tipo_veiculo, cfg.tracao), (2013, CAVALO, "6x2")
        )
        cfg = extrair(
            "VW/DELIVERY 11.180, ANO 2024/2025, CARROCERIA ABERTA/CABINE SUPLEMENTAR",
            DIA,
        )
        self.assertEqual(cfg.ano_modelo, 2025)
        self.assertEqual(cfg.tipo_veiculo, RIGIDO)
        self.assertIsNone(cfg.tracao)
        self.assertIn("suplementar", cfg.carroceria)
        cfg = extrair("Volkswagen ano 2003", DIA)
        self.assertEqual(cfg.ano_informado, 2003)
        self.assertIsNone(cfg.ano_modelo)
        self.assertIsNone(extrair("2019/2025 6x2 6x4", DIA).tracao)
        self.assertIsNone(extrair("2019/2025", DIA).ano_modelo)
        self.assertEqual(extrair("1999/2000", DIA).ano_modelo, 2000)

    def test_anteriores_sem_contaminacao(self):
        anuncios = [oferta(i) for i in range(5)] + [
            oferta(i, 1, valor_exibido_brl=Decimal(9000)) for i in range(9)
        ]
        venda = dict(
            VENDA, comissao_calculada_brl=Decimal(3000), despesas_brl=Decimal(1000)
        )
        v, pares = d.medir(venda, anuncios)
        self.assertEqual(
            (v["recorte"], v["desagio_bruto_pct"], v["desagio_com_encargos_pct"]),
            ("anterior", 40, 36),
        )
        self.assertEqual(len(pares), 5)
        self.assertTrue(all(x["dias_desde_evento"] < 0 for x in pares))

    def test_posteriores_isolados_e_sensibilidade(self):
        v, pares = d.medir(
            VENDA,
            [oferta(i, 3, km=None, status="exploratorio") for i in range(3)]
            + [oferta(3, 1)],
        )
        self.assertEqual(
            (v["recorte"], v["sem_km"], len(pares)), ("exploratorio_posterior", 3, 4)
        )
        self.assertIsNone(v["desagio_anuncios_com_km_pct"])
        self.assertIsNone(v["desagio_com_encargos_pct"])
        self.assertEqual(v["mediana_anunciada_brl"], 99500)
        v, _ = d.medir(VENDA, [oferta(0), oferta(1), oferta(2, 3), oferta(3, 2)])
        self.assertIsNone(v["desagio_bruto_pct"])

    def test_exclusoes_e_deduplicacao(self):
        itens = [
            oferta(0, -2),
            oferta(0, -1),
            oferta(1, 0),
            oferta(2, -31),
            oferta(3, 31),
            oferta(4, km=1000),
            oferta(5, status="sem_ficha"),
            oferta(6, tracao="6x4"),
            oferta(7, tipo_veiculo=RIGIDO),
            oferta(8, tipo_ano="informado"),
            oferta(9, km=100010),
            oferta(10),
            oferta(11, modelo="VOLVO/FH 540"),
            oferta(12, ano_informado=2014),
            oferta(13, valor_exibido_brl=0),
            oferta(14, -2),
            oferta(14, -1, status="sem_preco"),
        ]
        self.assertEqual(d.janela(VENDA, itens, False), [oferta(0)])
        self.assertEqual(d.janela(VENDA, itens, True), [])
        self.assertFalse(d.compativel(dict(VENDA, tracao=None), oferta(0, tracao=None)))
        self.assertFalse(
            d.compativel(
                dict(VENDA, tipo_veiculo=RIGIDO, carroceria="Baú"),
                oferta(0, tipo_veiculo=RIGIDO, carroceria="Chassis"),
            )
        )

    def test_fontes_concentradas(self):
        v, _ = d.medir(VENDA, [oferta(i, fonte="portal") for i in range(6)])
        self.assertEqual(v["recorte"], "sem_referencia")
        self.assertEqual(v["restricao"], "Origem concentrada")

    def test_origem_sem_atribuicao_por_ausencia(self):
        itens = [oferta(i, desmobilizacao=1) for i in range(5)]
        v, _ = d.medir(VENDA, itens)
        self.assertIsNone(v["desagio_saida_frota_pct"])
        frota = dict(VENDA, origem="renovacao_frota")
        v, _ = d.medir(frota, itens)
        self.assertEqual(v["desagio_saida_frota_pct"], 40)
        itens[0]["vinculo_posterior"] = 1
        self.assertIsNone(d.medir(frota, itens)[0]["desagio_saida_frota_pct"])
        self.assertEqual(d.percentual(110, Decimal(100)), -10)

    def test_universo_e_vendas_validas(self):
        vendas = [
            VENDA,
            dict(VENDA, situacao="condicional"),
            dict(VENDA, arrematacao_brl=None),
            dict(VENDA, data_evento=DIA + timedelta(days=2)),
        ]
        res, pares, cob = d.cruzar(vendas, [oferta(i, 1) for i in range(5)], DIA)
        self.assertEqual((len(res), len(pares), len(cob)), (1, 0, 29))
        self.assertEqual(sum(x["vendas"] for x in cob), 1)
        self.assertEqual(sum(x["sem_referencia"] for x in cob), 1)

    def test_grupos_separam_origem_e_janela(self):
        r, _ = d.medir(VENDA, [oferta(i) for i in range(5)])
        r = dict(r, data_evento=str(DIA))
        grupos = d.por_origem(
            [
                r,
                r,
                dict(r, origem="sinistro"),
                dict(r, recorte="exploratorio_posterior"),
            ]
        )
        self.assertEqual(len(grupos), 3)
        self.assertEqual(grupos[0]["lotes"], 2)
        self.assertEqual(grupos[0]["mediana_desagio_pct"], 40)

    def test_rotas_privadas(self):
        for mod in [desagio_leiloes, leiloes]:
            req = Mock(headers={})
            mod.handler.do_GET(req)
            self.assertEqual(req.enviar.call_args.args[0], 401)
        self.assertIn(
            {"path": "/api/desagio_leiloes", "schedule": "48 2 * * *"},
            json.loads(Path("vercel.json").read_text())["crons"],
        )
