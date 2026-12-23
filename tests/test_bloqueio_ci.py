"""Teste temporário da proteção da main. Fechar o PR sem integrar."""

import unittest


class TesteBloqueioCI(unittest.TestCase):
    def test_falha_intencional(self):
        self.fail("Falha intencional para validar o bloqueio de merge pelo GitHub Actions.")
