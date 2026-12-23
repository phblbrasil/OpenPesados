import json
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from openpesados import direcionada as d
from openpesados import fontes_municipais as f

C = "4106902"
M = "VOLVO/FH 460"
A = {"modelo": M, "codigo_ibge": C, "uf": "PR", "posicao": 1, "saldo": 30}
ID = "12345678-aaaa-1234-aaaa-123456789123"
URL = f.SCV + "caminhao/curitiba/pr/volvo/fh-460/2023/6x2/cavalo-mecanico/loja/" + ID


class Direcionada(unittest.TestCase):
    def test_cota_e_sem_amostra(self):
        dados = {
            "mapa": {str(i): ["PR", str(i)] for i in range(14)},
            "resumo": [
                {},
                {"modelo": M, "localizados": 4},
                {"modelo": "X", "localizados": 0},
            ],
            "linhas": [[str(i), 1, 100, 98, i, 0, 0, i > 0] for i in range(14)]
            + [["2", 2, 42, 42, 10, 0, 0, False]],
        }
        r = d.alvos(dados)
        self.assertEqual(len(r), 11)
        self.assertEqual([i["saldo"] for i in r[:3]], [99, 32, 98])
        self.assertEqual(r[1]["criterio"], "sem_amostra")
        self.assertEqual(r[-1]["posicao"], 10)

    def test_concluidas_nao_repetem_e_restricao_bloqueia(self):
        feitas = [
            ("napista", "PR", None),
            ("maquinas", "224/PR", "AcessoRestrito"),
            ("scvirtual", "mapa", "ValueError"),
        ]
        fila = d.fila([A], feitas, set())
        self.assertFalse(any(t.fonte in ("napista", "maquinas") for t in fila))
        self.assertEqual(fila[-1].fonte, "scvirtual")
        self.assertFalse(
            any(
                t.fonte == "scvirtual"
                for t in d.fila([A], feitas + [feitas[-1]], set())
            )
        )

    def test_cidade_do_mapa_e_da_ficha(self):
        xml = f"<urlset><loc>{URL}</loc><loc>{URL.replace('curitiba', 'maringa')}</loc></urlset>"
        self.assertEqual(f.mapa_scv(xml, [A], set()), [(URL, (0, M, C))])
        self.assertFalse(f.mapa_scv(xml, [A], {("scvirtual", ID)}))
        doc = """<title>Volvo FH 460 R$ 500.000 em Curitiba/PR</title>
        <h1>VOLVO FH-460 6X2</h1> Salvar 2023 · 151.000 km · Curitiba/PR
        Tração: 6x2 R$ 500.000 Fale com a revenda"""
        r = f.ficha_scv(URL, BeautifulSoup(doc, "html.parser"), M, C)
        self.assertEqual(r["exibido_centavos"], 50000000)
        for s in (
            doc.replace("Curitiba", "Maringá"),
            doc + " Veículo vendido",
            doc.replace("FH-460", "FH-500"),
        ):
            self.assertIsNone(f.ficha_scv(URL, BeautifulSoup(s, "html.parser"), M, C))

    def test_pistas_de_frota_ficam_fora_da_amostra(self):
        base = '<li class="preowned"><a class="card-link" href="/seminovo/1"><h2>VOLVO FH 460 6x4 // 2021</h2></a></li>'
        r = f.direto(
            "peregrina",
            [A],
            lambda u: base + base.replace("/1", "/2").replace("2021", "2021 vendido"),
        )
        self.assertEqual((len(r.pistas), len(r.ofertas)), (1, 0))

    def test_republicacao_e_fora_do_alvo(self):
        t = d.Tarefa("maquinas", "224/PR", [A])
        r = {
            "codigo": "1",
            "modelo": M,
            "km": 112000,
            "ano_informado": 2022,
            "uf": "PR",
            "url": "https://example.org/1",
        }
        res = f.Resultado(ofertas=[(r, C), (dict(r, codigo="2"), C)])
        self.assertEqual(len(d.selecionar(t, res, [], {})), 1)
        res.ofertas = [(r, "4115200")]
        with self.assertRaises(ValueError):
            d.selecionar(t, res, [], {})

    def test_prazo_nao_consume_consulta(self):
        t = d.Tarefa("napista", "PR", [A])
        self.assertEqual(d.coletar([t], set(), janela=0), [])
        with patch.object(f, "napista", side_effect=PermissionError()):
            visitas = d.coletar([t, t], set())
        self.assertEqual(len(visitas), 1)
        self.assertEqual(visitas[0][2], "AcessoRestrito")

    def test_agenda_e_dependencias(self):
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {
                "path": "/api/coletas/municipios",
                "schedule": "0,10,20,30,40,50 20 * * *",
            },
            cfg["crons"],
        )
        self.assertIn(
            "navegador", cfg["functions"]["api/coletas/municipios.py"]["includeFiles"]
        )
