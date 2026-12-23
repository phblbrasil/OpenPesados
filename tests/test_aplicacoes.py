import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from urllib.error import HTTPError

from openpesados import aplicacoes as app
from openpesados import carajas, descricoes, historico, para, top20, uso

DIA = "2026-12-22"
ANTERIOR = "2026-12-21"
URL = "https://www.maquinasdeconstrucao.com.br/veiculo/pa/caminhao/123"
ITEM = {
    "fonte": "maquinas",
    "codigo": "123",
    "modelo": para.XF,
    "url": URL,
    "ano_chave": 2023,
}


def ficha(texto, codigo=123):
    props = {
        "veiculo": {
            "id": codigo,
            "indAtivo": True,
            "indPublicado": True,
            "urlVeiculoPortal": URL.split(".br/")[1],
            "dscObservacao": texto,
        }
    }
    dados = json.dumps({"props": {"pageProps": props}})
    return f'<script id="__NEXT_DATA__" type="application/json">{dados}</script><footer>Trabalhou na mineração</footer>'


class Regras(unittest.TestCase):
    def test_classes_com_relato_de_uso(self):
        for s, classe in [
            ("Sempre fez manutenção. Rodava em viagens longas.", uso.LONGA),
            ("Operava no transporte rodoviário de longa distância", uso.LONGA),
            ("Usado em entregas urbanas", uso.REGIONAL),
            ("Trabalhou em rotas regionais.", uso.REGIONAL),
            ("TRABALHOU NA MINERAÇÃO", uso.MINERACAO),
            ("Operava em regime severo.", uso.MINERACAO),
            ("Uso anterior em terraplenagem", uso.CONSTRUCAO),
            ("Trabalhava em obras de pavimentação.", uso.CONSTRUCAO),
            ("Transportava grãos e milho", uso.AGRO),
            ("Só puxava cana", uso.AGRO),
        ]:
            with self.subTest(s=s):
                r = uso.classificacao(s)
                self.assertEqual(
                    (r.situacao, r.aplicacao, r.hipotese), ("declarada", classe, "")
                )
                self.assertTrue(r.evidencia)

    def test_promocao_negacao_local_e_configuracao_nao_confirmam_uso(self):
        for s in [
            "DAF XF 530 6x4 em Parauapebas. Concessionária de Minas Gerais.",
            "Motor 530 cv. Conforto para longas viagens. 650.000 km.",
            "Usado, ideal para entregas regionais.",
            "Ideal para operações de construção civil, mineração e agronegócio.",
            "Não trabalhou em mina. Nunca transportou grãos.",
            "Jamais operou em terraplanagem",
            "Sem histórico de uso na mineração.",
            "Versatilidade extrema. Permite adaptação a uma gama de implementos como betoneira.",
            "Aceitamos gado como entrada.",
            "Tanque de combustível de 500 litros, cabine basculante.",
        ]:
            with self.subTest(s=s):
                self.assertEqual(uso.classificacao(s), uso.Resultado("sem_evidencia"))

    def test_evidencia_incompleta_nao_se_transforma_em_declaracao(self):
        for s, estado in [
            ("Puxava tanque", "uso_parcial"),
            ("Só rodou no sider", "uso_parcial"),
            ("Puxa terra e soja", "uso_parcial"),
            ("Equipado com caçamba basculante", "implemento"),
            ("Baú frigorífico", "implemento"),
            ("Implemento graneleiro", "indicio"),
            ("Caminhão com betoneira", "indicio"),
            ("Trabalhou em mineração. Transportava soja.", "conflito"),
            ("  ", "sem_descricao"),
        ]:
            with self.subTest(s=s):
                r = uso.classificacao(s)
                self.assertEqual((r.situacao, r.aplicacao), (estado, ""))
                self.assertEqual(bool(r.hipotese), estado == "indicio")
        self.assertEqual(
            uso.classificacao(
                "Nunca puxou minério. Rodava em entregas locais."
            ).aplicacao,
            uso.REGIONAL,
        )

    def test_le_somente_a_descricao_e_descarta_texto_livre(self):
        self.assertEqual(
            descricoes.avaliar(ITEM, lambda u: ficha("")).situacao, "sem_descricao"
        )
        r = descricoes.avaliar(
            ITEM, lambda u: ficha("Trabalhou em terraplenagem. Contato 99999-1234")
        )
        self.assertEqual(r.aplicacao, uso.CONSTRUCAO)
        self.assertNotIn("99999", repr(r))
        self.assertEqual(
            descricoes.avaliar(
                ITEM, lambda u: ficha("Transportava soja", 456)
            ).situacao,
            "divergente",
        )
        self.assertEqual(
            descricoes.avaliar(
                ITEM, lambda u: "<h1>Trabalhou em mineração</h1>"
            ).situacao,
            "divergente",
        )

    def test_valida_o_vinculo_antes_da_consulta(self):
        ler = Mock()
        for mudanca, resultado in [
            ({"fonte": "livre"}, "sem_adaptador"),
            ({"codigo": "444"}, "divergente"),
            ({"url": URL.replace(".br/", ".br.invalid/")}, "divergente"),
            ({"url": URL + "?q=1"}, "divergente"),
            ({"url": URL.replace("https:", "http:")}, "divergente"),
        ]:
            self.assertEqual(
                descricoes.avaliar(dict(ITEM, **mudanca), ler).situacao, resultado
            )
        ler.assert_not_called()

    def test_restricao_suspende_dominio_e_preserva_fila(self):
        ler = Mock(side_effect=HTTPError(URL, 429, "", {}, None))
        lote = [ITEM, dict(ITEM, codigo="124", url=URL[:-1] + "4")]
        self.assertEqual(app.coletar(lote, set(), 0, ler), [])
        linhas = app.coletar(lote, set(), 30, ler)
        ler.assert_called_once_with(URL)
        self.assertEqual([r[8] for r in linhas], ["restrita", "restrita"])
        self.assertEqual(app.falha(404).situacao, "indisponivel")
        self.assertEqual(app.falha(503).situacao, "erro")


