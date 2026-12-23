"""Classificação incremental das fichas dos modelos acompanhados."""

import argparse
import csv
import io
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlsplit

from . import empresas, vinculos
from .amostragem import base_frota
from .descricoes import avaliar, ler_ficha
from .historico import FUSO
from .uso import CLASSES, VERSAO, Resultado

TABELAS = {"aplicacoes": 12, "perfis_empresas": 12, "vinculos_frota": 12}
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


def pendentes(db, dia, marcador="?", *, origem=False):
    """Deduplicar dias, sem reutilizar o código se a URL, o modelo ou o ano mudou."""
    tabela, versao, situacao, data = (
        ("vinculos_frota", vinculos.VERSAO, "tipo", "dia")
        if origem
        else ("aplicacoes", VERSAO, "situacao", "dia_leitura")
    )
    sql = f"""
        WITH fichas AS (
          SELECT fonte,codigo,modelo,url,coalesce(ano_informado,0) AS ano_chave,max(dia) AS ultima
          FROM amostra_localizada GROUP BY 1,2,3,4,5
        )
        SELECT f.fonte,f.codigo,f.modelo,f.url,f.ano_chave
        FROM fichas f WHERE NOT EXISTS (
            SELECT 1 FROM {tabela} a
            WHERE a.fonte=f.fonte AND a.codigo=f.codigo AND a.modelo=f.modelo
            AND a.url=f.url AND a.ano_chave=f.ano_chave AND a.versao>={marcador}
            AND (a.{situacao} NOT IN ('erro','restrita') OR a.{data}>={marcador})
        ) ORDER BY ultima DESC, f.fonte, f.codigo, f.url
    """
    catalogo = set(modelos())
    return [
        dict(zip(CHAVE, r, strict=True))
        for r in db.execute(sql, (versao, dia))
        if r[2] in catalogo
    ]


def inserir(tabela, marcador):
    valores = ",".join([marcador] * TABELAS[tabela])
    return f"INSERT INTO {tabela} VALUES ({valores}) ON CONFLICT DO NOTHING"


def linha(r, resultado, instante):
    return (*(r[c] for c in CHAVE), VERSAO, instante[:10], instante, *resultado)


def gravar(db, linhas, marcador="?", tabela="aplicacoes"):
    with closing(db.cursor()) as cursor:
        cursor.executemany(inserir(tabela, marcador), linhas)


def falha(codigo):
    if codigo in (401, 403, 429):
        return Resultado("restrita")
    if codigo in (404, 410):
        return Resultado("indisponivel")
    return Resultado("erro")


def coletar(itens, bloqueados, janela, ler=ler_ficha, ao_extrair=None):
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
                resultado = (
                    Resultado("restrita") if restrita else avaliar(r, ler, ao_extrair)
                )
            except HTTPError as exc:
                resultado = falha(exc.code)
            except PermissionError:
                resultado = Resultado("restrita")
            except (OSError, HTTPException):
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
            f"""SELECT DISTINCT url FROM aplicacoes WHERE situacao='restrita' AND dia_leitura={marcador}
                UNION SELECT url FROM vinculos_frota WHERE tipo='restrita' AND dia={marcador}""",
            (dia, dia),
        )
    }
    return pendentes(db, dia, marcador), bloqueados


def resumo(itens, linhas):
    return {
        "processadas": len(linhas),
        "restantes": len(itens) - len(linhas),
        **Counter(r[8] for r in linhas),
    }


def empresas_pendentes(db, dia, marcador):
    feitas = {
        r[0]
        for r in db.execute(
            f"SELECT empresa_ref FROM perfis_empresas WHERE dia={marcador}", (dia,)
        )
    }
    return [chave for chave in empresas.FONTES if chave not in feitas]


def atualizar_empresas(dia):
    from .postgres import transacao

    with transacao() as db:
        chaves = empresas_pendentes(db, dia, "%s")
    perfis = empresas.atualizar(dia, chaves, janela=130)
    if perfis:
        with transacao() as db:
            gravar(db, perfis, "%s", "perfis_empresas")
    return {p[1]: p[4] for p in perfis}


def chave(r):
    return tuple(r[c] for c in CHAVE)


def filas(db, dia, marcador):
    aplicacoes, bloqueios = fila(db, dia, marcador)
    origens = pendentes(db, dia, marcador, origem=True)
    return aplicacoes, origens, bloqueios


