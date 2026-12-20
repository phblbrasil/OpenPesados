import os
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, Mock, patch

from openpesados import postgres
from openpesados.servidor import autorizado, relatorio


class TestNuvem(unittest.TestCase):
    def test_cron_rejeita_ausencia_ou_valor_incorreto(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(autorizado("Bearer "))
        with patch.dict(os.environ, {"CRON_SECRET": "teste-isolado"}):
            self.assertFalse(autorizado(None))
            self.assertFalse(autorizado("Bearer invalido"))
            self.assertTrue(autorizado("Bearer teste-isolado"))

    def test_exporta_apenas_visoes_permitidas(self):
        db = Mock()
        with self.assertRaises(ValueError):
            relatorio(db, "pg_catalog.pg_roles")
        db.execute.assert_not_called()

    def test_formatos_dos_dois_bancos(self):
        self.assertEqual(
            postgres.registros([(date(2026, 12, 20), Decimal("1.25"), None)]),
            [("2026-12-20", 1.25, None)],
        )

    @patch("openpesados.postgres.FONTES", ("treviso", "campo_mourao", "caminho"))
    @patch("openpesados.postgres.gravar")
    @patch("openpesados.postgres.transacao")
    def test_coleta_pula_sucessos_isola_falhas(self, transacao, gravar):
        db = transacao.return_value.__enter__.return_value
        db.execute.return_value = [("treviso",)]

        def ler(fonte, dia):
            if fonte == "campo_mourao":
                raise TimeoutError
            return 1, [{"item": "sintetico"}]

        consultar = Mock(side_effect=ler)
        resultado = postgres.coletar("2026-12-20", consultar)
        self.assertEqual(
            resultado, {"treviso": "concluida", "campo_mourao": "erro", "caminho": 1}
        )
        self.assertEqual(consultar.call_count, 2)
        gravar.assert_any_call("campo_mourao", "2026-12-20", 0, [], "TimeoutError")
        gravar.assert_any_call("caminho", "2026-12-20", 1, [{"item": "sintetico"}])

    @patch("openpesados.postgres.transacao")
    def test_recusa_sobrescrever_historico_divergente(self, transacao):
        db = transacao.return_value.__enter__.return_value
        db.execute.return_value = []
        local = MagicMock()
        local.execute.return_value.fetchall.return_value = [(1, "2026-12-19")]
        with self.assertRaisesRegex(ValueError, "divergente"):
            postgres.sincronizar(local)
        local.executemany.assert_not_called()