class Historico(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.db = historico.conectar(Path(pasta.name) / "base.db")
        self.addCleanup(self.db.close)
        for dia in (ANTERIOR, DIA):
            r = carajas.venda(
                URL,
                "123",
                "DAF XF 530",
                "2023",
                "144000",
                34000000,
                "Veículo em Marabá/PA",
            )
            top20.registrar(
                self.db,
                dia,
                {
                    "fonte": "maquinas",
                    "busca": "1",
                    "modelo": para.XF,
                    "segmento": "Pesado",
                },
                1,
                [dict(r, codigo="123", uf="PA", km=144000)],
            )
        self.itens = app.pendentes(self.db, DIA)
        self.assertEqual(len(self.itens), 1)

    def test_releitura_nao_multiplica_dias_nem_inventa_a_data_original(self):
        db = self.db
        item = self.itens[0]
        r = app.linha(
            item, uso.classificacao("Trabalhou em mineração"), DIA + "T10:00:00-03:00"
        )
        app.gravar(db, [r, r])
        self.assertFalse(app.pendentes(db, DIA))
        self.assertEqual(db.execute("select count(*) from aplicacoes").fetchone()[0], 1)
        self.assertEqual(
            db.execute(
                "select dia,retrospectiva from amostra_aplicacoes order by dia"
            ).fetchall(),
            [(ANTERIOR, 1), (DIA, 0)],
        )
        for dia in (None, ANTERIOR, DIA):
            resumo = list(csv.DictReader(io.StringIO(app.relatorio(db, dia))))
            self.assertEqual(len(resumo), 23)
            self.assertEqual(sum(int(x["anuncios"]) for x in resumo), 1)
            linha = next(x for x in resumo if x["modelo"] == para.XF)
            self.assertEqual(linha["declarada - " + uso.MINERACAO], "1")
            self.assertEqual(linha["indicio"], "0")

    def test_identidade_alterada_e_nova_versao(self):
        item = self.itens[0]
        r = uso.classificacao("Graneleiro")
        app.gravar(self.db, [app.linha(dict(item, url=URL + "/"), r, DIA)])
        self.assertEqual(self.itens, app.pendentes(self.db, DIA))
        app.gravar(self.db, [app.linha(item, r, DIA)])
        with unittest.mock.patch.object(app, "VERSAO", uso.VERSAO + 1):
            self.assertEqual(self.itens, app.pendentes(self.db, DIA))
            app.gravar(self.db, [app.linha(item, uso.Resultado("sem_descricao"), DIA)])
        self.assertEqual(
            self.db.execute(
                "select distinct situacao_uso from amostra_aplicacoes"
            ).fetchall(),
            [("sem_descricao",)],
        )

    def test_retentativa_no_dia_seguinte(self):
        item = self.itens[0]
        app.gravar(self.db, [app.linha(item, uso.Resultado("restrita"), ANTERIOR)])
        pendentes, bloqueios = app.fila(self.db, ANTERIOR, "?")
        self.assertFalse(pendentes)
        self.assertEqual(bloqueios, {"www.maquinasdeconstrucao.com.br"})
        self.assertEqual(app.fila(self.db, DIA, "?"), (self.itens, set()))
        app.gravar(self.db, [app.linha(item, uso.classificacao("Puxava sider"), DIA)])
        self.assertEqual(
            self.db.execute(
                "select distinct situacao_uso from amostra_aplicacoes"
            ).fetchall(),
            [("uso_parcial",)],
        )
        self.assertFalse(app.pendentes(self.db, "2026-12-23"))
