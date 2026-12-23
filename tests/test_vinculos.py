import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from urllib.error import HTTPError

from openpesados import aplicacoes, carajas, empresas, historico, para, top20, vinculos

DIA = "2026-12-22"
ANTERIOR = "2026-12-21"
URL = "https://www.maquinasdeconstrucao.com.br/veiculo/pa/caminhao/998"
ITEM = {
    "fonte": "maquinas",
    "codigo": "998",
    "modelo": para.XF,
    "url": URL,
    "ano_chave": 2023,
}
LOJA = "araucaria/pr/loja/via-dupla-transportes/veiculo/15151"
TEXTO = (
    "Veículo de frota própria adquirido 0 km pela Via Dupla Transportes.\nÚnico dono."
)


def ficha(texto, loja=LOJA):
    veiculo = {
        "id": 998,
        "indAtivo": True,
        "indPublicado": True,
        "urlVeiculoPortal": URL.split(".br/")[1],
        "idRevenda": 15151,
        "nomeRevenda": "Via Dupla Transportes",
        "urlRevenda": loja,
        "dscObservacao": texto,
    }
    dados = json.dumps({"props": {"pageProps": {"veiculo": veiculo}}})
    return f'<script id="__NEXT_DATA__" type="application/json">{dados}</script><a href="/{LOJA}">Loja</a><footer>Ex-frota da Axon Logística</footer>'


