"""Gerar somente contagens agregadas para o repositório público."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .analise import REGIOES, localidade
from .anuncios import FONTES
from .fontes import salvar
from .historico import BANCO


def agregar(db):
    """Cada linha da visão de cobertura já é única por dia, fonte, modelo e tração."""
    db.create_function("canal_fonte", 1, lambda fonte: FONTES[fonte].canal)
    cursor = db.execute("""
        SELECT dia, canal_fonte(fonte) AS canal, modelo, tracao,
               count(*) AS fontes, sum(anuncios) AS anuncios,
               sum(candidatos) AS candidatos, sum(sem_preco) AS sem_preco,
               sum(revisao) AS revisao
        FROM cobertura
        GROUP BY dia, canal, modelo, tracao
        ORDER BY dia, canal, modelo, tracao
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


def regional(db):
    db.create_function("uf_anuncio", 2, lambda f, u: localidade({"fonte": f, "url": u}))
    cursor = db.execute("""
        SELECT dia, uf_anuncio(fonte,url) AS uf, count(*), count(preco_anunciado_brl)
        FROM historico GROUP BY dia, uf ORDER BY dia, uf
    """)
    return [
        {
            "dia": dia,
            "regiao": REGIOES.get(uf, "Não informada"),
            "uf": uf,
            "anuncios": n,
            "candidatos": c,
        }
        for dia, uf, n, c in cursor
    ]


if __name__ == "__main__":
    with closing(sqlite3.connect(f"file:{BANCO}?mode=ro", uri=True)) as db:
        salvar(Path("dados/cobertura_ofertas.csv"), agregar(db))
        salvar(Path("dados/cobertura_uf.csv"), regional(db))
