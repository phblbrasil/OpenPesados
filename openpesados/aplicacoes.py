"""Classificação incremental das fichas dos modelos acompanhados."""

import argparse
import csv
import io
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlsplit

from .amostragem import base_frota
from .descricoes import avaliar, ler_ficha
from .historico import FUSO
from .uso import CLASSES, VERSAO, Resultado

TABELAS = {"aplicacoes": 12}
CHAVE = ("fonte", "codigo", "modelo", "url", "ano_chave")
TIPOS = (
    "declarada",
    "indicio",
    "uso_parcial",
    "implemento",
    "conflito",
    "sem_evidencia",
    "sem_descricao",
    "indisponivel",
    "divergente",
    "restrita",
    "erro",
    "sem_adaptador",
    "pendente",
)


def modelos():
    return sorted({m for m, _ in base_frota()})


def pendentes(db, dia, marcador="?"):
    """Deduplicar dias, sem reutilizar o código se a URL, o modelo ou o ano mudou."""
    sql = f"""
        WITH fichas AS (
          SELECT fonte,codigo,modelo,url,coalesce(ano_informado,0) AS ano_chave,max(dia) AS ultima
          FROM amostra_localizada GROUP BY 1,2,3,4,5
        )
        SELECT f.fonte,f.codigo,f.modelo,f.url,f.ano_chave
        FROM fichas f WHERE NOT EXISTS (
            SELECT 1 FROM aplicacoes a
            WHERE a.fonte=f.fonte AND a.codigo=f.codigo AND a.modelo=f.modelo
            AND a.url=f.url AND a.ano_chave=f.ano_chave AND a.versao>={marcador}
            AND (a.situacao NOT IN ('erro','restrita') OR a.dia_leitura>={marcador})
        ) ORDER BY ultima DESC, f.fonte, f.codigo, f.url
    """
    catalogo = set(modelos())
    return [
        dict(zip(CHAVE, r, strict=True))
        for r in db.execute(sql, (VERSAO, dia))
        if r[2] in catalogo
    ]


def inserir(tabela, marcador):
    valores = ",".join([marcador] * TABELAS[tabela])
    return f"INSERT INTO {tabela} VALUES ({valores}) ON CONFLICT DO NOTHING"


def linha(r, resultado, instante):
    return (*(r[c] for c in CHAVE), VERSAO, instante[:10], instante, *resultado)


def gravar(db, linhas, marcador="?"):
    with closing(db.cursor()) as cursor:
        cursor.executemany(inserir("aplicacoes", marcador), linhas)


def falha(codigo):
    if codigo in (401, 403, 429):
        return Resultado("restrita")
    if codigo in (404, 410):
        return Resultado("indisponivel")
    return Resultado("erro")


def coletar(itens, bloqueados, janela, ler=ler_ficha):
    limite = monotonic() + janela
    lotes = defaultdict(list)
    for r in itens:
        lotes[urlsplit(r["url"]).netloc].append(r)

    def consultar(lote):
        host, fichas = lote
        restrita = host in bloqueados
        lidas = []
        for r in fichas:
            if monotonic() >= limite:
                break
            try:
                resultado = Resultado("restrita") if restrita else avaliar(r, ler)
            except HTTPError as exc:
                resultado = falha(exc.code)
            except PermissionError:
                resultado = Resultado("restrita")
            except OSError:
                resultado = Resultado("erro")
            restrita = resultado.situacao == "restrita"
            lidas.append(linha(r, resultado, datetime.now(FUSO).isoformat()))
        return lidas

    # Uma consulta por vez em cada domínio, sem segurar conexão com o banco.
    with ThreadPoolExecutor(4) as pool:
        lotes_ordenados = sorted(lotes.items(), key=lambda x: -len(x[1]))
        return [r for lote in pool.map(consultar, lotes_ordenados) for r in lote]


def fila(db, dia, marcador):
    bloqueados = {
        urlsplit(url).netloc
        for (url,) in db.execute(
            f"SELECT DISTINCT url FROM aplicacoes WHERE situacao='restrita' AND dia_leitura={marcador}",
            (dia,),
        )
    }
    return pendentes(db, dia, marcador), bloqueados


def resumo(itens, linhas):
    return {
        "processadas": len(linhas),
        "restantes": len(itens) - len(linhas),
        **Counter(r[8] for r in linhas),
    }


def nuvem(dia, janela=145):
    from .postgres import transacao

    with transacao() as db:
        itens, bloqueados = fila(db, dia, "%s")
    linhas = coletar(itens, bloqueados, janela)
    if linhas:
        with transacao() as db:
            gravar(db, linhas, "%s")
    return resumo(itens, linhas)


def relatorio(db, dia=None, marcador="?"):
    """Uma ocorrência por portal e identificador. Manter modelos sem anúncios."""
    consulta = """SELECT fonte,codigo,modelo,situacao_uso,aplicacao,hipotese_uso
                FROM amostra_aplicacoes"""
    if dia is not None:
        consulta += f" WHERE dia={marcador}"
    consulta += " ORDER BY dia DESC,fonte,codigo,modelo,url"
    vistos = set()
    contagens = defaultdict(Counter)
    for f, c, m, s, a, h in db.execute(consulta, (dia,) if dia is not None else ()):
        if (f, c) in vistos:
            continue
        vistos.add((f, c))
        contagens[m][s] += 1
        if a or h:
            contagens[m][s, a or h] += 1
    saida = io.StringIO()
    writer = csv.writer(saida, lineterminator="\n")
    classes = [(s, c) for s in ("declarada", "indicio") for c in CLASSES]
    writer.writerow(["modelo", "anuncios", *TIPOS, *(f"{s} - {c}" for s, c in classes)])
    for m in modelos():
        totais = contagens[m]
        writer.writerow(
            [m, sum(totais[s] for s in TIPOS), *(totais[k] for k in (*TIPOS, *classes))]
        )
    return saida.getvalue()


def main():
    from .historico import conectar, exportar

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        print(nuvem(dia))
        return
    with closing(conectar()) as db:
        itens, bloqueados = fila(db, dia, "?")
        linhas = coletar(itens, bloqueados, float("inf"))
        with db:
            gravar(db, linhas)
        exportar(db)
        print(resumo(itens, linhas))


if __name__ == "__main__":
    main()
