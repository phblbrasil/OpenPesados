"""Busca incremental limitada pela distribuição da frota de cada modelo."""

import argparse
import os
from collections import Counter
from contextlib import closing
from datetime import datetime
from math import ceil
from threading import Lock

from . import historico, top20
from .amostragem import cruzar, linhas_dia
from .buscas_regionais import consultar, plano, rede
from .ranking import ranking

CAMPOS = top20.CAMPOS + ("modelo", "segmento", "tipo_ano")
TRIAGEM = ("codigo", "modelo", "tracao", "municipio", "motivo", "url")
SCANIA = (
    "codigo",
    "modelo",
    "tracao",
    "ano_informado",
    "tipo_ano",
    "km",
    "situacao_km",
    "exibido_centavos",
    "uf",
    "criterio_uf",
    "url",
)
TABELAS = {
    "buscas_regionais": top20.CHAVE + ("cartoes", "novas", "erro"),
    "ofertas_regionais": top20.CHAVE + CAMPOS,
    "triagem_carajas": top20.CHAVE + TRIAGEM,
    "triagem_setorial": top20.CHAVE + ("codigo", "modelo", "motivo", "url"),
    "scania_regionais": top20.CHAVE + SCANIA,
    "monitor_frotas": top20.CHAVE
    + ("codigo", "modelo", "sinal", "ano", "km", "exibido_centavos", "url"),
    "triagem_direta": top20.CHAVE
    + (
        "codigo",
        "modelo",
        "situacao",
        "banco",
        "ano_cartao",
        "ano_informado",
        "km",
        "exibido_centavos",
        "url",
    ),
}


def inserir(tabela, marcador):
    colunas = TABELAS[tabela]
    return f"INSERT INTO {tabela} ({','.join(colunas)}) VALUES ({','.join([marcador] * len(colunas))})"


def registrar(db, dia, b, cartoes, itens, erro, marcador="?", *, triagem=()):
    chave = dia, b["fonte"], b["busca"], datetime.now(historico.FUSO).isoformat()
    escrita = db.execute(
        inserir("buscas_regionais", marcador)
        + " ON CONFLICT DO NOTHING RETURNING busca",
        (*chave, cartoes, len(itens), erro),
    ).fetchone()
    if escrita and itens:
        with closing(db.cursor()) as cursor:
            cursor.executemany(
                inserir("ofertas_regionais", marcador),
                [(*chave, *(r[k] for k in CAMPOS)) for r in itens],
            )
    if escrita and triagem:
        with closing(db.cursor()) as cursor:
            cursor.executemany(
                inserir("triagem_carajas", marcador),
                [(*chave, *(r[k] for k in TRIAGEM)) for r in triagem],
            )
    return chave if escrita else None


def anteriores(db, dia, marcador="?"):
    return list(
        db.execute(
            f"SELECT fonte,busca,erro FROM buscas_regionais WHERE dia={marcador} ORDER BY registrado_em",
            (dia,),
        )
    )


def assinatura(r):
    # Evita republicações prováveis, sem equiparar veículos apenas pelo preço.
    return r["modelo"], r["ano_informado"], r["km"]


def coletar(dia, feitas, ofertas, gravar, consultar_busca=consultar, janela=None):
    # Retomar com o mesmo denominador. As inclusões regionais já feitas consomem a cota.
    normais = [r for r in ofertas if r["origem"] != "regional"]
    if not normais:
        return {}
    tabela = cruzar(normais, dia)
    vagas = Counter(
        {
            (r["modelo"], r["uf"]): ceil(r["prioridade"])
            for r in tabela
            if r["uf"] and r["prioridade"]
        }
    )
    segmentos = {r["modelo"]: r["segmento"] for r in ranking()}
    vistos = {(rede(r["fonte"], r["url"]), r["codigo"]) for r in ofertas}
    chaves = {assinatura(r) for r in ofertas if (r["km"] or 0) >= 10000}
    for r in ofertas:
        if r["origem"] == "regional":
            vagas[r["modelo"], r["uf"]] -= 1
    filtros = [dict(b, filtro=b["busca"], busca=b["chave"]) for b in plano(tabela)]
    trava = Lock()

    def buscar(b, ler):
        with trava:
            anteriores = vistos.copy()
        n, itens = consultar_busca(dict(b, busca=b["filtro"]), ler, anteriores)
        aceitas = []
        with trava:
            for r in itens:
                chave = b["fonte"], r["codigo"]
                alvo = r["modelo"], r["uf"]
                if (
                    chave in vistos
                    or vagas[alvo] <= 0
                    or (r["km"] or 0) >= 10000
                    and assinatura(r) in chaves
                ):
                    continue
                vistos.add(chave)
                chaves.add(assinatura(r))
                vagas[alvo] -= 1
                aceitas.append(dict(r, segmento=segmentos.get(r["modelo"], "Pesado")))
        return n, aceitas

    return top20.coletar(dia, feitas, gravar, buscar, janela, plano=filtros)


def local(db, dia, consultar_busca=consultar):
    def gravar(*args):
        with db:
            registrar(db, dia, *args)

    return coletar(
        dia, anteriores(db, dia), list(linhas_dia(db, dia)), gravar, consultar_busca
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, coletar_regional

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = coletar_regional(dia, janela=None)
    else:
        with closing(historico.conectar()) as db:
            resultado = local(db, dia)
            historico.exportar(db)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
