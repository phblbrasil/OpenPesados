"""Avaliação mensal com escores congelados em dezembro de 2024."""

import csv
import gzip
import io
import json
from collections import Counter, defaultdict

from . import iprf, lacunas
from . import validacao as v
from .postgres import transacao

VERSAO = 1
CAMPOS = [
    "log_frota",
    "log_antigos",
    "idade",
    "fracao_recentes",
    "fluxo",
    "tem_historico",
]
METODOS = [
    "Tamanho da frota",
    "IPRF v1",
    "Logística sem perfil",
    "IPRF v2 · Logística",
    "Floresta aleatória",
    "Gradient boosting",
]
TODOS = "Todos os perfis"


def abrir(blob):
    return json.loads(gzip.decompress(blob))


def publicar(dados):
    if dados["corte"] != v.CORTE or dados["versao"] != VERSAO:
        raise ValueError("Treino incompatível")
    params = {k: val for k, val in dados.items() if k != "locais"}
    scores = {"locais": dados["locais"]}
    for t in v.TESTES:
        params[t] = dict(dados[t])
        scores[t] = params[t].pop("scores")
    with transacao(True) as db:
        db.execute(
            """INSERT INTO treino_iprf_v2 VALUES(%s,%s,%s)
                    ON CONFLICT DO NOTHING""",
            (VERSAO, lacunas.compactar(params), lacunas.compactar(scores)),
        )
        a, b = db.execute(
            "SELECT parametros,escores FROM treino_iprf_v2 WHERE versao=%s", (VERSAO,)
        ).fetchone()
        if abrir(a) != params or abrir(b) != scores:
            raise ValueError("Já existe outro treino. Atualize a versão.")


def avaliar(grupos, metodos=METODOS):
    # A posição zero é a média com peso igual por modelo avaliável.
    total = [0, 0, 0, []]
    linhas = [total]
    acumuladas = [Counter() for _ in metodos]
    for amostra in grupos:
        n = len(amostra)
        p = sum(r[-1] for r in amostra)
        ok = min(p, n - p) >= v.MINIMO
        medidas = []
        linhas.append([n, p, int(ok), medidas])
        total[0] += n
        total[1] += p
        if not ok:
            continue
        total[2] += 1
        for j in range(len(metodos)):
            a, inf = v.auc(amostra, j + 1)
            if j == 0:
                ref, base = a, inf
            dif = {c: w - base[c] for c, w in inf.items()}
            acumuladas[j].update(dif)
            delta = a - ref
            medidas.append([a, v.topo(amostra, j + 1), delta, *v.faixa(delta, dif)])
    k = total[2]
    if k:
        for j, inf in enumerate(acumuladas):
            a, top, delta = [
                sum(r[3][j][i] for r in linhas[1:] if r[2]) / k for i in range(3)
            ]
            total[3].append(
                [a, top, delta, *v.faixa(delta, {c: w / k for c, w in inf.items()})]
            )
    for fila in linhas:
        fila[3] = [
            [round(n, 6) if n is not None else None for n in medidas]
            for medidas in fila[3]
        ]
    return linhas


def agrupar(pares, teste, scores, qtd):
    por_chave = {
        (c, i): (s, x)
        for (c, i, s), x in zip(scores["locais"], scores[teste], strict=True)
    }
    if len(por_chave) != len(pares) or len(por_chave) != len(scores["locais"]):
        raise ValueError("Cobertura divergente")
    grupos = defaultdict(lambda: [[] for _ in range(qtd)])
    for r in pares:
        setor, x = por_chave[r.codigo, r.modelo]
        y = getattr(r, teste)
        for perfil in (TODOS, setor):
            amostra = grupos[perfil][r.modelo - 1]
            if y is not None:
                amostra.append((r.codigo, r.frota, r.pontos, *x, int(y > 0)))
    return {s: avaliar(g) for s, g in grupos.items()}


