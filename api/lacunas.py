from urllib.parse import parse_qs, urlsplit

from openpesados.direcionada import relatorio
from openpesados.lacunas import html, ler_painel
from openpesados.postgres import transacao
from openpesados.servidor import Resposta


class handler(Resposta):
    def do_GET(self):
        try:
            modo = parse_qs(urlsplit(self.path).query).get("csv", [""])[0]
            if modo:
                if modo not in ("fila", "buscas", "resultados"):
                    return self.enviar(400, "Relatório inválido.")
                with transacao() as db:
                    db.execute(
                        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                    )
                    corpo = relatorio(db, modo)
                return self.enviar(200, corpo, "text/csv", "municipios-" + modo)
            self.enviar(200, html(ler_painel()), "text/html")
        except Exception as exc:  # noqa: BLE001 - preservar detalhes de conexão.
            print("Falha no cruzamento", type(exc).__name__)
            self.enviar(503, "Cruzamento temporariamente indisponível.")
