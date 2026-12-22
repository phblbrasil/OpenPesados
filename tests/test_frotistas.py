"""Páginas sintéticas. As ofertas originais ficam fora do repositório."""

import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock

from openpesados import cobertura, frotistas, historico, inventario, servidor
from openpesados.analise import preparar
from openpesados.ranking import ranking

DIA = "2026-12-21"
UNIDAS = """
<a class="div-card-caminhao" href="/pesados/exemplo-1">
  <div fs-cmsfilter-field="tipo">Caminhão</div>
  <div fs-cmsfilter-field="uf">PR</div>
  <h1 card-nome-do-carro>DAF XF FTS 530 - 6x2 - 2023</h1>
  <h1 card-marca-do-carro>DAF</h1>
  <div class="div-attribute"><span class="textos-menores">PR</span></div>
  <div class="div-attribute"><span class="textos-menores">12345</span><span class="textos-menores">KM</span></div>
  <div class="div-attribute"><span class="textos-menores">2023/2024</span></div>
  <span class="h3-valor">514.000,14</span><span class="h3-valor hidden">514000</span>
</a>
<div class="w-pagination-wrapper"></div>
"""
FICHA = """
<h1>DAF XF FTS 530 - 6x2 - 2023</h1>
<div class="div-grid-veiculo-infos">
  <div class="div-veiculo-info">2023/2024</div>
  <div class="div-veiculo-info">12345KM</div>
</div>
<div class="div-preco">R$ 514.000,14</div>
"""
VAMOS = """
<p>1 veículos encontrados</p>
<article class="est-card" data-id="12345678-abcd-abcd-abcd-123456789abc"
 data-categoria="Cavalos mecânicos" data-marca="VOLVO" data-modelo="FH 540"
 data-ano="2023" data-km="148000" data-preco="450000" data-tipo="Seminovo">
 <div class="est-tt"><a href="/seminovo/exemplo-2">VOLVO FH 540</a></div>
 <div class="est-ver">6x4</div><div class="est-loc">Cidade (GO)</div>
 <span class="i-ano">2022/2023</span><span class="i-km">148.000 km</span>
 <div class="est-preco">R$ 450.000</div><a class="est-cta" href="/seminovo/exemplo-2"></a>
</article>
"""


def detalhe():
    item = {
        "@type": "Vehicle",
        "name": "Volvo FH 540 6x4",
        "brand": {"name": "Volvo"},
        "model": "FH 540",
        "productionDate": "2022",
        "vehicleModelDate": 2023,
        "offers": {
            "price": 450000,
            "priceCurrency": "BRL",
            "availability": "https://schema.org/InStock",
            "availableAtOrFrom": {"address": {"addressRegion": "GO"}},
        },
        "mileageFromOdometer": {"unitCode": "KMT", "value": 148000},
    }
    return f"""
    <link rel="canonical" href="https://vamos.com.br/seminovo/exemplo-2">
    <script type="application/ld+json">{json.dumps(item)}</script>
    <h1 class="edt-title">Volvo FH 540 6x4</h1><p class="edt-sub">6x4</p>
    <ul class="edt-specs"><li><span>Ano</span><strong>2022/2023</strong></li></ul>
    <p class="edt-preco">R$ 450.000,00</p>"""


def exemplo(fonte, _=None):
    paginas = [VAMOS, detalhe()] if fonte == "vamos" else [UNIDAS, FICHA]
    return frotistas.coletar(fonte, Mock(side_effect=paginas))


