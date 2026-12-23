"""Cruzar estoque municipal, anúncios do dia e referências de compradores."""

import csv
import gzip
import io
import json
import re
from base64 import b64encode
from collections import Counter, defaultdict
from pathlib import Path

from . import alocacao, renovacao
from .amostragem import linhas_dia
from .geografia import REGIOES
from .locais_anuncios import anteriores, complementar, ibge, localizar
from .renavam import sequencia
from .serie_renavam import geografia

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / ".local" / "lacunas"
TOTAL = "Todos os 23 modelos"
FORA = {
    "tipo_divergente",
    "modelo_divergente",
    "possivel_duplicata",
    "lote",
    "modelo_ou_ano_divergente",
}
JANELAS = (1, 12, 24)


def ler(nome):
    with (RAIZ / "dados" / (nome + ".csv")).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def referencias(modelos):
    locais = defaultdict(list)
    for r in ler("locais_frotas"):
        locais[r["organizacao"]].append(r)
    refs = []
    for arquivo in ("compras_frotas", "monitor_regional", "canais_polos"):
        for r in ler(arquivo):
            m = r.get("modelo") or r["modelo_procurado"]
            org = r["organizacao"]
            if m not in modelos:
                raise ValueError(f"Modelo fora do recorte em {arquivo}")
            tipo = r.get("tipo") or r.get("situacao") or r["evidencia"]
            compra = tipo in ("empresa", "publico") and bool(r.get("unidades"))
            ufs = re.findall(r"\b[A-Z]{2}\b", r.get("base_ou_operacao", ""))
            cidades = [x for x in locais[org] if x["uf"] in ufs]
            if arquivo == "canais_polos":
                cidades = [dict(r, relacao=tipo, fonte_local=r.get("complemento", ""))]
            for x in cidades or [{}]:
                cod = ibge(x["uf"], x["municipio"]) if x else ""
                if x and not cod:
                    raise ValueError("Revisar município de " + org)
                refs.append(
                    {
                        "modelo": m,
                        "organizacao": org,
                        "compra": compra,
                        "tipo": tipo,
                        "ufs": [x["uf"]] if x else ufs,
                        "codigo": cod,
                        "relacao": x.get("relacao", ""),
                        "ano": r.get("ano_referencia") or r.get("ano_evidencia", ""),
                        "lote": r["unidades"] if compra else "",
                        "fonte": r["fonte"],
                        "fonte_local": x.get("fonte_local", ""),
                        "criterio": r["criterio"],
                    }
                )
    for r in ler("vinculos_iprf"):
        codigo = ibge(r["uf"], r["municipio"])
        if not codigo or r["modelo"] not in modelos:
            raise ValueError("Revisar evidência municipal do IPRF")
        refs.append(
            dict(
                r,
                codigo=codigo,
                ufs=[r["uf"]],
                compra=False,
                relacao=r["tipo"].replace("_", " "),
                lote="",
            )
        )
    return refs


def periodos(mes):
    s = list(sequencia(mes))
    if len(s) < 25:
        raise ValueError("São necessárias 25 competências")
    return [s[-1 - k] for k in (0, *JANELAS)]


def matriz(mes, conteudo, modelos):
    linhas = csv.reader(io.StringIO(gzip.decompress(conteudo).decode()))
    if next(linhas) != ["mes", "uf", "municipio", *modelos]:
        raise ValueError("Catálogo divergente")
    mapa = {}
    for ref, uf, nome, *vetor in linhas:
        if ref != mes or len(vetor) != len(modelos):
            raise ValueError("Competência ou vetor inválido")
        if uf == "NI":
            continue
        codigo, _ = geografia()[uf, nome]
        valores = list(map(int, vetor))
        if codigo in mapa:
            valores = [a + b for a, b in zip(mapa[codigo][1:], valores, strict=True)]
        mapa[codigo] = [sum(valores), *valores]
    return mapa


def obter(db):
    mes, modelos = db.execute(
        "SELECT mes,modelos FROM renavam_edicoes ORDER BY mes DESC LIMIT 1"
    ).fetchone()
    meses = periodos(mes)
    edicoes = {
        m: (v, crc)
        for m, v, crc in db.execute(
            "SELECT mes,matriz,crc_fonte FROM renavam_edicoes WHERE mes=ANY(%s)",
            (meses,),
        )
    }
    if len(edicoes) != 4 or len(modelos) != 23:
        raise ValueError("Série incompleta")
    if len({v[1] for v in edicoes.values()}) != len(edicoes):
        raise ValueError("Revisar edição repetida")
    return meses, modelos, [matriz(m, edicoes[m][0], modelos) for m in meses]