def processar(aplicacoes, origens, bloqueios, janela, ler=ler_ficha):
    """Reutilizar a mesma resposta de rede para uso e vínculo empresarial."""
    usos = {chave(r): r for r in aplicacoes}
    fila_origem = {chave(r): r for r in origens}
    itens = list((usos | fila_origem).values())
    encontrados = {}

    def analisar(r, pagina, descricao):
        k = chave(r)
        if k in fila_origem:
            try:
                encontrados[k] = vinculos.analisar(r, pagina, descricao)
            except (ValueError, KeyError, TypeError, AttributeError):
                encontrados[k] = vinculos.Vinculo("divergente")

    resultados = coletar(itens, bloqueios, janela, ler, analisar)
    linhas = []
    vinc = []
    for linha_uso in resultados:
        k = linha_uso[: len(CHAVE)]
        if k in usos:
            linhas.append(linha_uso)
        if k in fila_origem:
            origem = encontrados.get(k) or vinculos.Vinculo(linha_uso[8])
            vinc.append((*k, vinculos.VERSAO, *linha_uso[6:8], *origem))
    return linhas, vinc, resumo(itens, resultados)


def nuvem(dia, janela=145):
    from .postgres import transacao

    with transacao() as db:
        dados = filas(db, dia, "%s")
    linhas, vinc, totais = processar(*dados, janela)
    if linhas or vinc:
        with transacao() as db:
            gravar(db, linhas, "%s")
            gravar(db, vinc, "%s", "vinculos_frota")
    return totais


def relatorio(db, dia=None, marcador="?"):
    """Uma ocorrência por portal e identificador. Manter modelos sem anúncios."""
    consulta = """SELECT fonte,codigo,modelo,situacao_uso,aplicacao,hipotese_uso,
                vinculo,desmobilizacao,cnae,contexto_operacional
                FROM amostra_vinculos"""
    if dia is not None:
        consulta += f" WHERE dia={marcador}"
    consulta += " ORDER BY dia DESC,fonte,codigo,modelo,url"
    vistos = set()
    contagens = defaultdict(Counter)
    for f, c, m, s, a, h, vinculo, baixa, cnae, contexto in db.execute(
        consulta, (dia,) if dia is not None else ()
    ):
        if (f, c) in vistos:
            continue
        vistos.add((f, c))
        contagens[m][s] += 1
        contagens[m]["proprietario_citado"] += vinculo in ("original", "anterior")
        contagens[m]["frota_nomeada"] += vinculo in (
            "frota",
            "anterior",
            "original",
            "institucional",
        )
        contagens[m]["so_canal"] += vinculo == "canal"
        contagens[m]["desmobilizacao"] += baixa
        contagens[m]["cnae_referencia"] += bool(cnae)
        contagens[m]["contexto_operacional"] += bool(contexto)
        contagens[m]["vinculo_pendente"] += vinculo == "pendente"
        if a or h:
            contagens[m][s, a or h] += 1
    saida = io.StringIO()
    writer = csv.writer(saida, lineterminator="\n")
    vinculos_resumo = (
        "proprietario_citado",
        "frota_nomeada",
        "so_canal",
        "desmobilizacao",
        "cnae_referencia",
        "contexto_operacional",
        "vinculo_pendente",
    )
    classes = [(s, c) for s in ("declarada", "indicio") for c in CLASSES]
    writer.writerow(
        [
            "modelo",
            "anuncios",
            *TIPOS,
            *(f"{s} - {c}" for s, c in classes),
            *vinculos_resumo,
        ]
    )
    for m in modelos():
        totais = contagens[m]
        writer.writerow(
            [
                m,
                sum(totais[s] for s in TIPOS),
                *(totais[k] for k in (*TIPOS, *classes, *vinculos_resumo)),
            ]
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
        print(atualizar_empresas(dia))
        print(nuvem(dia))
        return
    with closing(conectar()) as db:
        perfis = empresas.atualizar(dia, empresas_pendentes(db, dia, "?"))
        linhas, vinc, totais = processar(*filas(db, dia, "?"), float("inf"))
        with db:
            gravar(db, perfis, tabela="perfis_empresas")
            gravar(db, linhas)
            gravar(db, vinc, tabela="vinculos_frota")
        exportar(db)
        print(totais)


if __name__ == "__main__":
    main()
