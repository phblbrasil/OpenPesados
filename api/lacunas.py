from openpesados.lacunas import html, ler_painel
from openpesados.servidor import Resposta


class handler(Resposta):
    def do_GET(self):
        try:
            self.enviar(200, html(ler_painel()), "text/html")
        except Exception as exc:  # noqa: BLE001 - preservar detalhes de conexão.
            print("Falha no cruzamento", type(exc).__name__)
            self.enviar(503, "Cruzamento temporariamente indisponível.")