class Evidencia(unittest.TestCase):
    def test_nao_confunde_anunciante_proprietario_e_carga(self):
        for texto in (
            "Único dono",
            "De uma concessionária",
            "Ideal para renovar sua frota",
            "Nunca pertenceu à empresa",
            "Não era de frota própria",
            "Veículo de terceiros em consignação",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(vinculos.identificar(texto, "vamos").tipo, "canal")
        self.assertEqual(vinculos.identificar(TEXTO, "viadupla").tipo, "original")
        self.assertEqual(vinculos.identificar(TEXTO).tipo, "frota_sem_nome")
        self.assertEqual(
            vinculos.identificar(
                "Era de empresa única dona que transportava madeira"
            ).tipo,
            "empresa_sem_nome",
        )
        r = vinculos.identificar("Proprietário anterior: Axon Logística.", "rodolatina")
        self.assertEqual((r.tipo, r.empresa), ("anterior", "axon"))
        self.assertEqual(
            vinculos.identificar(
                "Ex-frota da Axon Logística. Pertencia à Via Dupla Transportes."
            ).tipo,
            "conflito",
        )
        self.assertEqual(
            vinculos.identificar("Renovação de frota Cearalog", "axon").tipo, "conflito"
        )

    def test_retorna_apenas_vocabulario_controlado(self):
        r = vinculos.identificar(
            "Motivo da venda: renovação de frota. Contato 99000-1234."
        )
        self.assertEqual((r.tipo, r.desmobilizacao), ("frota_sem_nome", 1))
        self.assertNotIn("99000", repr(r))
        self.assertFalse(
            vinculos.identificar("Antigo proprietário: Nome Particular").empresa
        )

    def test_usa_uma_resposta_por_anuncio_e_exige_rota_da_loja(self):
        ler = Mock(return_value=ficha(TEXTO))
        u, v, _ = aplicacoes.processar([ITEM], [ITEM], set(), 30, ler)
        ler.assert_called_once_with(URL)
        self.assertEqual(u[0][8], "sem_evidencia")
        self.assertEqual(v[0][8:10], ("original", "viadupla"))
        u, v, _ = aplicacoes.processar(
            [], [ITEM], set(), 30, lambda url: ficha(TEXTO, LOJA + "1")
        )
        self.assertEqual(u, [])
        self.assertEqual(v[0][8], "divergente")
        _, v, _ = aplicacoes.processar([], [ITEM], set(), 30, lambda url: ficha(""))
        self.assertEqual(v[0][8], "canal")
        _, v, _ = aplicacoes.processar(
            [], [ITEM], {"www.maquinasdeconstrucao.com.br"}, 30, ler
        )
        self.assertEqual(v[0][8], "restrita")
        ler.assert_called_once_with(URL)


class Cadastro(unittest.TestCase):
    def setUp(self):
        self.axon = empresas.FONTES["axon"]
        self.info = {
            "cnpj": self.axon.cnpj,
            "razao_social": "AXON LOGISTICA S/A",
            "descricao_situacao_cadastral": "ATIVA",
            "cnae_fiscal": 4930202,
            "cnae_fiscal_descricao": "Transporte rodoviário",
            "qsa": ["Dado descartado"],
        }
        self.ibge = {"id": "4930202", "descricao": "TRANSPORTE RODOVIÁRIO"}

    def ler(self, url):
        return {
            self.axon.url: "Axon Logística CNPJ 03.357.962/0001-90",
            empresas.BRASIL + self.axon.cnpj: json.dumps(self.info),
            empresas.IBGE + "4930202": json.dumps(self.ibge),
        }[url]

    def test_janela_preserva_pendentes(self):
        ler = Mock()
        self.assertEqual(empresas.atualizar(DIA, ["axon"], ler, janela=0), [])
        ler.assert_not_called()

    def test_razao_codigo_e_atividade_devem_conferir(self):
        perfil = empresas.consultar("axon", DIA, self.ler)
        self.assertEqual(perfil[4:7], ("validado", self.axon.cnpj, "4930202"))
        self.assertNotIn("Dado descartado", repr(perfil))
        for dados, campo, valor in [
            (self.info, "cnpj", "123"),
            (self.info, "razao_social", "Outra Empresa"),
            (self.info, "descricao_situacao_cadastral", "BAIXADA"),
            (self.ibge, "id", "7777777"),
            (self.ibge, "descricao", "Mineração"),
        ]:
            anterior = dados[campo]
            dados[campo] = valor
            perfil = empresas.consultar("axon", DIA, self.ler)
            self.assertEqual(perfil[4:9], ("divergente", "", "", "", ""))
            dados[campo] = anterior

    def test_bloqueio_nao_propaga_cadastro_e_omite_dados(self):
        def ler(url):
            if url in (self.axon.url, empresas.FONTES["vamos"].url):
                return "Axon Logística 03.357.962/0001-90 Vamos Locação de Caminhões Máquinas e Equipamentos 23.373.000/0001-32"
            raise HTTPError(url, 429, "", {}, None)

        leituras = Mock(side_effect=ler)
        perfis = empresas.atualizar(DIA, ["axon", "vamos"], leituras)
        self.assertEqual([p[4] for p in perfis], ["restrita", "restrita"])
        self.assertEqual(leituras.call_count, 3)

    def test_frota_institucional_depende_do_texto_original(self):
        r = empresas.consultar("unidas", DIA, lambda u: "Unidas Seminovos Pesados")
        self.assertEqual((r[4], r[-1]), ("divergente", 0))


class Cruzamento(unittest.TestCase):
    def test_historico_nao_duplicado_sem_promover_segmento_a_uso(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = historico.conectar(Path(temp.name) / "base.db")
        self.addCleanup(db.close)
        for dia in (ANTERIOR, DIA):
            r = carajas.venda(
                URL,
                "998",
                "DAF XF 530",
                "2023",
                "144000",
                34000000,
                "Veículo em Marabá/PA",
            )
            top20.registrar(
                db,
                dia,
                {
                    "fonte": "maquinas",
                    "busca": "1",
                    "modelo": para.XF,
                    "segmento": "Pesado",
                },
                1,
                [dict(r, codigo="998", uf="PA", km=144000)],
            )
        filas = aplicacoes.filas(db, DIA, "?")
        usos, vinc, _ = aplicacoes.processar(*filas, 30, lambda u: ficha(TEXTO))
        aplicacoes.gravar(db, usos)
        aplicacoes.gravar(db, vinc + vinc, tabela="vinculos_frota")
        for dia in (ANTERIOR, DIA):
            perfil = (
                dia,
                "viadupla",
                dia,
                "Via Dupla Transportes",
                "validado",
                "78141694000174",
                "4930203",
                "Produtos perigosos",
                "Transporte de produtos perigosos",
                "https://site.invalid/",
                "",
                1,
            )
            aplicacoes.gravar(db, [perfil], tabela="perfis_empresas")
        self.assertEqual(aplicacoes.filas(db, DIA, "?"), ([], [], set()))
        self.assertNotIn("viadupla", aplicacoes.empresas_pendentes(db, DIA, "?"))
        registros = db.execute(
            "SELECT proprietario_citado,desmobilizacao,vinculo_posterior,aplicacao,hipotese_uso,contexto_operacional FROM amostra_vinculos ORDER BY dia"
        ).fetchall()
        self.assertEqual(len(registros), 2)
        self.assertEqual(registros[0][:5], ("Via Dupla Transportes", 1, 1, "", ""))
        self.assertTrue(registros[1][5])
        resumo = list(csv.DictReader(io.StringIO(aplicacoes.relatorio(db))))
        self.assertEqual(len(resumo), 23)
        self.assertEqual(sum(int(x["proprietario_citado"]) for x in resumo), 1)
        self.assertEqual(sum(int(x["anuncios"]) for x in resumo), 1)
