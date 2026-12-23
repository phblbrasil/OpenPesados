"""IPRF experimental. O índice mensal usa somente edições disponíveis até a competência."""

import gzip
import json
from collections import defaultdict
from typing import NamedTuple

from . import renavam, renovacao

VERSAO = 1


class Registro(NamedTuple):
    codigo: str
    i: int
    frota: int
    validos: int
    anos_limitados: int
    cinco: int
    quatro: int
    dois_ou_menos: int
    um_ou_menos: int
    janelas: int
    coincidencias: int
    exposicao: int
    pontos: float | None


def componentes(k, anos, cinco, coincidencias, exposicao):
    # Penalizar bases pequenas. Sem exposição não há bônus de histórico.
    return (
        55 * anos / (10 * (k + 10)),
        25 * cinco / (cinco + 25),
        20 * coincidencias / (coincidencias + 0.1 * exposicao + 1),
    )


def calcular(matriz, perfis, coortes, anterior, ano_passado):
    """Usar as mesmas safras nos dois extremos de cada janela de 12 meses."""
    fluxo = defaultdict(lambda: [0, 0])
    for chave, antes in ano_passado.items():
        c, i = chave
        if not i or c not in matriz or not antes.quatro:
            continue
        # Ausência de modelo em município coberto é estoque zero.
        k, _, cinco, _ = perfis.get(chave, (0,) * 4)
        if matriz[c][i] and not k:
            continue
        jovens = coortes.get(chave, (0,) * 4)[2]
        par = max(0, min(antes.quatro - cinco, jovens - antes.um_ou_menos))
        for destino in (chave, (c, 0)):
            fluxo[destino][0] += par
            fluxo[destino][1] += antes.quatro
    saida = []
    for chave in sorted(perfis.keys() | fluxo.keys() | anterior.keys()):
        c, i = chave
        if c not in matriz:
            continue
        n = matriz[c][i]
        k, _, cinco, _ = perfis.get(chave, (0,) * 4)
        anos, quatro, dois, um = coortes.get(chave, (0,) * 4)
        par, base = fluxo.get(chave, (0, 0))
        janelas = int(base > 0)
        if ant := anterior.get(chave):
            janelas += ant.janelas
            par += ant.coincidencias
            base += ant.exposicao
        if not n and not base:
            continue
        nota = round(sum(componentes(k, anos, cinco, par, base)), 2) if k else None
        saida.append(
            Registro(
                c, i, n, k, anos, cinco, quatro, dois, um, janelas, par, base, nota
            )
        )
    return saida


def ler(bloco):
    return {(r[0], r[1]): Registro(*r) for r in json.loads(gzip.decompress(bloco))}


def carregar(db, mes):
    row = db.execute(
        """SELECT i.conteudo FROM iprf_mensal i JOIN renavam_edicoes e USING(mes,sha256)
        WHERE i.versao=%s AND i.mes=%s""",
        (VERSAO, mes),
    ).fetchone()
    if not row:
        raise ValueError("IPRF ainda não calculado para " + mes)
    return ler(row[0])


def faltantes(db):
    linhas = db.execute(
        """SELECT e.mes,e.sha256,e.crc_fonte,i.sha256
        FROM renavam_edicoes e LEFT JOIN iprf_mensal i ON i.mes=e.mes AND i.versao=%s
        ORDER BY e.mes""",
        (VERSAO,),
    ).fetchall()
    if not linhas or [r[0] for r in linhas] != list(renavam.sequencia(linhas[-1][0])):
        raise ValueError("Histórico mensal incompleto")
    faltas = []
    vistos = set()
    repetidas = set()
    for j, (mes, sha, crc, feito) in enumerate(linhas):
        if crc in vistos:
            repetidas.add(mes)
        vistos.add(crc)
        if feito:
            if feito != sha or faltas:
                raise ValueError("Revisar sequência e versão do IPRF")
            continue
        ant = linhas[j - 1][0] if j else None
        ref = linhas[j - 12][0] if j >= 12 else None
        if mes in repetidas or ref in repetidas:
            ref = None
        faltas.append((mes, ant, ref, mes in repetidas))
    return faltas


def publicar(db, mes, ant, ref, repetida):
    from . import lacunas

    modelos, matriz, detalhe, sha = db.execute(
        "SELECT modelos,matriz,detalhe,sha256 FROM renavam_edicoes WHERE mes=%s", (mes,)
    ).fetchone()
    if modelos != sorted({m for m, _ in renavam.catalogo().values()}):
        raise ValueError("Modelos incompatíveis")
    atual = lacunas.matriz(mes, matriz, modelos)
    coortes = {}
    perfis = renovacao.perfis(mes, modelos, detalhe, atual, coortes=coortes)
    registros = calcular(
        atual,
        perfis,
        coortes,
        carregar(db, ant) if ant else {},
        carregar(db, ref) if ref else {},
    )
    db.execute(
        """INSERT INTO iprf_mensal(versao,mes,sha256,repetida,conteudo)
            VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (VERSAO, mes, sha, repetida, lacunas.compactar(registros)),
    )
    return len(registros)


def atualizar(limite=None):
    from .postgres import transacao

    with transacao() as db:
        pendentes = faltantes(db)
    novas = 0
    for item in pendentes[:limite]:
        with transacao() as db:
            n = publicar(db, *item)
        print("IPRF", item[0], n, flush=True)
        novas += 1
    return {"processadas": novas, "pendentes": len(pendentes) - novas}


def nuvem(dia):
    from . import iprf_v2, iprf_v3, taxas, validacao

    resultado = atualizar(3)
    resultado["validacao"] = validacao.atualizar(3)
    resultado["iprf_v2"] = iprf_v2.atualizar(3)
    resultado["taxas"] = taxas.atualizar(3)
    resultado["iprf_v3"] = iprf_v3.atualizar(3)
    return resultado


def exportar(destino):
    """Exportar em fluxo para não carregar a série inteira na memória."""
    import csv

    from .postgres import transacao

    destino.parent.mkdir(exist_ok=True, parents=True)
    with transacao() as db:
        edicoes = db.execute(
            """SELECT mes,modelos,repetida FROM iprf_mensal JOIN renavam_edicoes
            USING(mes,sha256) WHERE versao=%s ORDER BY mes""",
            (VERSAO,),
        ).fetchall()
    temp = destino.with_suffix(".tmp")
    with gzip.open(temp, "wt", encoding="utf-8", compresslevel=5) as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(
            [
                "mes",
                "repetida",
                "codigo_ibge",
                "modelo",
                "iprf",
                "frota",
                "com_ano",
                "anos_limitados",
                "cinco_ou_mais",
                "janelas",
                "coincidencias",
                "exposicao",
            ]
        )
        for mes, modelos, repetida in edicoes:
            with transacao() as db:
                dados = carregar(db, mes)
            for r in dados.values():
                if r.i and r.frota:
                    w.writerow(
                        [
                            mes,
                            int(repetida),
                            r.codigo,
                            modelos[r.i - 1],
                            r.pontos,
                            r.frota,
                            r.validos,
                            r.anos_limitados,
                            r.cinco,
                            r.janelas,
                            r.coincidencias,
                            r.exposicao,
                        ]
                    )
    temp.replace(destino)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--exportar", action="store_true")
    args = parser.parse_args()
    from dotenv import load_dotenv

    load_dotenv(renavam.RAIZ / ".env.local", interpolate=False)
    print(atualizar())
    if args.exportar:
        exportar(renavam.RAIZ / ".local" / "iprf" / "historico.csv.gz")
