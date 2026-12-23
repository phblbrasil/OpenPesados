"""Painel privado atrás de Vercel Authentication e rotina com segredo próprio."""

import csv
import hmac
import io
import json
import os
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from .anuncios import catalogo
from .apresentacao import montar_painel
from .historico import ESTOQUE, FUSO, VISOES
from .postgres import coletar, registros, transacao
from .terceirizadas import relatorio as relatorio_terceirizadas

RELATORIOS = (
    *VISOES,
    "terceirizadas",
    "aplicacao_modelos",
    "desmobilizacoes",
    "compradores_axor",
    "compradores_23",
    "mapa_compradores",
    "compras_frotas",
    "monitor_regional",
    "prioridades_regionais",
    "frota_polos",
    "canais_polos",
    "ampliacao_marcas",
)


def autorizado(header):
    segredo = os.environ.get("CRON_SECRET")
    return bool(
        segredo
        and header
        and hmac.compare_digest(header.encode(), f"Bearer {segredo}".encode())
    )


def dicionarios(cursor):
    campos = [c.name for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in registros(cursor)]


def painel(db, dia=None):
    coletas = dicionarios(
        db.execute("SELECT dia, fonte, origem, erro FROM coletas ORDER BY id")
    )
    buscas = dicionarios(
        db.execute(
            "SELECT dia, fonte, busca, modelo, erro FROM buscas_top20 ORDER BY registrado_em"
        )
    )
    visitas = dicionarios(
        db.execute(
            "SELECT dia, fonte, erro FROM visitas_frotistas ORDER BY registrado_em"
        )
    )
    axor = dicionarios(
        db.execute(
            "SELECT dia, fonte, cartoes, confirmados, erro FROM buscas_axor ORDER BY registrado_em"
        )
    )
    dias = {c["dia"] for c in coletas + buscas + visitas + axor}
    if dia is None:
        dia = max(dias, default=None)
    elif dia not in dias:
        raise ValueError("Dia sem coleta")
    linhas = dicionarios(
        db.execute(
            """
        SELECT h.*, v.variacao_brl, v.dia_anterior
        FROM amostra_vinculos h LEFT JOIN variacoes v USING (fonte,codigo,dia)
        WHERE h.dia=%s ORDER BY modelo,tracao,ano_informado DESC,km
    """,
            (dia,),
        )
    )
    publicacoes = dicionarios(
        db.execute(
            "SELECT fonte, codigo, modelo, publicado_em, consultado_em FROM publicacoes ORDER BY publicado_em"
        )
    )
    dados = {
        "publicacoes": publicacoes,
        "fontes": catalogo(),
        "buscas_axor": axor,
        "visitas_frotistas": visitas,
        "estoque": dicionarios(
            db.execute(
                ESTOQUE
                + " WHERE e.dia=%s ORDER BY e.fonte,e.categoria,e.titulo,e.codigo",
                (dia,),
            )
        ),
        "coletas": coletas,
        "buscas": buscas,
        "historico": linhas,
        "diaServidor": dia,
    }
    return montar_painel(dados, visoes_remotas=RELATORIOS)


