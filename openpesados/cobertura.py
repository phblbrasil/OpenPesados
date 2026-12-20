"""Gerar somente contagens agregadas para o repositório público."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .analise import REGIOES, localidade
from .anuncios import FONTES
from .fontes import salvar
from .historico import BANCO
from .ranking import ranking
from .vitrines import buscas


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


def top20(db):
    """Inclui zeros após uma busca concluída, com lacunas onde a busca falta."""
    previstas = {}
    for b in buscas():
        previstas.setdefault(b["modelo"], set()).add((b["fonte"], b["busca"]))
    resultado = []
    for (dia,) in db.execute("SELECT DISTINCT dia FROM buscas_top20 ORDER BY dia"):
        feitas = set(
            db.execute(
                "SELECT fonte, busca FROM buscas_top20 WHERE dia=? AND erro IS NULL",
                (dia,),
            )
        )
        for r in ranking():
            modelo = r["modelo"]
            filtros = previstas.get(modelo, set())
            pendentes = len(filtros - feitas)
            n, fontes, valores, candidatos, cavalos, rigidos, revisao, ausentes = (
                db.execute(
                    """SELECT count(*), count(DISTINCT fonte), count(valor_exibido_brl), count(preco_anunciado_brl),
                   count(*) FILTER (WHERE tipo_veiculo='Cavalo mecânico'),
                   count(*) FILTER (WHERE tipo_veiculo='Caminhão rígido'),
                   count(*) FILTER (WHERE tipo_veiculo='Em revisão'),
                   count(*) FILTER (WHERE tipo_veiculo='Não informado')
                   FROM amostra WHERE dia=? AND modelo=?""",
                    (dia, modelo),
                ).fetchone()
            )
            medido = n or bool(filtros & feitas)
            resultado.append(
                {
                    "dia": dia,
                    "segmento": r["segmento"],
                    "modelo": modelo,
                    "recorte": "ampliado" if filtros else "piloto",
                    "buscas_pendentes_ampliacao": pendentes if filtros else None,
                    "fontes_com_anuncio": fontes if medido else None,
                    "anuncios": n if medido else None,
                    "com_valor_exibido": valores if medido else None,
                    "candidatos_piloto": candidatos if not filtros and medido else None,
                    "cavalo_mecanico": cavalos if medido else None,
                    "caminhao_rigido": rigidos if medido else None,
                    "tipo_em_revisao": revisao if medido else None,
                    "tipo_nao_informado": ausentes if medido else None,
                }
            )
    return resultado


def categorias(db):
    cursor = db.execute("""
        SELECT dia, segmento, tipo_veiculo, count(DISTINCT modelo) AS modelos,
               count(*) AS anuncios, count(valor_exibido_brl) AS com_valor_exibido,
               count(preco_anunciado_brl) AS candidatos_piloto
        FROM amostra WHERE dia IN (SELECT dia FROM buscas_top20)
        GROUP BY dia, segmento, tipo_veiculo ORDER BY dia, segmento, tipo_veiculo
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


if __name__ == "__main__":
    with closing(sqlite3.connect(f"file:{BANCO}?mode=ro", uri=True)) as db:
        salvar(Path("dados/cobertura_ofertas.csv"), agregar(db))
        salvar(Path("dados/cobertura_uf.csv"), regional(db))
        if linhas := top20(db):
            salvar(Path("dados/cobertura_top20.csv"), linhas)
        if linhas := categorias(db):
            salvar(Path("dados/categorias.csv"), linhas)