def cruzar(dia, meses, modelos, matrizes, amostra, refs):
    nomes = [TOTAL, *modelos]
    mapa = {c: (uf, n) for (uf, _), (c, n) in geografia().items() if c in matrizes[0]}
    contagem = Counter()
    bruta = Counter()
    validos = Counter()
    localizados = Counter()
    pendentes = defaultdict(Counter)
    vistos = set()
    elegiveis = []
    for r in sorted(amostra, key=lambda x: (x["fonte"], x["codigo"])):
        chave = (r["fonte"], r["codigo"])
        m = r["modelo"]
        if r["dia"] != dia or m not in modelos or chave in vistos:
            continue
        vistos.add(chave)
        if r["status"] not in FORA:
            elegiveis.append(r)
        for nome in (TOTAL, m):
            bruta[nome] += 1
            if r["status"] in FORA:
                continue
            validos[nome] += 1
            cod = r["codigo_ibge"]
            if cod in mapa and mapa[cod][0] == r["uf"]:
                localizados[nome] += 1
                contagem[cod, nome] += 1
            else:
                pendentes[nome][r["uf"] or "NI"] += 1
    if not bruta[TOTAL]:
        raise ValueError("Sem coleta para o dia")
    resumo = []
    for i, m in enumerate(nomes):
        frota = sum(x[i] for x in matrizes[0].values())
        resumo.append(
            {
                "modelo": m,
                "brutos": bruta[m],
                "validos": validos[m],
                "localizados": localizados[m],
                "frota": frota,
                "sem_cidade": dict(sorted(pendentes[m].items())),
                "compradores": len(
                    {
                        x["organizacao"]
                        for x in refs
                        if x["compra"] and (not i or x["modelo"] == m)
                    }
                ),
            }
        )
    # Omissão de combinações inteiramente vazias. Município ausente permanece nulo.
    linhas = []
    for cod in sorted(mapa):
        for i, m in enumerate(nomes):
            v = [t[cod][i] if cod in t else None for t in matrizes]
            a = contagem[cod, m]
            if not any(v) and not a:
                continue
            # Compara as duas densidades sem arredondar. Exige amostra do modelo.
            baixa = (
                localizados[m] > 0
                and a <= 1
                and a * resumo[i]["frota"] < localizados[m] * v[0]
            )
            linhas.append([cod, i, *v, a, baixa])
    return {
        "dia": dia,
        "meses": meses,
        "resumo": resumo,
        "cobertura": alocacao.cobertura(elegiveis),
        "mapa": mapa,
        "linhas": linhas,
        "refs": refs,
    }


def gerar(db, dia):
    meses, modelos, matrizes = obter(db)
    amostra = localizar(db, dia, list(linhas_dia(db, dia, "%s")))
    d = cruzar(dia, meses, modelos, matrizes, amostra, referencias(modelos))
    detalhe = db.execute(
        "SELECT detalhe FROM renavam_edicoes WHERE mes=%s", (meses[0],)
    ).fetchone()[0]
    from . import iprf_painel

    renovacao.incorporar(d, renovacao.perfis(meses[0], modelos, detalhe, matrizes[0]))
    iprf_painel.incorporar(db, d, amostra)
    from .direcionada import alvos

    d["simulacao"] = [[a["modelo"], a["regiao"], a["reforco"]] for a in alvos(d)]
    return d


def compactar(dados):
    return gzip.compress(
        json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode(),
        compresslevel=5,
        mtime=0,
    )


def atualizar(dia, *, buscar=True):
    from .postgres import transacao

    erros = 0
    if buscar:
        with transacao() as db:
            amostra = list(linhas_dia(db, dia, "%s"))
            cache = anteriores(db, dia)
        if not amostra:
            return {"amostra": "aguardando coleta"}
        erros = complementar(dia, amostra, cache)
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        from . import iprf_painel

        d = gerar(db, dia)
        db.execute(
            """INSERT INTO iprf_setores(versao,dia,mes,relatorio) VALUES (%s,%s,%s,%s)
        ON CONFLICT(versao,dia) DO UPDATE SET mes=excluded.mes, relatorio=excluded.relatorio
        WHERE iprf_setores.mes<=excluded.mes AND iprf_setores.relatorio IS DISTINCT FROM excluded.relatorio""",
            (d["iprf"], dia, d["meses"][0], iprf_painel.setores(d)),
        )
        db.execute(
            """INSERT INTO lacunas_mercado (id,dia,mes,conteudo) VALUES (1,%s,%s,%s)
             ON CONFLICT(id) DO UPDATE SET dia=excluded.dia,mes=excluded.mes,
             atualizado_em=now(),conteudo=excluded.conteudo
             WHERE (lacunas_mercado.dia,lacunas_mercado.mes)<=(excluded.dia,excluded.mes)
             AND lacunas_mercado.conteudo IS DISTINCT FROM excluded.conteudo""",
            (dia, d["meses"][0], compactar(d)),
        )
    return {
        "mes": d["meses"][0],
        "localizados": d["resumo"][0]["localizados"],
        "falhas_de_leitura": erros,
    }


def ler_painel():
    from .postgres import transacao

    with transacao() as db:
        return bytes(
            db.execute("SELECT conteudo FROM lacunas_mercado WHERE id=1").fetchone()[0]
        )


