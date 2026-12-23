from openpesados.serie_renavam import responder
from openpesados.servidor import Resposta


class handler(Resposta):
    def do_GET(self):
        try:
            return responder(self)
        except ValueError:
            self.enviar(400, "Consulta inválida ou indisponível.")
        except Exception as exc:  # noqa: BLE001 — não expor detalhes da conexão
            print("Falha no RENAVAM", type(exc).__name__)
            self.enviar(503, "Série temporariamente indisponível.")