def relatorio(db, tabela, dia=None):
    if tabela not in RELATORIOS:
        raise ValueError("Relatório desconhecido")
    if dia is not None:
        from datetime import date

        if (
            tabela
            not in {
                "amostra",
                "estoque_frotistas",
                "amostra_expandida",
                "amostra_regional",
                "amostra_localizada",
                "amostra_aplicacoes",
                "amostra_vinculos",
                "perfis_empresas",
                "vinculos_frota",
                "aplicacao_modelos",
                "verificacoes_uf",
                "buscas_regionais",
                "ofertas_regionais",
                "triagem_carajas",
                "triagem_setorial",
                "scania_regionais",
                "triagem_direta",
                "monitor_frotas",
                "compradores_axor",
                "compradores_23",
                "desmobilizacoes",
                "ampliacao_marcas",
                "terceirizadas",
                "amostra_geral",
                "ofertas_axor",
                "buscas_axor",
                "complementares",
            }
            or date.fromisoformat(dia).isoformat() != dia
        ):
            raise ValueError("Filtro inválido")
    if tabela in (
        "mapa_compradores",
        "compras_frotas",
        "monitor_regional",
        "prioridades_regionais",
        "frota_polos",
        "canais_polos",
    ):
        from .lotes import (
            CADASTRO,
            CANAIS_POLOS,
            FROTA_POLOS,
            PRIORIDADES,
            REGIONAL,
            mapa,
        )

        if tabela == "mapa_compradores":
            return mapa()
        arquivos = {
            "compras_frotas": CADASTRO,
            "monitor_regional": REGIONAL,
            "prioridades_regionais": PRIORIDADES,
            "frota_polos": FROTA_POLOS,
            "canais_polos": CANAIS_POLOS,
        }
        return arquivos[tabela].read_text(encoding="utf-8")
    if tabela in ("compradores_axor", "compradores_23"):
        from .compradores import relatorio as resumo_compradores

        return resumo_compradores(db, dia, "%s", todos=tabela == "compradores_23")
    if tabela == "ampliacao_marcas":
        from .marcas import relatorio as resumo_marcas

        return resumo_marcas(db, dia, "%s")
    if tabela == "desmobilizacoes":
        from .desmobilizacoes import relatorio as resumo_setores

        return resumo_setores(db, dia, "%s")
    if tabela == "aplicacao_modelos":
        from .aplicacoes import relatorio as resumo_uso

        return resumo_uso(db, dia, "%s")
    if tabela == "terceirizadas":
        return relatorio_terceirizadas(db, dia, "%s")
    if dia is not None:
        consulta = db.execute(
            f"SELECT * FROM {tabela} WHERE dia=%s ORDER BY 1, 2, 3", (dia,)
        )
    else:
        consulta = db.execute(f"SELECT * FROM {tabela} ORDER BY 1, 2, 3")
    destino = io.StringIO()
    writer = csv.writer(destino, lineterminator="\n")
    campos = [c.name for c in consulta.description]
    if tabela in ("amostra_localizada", "amostra_aplicacoes", "amostra_vinculos"):
        from .analise import escrever_amostra

        escrever_amostra(writer, campos, registros(consulta))
    else:
        writer.writerow(campos)
        writer.writerows(registros(consulta))
    return destino.getvalue()


class Resposta(BaseHTTPRequestHandler):
    def enviar(self, codigo, texto, tipo="text/plain", arquivo=None):
        corpo = texto.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(corpo)))
        if arquivo:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{arquivo}.csv"'
            )
        self.end_headers()
        self.wfile.write(corpo)


class Painel(Resposta):
    def do_GET(self):
        params = parse_qs(urlsplit(self.path).query)
        tabela = params.get("csv", [None])[0]
        dia = params.get("dia", [None])[0]
        try:
            with transacao() as db:
                db.execute("SET TRANSACTION READ ONLY")
                if tabela:
                    return self.enviar(
                        200, relatorio(db, tabela, dia), "text/csv", tabela
                    )
                return self.enviar(200, painel(db, dia), "text/html")
        except ValueError:
            self.enviar(400, "Relatório ou dia inválido.")
        except Exception as exc:  # noqa: BLE001 — não incluir dados de conexão na resposta
            print("Falha no painel", type(exc).__name__)
            self.enviar(503, "Painel temporariamente indisponível.")


class Rotina(Resposta):
    executar = staticmethod(coletar)

    def do_GET(self):
        if not autorizado(self.headers.get("Authorization")):
            return self.enviar(401, "Acesso não autorizado.")
        try:
            dia = datetime.now(FUSO).date().isoformat()
            resultado = self.executar(dia)
            codigo = 503 if "erro" in resultado.values() else 200
            self.enviar(
                codigo,
                json.dumps({"dia": dia, "fontes": resultado}),
                "application/json",
            )
        except Exception as exc:  # noqa: BLE001 — não imprimir credenciais
            print("Falha de coleta", type(exc).__name__)
            self.enviar(503, "Falha de coleta.")