def html(bloco):
    return (
        Path(__file__)
        .with_name("lacunas.html")
        .read_text(encoding="utf-8")
        .replace("__BLOCO__", b64encode(bloco).decode())
    )


def ordenar(d, janela=12):
    pos = 3 + JANELAS.index(janela)
    return sorted(
        (r for r in d["linhas"] if r[pos] is not None and r[2] > r[pos]),
        key=lambda r: (r[1], r[pos] - r[2], r[6], -r[2], r[0]),
    )


def tabela(d, *, prioridades=False, limite=None, agregado=False, idade=False):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "dia_anuncios",
            "mes_renavam",
            "modelo",
            "codigo_ibge",
            "municipio",
            "uf",
            "regiao",
            "frota",
            "saldo_1m",
            "saldo_12m",
            "saldo_24m",
            "anuncios",
            "por_mil",
            "referencia_por_mil",
            "sem_municipio_brasil",
            "sem_municipio_na_uf",
            "sem_uf",
            "amostra_nacional_localizada",
            "prioridade_12m",
            "compradores_com_base_ou_operacao",
            "pistas_locais",
            "compradores_so_uf",
            *renovacao.COLUNAS,
            "iprf",
            "janelas_iprf",
        ]
    )
    por_local = defaultdict(set)
    por_uf = defaultdict(set)
    for r in d["refs"]:
        for m in (TOTAL, r["modelo"]):
            if r["codigo"]:
                por_local[r["codigo"], m, r["compra"]].add(r["organizacao"])
            elif r["compra"]:
                for uf in r["ufs"]:
                    por_uf[uf, m].add(r["organizacao"])
    contagem = Counter()
    linhas = (
        renovacao.ordenar(d) if idade else ordenar(d) if prioridades else d["linhas"]
    )
    for c, i, n, p1, p12, p24, a, baixa, *perfil in linhas:
        s = d["resumo"][i]
        if (i == 0) != agregado:
            continue
        if prioridades and not baixa and (not limite or s["localizados"]):
            continue
        if limite and contagem[i] >= limite:
            continue
        contagem[i] += 1
        uf, cidade = d["mapa"][c]
        m = s["modelo"]
        w.writerow(
            [
                d["dia"],
                d["meses"][0],
                m,
                c,
                cidade,
                uf,
                REGIOES[uf],
                n,
                *(n - p if p is not None else "" for p in (p1, p12, p24)),
                a,
                round(1000 * a / n, 4) if n else "",
                round(1000 * s["localizados"] / s["frota"], 4) if s["frota"] else "",
                s["validos"] - s["localizados"],
                s["sem_cidade"].get(uf, 0),
                s["sem_cidade"].get("NI", 0),
                s["localizados"],
                int(baixa and p12 is not None and n > p12)
                if s["localizados"]
                else "sem_amostra",
                *(
                    " | ".join(sorted(g))
                    for g in (
                        por_local[c, m, True],
                        por_local[c, m, False],
                        por_uf[uf, m],
                    )
                ),
                *renovacao.valores(n, *perfil[:4]),
                perfil[4] if len(perfil) > 4 else None,
                perfil[6] if len(perfil) > 6 else None,
            ]
        )
    return out.getvalue()


def exportar():
    bloco = ler_painel()
    d = json.loads(gzip.decompress(bloco))
    PASTA.mkdir(parents=True, exist_ok=True)
    from . import iprf_painel
    from .direcionada import simulacao

    painel = html(bloco)
    from .postgres import transacao

    with transacao() as db:
        empresas = renovacao.empresas(db, d)
    for nome in (
        "regioes",
        "renovacao",
        "empresas",
        "simulacao",
        "iprf",
        "segmentos",
        "vinculos",
    ):
        painel = painel.replace(f"/api/lacunas?csv={nome}", f"{nome}.csv")
    for nome in ("fila", "buscas", "resultados"):
        painel = painel.replace(
            f"/api/lacunas?csv={nome}", f"../direcionada/{nome}.csv"
        )
    for nome, valor in [
        ("index.html", painel),
        ("municipios.csv", tabela(d)),
        ("renovacao.csv", tabela(d, idade=True, limite=10)),
        ("regioes.csv", renovacao.regionais(d)),
        ("empresas.csv", empresas),
        ("simulacao.csv", simulacao(d)),
        ("iprf.csv", iprf_painel.ranking(d)),
        ("segmentos.csv", iprf_painel.setores(d, resumo=True)),
        ("vinculos.csv", iprf_painel.setores(d)),
        ("prioridades.csv", tabela(d, prioridades=True)),
        ("top10_modelo.csv", tabela(d, prioridades=True, limite=10)),
        ("ranking_cidades.csv", tabela(d, prioridades=True, agregado=True)),
    ]:
        temp = PASTA / (nome + ".tmp")
        temp.write_text(valor, encoding="utf-8")
        temp.replace(PASTA / nome)
    print(d["dia"], d["meses"], d["resumo"][0])


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(RAIZ / ".env.local", interpolate=False)
    exportar()
