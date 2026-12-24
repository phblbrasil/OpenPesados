import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from openpesados import rntrc as a
from openpesados import rntrc_vw30 as v

DOC = "03721769000197"
CAB = "cpfcnpjtransportador;numero_rntrc;situacao_rntrc;categoria_transportador;uf;municipio;equiparado\n"
CAD = (
    CAB
    + """03.721.769/0001-97;12475827;ATIVO;ETC;PE;RECIFE;SIM
03721769000278;777;PENDENTE;ETC;PE;RECIFE;SIM
00000000000001;111;ATIVO;ETC;BA;Mata de São João;NÃO
00000000000002;112;ATIVO;ETC;MA;Bacabal;SIM
anonimizado;333;ATIVO;TAC;PE;RECIFE;SIM
"""
)
FROTA = """Categoria do Transportador;Tipo de Veículo;UF do Veículo;Categoria;Carroceria;Ano de Fabricação do Veículo;Quantidade
ETC;Tração;PE;Caminhão;Tanque;2025;3
ETC;Tração;PE;Caminhão;Tanque;2025;4
TAC;Implemento;MA;Semirreboque;Furgão;2024;7
ETC;Tração;BA;Caminhão;Furgão;2026;2
ETC;Tração;SP;Caminhão;Furgão;2026;800
"""


class RNTRC(unittest.TestCase):
    def test_cnpj_completo_e_equiparacao(self):
        cad = a.transportadores(io.BytesIO(CAD.encode("cp1252")), {DOC})
        self.assertEqual(set(cad["empresas"]), {DOC})
        m = cad["empresas"][DOC]
        self.assertEqual((m["rntrc"], m["faixa_automotores"]), ("012475827", "até 3"))
        self.assertNotIn("anonimizado", str(cad))
        self.assertEqual(sum(x["etcs_ativas"] for x in cad["municipios"]), 3)
        self.assertEqual(sum(x["nao_equiparadas"] for x in cad["municipios"]), 1)
        with self.assertRaises(ValueError):
            a.transportadores(io.BytesIO((CAD + CAD.splitlines()[1]).encode()), {DOC})

    def test_carroceria_so_por_uf(self):
        dados = a.veiculos(io.BytesIO(FROTA.encode("utf-8-sig")), set())["composicao"]
        self.assertEqual(len(dados), 3)
        self.assertEqual(sum(r["quantidade"] for r in dados), 16)
        for r in dados:
            self.assertTrue(set(r).isdisjoint({"cnpj", "modelo", "municipio"}))
        with self.assertRaises(ValueError):
            a.veiculos(io.BytesIO(FROTA.replace(";BA;", ";SP;").encode()), set())

    def test_edicao_e_origem(self):
        ref = a.REFERENCIAS["rntrc"]
        nov = ref.replace("_10_", "_11_")
        registros = [
            {"url": s}
            for s in (
                ref,
                nov,
                nov.replace("dados.antt.gov.br", "outra.example").replace(
                    "_11_", "_12_"
                ),
            )
        ]
        self.assertEqual(a.recurso("rntrc", registros), ("2026-11", "", nov))
        with self.assertRaises(ValueError):
            a.recurso("rntrc", registros[2:])

    def test_cache_e_falha_de_atualizacao(self):
        pacote = {
            "result": {
                "resources": [
                    {"url": a.REFERENCIAS["rntrc"], "last_modified": "2026-11-10"}
                ]
            }
        }

        def ler(_url):
            return io.BytesIO(json.dumps(pacote).encode())

        with (
            TemporaryDirectory() as tmp,
            patch.object(a, "resposta", ler),
            patch.object(a, "baixar", return_value={"empresas": {}}) as baixar,
        ):
            base = Path(tmp)
            d = a.atualizar("rntrc", {DOC}, base)
            self.assertEqual(a.atualizar("rntrc", {DOC}, base), d)
            baixar.assert_called_once()
            pacote["result"]["resources"][0]["last_modified"] = "2026-11-11"
            baixar.side_effect = OSError
            with self.assertRaises(OSError):
                a.atualizar("rntrc", {DOC}, base)
            self.assertEqual(json.loads((base / "rntrc.json").read_text()), d)

    def test_ficha_nao_confunde_situacao_fiscal_com_rntrc(self):
        html = """<nav>Início / Transportadoras / PE / Recife / Loja</nav>
        <p>03.721.769/0001-97</p> Cadastro ativo. Última atualização em 18/06/2026.
        <div><h2>Registro ANTT (RNTRC)</h2>012475827 Situação Pendente Categoria ETC Primeiro cadastro 01/01/2020</div>
        <p>Contato restrito</p>"""
        registro = v.ficha(html, DOC)
        self.assertEqual(registro["situacao"], "Pendente")
        self.assertNotIn("Contato", str(registro))
        with self.assertRaises(ValueError):
            v.ficha(html, "03721769000278")

    def test_bloqueio_interrompe_dominio(self):
        abrir = Mock(side_effect=HTTPError("url", 429, "restrição", None, None))
        with TemporaryDirectory() as tmp:
            fichas = v.complementar({DOC, "99999999999999"}, Path(tmp), abrir)
        abrir.assert_called_once()
        self.assertEqual(fichas[DOC]["leitura_guia"], "HTTP 429")
        self.assertEqual(fichas[DOC]["referencia"], "2026-06-18")
        self.assertNotIn("rntrc", fichas["99999999999999"])

    def test_municipios_e_pistas(self):
        with TemporaryDirectory() as tmp:
            municipios = v.municipal(Path(tmp))
        for r in municipios:
            self.assertEqual(
                int(r["vw30320_municipio"]),
                sum(
                    int(r[k])
                    for k in (
                        "ate_2024",
                        "ano_2025",
                        "ano_2026",
                        "apos_2026",
                        "sem_ano",
                    )
                ),
            )
        self.assertEqual(sum(int(r["vw30320_municipio"]) for r in municipios), 64)
        d = a.transportadores(io.BytesIO(CAD.encode()), {DOC})
        refs = {r["cnpj"]: r for r in a.ler("rntrc_referencias.csv")}
        linhas = v.cruzar(
            municipios, {**d, "chave": ["2026-10"], "fonte": "teste"}, refs
        )
        self.assertEqual(len({r["organizacao"] for r in linhas}), 10)
        self.assertEqual(len({r["cnpj"] for r in linhas}), 15)
        for r in linhas:
            if r["cnpj"] == DOC:
                self.assertEqual(r["origem"], "ANTT")
                self.assertEqual(r["registro_no_municipio"], "sim")
            else:
                self.assertFalse(r["faixa_automotores"])
            if r["vinculo"] != "matriz":
                self.assertFalse(r["caminhoes_operacao_total_declarado_2026_12_24"])
            if r["vinculo"] == "homonimo":
                self.assertEqual(r["registro_no_municipio"], "não")
