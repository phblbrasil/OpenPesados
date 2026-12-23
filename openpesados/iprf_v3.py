"""IPRF v3. Persistência por município e modelo, sem antecipar evidências comerciais."""

import csv
import io
import math
from collections import defaultdict

from . import iprf, lacunas, taxas, treinar_iprf
from . import iprf_v2 as v2
from .postgres import transacao

VERSAO = 1
COORTE = "2026-10"
METODOS = ["IPRF v2", "IPRF v3", "Frota"]
ALVOS = ["movimento", "acima"]
TESTE = "substituicao"


def anos(mes):
    return [f"{int(mes[:4]) - k}-{mes[5:]}" for k in range(3)]


def edicao(db, mes, modelos):
    d = v2.abrir(taxas.ler(db, mes))
    if d["mes"] != mes or d["modelos"] != modelos:
        raise ValueError("Edição ou catálogo divergente")
    return d


def persistencia(edicoes):
    historico = defaultdict(lambda: [None] * 3)
    for j, d in enumerate(edicoes):
        for r in d[TESTE]:
            historico[r[0], r[1]][j] = int(r[8] == 5) if r[8] >= 3 else None
    return historico


def atributos(hist):
    # Um evento recente e uma parcela própria para a repetição em anos distintos.
    return [1, int(hist[0] == 1), max(hist.count(1) - 1, 0)]