class Fontes(unittest.TestCase):
    def test_familia_marca_e_potencia_precisam_concordar(self):
        modelos = {r["modelo"]: r["segmento"] for r in ranking()}
        for marca, titulo, modelo in [
            ("Volkswagen", "11-180 Delivery", "VW TRUCK E BUS/11.180"),
            ("Volkswagen", "24-260", None),
            ("VOLVO", "FMX 540 T", None),
            ("VOLVO", "FH 540 ou FH 460", None),
            ("VOLVO", "FH-460 6x2", "VOLVO/FH 460"),
            ("Mercedes-Benz", "ATEGO 1719", "M.BENZ/ATEGO 1719"),
            ("Mercedes-Benz", "Atron 1719", None),
            ("Mercedes-Benz", "Axor 3344 S", None),
            ("Mercedes-Benz", "Axor 2545 S", "M.BENZ/AXOR 2545S"),
            ("Scania", "G-460", None),
            ("DAF", "CF 530 6x4", None),
        ]:
            with self.subTest(titulo=titulo):
                self.assertEqual(frotistas.identificar(marca, titulo, modelos), modelo)

    def test_unidas_preco_em_centavos_e_ano_modelo(self):
        n, [r] = exemplo("unidas")
        self.assertEqual(
            (n, r["modelo"], r["tracao"], r["ano_modelo"]),
            (1, "DAF/XF 530", "6x2", 2024),
        )
        self.assertEqual(
            (r["exibido_centavos"], r["status"]), (51400014, "exploratorio")
        )
        self.assertNotIn("placa", r)
        _, [r] = frotistas.coletar(
            "unidas", Mock(side_effect=[UNIDAS.replace("514000", "520000"), FICHA])
        )
        self.assertEqual(r["status"], "preco_divergente")

    def test_vamos_compara_ficha_e_json_ld(self):
        n, [r] = exemplo("vamos")
        self.assertEqual(
            (n, r["modelo"], r["uf"], r["leitura"]), (1, "VOLVO/FH 540", "GO", 148000)
        )
        for ficha in [
            detalhe().replace("InStock", "SoldOut"),
            detalhe().replace("148000", "148001"),
            detalhe().replace("450.000", "451.000"),
        ]:
            _, [r] = frotistas.coletar("vamos", Mock(side_effect=[VAMOS, ficha]))
            self.assertIsNone(r["modelo"])
            self.assertEqual(r["status"], "ficha_divergente")

    def test_maquina_nao_conta_como_caminhao(self):
        pagina = UNIDAS.replace("Caminhão", "Máquina").replace(">KM<", ">H<")
        ler = Mock(side_effect=[pagina])
        _, [r] = frotistas.coletar("unidas", ler)
        self.assertEqual((r["modelo"], r["unidade"], r["leitura"]), (None, "h", 12345))
        ler.assert_called_once_with(frotistas.UNIDAS)

    def test_rejeita_truncamento_link_externo_e_repeticoes_antes_da_ficha(self):
        for fonte, pagina in [
            ("vamos", VAMOS.replace("1 veículos", "49 veículos")),
            ("vamos", VAMOS.replace("/seminovo/", "https://example.org/")),
            ("vamos", VAMOS.replace('data-ano="2023"', 'data-ano="2025"')),
            ("unidas", UNIDAS + UNIDAS),
            ("unidas", UNIDAS.replace("/pesados/", "//example.org/")),
        ]:
            ler = Mock(side_effect=[pagina])
            with self.assertRaises(ValueError):
                frotistas.coletar(fonte, ler)
            self.assertEqual(ler.call_count, 1)

    def test_km_simbolico_e_republicacoes_nao_sao_excluidos(self):
        pagina = VAMOS.replace("148.000", "1").replace("148000", "1")
        _, [r] = frotistas.coletar(
            "vamos", Mock(side_effect=[pagina, detalhe().replace("148000", "1")])
        )
        self.assertEqual((r["status"], r["leitura"]), ("km_atipico", 1))
        _, itens = frotistas.coletar(
            "unidas",
            Mock(
                side_effect=[
                    UNIDAS + UNIDAS.replace("exemplo-1", "exemplo-2"),
                    FICHA,
                    FICHA,
                ]
            ),
        )
        self.assertEqual([i["status"] for i in itens], ["possivel_duplicata"] * 2)

    def test_valores_ausentes_e_campos_improprios(self):
        for texto in ("Sob consulta", "R$ 0,00", ""):
            self.assertIsNone(frotistas.valor(texto))
        for texto in ("=A1", "nome@example.org", "https://example.org"):
            with self.assertRaises(ValueError):
                frotistas.campo(texto)


