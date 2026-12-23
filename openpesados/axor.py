"""Buscas diárias independentes do Top 20 e das redes de frotistas."""

import argparse
import os
from contextlib import closing
from datetime import datetime

from . import historico, top20
from .fontes_axor import FONTES, consultar

CHAVE = ("dia", "fonte", "registrado_em")
CAMPOS = (
    "codigo",
    "ano_informado",
    "tipo_ano",
    "km",
    "uf",
    "exibido_centavos",
    "tipo_veiculo",
    "carroceria",
    "status",
    "url",
)
TABELAS = {
    "buscas_axor": CHAVE + ("cartoes", "confirmados", "erro"),
    "ofertas_axor": CHAVE + CAMPOS,
}


def inserir(tabela, marcador):
    colunas = TABELAS[tabela]
    return f"INSERT INTO {tabela} ({','.join(colunas)}) VALUES ({','.join([marcador] * len(colunas))})"


def registrar(db, dia, b, cartoes, itens, erro, marcador="?"):
    chave = dia, b["fonte"], datetime.now(historico.FUSO).isoformat()
    escrita = db.execute(
        inserir("buscas_axor", marcador) + " ON CONFLICT DO NOTHING RETURNING fonte",
        (*chave, cartoes, len(itens), erro),
    ).fetchone()
    if escrita and itens:
        with closing(db.cursor()) as cursor:
            cursor.executemany(
                inserir("ofertas_axor", marcador),
                [(*chave, *(r[k] for k in CAMPOS)) for r in itens],
            )


def anteriores(db, dia, marcador="?"):
    return list(
        db.execute(
            f"SELECT fonte, '3344s', erro FROM buscas_axor WHERE dia={marcador} ORDER BY registrado_em",
            (dia,),
        )
    )


def coletar(dia, feitas, gravar, consultar_busca=consultar, janela=None):
    plano = [{"fonte": f, "busca": "3344s"} for f in FONTES]
    return top20.coletar(dia, feitas, gravar, consultar_busca, janela, plano=plano)


def local(db, dia, consultar_busca=consultar):
    def gravar(*args):
        with db:
            registrar(db, dia, *args)

    return coletar(dia, anteriores(db, dia), gravar, consultar_busca)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, coletar_axor

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = coletar_axor(dia, janela=None)
    else:
        with closing(historico.conectar()) as db:
            resultado = local(db, dia)
            historico.exportar(db)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
