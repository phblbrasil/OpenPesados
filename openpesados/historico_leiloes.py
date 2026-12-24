"""Fila de reconsulta dos leilões e histórico independente da amostra de anúncios."""

import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError

from bs4 import BeautifulSoup
from psycopg import DataError, IntegrityError

from . import leiloes, origens_leiloes
from .descricoes import ler_ficha
from .historico import FUSO
from .postgres import transacao

CAMPOS = "situacao,data_evento,inicial,atual,arrematacao,comissao_pct,comissao_fixa,despesas,total_lances"
FONTES = ("gutemberg", "leilo")


FALHAS = (
    OSError,
    HTTPException,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
)


def janela_atual(agora):
    return agora.replace(minute=agora.minute // 15 * 15, second=0, microsecond=0)


def proxima(r, agora, inicio, alterado):
    janela = janela_atual(agora)
    if r.situacao in ("vendido", "sem_venda"):
        # Uma nova conferência no dia seguinte para possíveis retificações.
        return janela + timedelta(days=1) if alterado else None
    referencia = max(inicio.date(), r.data_evento or inicio.date())
    if (agora.date() - referencia).days > 14:
        return None
    if r.situacao in ("encerrado", "suspenso", "condicional"):
        return janela + timedelta(hours=6)
    return janela + timedelta(minutes=15 if r.data_evento == agora.date() else 120)


def armazenar(db, lote, r, agora):
    chave = (lote.fonte, r.evento, lote.codigo)
    db.execute(
        """INSERT INTO leilao_lotes
        (fonte,evento,codigo,numero,modelo,primeira_leitura,ultima_leitura)
        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (*chave, r.numero, lote.modelo, agora, agora),
    )
    numero, modelo, inicio, ultima = db.execute(
        """SELECT numero,modelo,primeira_leitura,ultima_leitura
        FROM leilao_lotes WHERE (fonte,evento,codigo)=(%s,%s,%s) FOR UPDATE""",
        chave,
    ).fetchone()
    if (numero, modelo) != (r.numero, lote.modelo):
        raise ValueError("Identidade do lote alterada")
    if ultima > agora:
        return
    leiloes.config.gravar(db, chave, r.configuracao)
    if r.prova or lote.prova:
        origens_leiloes.aplicar(
            db,
            leiloes.Lote(lote.fonte, lote.codigo, lote.modelo, r.evento),
            r.prova or lote.prova,
        )
    if r.documento:
        db.execute(
            "UPDATE leilao_lotes SET documento=%s WHERE (fonte,evento,codigo)=(%s,%s,%s)",
            (r.documento, *chave),
        )
    anterior = db.execute(
        f"""SELECT {CAMPOS} FROM leilao_observacoes
        WHERE (fonte,evento,codigo)=(%s,%s,%s) ORDER BY observado_em DESC LIMIT 1""",
        chave,
    ).fetchone()
    estado = tuple(getattr(r, c) for c in CAMPOS.split(","))
    if anterior != estado:
        db.execute(
            f"""INSERT INTO leilao_observacoes (fonte,evento,codigo,observado_em,{CAMPOS})
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (*chave, agora, *estado),
        )
    for instante, valor in sorted(r.lances):
        db.execute(
            """INSERT INTO leilao_lances(fonte,evento,codigo,ocorrido_em,valor,observado_em)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (*chave, instante, valor, agora),
        )
    db.execute(
        """UPDATE leilao_lotes SET ultima_leitura=%s,rever_em=%s
        WHERE (fonte,evento,codigo)=(%s,%s,%s)""",
        (agora, proxima(r, agora, inicio, anterior != estado), *chave),
    )


def preparar(db, fonte, agora, janela):
    # A reserva se encerra com a janela mesmo em caso de interrupção do processo.
    if not db.execute(
        """INSERT INTO leilao_coletas(janela,fonte) VALUES (%s,%s)
        ON CONFLICT DO NOTHING RETURNING 1""",
        (janela, fonte),
    ).fetchone():
        return None
    ultima = db.execute(
        """SELECT max(janela) FROM leilao_coletas WHERE fonte=%s
        AND catalogo AND concluida_em IS NOT NULL AND erro IS NULL""",
        (fonte,),
    ).fetchone()[0]
    conferir = not ultima or janela - ultima >= timedelta(hours=2)
    arquivados = not ultima or ultima.date() != agora.date()
    # A fila continua mesmo se o lote sair da listagem pública.
    linhas = db.execute(
        """SELECT codigo,modelo,evento,rever_em FROM leilao_lotes
        WHERE fonte=%s ORDER BY rever_em NULLS LAST""",
        (fonte,),
    ).fetchall()
    fila = {
        c: leiloes.Lote(fonte, c, m, e) for c, m, e, t in linhas if t and t <= agora
    }
    return fila, {c for c, _, _, _ in linhas}, conferir, arquivados


def visitar(fonte, agora, limite, ler=ler_ficha, *, manual=False):
    # Retentativas locais ficam registradas sem sobrescrever a execução agendada.
    janela = agora if manual else janela_atual(agora)
    with transacao() as db:
        plano = preparar(db, fonte, agora, janela)
    if plano is None:
        return {"repetida": True}

    fila, conhecidos, descobrir, arquivo = plano
    erro = None
    falhas = 0
    leituras = []

    def abrir(url):
        if monotonic() >= limite:
            raise TimeoutError
        return BeautifulSoup(ler(url), "html.parser")

    def novos(itens):
        for lote in itens:
            if lote.codigo not in conhecidos:
                fila[lote.codigo] = lote

    bloqueio = (PermissionError, HTTPError)
    if descobrir:
        try:
            if fonte == "leilo":
                novos(leiloes.descobrir_leilo(abrir))
            else:
                novos(leiloes.descobrir_gutemberg(abrir))
                if arquivo:
                    novos(leiloes.descobrir_gutemberg(abrir, True))
        except FALHAS as exc:  # uma agenda indisponível não invalida a fila anterior
            erro = type(exc).__name__
            if isinstance(exc, bloqueio) and getattr(exc, "code", 403) in (
                401,
                403,
                429,
            ):
                fila.clear()

    for lote in fila.values():
        if monotonic() >= limite:
            erro = "Prazo"
            break
        try:
            pagina = abrir(lote.url)
            leitor = leiloes.gutemberg if fonte == "gutemberg" else leiloes.leilo
            leituras.append((lote, leitor(lote, pagina), datetime.now(FUSO)))
        except FALHAS as exc:
            falhas += 1
            erro = type(exc).__name__
            if isinstance(exc, bloqueio) and getattr(exc, "code", 403) in (
                401,
                403,
                429,
            ):
                break

    with transacao() as db:
        salvos = 0
        for lote, r, quando in leituras:
            try:
                with db.transaction():
                    armazenar(db, lote, r, quando)
            except (ValueError, DataError, IntegrityError) as exc:
                erro = type(exc).__name__
                falhas += 1
            else:
                salvos += 1
        db.execute(
            """UPDATE leilao_coletas SET catalogo=%s,fichas=%s,falhas=%s,erro=%s,concluida_em=clock_timestamp()
            WHERE janela=%s AND fonte=%s""",
            (descobrir, salvos, falhas, erro, janela, fonte),
        )
    return {"fichas": salvos, "falhas": falhas, "erro": erro}


def nuvem(_dia=None, *, manual=False):
    agora = datetime.now(FUSO)
    limite = monotonic() + 195
    with ThreadPoolExecutor(max_workers=2) as pool:
        tarefas = {
            f: pool.submit(visitar, f, agora, limite, manual=manual) for f in FONTES
        }
        return {
            f: ("erro" if t.result().get("erro") else t.result())
            for f, t in tarefas.items()
        }


# O resumo conserva o lance inicial e os encargos já observados se o
# leiloeiro deixar de exibi-los. O histórico reflete cada leitura sem imputar.
BASE = """WITH historico AS (
 SELECT o.*, l.modelo, l.numero, l.ultima_leitura,l.origem,l.evidencia_origem,l.documento,
 l.ano_modelo,l.ano_informado,l.tipo_veiculo,l.tracao,l.carroceria,
 row_number() OVER w AS pos,
 (array_agg(inicial) FILTER (WHERE inicial IS NOT NULL) OVER p)[1] AS abertura,
 (array_agg(comissao_pct) FILTER (WHERE comissao_pct IS NOT NULL) OVER p)[1] AS taxa,
 (array_agg(comissao_fixa) FILTER (WHERE comissao_fixa IS NOT NULL) OVER p)[1] AS fixa,
 (array_agg(despesas) FILTER (WHERE despesas IS NOT NULL) OVER p)[1] AS outras
 FROM leilao_observacoes o JOIN leilao_lotes l USING (fonte,evento,codigo)
 WINDOW w AS (PARTITION BY fonte,evento,codigo ORDER BY observado_em DESC),
 p AS (w ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
)"""
IDENTIDADE = "fonte,evento,codigo,numero,modelo"


def consulta(modo):
    if modo == "lances":
        return f"""SELECT {IDENTIDADE}, ocorrido_em, (valor*0.01)::numeric(16,2) AS lance_brl,
                   observado_em,origem,evidencia_origem,documento FROM leilao_lances JOIN leilao_lotes USING(fonte,evento,codigo)
                   ORDER BY fonte,evento,codigo,ocorrido_em,valor"""
    if modo == "arrematacoes":
        return f"""SELECT * FROM ({consulta("lotes")}) AS lotes
            WHERE situacao='vendido' AND arrematacao_brl IS NOT NULL
              AND data_evento >= DATE '2025-01-01' AND data_evento < DATE '2027-01-01'
              AND data_evento <= (now() AT TIME ZONE 'America/Sao_Paulo')::date
            ORDER BY data_evento,fonte,evento,codigo"""
    if modo not in ("lotes", "historico"):
        raise ValueError("Relatório desconhecido")
    atual = modo == "lotes"
    campos = (
        "abertura,taxa,fixa,outras"
        if atual
        else "inicial,comissao_pct,comissao_fixa,despesas"
    )
    inicial, taxa, fixa, despesas = campos.split(",")
    return (
        BASE
        + f"""
    SELECT {IDENTIDADE}, data_evento, situacao, observado_em,
      {"ultima_leitura," if atual else ""}
      {inicial}*0.01 AS lance_inicial_brl, atual*0.01 AS maior_lance_observado_brl,
      arrematacao*0.01 AS arrematacao_brl, {taxa} AS comissao_pct,
      {fixa}*0.01 AS comissao_fixa_brl,
      CASE WHEN {fixa} IS NULL THEN round(arrematacao*{taxa}/10000,2) END AS comissao_calculada_brl,
      {despesas}*0.01 AS despesas_brl, total_lances AS total_lances_publicado,origem,evidencia_origem,
      ano_modelo,ano_informado,tipo_veiculo,tracao,carroceria,documento
    FROM historico {"WHERE pos=1" if atual else ""}
    ORDER BY fonte,evento,codigo,observado_em"""
    )


def relatorio(db, modo):
    cursor = db.execute(consulta(modo))
    saida = io.StringIO()
    writer = csv.writer(saida, lineterminator="\n")
    writer.writerow([c.name for c in cursor.description[:-1]] + ["url"])
    for linha in cursor:
        fonte, evento, codigo, _, modelo = linha[:5]
        writer.writerow(
            [*linha[:-1], linha[-1] or leiloes.Lote(fonte, codigo, modelo, evento).url]
        )
    return saida.getvalue()


if __name__ == "__main__":
    print(nuvem(manual=True))
