from urllib.parse import parse_qs, urlsplit

from openpesados import desagio, historico_leiloes
from openpesados.postgres import transacao
from openpesados.servidor import Resposta, autorizado


class handler(Resposta):
    def do_GET(self):
        if not autorizado(self.headers.get("Authorization")):
            return self.enviar(401, "Acesso não autorizado.")
        modo = parse_qs(urlsplit(self.path).query).get("csv", ["lotes"])[0]
        if modo not in ("lotes", "historico", "lances", "arrematacoes", *desagio.MODOS):
            return self.enviar(400, "Relatório desconhecido.")
        try:
            with transacao() as db:
                leitor = desagio if modo in desagio.MODOS else historico_leiloes
                corpo = leitor.relatorio(db, modo)
        except Exception:  # noqa: BLE001 - resposta pública sem detalhes do banco
            return self.enviar(503, "Histórico temporariamente indisponível.")
        return self.enviar(200, corpo, "text/csv", "leiloes-" + modo)
