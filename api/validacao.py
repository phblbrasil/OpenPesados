from urllib.parse import parse_qs, urlsplit

from openpesados import iprf_v2, validacao
from openpesados.postgres import transacao
from openpesados.servidor import Resposta


class handler(Resposta):
    def do_GET(self):
        params = parse_qs(urlsplit(self.path).query)
        mes = params.get("mes", [None])[0]
        csv = params.get("csv", [""])[0]
        try:
            with transacao() as db:
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                if csv in ("v2", "pesos"):
                    dados = iprf_v2.painel(db)
                    if not dados:
                        return self.enviar(503, "Treino indisponível.")
                    if csv == "v2":
                        if not dados["meses"]:
                            return self.enviar(503, "Validação pendente.")
                        alvo = mes or max(dados["meses"])
                        if alvo not in dados["meses"]:
                            raise ValueError("Competência inválida")
                        dados["meses"] = {alvo: dados["meses"][alvo]}
                    return self.enviar(
                        200,
                        iprf_v2.relatorio(dados, csv == "pesos"),
                        "text/csv",
                        "iprf-" + csv,
                    )
                if csv == "modelos":
                    return self.enviar(
                        200,
                        validacao.relatorio(validacao.series(db)),
                        "text/csv",
                        "validacao-iprf",
                    )
                if csv == "municipios" and mes:
                    d, pares = validacao.ler(db, mes)
                    return self.enviar(
                        200,
                        validacao.municipios(d, pares),
                        "text/csv",
                        f"iprf-municipios-{d['mes']}",
                    )
                if csv:
                    return self.enviar(400, "Relatório inválido.")
                return self.enviar(200, validacao.bloco(db, mes))
        except ValueError:
            self.enviar(400, "Verifique a competência solicitada.")
        except Exception as exc:  # noqa: BLE001
            print("Falha na validação municipal", type(exc).__name__)
            self.enviar(503, "Validação indisponível.")
