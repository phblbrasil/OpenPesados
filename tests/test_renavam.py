import csv
import gzip
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from openpesados import renavam as r
from openpesados import serie_renavam as serie


class Serie(unittest.TestCase):
    def test_descoberta_e_lacunas(self):
        def link(nome, id="a"):
            return f"{r.BASE}{id * 36}/download/{r.NOME}{nome}.zip"

        jan = link("janeiro_2020")
        mar = link("marco_2020")
        html = "".join(
            f'<a href="{u}">Download</a>'
            for u in [
                mar,
                jan,
                jan,
                link("dezembro_2019"),
                jan.replace("dados.transportes.gov.br", "example.org"),
            ]
        )
        fontes = r.listar(html)
        self.assertEqual(fontes, {"2020-01": jan, "2020-03": mar})
        with self.assertRaises(ValueError):
            r.pendencias(fontes, {})
        with self.assertRaises(ValueError):
            r.listar(html + f'<a href="{link("janeiro_2020", "b")}">outra</a>')
        with self.assertRaises(ValueError):
            r.pendencias({"2020-01": jan}, {"2020-01": ("outra", "hash")})
        self.assertEqual(len(list(r.sequencia("2026-10"))), 82)

    def test_municipios_sem_frota_e_valores(self):
        with TemporaryDirectory() as temp:
            base = Path(temp)
            p = base / "teste.zip"
            cab = "UF;Município;Marca Modelo;Ano Fabricação Veículo CRV;Qtd. Veículos"
            linhas = [
                cab,
                "AMAZONAS;MANAUS;VOLVO/VM 360 6X4 R;2025; 2.0",
                "AMAZONAS;MANAUS;VOLVO/VM 360 6X4 R;2026; 3.0",
                "Sem Informação;Sem Informação;VOLVO/VM 360 6X4 R;2025;1.0",
                "GOIAS;RIO VERDE;SCANIA/R420 A6X2;2011;2.0",
            ]
            linhas += [
                f"{nome};CIDADE{i};IGNORAR;2011;1.0"
                for i, nome in enumerate(
                    [n for n in r.SIGLAS if n != "Sem Informação"] * 204
                )
            ]
            with ZipFile(p, "w") as z:
                z.writestr("dados.txt", "\n".join(linhas))
            e = r.processar("2026-10", "origem", p)
            self.assertEqual(len(e.modelos), 29)
            self.assertEqual(sum(e.locais["AM", "MANAUS"]), 5)
            self.assertEqual(sum(e.locais["GO", "RIO VERDE"]), 2)
            self.assertEqual(e.resumo()["sem_uf"], 1)
            self.assertEqual(e.resumo()["frota"], 8)
            self.assertEqual(
                len(list(csv.reader(io.StringIO(gzip.decompress(e.detalhe).decode())))),
                5,
            )
            r.validar(e)
            r.gravar(e, base)
            self.assertEqual(r.carregar(e.mes, base), e)
            e.locais["AM", "MANAUS"][0] += 1
            with self.assertRaises(ValueError):
                r.validar(e)
            with self.assertRaises(ValueError):
                r.processar("2026-10", "origem", p, "outro")

    def test_repetida_e_grafias(self):
        meses, avisos = serie.periodos({"2020-01": "a", "2020-02": "a", "2020-04": "b"})
        self.assertEqual(meses[2], "2020-03")
        self.assertEqual(set(avisos), {"2020-02", "2020-03"})
        self.assertEqual(
            serie.municipio("SP", "EMBU"), serie.municipio("SP", "EMBU DAS ARTES")
        )
        self.assertEqual(serie.geografia()["AM", "MANAUS"], ("1302603", "Manaus"))
        self.assertEqual(len(set(serie.geografia().values())), 5571)
        with self.assertRaises(ValueError):
            serie.arquivo(None, "frota", "../2020-01")
        with self.assertRaises(ValueError):
            serie.dados(None, "XX")

    def test_atualizacao_sem_repeticao(self):
        fontes = {"2020-01": "jan", "2020-02": "fev"}
        with (
            patch.object(r, "descobrir", return_value=fontes),
            patch.object(
                r, "publicadas", return_value={"2020-01": ("jan", "a")}
            ) as prontas,
            patch.object(r, "baixar") as baixar,
            patch.object(r, "processar"),
            patch.object(r, "publicar", return_value=True),
        ):
            self.assertTrue(r.nuvem("2020-03-01")["nova"])
            self.assertEqual(baixar.call_args.args[0], "fev")
            prontas.return_value["2020-02"] = ("fev", "b")
            self.assertEqual(r.nuvem("2020-03-02")["situacao"], "atualizada")
            self.assertEqual(baixar.call_count, 1)
        cfg = json.loads(Path("vercel.json").read_text())
        self.assertIn(
            {"path": "/api/atualizar_renavam", "schedule": "15 9 * * *"}, cfg["crons"]
        )
