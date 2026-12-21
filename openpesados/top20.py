"""Amostragem diária por portal e filtro de modelo, com retomada de buscas."""

import argparse
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from time import monotonic

from . import historico
from .estoques import sessao
from .vitrines import buscas, consultar

CHAVE = ("dia", "fonte", "busca", "registrado_em")
CAMPOS = (
    "codigo",
    "uf",
    "tipo_veiculo",
    "carroceria",
    "tracao",
    "ano_informado",
    "km",
    "exibido_centavos",
    "url",
)
TABELAS = {
    "buscas_top20": CHAVE + ("modelo", "segmento", "cartoes", "aceitos", "erro"),
    "ofertas_top20": CHAVE + CAMPOS,
}


def inserir(tabela, marcador):
    colunas = TABELAS[tabela]
    return f"INSERT INTO {tabela} ({','.join(colunas)}) VALUES ({','.join([marcador] * len(colunas))})"


def registrar(db, dia, b, cartoes, itens, erro=None, marcador="?"):
    momento = datetime.now(historico.FUSO).isoformat()
    chave = (dia, b["fonte"], b["busca"], momento)
    linha = (*chave, b["modelo"], b["segmento"], cartoes, len(itens), erro)
    gravada = db.execute(
        inserir("buscas_top20", marcador) + " ON CONFLICT DO NOTHING RETURNING busca",
        linha,
    ).fetchone()
    if gravada and itens:
        with closing(db.cursor()) as cursor:
            cursor.executemany(
                inserir("ofertas_top20", marcador),
                [(*chave, *(r[k] for k in CAMPOS)) for r in itens],
            )


def historico_buscas(db, dia, marcador="?"):
    return list(
        db.execute(
            f"SELECT fonte, busca, erro FROM buscas_top20 WHERE dia={marcador} ORDER BY registrado_em",
            (dia,),
        )
    )


class FimDaJanela(Exception):
    pass


def coletar(
    dia, anteriores, gravar, consultar_busca=consultar, janela=None, *, plano=None
):
    inicio = monotonic()
    estado = {(f, b): erro for f, b, erro in anteriores}
    lotes = defaultdict(list)
    for b in buscas() if plano is None else plano:
        chave = (b["fonte"], b["busca"])
        if chave not in estado or estado[chave]:
            lotes[chave[0]].append(b)

    def portal(filtros):
        resultado = {}
        baixar = sessao()

        def ler(url):
            if janela and monotonic() - inicio > janela + 35:
                raise FimDaJanela
            return baixar(url)

        # Uma busca indisponível não toma o lugar das que ainda faltam.
        filtros.sort(key=lambda b: (b["fonte"], b["busca"]) in estado)
        for b in filtros:
            chave = b["fonte"] + "/" + b["busca"]
            if janela and monotonic() - inicio >= janela:
                resultado[chave] = "pendente"
                break
            try:
                cartoes, itens = consultar_busca(b, ler)
            except FimDaJanela:
                resultado[chave] = "pendente"
                break
            except Exception as exc:  # noqa: BLE001 — cada filtro tem sua própria auditoria
                gravar(b, 0, [], type(exc).__name__)
                resultado[chave] = "erro"
                if isinstance(exc, PermissionError) or getattr(exc, "code", 0) in (
                    403,
                    429,
                ):
                    break
            else:
                gravar(b, cartoes, itens, None)
                resultado[chave] = len(itens)
        return resultado

    if janela:
        # Em produção, um leitor por domínio. Cada gravação usa sua própria transação.
        with ThreadPoolExecutor(max_workers=2) as pool:
            return {
                k: v
                for lote in pool.map(portal, lotes.values())
                for k, v in lote.items()
            }
    return {k: v for filtros in lotes.values() for k, v in portal(filtros).items()}


def local(db, dia, consultar_busca=consultar):
    def gravar(*args):
        with db:
            registrar(db, dia, *args)

    return coletar(dia, historico_buscas(db, dia), gravar, consultar_busca)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, coletar_top20

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = coletar_top20(dia, janela=None)
    else:
        with closing(historico.conectar()) as db:
            resultado = local(db, dia)
            historico.exportar(db)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
