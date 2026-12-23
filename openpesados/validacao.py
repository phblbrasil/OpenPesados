"""Teste temporal do IPRF. Previsores de dezembro de 2024, desfechos anuais posteriores."""

import csv
import gzip
import io
import json
import math
from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter
from typing import NamedTuple

from . import iprf, lacunas, renavam
from .serie_renavam import geografia

CORTE = "2024-12"
VERSAO = 1
MINIMO = 10
TESTES = ("renovacao", "substituicao")


class Par(NamedTuple):
    codigo: str
    modelo: int
    pontos: float
    frota: int
    idade: float
    inicio: int
    fim: int
    antigos_inicio: int
    antigos_fim: int
    novos_inicio: int
    novos_fim: int
    fabricados: int
    renovacao: int | None
    substituicao: int | None
    motivo: str


def observar(base, inicio, fim, fabricacao, municipios, municipios_inicio):
    """Cada janela começa em dezembro. Comparar safras fixas, nunca IDs individuais."""
    for (c, i), b in base.items():
        if not i or not b.frota or b.pontos is None:
            continue
        a = inicio.get((c, i))
        z = fim.get((c, i))
        n = a.frota if a else 0
        total = z.frota if z else 0
        antigos = a.quatro if a else 0
        antes = a.um_ou_menos if a else 0
        depois = z.dois_ou_menos if z else 0
        velhos = z.cinco if z else 0
        novos = fabricacao.get((c, i), 0)
        motivo = ""
        principal = amplo = None
        if c not in municipios or c not in municipios_inicio:
            motivo = "sem_municipio"
        elif not n:
            motivo = "sem_frota_inicial"
        elif b.validos != b.frota or a.validos != n or (z and z.validos != total):
            motivo = "ano_incompleto"
        else:
            if not 0 <= novos <= depois <= total:
                raise ValueError("Fabricação incompatível com a frota final")
            amplo = min(max(0, n - (total - novos)), novos)
            if antigos:
                principal = max(0, min(antigos - velhos, depois - antes))
            else:
                motivo = "sem_safra_antiga"
        yield Par(
            c,
            i,
            b.pontos,
            b.frota,
            b.anos_limitados / b.validos,
            n,
            total,
            antigos,
            velhos,
            antes,
            depois,
            novos,
            principal,
            amplo,
            motivo,
        )


def auc(amostra, indice):
    """AUC com meio crédito aos empates e influência por município para o IC pareado."""
    n = len(amostra)
    positivos = sum(x[-1] for x in amostra)
    negativos = n - positivos
    if not positivos or not negativos:
        return None, {}
    acertos = 0
    pos = neg = 0
    parcelas = []
    for _, itens in groupby(
        sorted(amostra, key=itemgetter(indice)), key=itemgetter(indice)
    ):
        grupo = list(itens)
        p = sum(x[-1] for x in grupo)
        q = len(grupo) - p
        acertos += p * (neg + q / 2)
        for x in grupo:
            if x[-1]:
                parcelas.append((x[0], (neg + q / 2) / negativos, positivos))
            else:
                parcelas.append(
                    (x[0], (positivos - pos - p / 2) / positivos, negativos)
                )
        pos += p
        neg += q
    valor = acertos / (positivos * negativos)
    influencia = defaultdict(float)
    for c, v, t in parcelas:
        influencia[c] += (v - valor) / t
    return valor, dict(influencia)


def faixa(valor, influencia):
    n = len(influencia)
    if n < 2:
        return [None, None]
    margem = 1.96 * math.sqrt(n / (n - 1) * sum(v * v for v in influencia.values()))
    return [round(max(-1, valor - margem), 5), round(min(1, valor + margem), 5)]


def topo(amostra, indice):
    """Rendimento de 10% da fila. Dividir a última posição entre os empatados."""
    if not amostra:
        return None
    k = math.ceil(len(amostra) / 10)
    limite = sorted((r[indice] for r in amostra), reverse=True)[k - 1]
    frente = [x[-1] for x in amostra if x[indice] > limite]
    iguais = [x[-1] for x in amostra if x[indice] == limite]
    return round((sum(frente) + (k - len(frente)) * sum(iguais) / len(iguais)) / k, 5)