def atualizar(limite=None):
    with transacao() as db:
        meses = [
            m
            for (m,) in db.execute(
                """SELECT v.mes FROM validacao_iprf v
           LEFT JOIN teste_iprf_v2 t ON (t.iprf,t.teste,t.mes,t.versao)=(v.iprf,v.versao,v.mes,%s)
           WHERE v.iprf=%s AND v.versao=%s AND t.mes IS NULL ORDER BY v.mes""",
                (VERSAO, iprf.VERSAO, v.VERSAO),
            )
        ]
        if not meses:
            return {"novas": 0, "pendentes": 0}
        linha = db.execute(
            "SELECT parametros,escores FROM treino_iprf_v2 WHERE versao=%s", (VERSAO,)
        ).fetchone()
        if not linha:
            raise ValueError("Publique o treino do IPRF v2")
        params, scores = map(abrir, linha)
    novas = 0
    for mes in meses[:limite]:
        with transacao() as db:
            d, pares = v.ler(db, mes)
            if (
                d["catalogo"] != params["modelos"]
                or d["corte"] != params["corte"]
                or mes <= d["corte"]
            ):
                raise ValueError("Validação incompatível")
            saida = {t: agrupar(pares, t, scores, len(d["catalogo"])) for t in v.TESTES}
            novas += db.execute(
                """INSERT INTO teste_iprf_v2 VALUES(%s,%s,%s,%s,%s)
              ON CONFLICT DO NOTHING""",
                (VERSAO, iprf.VERSAO, v.VERSAO, mes, lacunas.compactar(saida)),
            ).rowcount
        print("IPRF v2", mes, flush=True)
    return {"novas": novas, "pendentes": len(meses) - novas}


def painel(db, *, locais=False):
    r = db.execute(
        "SELECT parametros FROM treino_iprf_v2 WHERE versao=%s", (VERSAO,)
    ).fetchone()
    if not r:
        return None
    d = abrir(r[0])
    if locais:
        pacote = abrir(
            db.execute(
                "SELECT escores FROM treino_iprf_v2 WHERE versao=%s", (VERSAO,)
            ).fetchone()[0]
        )
        d["municipios"] = {
            f"{c}|{i}": [s, *[round(pacote[t][j][1] * 100, 3) for t in v.TESTES]]
            for j, (c, i, s) in enumerate(pacote["locais"])
        }
    d.update(metodos=METODOS, campos=CAMPOS, todos=TODOS)
    d["meses"] = {
        m: abrir(b)
        for m, b in db.execute(
            """SELECT mes,resumo FROM teste_iprf_v2
        WHERE versao=%s AND iprf=%s AND teste=%s ORDER BY mes""",
            (VERSAO, iprf.VERSAO, v.VERSAO),
        )
    }
    return d


def relatorio(d, pesos=False):
    saida = io.StringIO()
    w = csv.writer(saida, lineterminator="\n")
    modelos = ["Média por modelo", *d["modelos"]]
    if pesos:
        w.writerow(
            [
                "teste",
                "modelo",
                "perfil",
                "n_treino",
                "positivos",
                "efeitos",
                "intercepto",
                *CAMPOS,
                *["media_" + c for c in CAMPOS],
                *["escala_" + c for c in CAMPOS],
            ]
        )
        for t in v.TESTES:
            for i, *campos in d[t]["pesos"]:
                w.writerow([t, modelos[i], *campos, *d[t]["media"], *d[t]["escala"]])
    else:
        w.writerow(
            [
                "corte",
                "fim",
                "teste",
                "perfil",
                "modelo",
                "n",
                "sinais",
                "modelos_avaliaveis",
                "metodo",
                "auc",
                "top10",
                "delta_frota",
                "ic_inf",
                "ic_sup",
            ]
        )
        for m, dados in d["meses"].items():
            for t, grupos in dados.items():
                for s, linhas in grupos.items():
                    for i, (n, p, k, medidas) in enumerate(linhas):
                        for metodo, valores in zip(
                            METODOS, medidas or [[None] * 5] * len(METODOS), strict=True
                        ):
                            w.writerow(
                                [
                                    d["corte"],
                                    m,
                                    t,
                                    s,
                                    modelos[i],
                                    n,
                                    p,
                                    k,
                                    metodo,
                                    *valores,
                                ]
                            )
    return saida.getvalue()


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(".env.local", interpolate=False)
    print(atualizar())
