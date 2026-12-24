from urllib.parse import parse_qs, urlsplit

from openpesados.historico_leiloes import relatorio
from openpesados.postgres import transacao
from openpesados.servidor import Resposta, autorizado


class handler(Resposta):
    def do_GET(self):
        if not autorizado(self.headers.get("Authorization")):
            return self.enviar(401, "Acesso não autorizado.")
        modo = parse_qs(urlsplit(self.path).query).get("csv", ["lotes"])[0]
        if modo not in ("lotes", "historico", "lances", "arrematacoes"):
            return self.enviar(400, "Relatório desconhecido.")
        try:
            with transacao() as db:
                corpo = relatorio(db, modo)
        except Exception:  # noqa: BLE001 - resposta pública sem detalhes do banco
            return self.enviar(503, "Histórico temporariamente indisponível.")
        return self.enviar(200, corpo, "text/csv", "leiloes-" + modo)
