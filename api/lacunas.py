import gzip
import json
from urllib.parse import parse_qs, urlsplit

from openpesados import iprf, iprf_painel, lacunas, renovacao
from openpesados.direcionada import relatorio, simulacao
from openpesados.lacunas import html, ler_painel
from openpesados.postgres import transacao
from openpesados.servidor import Resposta


class handler(Resposta):
    def do_GET(self):
        try:
            params = parse_qs(urlsplit(self.path).query)
            modo = params.get("csv", [""])[0]
            if modo == "mensal":
                try:
                    mes = params["mes"][0]
                    indice = int(params.get("modelo", ["0"])[0])
                    with transacao() as db:
                        corpo = iprf_painel.mensal(db, mes, indice)
                except (ValueError, KeyError):
                    return self.enviar(400, "Competência ou modelo inválido.")
                return self.enviar(200, corpo, "text/csv", f"iprf-{mes}-{indice}")
            if modo == "vinculos" and "dia" in params:
                from datetime import date

                try:
                    dia = date.fromisoformat(params["dia"][0])
                except ValueError:
                    return self.enviar(400, "Data inválida.")
                with transacao() as db:
                    row = db.execute(
                        "SELECT relatorio FROM iprf_setores WHERE dia=%s AND versao=%s",
                        (dia, iprf.VERSAO),
                    ).fetchone()
                if not row:
                    return self.enviar(404, "Sem recorte setorial para esta data.")
                return self.enviar(200, row[0], "text/csv", f"iprf-setores-{dia}")
            if modo in (
                "regioes",
                "renovacao",
                "empresas",
                "simulacao",
                "iprf",
                "segmentos",
                "vinculos",
            ):
                d = json.loads(gzip.decompress(ler_painel()))
                if modo == "iprf":
                    corpo = iprf_painel.ranking(d)
                elif modo in ("vinculos", "segmentos"):
                    corpo = iprf_painel.setores(d, resumo=modo == "segmentos")
                elif modo == "simulacao":
                    corpo = simulacao(d)
                elif modo == "regioes":
                    corpo = renovacao.regionais(d)
                elif modo == "renovacao":
                    corpo = lacunas.tabela(d, idade=True, limite=10)
                else:
                    with transacao() as db:
                        corpo = renovacao.empresas(db, d)
                return self.enviar(200, corpo, "text/csv", "municipios-" + modo)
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