def avaliar(pares, teste):
    amostra = [
        (r.codigo, r.pontos, r.frota, r.idade, int(getattr(r, teste) > 0))
        for r in pares
        if getattr(r, teste) is not None
    ]
    n = len(amostra)
    p = sum(x[-1] for x in amostra)
    a, ia = auc(amostra, 1)
    b, ib = auc(amostra, 2)
    idade, _ = auc(amostra, 3)
    estado = (
        "sem_nota"
        if not pares
        else "sem_exposicao"
        if not n
        else "classe_unica"
        if a is None
        else "poucos_casos"
        if min(p, n - p) < MINIMO
        else "avaliavel"
    )
    delta = a - b if a is not None else None
    dif = {c: ia[c] - ib[c] for c in ia}
    ic = faixa(delta, dif) if estado == "avaliavel" else [None, None]
    info = {
        "base": len(pares),
        "n": n,
        "eventos": p,
        "estado": estado,
        "taxa": round(p / n, 5) if n else None,
        "auc": a,
        "frota": b,
        "idade": idade,
        "delta": delta,
        "inferior": ic[0],
        "superior": ic[1],
        "topo": topo(amostra, 1),
        "topo_frota": topo(amostra, 2),
    }
    return info, dif


def resumo(linhas, teste, modelos):
    por_modelo = defaultdict(list)
    for x in linhas:
        por_modelo[x.modelo].append(x)
    metricas = []
    influencia = Counter()
    for i, _ in enumerate(modelos, 1):
        met, inf = avaliar(por_modelo[i], teste)
        if met["estado"] == "avaliavel":
            influencia.update(inf)
        metricas.append(met)
    validas = [x for x in metricas if x["estado"] == "avaliavel"]
    k = len(validas)
    geral = {
        "modelos": k,
        "n": sum(r["n"] for r in metricas),
        "eventos": sum(r["eventos"] for r in metricas),
        "municipios": len({r.codigo for r in linhas if getattr(r, teste) is not None}),
    }
    for campo in ("auc", "frota", "idade", "delta", "taxa", "topo", "topo_frota"):
        geral[campo] = sum(r[campo] for r in validas) / k if k else None
    geral["inferior"], geral["superior"] = (
        faixa(geral["delta"], {c: v / k for c, v in influencia.items()})
        if k
        else [None, None]
    )
    for row in [geral, *metricas]:
        for nome, v in row.items():
            if isinstance(v, float):
                row[nome] = round(v, 5)
    return {"geral": geral, "modelos": metricas}


def fabricados(mes, modelos, detalhe):
    indice = {m: i for i, m in enumerate(modelos, 1)}
    locais = geografia()
    totais = Counter()
    with gzip.open(io.BytesIO(detalhe), "rt", encoding="utf-8") as f:
        reader = csv.reader(f)
        if tuple(next(reader)) != renavam.CAMPOS:
            raise ValueError("Detalhe inválido")
        for ref, uf, cidade, m, _, ano, n in reader:
            if ref != mes:
                raise ValueError("Competência incorreta")
            if ano == mes[:4] and uf != "NI":
                totais[locais[uf, cidade][0], indice[m]] += int(n)
    return totais


def edicao(db, mes, modelos):
    t, m, detalhe = db.execute(
        "SELECT modelos,matriz,detalhe FROM renavam_edicoes WHERE mes=%s", (mes,)
    ).fetchone()
    if t != modelos:
        raise ValueError("Catálogo incompatível")
    return set(lacunas.matriz(mes, m, modelos)), detalhe


def executar(db, mes, modelos, base, partida):
    inicio = str(int(mes[:4]) - 1) + "-12"
    cidades, detalhe = edicao(db, mes, modelos)
    registros = iprf.carregar(db, mes)
    fabricacao = fabricados(mes, modelos, detalhe)
    pares = list(observar(base, partida[0], registros, fabricacao, cidades, partida[1]))
    dados = {
        "mes": mes,
        "inicio": inicio,
        "corte": CORTE,
        "versao": VERSAO,
        "catalogo": modelos,
        **{t: resumo(pares, t, modelos) for t in TESTES},
    }
    return dados, pares


def pendentes(db):
    rows = db.execute(
        """SELECT i.mes,i.repetida,e.modelos,v.mes FROM iprf_mensal i
       JOIN renavam_edicoes e USING(mes,sha256)
       LEFT JOIN validacao_iprf v ON i.mes=v.mes AND i.versao=v.iprf AND v.versao=%s
       WHERE i.versao=%s ORDER BY i.mes""",
        (VERSAO, iprf.VERSAO),
    ).fetchall()
    if (
        not rows
        or [r[0] for r in rows] != list(renavam.sequencia(rows[-1][0]))
        or rows[-1][0] < CORTE
    ):
        raise ValueError("Série IPRF incompleta")
    modelos = rows[0][2]
    if len(modelos) != 23 or any(
        x[2] != modelos or (x[0] >= CORTE and x[1]) for x in rows
    ):
        raise ValueError("Revisar série ou competência repetida")
    return modelos, [m for m, _, _, feito in rows if m > CORTE and not feito]