class Banco(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.db = historico.conectar(Path(pasta.name) / "teste.sqlite3")
        self.addCleanup(self.db.close)

    def test_retomada_e_dois_dias(self):
        def falha(fonte, _):
            return (1, []) if fonte == "vamos" else exemplo(fonte)

        self.assertEqual(
            inventario.local(self.db, DIA, falha), {"unidas": 1, "vamos": "erro"}
        )
        consultar = Mock(side_effect=exemplo)
        self.assertEqual(
            inventario.local(self.db, DIA, consultar),
            {"unidas": "concluida", "vamos": 1},
        )
        inventario.local(self.db, DIA, consultar)
        self.assertEqual(consultar.call_count, 1)
        inventario.local(self.db, "2026-12-22", consultar)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM visitas_frotistas").fetchone(), (5,)
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM estoque_frotistas").fetchone(), (4,)
        )

    def test_rollback_sem_visita_parcial(self):
        n, [r] = exemplo("unidas")
        for itens in [[r, r], [dict(r, status="candidato")]]:
            with self.assertRaises(sqlite3.IntegrityError), self.db:
                inventario.registrar(self.db, DIA, "unidas", n, itens)
            self.assertFalse(inventario.concluidas(self.db, DIA))

    def test_cobertura_sem_piloto_e_sem_precos_candidatos(self):
        inventario.local(self.db, DIA, exemplo)
        linhas = cobertura.frotistas(self.db)
        self.assertEqual(sum(r["no_top20"] for r in linhas), 2)
        self.assertFalse(
            any(
                set(r) & {"url", "codigo", "titulo", "exibido_centavos"} for r in linhas
            )
        )
        self.assertEqual(
            sum(r["exploratorios"] for r in cobertura.modelos_frotistas(self.db)), 2
        )
        self.assertEqual(sum(r["anuncios"] or 0 for r in cobertura.top20(self.db)), 2)
        self.assertEqual(sum(r["anuncios"] for r in cobertura.categorias(self.db)), 2)
        self.assertEqual(
            self.db.execute(
                "SELECT count(*),count(preco_anunciado_brl) FROM amostra"
            ).fetchone(),
            (2, 0),
        )
        self.db.row_factory = sqlite3.Row
        dados = preparar(
            {
                "historico": [
                    dict(r) for r in self.db.execute("SELECT * FROM amostra")
                ],
                "coletas": [],
            }
        )
        self.assertFalse(dados["analise"])
        self.assertEqual({r["uf"] for r in dados["historico"]}, {"PR", "GO"})

    def test_csv_privado_com_dia_parametrizado(self):
        db = MagicMock()
        for tabela, dia in [
            ("estoque_frotistas", "2026-12-32"),
            ("coletas", DIA),
            ("estoque_frotistas", "20261221"),
        ]:
            with self.assertRaises(ValueError):
                servidor.relatorio(db, tabela, dia)
        db.execute.assert_not_called()
        servidor.relatorio(db, "estoque_frotistas", DIA)
        sql, params = db.execute.call_args.args
        self.assertIn("WHERE dia=%s", sql)
        self.assertEqual(params, (DIA,))

    def test_migrar_v3_preserva_historico(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "anterior.sqlite3"
            with closing(sqlite3.connect(path)) as db, db:
                for nome in ("historico", "publicacoes", "top20"):
                    db.executescript(
                        Path(historico.__file__).with_name(nome + ".sql").read_text()
                    )
                db.execute(
                    "INSERT INTO coletas (dia,fonte,origem,registrado_em,paginas) VALUES (?,?,?, ?,1)",
                    (DIA, "teste", "site", DIA + "T09:00:00-03:00"),
                )
            with closing(historico.conectar(path)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 11)
                self.assertEqual(
                    db.execute("SELECT fonte FROM coletas").fetchone(), ("teste",)
                )
