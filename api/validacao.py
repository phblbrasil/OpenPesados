import gzip
from base64 import b64encode
from urllib.parse import parse_qs, urlsplit

from openpesados import iprf_v2, iprf_v3, taxas, validacao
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
                if csv in ("v3", "mercado-v3", "fontes-v3"):
                    return self.enviar(
                        200,
                        iprf_v3.relatorio(
                            iprf_v3.painel(db), csv, params.get("coorte", [None])[0]
                        ),
                        "text/csv",
                        "iprf-" + csv,
                    )
                if csv == "serie-taxas":
                    return self.enviar(200, taxas.serie(db), "text/csv", "serie-taxas")
                if csv in ("taxas", "destaques") or "taxas" in params:
                    if not mes:
                        mes = next(iter(taxas.meses(db)), None)
                    blob = taxas.ler(db, mes)
                    if not csv:
                        return self.enviar(
                            200, b64encode(taxas.bloco(db, mes, blob)).decode()
                        )
                    if csv not in ("taxas", "destaques"):
                        raise ValueError("Relatório inválido")
                    teste = params.get("teste", ["substituicao"])[0]
                    modelo = int(params.get("modelo", ["0"])[0])
                    resultado = taxas.municipais(
                        iprf_v2.abrir(blob),
                        teste,
                        selecionado=modelo,
                        destaques=csv == "destaques",
                    )
                    if len(resultado.encode()) > 4350000:
                        corpo = gzip.compress(resultado.encode(), mtime=0)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/gzip")
                        self.send_header(
                            "Content-Disposition",
                            f'attachment; filename="{csv}-{teste}-{mes}.csv.gz"',
                        )
                        self.send_header("Cache-Control", "private, no-store")
                        self.send_header("Content-Length", str(len(corpo)))
                        self.end_headers()
                        return self.wfile.write(corpo)
                    return self.enviar(
                        200, resultado, "text/csv", f"{csv}-{teste}-{mes}"
                    )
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
