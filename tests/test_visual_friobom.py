import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from openpesados import fotos_friobom as fotos
from openpesados import visual_friobom as v

SHA = "a" * 64
FIGURA = "https://www.maquinalista.com/_next/image/?url=https%3A%2F%2Fstorage.maquinalista.com%2Fmachinery-images%2Farquivo-w900.jpg&w=1080&q=80"
DADOS = {
    "cabine": "branca",
    "cor_bau": "branca",
    "implemento": "bau_liso",
    "refrigeracao": "frontal",
    "grafismo": "sem_grafismo",
    "friobom_ocr": "nao_detectado",
    "marca_ocr": "frigoking",
    "marca_visual": v.INCERTO,
}


class MonitorVisual(unittest.TestCase):
    def test_atributos(self):
        sem_bau = v.validar(
            {k: "chassi_exposto" if k == "implemento" else DADOS[k] for k in v.OPCOES}
        )
        self.assertEqual(sem_bau["cor_bau"], v.INCERTO)
        self.assertEqual(sem_bau["refrigeracao"], v.INCERTO)
        self.assertEqual(sem_bau["grafismo"], v.INCERTO)
        with self.assertRaises(ValueError):
            v.validar({"campo_livre": "não persistir"})
        d = v.validar({k: "texto arbitrário" for k in v.OPCOES})
        self.assertEqual(set(d.values()), {v.INCERTO})

    @patch.object(v, "local")
    def test_segunda_leitura(self, chamar):
        chamar.return_value = {"message": {"content": "FRIGO KING"}}
        self.assertEqual(v.equipamento(b"foto"), "frigoking")
        chamar.return_value = {"message": {"content": "texto nao autorizado"}}
        self.assertEqual(v.equipamento(b"foto"), v.INCERTO)
        self.assertEqual(
            fotos.comparar(dict(DADOS, marca_visual="thermoking")), "revisar_conflito"
        )

    def test_referencias_independentes(self):
        d = fotos.contrastar(DADOS)
        self.assertEqual(d["coincidencias_accelo"], "cor_bau|refrigeracao")
        self.assertEqual(d["coincidencias_vw"], "cabine|cor_bau|refrigeracao")
        self.assertEqual(d["refrigerador_vw"], "difere")
        self.assertEqual(fotos.comparar(DADOS), "bau_branco_e_frio_frontal")
        self.assertEqual(
            fotos.comparar(dict(DADOS, marca_ocr="thermoking")),
            "revisar_configuracao_vw",
        )
        self.assertEqual(
            fotos.comparar(dict(DADOS, friobom_ocr="revisar")), "revisar_texto"
        )
        self.assertEqual(
            fotos.contrastar(dict(DADOS, marca_ocr=v.INCERTO))["refrigerador_vw"],
            "indefinido",
        )
        self.assertEqual(
            fotos.comparar(dict(DADOS, grafismo="vermelho")), "revisar_grafismo"
        )

    @patch("subprocess.run")
    def test_ocr_limitado_a_rotulos(self, executar):
        executar.return_value.stdout = (
            b"F R\nFRIOBOM Thermo King texto que deve ser descartado"
        )
        self.assertEqual(v.rotulos(b"foto"), ("revisar", "thermoking"))
        executar.return_value.stdout = b"Carrier e Frigoking"
        self.assertEqual(v.rotulos(b"foto"), ("nao_detectado", v.INCERTO))
        executar.side_effect = OSError()
        self.assertEqual(v.rotulos(b"foto"), ("indisponivel", v.INCERTO))

    @patch.object(fotos.fontes, "verificar_acesso", side_effect=PermissionError)
    def test_dominios_de_imagem(self, acesso):
        for url in (
            FIGURA.replace("storage.maquinalista.com", "example.org"),
            FIGURA + "&destino=externo",
            FIGURA.replace("https://", "http://"),
        ):
            with self.assertRaises(ValueError):
                fotos.baixar("maquinalista", url)
        acesso.assert_not_called()
        with self.assertRaises(PermissionError):
            fotos.baixar("maquinalista", FIGURA)
        acesso.assert_called_once()

    def test_trucadao(self):
        html = "".join(
            f'<a href="/caminhao/volkswagen/mg/vw-24280/{i}">VW {t}</a>'
            for i, t in enumerate(
                ("24-280 21/22", "17-190 20/21", "24-260 2021/2022", "17-280 21/22")
            )
        )
        linhas = list(fotos.trucadao(lambda u: BeautifulSoup(html, "html.parser")))
        self.assertEqual([r["modelo"] for r in linhas], ["24.280", "24.260"])

    @patch.object(v, "instalado", return_value=SHA)
    @patch.object(v, "analisar", return_value=DADOS)
    def test_cache_historico_e_restricao(self, analisar, _):
        def ler(_):
            return '<a href="/caminhao/volkswagen/mg/vw-24280/1">VW 24-280 20/21</a>'

        def obter(fonte, url):
            if url == "vetada":
                raise PermissionError()
            return b"foto sem persistencia"

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            fila = [
                {
                    "fonte": "maquinalista",
                    "url": u,
                    "foto": u,
                    "modelo": "24.280",
                    "ano_evidencia": "ano_informado",
                }
                for u in ("vetada", "ok")
            ]
            for dia in ("2026-12-23", "2026-12-24"):
                r = fotos.monitorar(dia, p, ler, obter, fila)
                self.assertEqual(r["anuncios"], 1)
                self.assertEqual(r["pendencias"], {"acesso_restrito": 1})
            analisar.assert_called_once()
            (r,) = fotos.ler_csv(p / "visual.csv")
            self.assertEqual(
                (r["primeira_observacao"], r["ultima_observacao"]),
                ("2026-12-23", "2026-12-24"),
            )
            self.assertFalse(
                any(
                    b"foto sem persistencia" in a.read_bytes()
                    for a in p.rglob("*")
                    if a.is_file()
                )
            )

    def test_amostra_revisada(self):
        dados = fotos.ler_csv(Path("dados/visual_friobom.csv"))
        self.assertTrue(
            any(
                r["papel"] == "referencia" and r["marca_visivel"] == "Thermo King"
                for r in dados
            )
        )
        self.assertEqual(
            {
                r["modelo"]
                for r in dados
                if r["papel"] == "anuncio" and r["ano_evidencia"] != "20/21"
            },
            set(fotos.frio.ALVOS),
        )
        for r in dados:
            self.assertRegex(r["sha256_midia"], "^[0-9a-f]{64}$")
