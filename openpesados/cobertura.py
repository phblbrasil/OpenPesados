"""Gerar somente contagens agregadas para o repositório público."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from .analise import REGIOES, localidade
from .anuncios import FONTES
from .fontes import salvar
from .historico import BANCO
from .ranking import ranking
from .vitrines import buscas

DIAS_AMOSTRA = """
    SELECT dia FROM buscas_top20
    UNION SELECT dia FROM visitas_frotistas WHERE erro IS NULL
"""


def frotistas(db):
    """O recorte do Top 20 é subconjunto do estoque, inclusive nos alertas."""
    cursor = db.execute("""
        SELECT dia, fonte, categoria, count(*) AS anuncios,
               count(exibido_centavos) AS com_valor_exibido,
               count(DISTINCT nullif(uf, '')) AS ufs, sum(uf='') AS sem_uf,
               sum(status='preco_divergente') AS precos_divergentes,
               count(modelo) AS no_top20,
               count(modelo) FILTER (WHERE status NOT IN ('exploratorio','sem_preco')) AS revisar_top20
        FROM estoque_frotistas
        GROUP BY dia, fonte, categoria ORDER BY dia, fonte, categoria
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


def modelos_frotistas(db):
    cursor = db.execute("""
        SELECT dia, fonte, segmento, modelo, tipo_veiculo, tracao, count(*) AS anuncios,
               sum(status='exploratorio') AS exploratorios, sum(status='sem_preco') AS sem_preco,
               sum(status NOT IN ('exploratorio','sem_preco')) AS revisar
        FROM amostra WHERE origem='frotista'
        GROUP BY dia, fonte, segmento, modelo, tipo_veiculo, tracao
        ORDER BY dia, fonte, segmento, modelo, tipo_veiculo, tracao
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


def complementares(db):
    """Conferências concluídas por modelo, inclusive divergências. Sem preços."""
    cursor = db.execute("""
        SELECT dia,fonte,modelo,tracao,resultado,count(*) AS fichas,
               sum(status='exploratorio') AS exploratorios,
               sum(status='km_atipico') AS km_atipico,
               sum(status='possivel_duplicata') AS possivel_duplicata,
               sum(status='tipo_nao_confirmado') AS tipo_nao_confirmado,
               count(DISTINCT nullif(uf,'')) AS ufs
        FROM complementares
        GROUP BY dia,fonte,modelo,tracao,resultado
        ORDER BY dia,fonte,modelo,tracao,resultado
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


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
    for (dia,) in db.execute(DIAS_AMOSTRA + " ORDER BY dia"):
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
    cursor = db.execute(f"""
        SELECT dia, segmento, tipo_veiculo, count(DISTINCT modelo) AS modelos,
               count(*) AS anuncios, count(valor_exibido_brl) AS com_valor_exibido,
               count(preco_anunciado_brl) AS candidatos_piloto
        FROM amostra WHERE dia IN ({DIAS_AMOSTRA})
        GROUP BY dia, segmento, tipo_veiculo ORDER BY dia, segmento, tipo_veiculo
    """)
    campos = [c[0] for c in cursor.description]
    return [dict(zip(campos, linha, strict=True)) for linha in cursor]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--frotistas",
        action="store_true",
        help="Gerar apenas as contagens dos frotistas",
    )
    args = parser.parse_args()
    with closing(sqlite3.connect(f"file:{BANCO}?mode=ro", uri=True)) as db:
        if linhas := frotistas(db):
            salvar(Path("dados/cobertura_frotistas.csv"), linhas)
        if linhas := modelos_frotistas(db):
            salvar(Path("dados/modelos_frotistas.csv"), linhas)
        if linhas := complementares(db):
            salvar(Path("dados/cobertura_complementares.csv"), linhas)
        if args.frotistas:
            raise SystemExit(0)
        if linhas := agregar(db):
            salvar(Path("dados/cobertura_ofertas.csv"), linhas)
        if linhas := regional(db):
            salvar(Path("dados/cobertura_uf.csv"), linhas)
        if linhas := top20(db):
            salvar(Path("dados/cobertura_top20.csv"), linhas)
        if linhas := categorias(db):
            salvar(Path("dados/categorias.csv"), linhas)