def produto(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def logistica(z):
    return 1 / (1 + math.exp(-max(-50, min(z, 50))))


def preditores(db, mes, params):
    modelos = params["modelos"]
    base = params["base"]
    betas = {(i, s): b for i, s, _, _, _, *b in base["pesos"]}
    edicoes = [edicao(db, m, modelos) for m in anos(mes) if m >= "2021-01"]
    hist = persistencia(edicoes)
    areas, perfis = taxas.perfis()
    if any(d["perfis"] != areas for d in edicoes):
        raise ValueError("Perfil econômico incompatível")
    linhas = {}
    for chave, r in iprf.carregar(db, mes).items():
        c, i = chave
        if not i or not r.frota or r.frota != r.validos or c not in perfis:
            continue
        x = [
            (val - m) / s
            for val, m, s in zip(
                treinar_iprf.atributos(r), base["media"], base["escala"], strict=True
            )
        ]
        h = hist[chave]
        z = produto(betas[i, areas[perfis[c]]], [1, *x])
        linhas[chave] = (r.frota, z, h)
    return linhas


def ajustar(amostra):
    """Newton para três termos logísticos com o preditor v2 como offset fixo."""
    pesos = [0.0] * 3
    if not amostra:
        raise ValueError("Treino vazio")
    for _ in range(40):
        grad = [0, -10 * pesos[1], -10 * pesos[2]]
        info = [[0.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]]
        for z, x, y in amostra:
            p = logistica(z + produto(x, pesos))
            for i in range(3):
                grad[i] += x[i] * (y - p)
                for j in range(3):
                    info[i][j] += p * (1 - p) * x[i] * x[j]
        for i in range(3):
            a = info[i][i]
            if a <= 1e-12:
                raise ValueError("Amostra singular")
            grad[i] /= a
            info[i] = [u / a for u in info[i]]
            for j in range(3):
                if j == i:
                    continue
                b = info[j][i]
                grad[j] -= b * grad[i]
                info[j] = [u - b * v for u, v in zip(info[j], info[i])]
        pesos = [u + v for u, v in zip(pesos, grad)]
        if max(map(abs, grad)) < 1e-8:
            return [round(x, 10) for x in pesos]
    raise ValueError("Rever convergência da v3")


def treinar():
    with transacao() as db:
        v = v2.abrir(
            db.execute(
                "SELECT parametros FROM treino_iprf_v2 WHERE versao=%s", (v2.VERSAO,)
            ).fetchone()[0]
        )
        if v["corte"] != "2024-12":
            raise ValueError("Corte de treino incompatível")
        params = {
            "modelos": v["modelos"],
            "base": v[TESTE],
            "corte": v["corte"],
            "taxas": taxas.VERSAO,
            "iprf": iprf.VERSAO,
            "v2": v2.VERSAO,
        }
        treino = []
        for ano in range(2022, 2025):
            x = preditores(db, f"{ano - 1}-12", params)
            registros = edicao(db, f"{ano}-12", params["modelos"])[TESTE]
            for c, i, _, _, y, *_ in registros:
                if y is not None and (c, i) in x:
                    _, z, h = x[c, i]
                    treino.append((z, atributos(h), int(y > 0)))
    params.update(
        n=len(treino), positivos=sum(r[-1] for r in treino), pesos=ajustar(treino)
    )
    with transacao(True) as db:
        db.execute(
            "INSERT INTO treino_iprf_v3 VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (VERSAO, lacunas.compactar(params)),
        )
        if parametros(db) != params:
            raise ValueError("Treino alterado. Use nova versão.")
    return params["n"], params["positivos"], params["pesos"]


def parametros(db):
    r = db.execute(
        "SELECT parametros FROM treino_iprf_v3 WHERE versao=%s", (VERSAO,)
    ).fetchone()
    if not r:
        raise ValueError("Falta o treino v3")
    p = v2.abrir(r[0])
    if (p["taxas"], p["iprf"], p["v2"]) != (taxas.VERSAO, iprf.VERSAO, v2.VERSAO):
        raise ValueError("Versões divergentes")
    return p


def notas(registro, pesos):
    n, z, h = registro
    return logistica(z), logistica(z + produto(pesos, atributos(h))), n


def avaliar(d, pred, params):
    grupos = {t: [[] for _ in d["modelos"]] for t in ALVOS}
    for c, i, _, n, y, _, f, s, status, _ in d[TESTE]:
        if y is None or (c, i) not in pred:
            continue
        valores = notas(pred[c, i], params["pesos"])
        if n != valores[2]:
            raise ValueError("Frota de referência divergente")
        grupos["movimento"][i - 1].append((c, *valores, int(y > 0)))
        if status >= 2:
            grupos["acima"][i - 1].append((c, *valores, int(y * f > n * s)))
    return {t: v2.avaliar(grupos[t], METODOS) for t in ALVOS}


def atualizar(limite=None):
    with transacao() as db:
        p = parametros(db)
        feitas = {
            m
            for (m,) in db.execute(
                "SELECT mes FROM teste_iprf_v3 WHERE versao=%s", (VERSAO,)
            )
        }
        meses = [
            m for m in reversed(taxas.meses(db)) if m > p["corte"] and m not in feitas
        ]
    atual = None
    novas = 0
    for mes in meses[:limite]:
        corte = taxas.periodo(mes)[0]
        with transacao() as db:
            if atual != corte:
                pred = preditores(db, corte, p)
                atual = corte
            resultado = avaliar(edicao(db, mes, p["modelos"]), pred, p)
            novas += db.execute(
                "INSERT INTO teste_iprf_v3 VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                (VERSAO, mes, lacunas.compactar(resultado)),
            ).rowcount
        print("IPRF v3", mes, flush=True)
    return {"novas": novas, "pendentes": len(meses) - novas}


def ofertas(db, d):
    """Recuperar a ficha do próprio dia, preservando a unidade fonte e código."""
    dia = d["dia"]
    a = lacunas.localizar(db, dia, list(lacunas.linhas_dia(db, dia, "%s")))
    vinculos = {
        (f, c, m, u): (tipo, org)
        for f, c, m, u, tipo, org in db.execute(
            """
       SELECT fonte,codigo,modelo,url,vinculo,empresa FROM amostra_vinculos
       WHERE dia=%s AND desmobilizacao=1 AND vinculo_posterior=0""",
            (dia,),
        )
    }
    saida = defaultdict(list)
    vistos = set()
    for r in sorted(a, key=lambda x: (x["fonte"], x["codigo"])):
        f, c, m, u = r["fonte"], r["codigo"], r["modelo"], r["url"]
        cod = r["codigo_ibge"]
        if (f, c) in vistos or r["dia"] != dia:
            continue
        vistos.add((f, c))
        if (
            r["status"] in lacunas.FORA
            or cod not in d["mapa"]
            or d["mapa"][cod][0] != r["uf"]
        ):
            continue
        tipo, org = vinculos.get((f, c, m, u), ("", ""))
        saida[cod, m].append([f, c, u, tipo, org])
    for r in d["linhas"]:
        if r[1] and r[6] != len(saida[r[0], d["resumo"][r[1]]["modelo"]]):
            raise ValueError(
                "Amostra municipal alterada. Atualize o painel de lacunas."
            )
    return saida


def evidencias(db, d):
    from .compradores import CANAIS

    canais = defaultdict(set)
    for f, m, url in db.execute(
        """SELECT fonte,modelo,url FROM monitor_frotas
        WHERE dia=%s AND sinal='possivel_desmobilizacao'""",
        (d["dia"],),
    ):
        if f in CANAIS:
            canais[CANAIS[f].empresa, m].add(url)
    saida = defaultdict(list)
    for r in d["refs"]:
        if not r["codigo"]:
            continue
        if not r["compra"] and r["tipo"] not in {
            "leilao",
            "desmobilizacao",
            "leilao_multilocal",
        }:
            continue
        org, m = r["organizacao"], r["modelo"]
        saida[r["codigo"], m].append(
            [
                org,
                r["tipo"],
                r["lote"],
                r["ano"],
                r["fonte"],
                r["fonte_local"],
                sorted(canais[org, m]),
            ]
        )
    return saida


def cruzar(d, coorte, pred, params, anuncios, refs):
    modelos = params["modelos"]
    if (
        modelos != [r["modelo"] for r in d["resumo"][1:]]
        or modelos != coorte["modelos"]
    ):
        raise ValueError("Catálogo divergente na fotografia comercial")
    focos = {(r[0], r[1]) for r in coorte[TESTE] if r[8] == 5}
    locais = sorted({c for c, _ in focos})
    frotas = {(r[0], r[1]): r[2] for r in d["linhas"] if r[1]}
    linhas = []
    for c in locais:
        for i, m in enumerate(modelos, 1):
            item = pred.get((c, i))
            n = frotas.get((c, i), 0)
            h = [None] * 3
            a = b = None
            if item:
                if item[0] != n:
                    raise ValueError("Frota corrente divergente")
                a, b, _ = notas(item, params["pesos"])
                a, b = round(100 * a, 6), round(100 * b, 6)
                h = item[2]
            linhas.append(
                [
                    c,
                    i,
                    int((c, i) in focos),
                    n,
                    a,
                    b,
                    h,
                    refs.get((c, m), []),
                    anuncios.get((c, m), []),
                ]
            )
    return {
        "mes": d["meses"][0],
        "dia": d["dia"],
        "coorte": coorte["mes"],
        "linhas": linhas,
    }


def mercado():
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        p = parametros(db)
        painel = db.execute(
            "SELECT conteudo FROM lacunas_mercado WHERE id=1"
        ).fetchone()
        if not painel:
            return {"situacao": "aguardando amostra municipal"}
        d = v2.abrir(painel[0])
        mes = d["meses"][0]
        if mes not in taxas.meses(db):
            return {"situacao": "aguardando taxas"}
        pred = preditores(db, mes, p)
        anuncios, refs = ofertas(db, d), evidencias(db, d)
        salvas = 0
        for corte in sorted({COORTE, mes}):
            if corte > mes:
                continue
            foto = cruzar(d, edicao(db, corte, p["modelos"]), pred, p, anuncios, refs)
            salvas += db.execute(
                """INSERT INTO mercado_iprf_v3 VALUES(%s,%s,%s,%s,%s)
                ON CONFLICT(versao,dia,mes,coorte) DO UPDATE SET dados=excluded.dados
                WHERE mercado_iprf_v3.dados IS DISTINCT FROM excluded.dados""",
                (VERSAO, d["dia"], mes, corte, lacunas.compactar(foto)),
            ).rowcount
    return {"dia": d["dia"], "mes": mes, "gravadas": salvas}


def rotina_mercado(dia):
    r = lacunas.atualizar(dia)
    if "mes" in r:
        r["v3"] = mercado()
    return r


def seguimento(fotos, db, modelos):
    """Uma janela comercial só fecha com 30 fotografias diárias posteriores."""
    from datetime import timedelta

    datas = sorted(fotos)
    completos = [
        d for d in datas if all(d + timedelta(days=k) in fotos for k in range(1, 31))
    ]
    resultado = {"dias": len(datas), "janelas": len(completos)}
    if not completos:
        return resultado
    inicio = completos[-1]
    fim = inicio + timedelta(days=30)
    novos = set(
        db.execute(
            "SELECT fonte,codigo FROM anuncios WHERE primeira_observacao>%s AND primeira_observacao<=%s",
            (inicio, fim),
        )
    )
    alvos = set()
    baixas = set()
    for dia in datas:
        if inicio < dia <= fim:
            for c, i, *_, anuncios in v2.abrir(fotos[dia])["linhas"]:
                for f, codigo, _, tipo, _ in anuncios:
                    if (f, codigo) in novos:
                        alvos.add((c, i))
                        if tipo:
                            baixas.add((c, i))
    base = v2.abrir(fotos[inicio])["linhas"]
    resultado.update(inicio=str(inicio), fim=str(fim))
    for nome, pares in [("oferta", alvos), ("desmobilizacao", baixas)]:
        grupos = [[] for _ in modelos]
        for c, i, _, n, a, b, *_ in base:
            if b is not None:
                grupos[i - 1].append((c, a, b, n, int((c, i) in pares)))
        resultado[nome] = v2.avaliar(grupos, METODOS)
    return resultado


def painel(db):
    p = parametros(db)
    series = {
        m: v2.abrir(r)
        for m, r in db.execute(
            "SELECT mes,resultado FROM teste_iprf_v3 WHERE versao=%s ORDER BY mes",
            (VERSAO,),
        )
    }
    fotos = {}
    for coorte, dia, b in db.execute(
        """SELECT DISTINCT ON (coorte) coorte,dia,dados FROM mercado_iprf_v3
         WHERE versao=%s AND coorte IN (%s,(SELECT max(coorte) FROM mercado_iprf_v3 WHERE versao=%s))
         ORDER BY coorte,dia DESC,mes DESC""",
        (VERSAO, COORTE, VERSAO),
    ):
        fotos[coorte] = v2.abrir(b)
    historico = dict(
        db.execute(
            """SELECT DISTINCT ON (dia) dia,dados FROM mercado_iprf_v3
        WHERE versao=%s AND coorte=%s ORDER BY dia DESC,mes DESC LIMIT 90""",
            (VERSAO, COORTE),
        )
    )
    return {
        "meses": series,
        "fotos": fotos,
        "metodos": METODOS,
        "pesos": p["pesos"],
        "modelos": p["modelos"],
        "seguimento": seguimento(historico, db, p["modelos"]),
    }


def relatorio(dados, modo, coorte=None):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    modelos = ["Média por modelo", *dados["modelos"]]
    if modo == "v3":
        w.writerow(
            [
                "mes",
                "corte",
                "sinal",
                "modelo",
                "n",
                "positivos",
                "modelos_avaliaveis",
                "metodo",
                "auc",
                "top10",
                "delta_v2",
                "ic95_inf",
                "ic95_sup",
            ]
        )
        periodos = [(m, taxas.periodo(m)[0], d) for m, d in dados["meses"].items()]
        f = dados["seguimento"]
        if f["janelas"]:
            periodos.append(
                (f["fim"], f["inicio"], {t: f[t] for t in ("oferta", "desmobilizacao")})
            )
        for m, corte, d in periodos:
            for alvo, linhas in d.items():
                for i, (n, y, k, resultados) in enumerate(linhas):
                    for nome, medidas in zip(
                        METODOS, resultados or [[None] * 5] * len(METODOS), strict=True
                    ):
                        w.writerow(
                            [
                                m,
                                corte,
                                alvo,
                                modelos[i],
                                n,
                                y,
                                k,
                                nome,
                                *medidas,
                            ]
                        )
        return out.getvalue()
    foto = dados["fotos"].get(coorte or COORTE)
    if not foto:
        raise ValueError("Coorte indisponível")
    locais = {c: (u, n) for (u, _), (c, n) in taxas.geografia().items()}
    cab = [
        "coorte",
        "mes",
        "dia",
        "ibge",
        "uf",
        "municipio",
        "modelo",
        "destaque_coorte",
    ]
    if modo == "mercado-v3":
        w.writerow(
            [
                *cab,
                "frota",
                "v2",
                "v3",
                "destaques_3_anos",
                "anos_comparaveis",
                "compradores",
                "anuncios",
                "indicios_frota",
                "referencias_desmobilizacao",
                "canais_a_revisar",
            ]
        )
    elif modo == "fontes-v3":
        w.writerow(
            [
                *cab,
                "tipo",
                "organizacao",
                "origem",
                "codigo",
                "lote_divulgado",
                "ano",
                "url",
                "fonte_local",
            ]
        )
    else:
        raise ValueError("Relatório inválido")
    for c, i, flag, n, a, b, h, refs, ofertas in foto["linhas"]:
        base = [
            foto["coorte"],
            foto["mes"],
            foto["dia"],
            c,
            *locais[c],
            modelos[i],
            flag,
        ]
        if modo == "mercado-v3":
            w.writerow(
                [
                    *base,
                    n,
                    a,
                    b,
                    h.count(1),
                    3 - h.count(None),
                    " | ".join(sorted({r[0] for r in refs if r[2]})),
                    len(ofertas),
                    sum(bool(r[3]) for r in ofertas),
                    sum(not r[2] for r in refs),
                    sum(len(r[-1]) for r in refs),
                ]
            )
            continue
        for org, tipo, lote, ano, url, local, canais in refs:
            w.writerow([*base, tipo, org, "cadastro", "", lote, ano, url, local])
            for canal in canais:
                w.writerow(
                    [*base, "canal a revisar", org, "monitor", "", "", "", canal, ""]
                )
        for f, codigo, url, tipo, org in ofertas:
            w.writerow([*base, tipo or "anúncio", org, f, codigo, "", "", url, ""])
    return out.getvalue()


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(".env.local", interpolate=False)
    print(treinar())
    print(atualizar())
    print(mercado())