def atualizar(limite=None):
    from .postgres import transacao

    with transacao() as db:
        modelos, faltam = pendentes(db)
        if not faltam:
            return {"novas": 0, "pendentes": 0}
        base = iprf.carregar(db, CORTE)
    anterior = None
    novas = 0
    for mes in faltam[:limite]:
        with transacao() as db:
            inicio = str(int(mes[:4]) - 1) + "-12"
            if anterior != inicio:
                partida = (
                    base if inicio == CORTE else iprf.carregar(db, inicio),
                    edicao(db, inicio, modelos)[0],
                )
                anterior = inicio
            dados, pares = executar(db, mes, modelos, base, partida)
            novas += db.execute(
                """INSERT INTO validacao_iprf(iprf,versao,mes,resumo,pares)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    iprf.VERSAO,
                    VERSAO,
                    mes,
                    lacunas.compactar(dados),
                    lacunas.compactar(pares),
                ),
            ).rowcount
            print(mes, dados["renovacao"]["geral"], flush=True)
    return {"novas": novas, "pendentes": len(faltam) - len(faltam[:limite])}


def ler(db, mes):
    linha = db.execute(
        "SELECT resumo,pares FROM validacao_iprf WHERE iprf=%s AND versao=%s AND mes=%s",
        (iprf.VERSAO, VERSAO, mes),
    ).fetchone()
    if not linha:
        raise ValueError("Período inválido")
    return json.loads(gzip.decompress(linha[0])), [
        Par(*r) for r in json.loads(gzip.decompress(linha[1]))
    ]


def series(db):
    return {
        mes: json.loads(gzip.decompress(bloco))
        for mes, bloco in db.execute(
            "SELECT mes,resumo FROM validacao_iprf WHERE iprf=%s AND versao=%s ORDER BY mes",
            (iprf.VERSAO, VERSAO),
        )
    }


def relatorio(dados):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    campos = [
        "base",
        "n",
        "eventos",
        "taxa",
        "auc",
        "frota",
        "idade",
        "delta",
        "inferior",
        "superior",
        "topo",
        "topo_frota",
    ]
    w.writerow(
        [
            "corte",
            "inicio",
            "fim",
            "teste",
            "modelo",
            "situacao",
            "modelos_avaliaveis",
            "pares_no_corte",
            "pares_elegiveis",
            "pares_com_sinal",
            "taxa",
            "auc_iprf",
            "auc_frota",
            "auc_idade",
            "diferenca",
            "ic95_inf",
            "ic95_sup",
            "taxa_top10_iprf",
            "taxa_top10_frota",
        ]
    )
    for mes, d in dados.items():
        for tipo in TESTES:
            g = d[tipo]["geral"]
            for nome, m in zip(
                ["Média por modelo", *d["catalogo"]],
                [g, *d[tipo]["modelos"]],
                strict=True,
            ):
                w.writerow(
                    [
                        d["corte"],
                        d["inicio"],
                        mes,
                        tipo,
                        nome,
                        m.get("estado", "resumo"),
                        m.get("modelos", ""),
                        *(m.get(c) for c in campos),
                    ]
                )
    return out.getvalue()


def municipios(d, pares):
    mapa = {c: (uf, nome) for (uf, _), (c, nome) in geografia().items()}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "corte",
            "inicio",
            "fim",
            "codigo_ibge",
            "municipio",
            "uf",
            "modelo",
            "iprf_corte",
            "frota_corte",
            "idade_media_limitada",
            "frota_inicio",
            "frota_fim",
            "antigos_inicio",
            "antigos_fim",
            "recentes_inicio",
            "recentes_fim",
            "fabricados_no_ano",
            "sinal_principal",
            "sinal_amplo",
            "exclusao_principal",
        ]
    )
    for r in pares:
        uf, nome = mapa[r.codigo]
        w.writerow(
            [
                CORTE,
                d["inicio"],
                d["mes"],
                r.codigo,
                nome,
                uf,
                d["catalogo"][r.modelo - 1],
                r.pontos,
                r.frota,
                round(r.idade, 4),
                *r[5:],
            ]
        )
    return out.getvalue()


def bloco(db, mes=None, *, mercado=None):
    from base64 import b64encode

    if mes:
        r = db.execute(
            "SELECT pares FROM validacao_iprf WHERE iprf=%s AND versao=%s AND mes=%s",
            (iprf.VERSAO, VERSAO, mes),
        ).fetchone()
        if not r:
            raise ValueError("Mês inválido")
        return b64encode(r[0]).decode()
    from .direcionada import alvos

    d = json.loads(
        gzip.decompress(
            db.execute("SELECT conteudo FROM lacunas_mercado WHERE id=1").fetchone()[0]
        )
    )
    dados = series(db)
    if not dados or "iprf" not in d or d["iprf"] != iprf.VERSAO:
        raise ValueError("Validação ainda não disponível")
    if [s["modelo"] for s in d["resumo"][1:]] != next(iter(dados.values()))["catalogo"]:
        raise ValueError("Catálogo do painel divergente")
    filas = alvos(d)
    mapa = {c: [uf, n] for (uf, _), (c, n) in geografia().items()}
    mapa.update(d["mapa"])
    from . import iprf_v2, iprf_v3, taxas

    payload = {
        "v3": mercado if mercado is not None else iprf_v3.painel(db),
        "taxas": taxas.meses(db),
        "perfisTaxas": taxas.perfis()[0],
        "v2": iprf_v2.painel(db, locais=True),
        "validacao": dados,
        "mes": d["meses"][0],
        "dia": d["dia"],
        "mapa": mapa,
        "setores": d["setores"],
        "resumo": d["resumo"],
        "fila": filas,
        "locais": [
            [r[0], r[1], r[2], r[6], r[8], r[9], r[10], r[12], r[4]]
            for r in d["linhas"]
            if r[2]
        ],
        "vinculos": [
            [r["codigo"], r["modelo"], r["organizacao"], r["tipo"], r["fonte"]]
            for r in d["refs"]
            if r["codigo"]
        ],
    }
    return b64encode(lacunas.compactar(payload)).decode()


def exportar():
    from pathlib import Path

    from .postgres import transacao

    pasta = Path(__file__).resolve().parents[1] / ".local" / "validacao"
    pasta.mkdir(exist_ok=True, parents=True)
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        dados = series(db)
        from . import iprf_v2, iprf_v3, taxas

        comparacao = iprf_v2.painel(db)
        mercado = iprf_v3.painel(db)
        pacote = {"painel": bloco(db, mercado=mercado)}
        (pasta / "v3.csv").write_text(
            iprf_v3.relatorio(mercado, "v3"), encoding="utf-8"
        )
        for coorte in mercado["fotos"]:
            sufixo = "" if coorte == iprf_v3.COORTE else "-" + coorte
            for nome in ("mercado-v3", "fontes-v3"):
                (pasta / (nome + sufixo + ".csv")).write_text(
                    iprf_v3.relatorio(mercado, nome, coorte), encoding="utf-8"
                )
        taxas.exportar(db, pasta, pacote)
        for mes in dados:
            pacote[mes] = bloco(db, mes)
    if comparacao:
        for nome, pesos in [("comparacao-v2", False), ("pesos-v2", True)]:
            (pasta / (nome + ".csv")).write_text(
                iprf_v2.relatorio(comparacao, pesos), encoding="utf-8"
            )
    temp = pasta / "painel.tmp"
    temp.write_text(json.dumps(pacote), encoding="utf-8")
    temp.replace(pasta / "painel.json")
    (pasta / "modelos.csv").write_text(relatorio(dados), encoding="utf-8")
    from base64 import b64decode

    for mes in {
        max(x for x in dados if x[:4] == ano) for ano in {x[:4] for x in dados}
    }:
        pares = [Par(*r) for r in json.loads(gzip.decompress(b64decode(pacote[mes])))]
        (pasta / f"municipios-{mes}.csv").write_text(
            municipios(dados[mes], pares), encoding="utf-8"
        )


def painel_local():
    from contextlib import closing

    from . import historico

    if not historico.BANCO.is_file():
        return
    pasta = renavam.RAIZ / ".local" / "validacao"
    with closing(historico.conectar()) as db:
        historico.painel(db, pasta)
    pagina = pasta / "painel.html"
    html = pagina.read_text(encoding="utf-8").replace(
        "iniciarMercado();aba();",
        "if(!location.hash)history.replaceState(null,'','#renovacao');iniciarMercado();aba();",
    )
    pagina.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(renavam.RAIZ / ".env.local", interpolate=False)
    from . import iprf_v2, iprf_v3, taxas

    print(atualizar())
    print(iprf_v2.atualizar())
    print(taxas.atualizar())
    print(iprf_v3.atualizar())
    print(iprf_v3.mercado())
    exportar()
    painel_local()
