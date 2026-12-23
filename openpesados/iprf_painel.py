"""Relatórios municipais e segmentos observados no dia de corte."""

import csv
import io
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from . import iprf, lacunas
from .serie_renavam import geografia

# Um canal de venda, uma referência apenas estadual ou uma versão a confirmar
# não identificam um setor de aplicação da frota daquela cidade.
TIPOS = {
    "entrega",
    "inventario",
    "empresa",
    "publico",
    "operador",
    "leilao",
    "abaixo_do_corte",
    "incorporacao",
    "locacao",
    "historico",
    "compra_historica",
    "operacao",
    "desmobilizacao",
}


def evidencias(d, amostra, vinculos, segmentos):
    saida = set()
    for ref in d["refs"]:
        org = ref["organizacao"]
        if ref["codigo"] and org in segmentos and ref["tipo"] in TIPOS:
            saida.add(
                (
                    ref["codigo"],
                    ref["modelo"],
                    segmentos[org],
                    org,
                    ref["tipo"],
                    ref["fonte"],
                )
            )
    for a in amostra:
        chave = a["fonte"], a["codigo"], a["modelo"], a["url"]
        codigo = a["codigo_ibge"]
        if (
            chave in vinculos
            and a["status"] not in lacunas.FORA
            and codigo in d["mapa"]
            and d["mapa"][codigo][0] == a["uf"]
        ):
            setor, org, tipo, url = vinculos[chave]
            saida.add((codigo, a["modelo"], setor, org, "CNAE · " + tipo, url))
    return sorted(saida)


def incorporar(db, d, amostra):
    mes = d["meses"][0]
    registros = iprf.carregar(db, mes)
    for r in d["linhas"]:
        reg = registros.get((r[0], r[1]))
        if r[2] and (
            not reg or (reg.frota, reg.validos, reg.cinco) != (r[2], r[8], r[10])
        ):
            raise ValueError("IPRF divergente do painel")
        r.extend(
            [
                reg.pontos,
                reg.anos_limitados,
                reg.janelas,
                reg.coincidencias,
                reg.exposicao,
            ]
            if reg
            else [None, 0, 0, 0, 0]
        )
    vinculos = {
        (f, c, m, url): (s, org, tipo, fonte)
        for f, c, m, url, s, org, tipo, fonte in db.execute(
            """SELECT fonte,codigo,modelo,url,segmento_economico,empresa,vinculo,fonte_empresa
        FROM amostra_vinculos WHERE dia=%s AND situacao_cadastro='validado'
        AND vinculo IN ('anterior','original','frota') AND vinculo_posterior=0 AND segmento_economico<>''""",
            (d["dia"],),
        )
    }
    segmentos = {x["organizacao"]: x["segmento"] for x in lacunas.ler("segmentos_iprf")}
    d["setores"] = evidencias(d, amostra, vinculos, segmentos)
    d["iprf"] = iprf.VERSAO
    d["competencias"] = [
        m
        for (m,) in db.execute(
            "SELECT mes FROM iprf_mensal WHERE versao=%s AND mes<=%s ORDER BY mes DESC",
            (iprf.VERSAO, mes),
        )
    ]
    return d


def ordenar(d):
    return sorted(
        (r for r in d["linhas"] if len(r) > 12 and r[12] is not None),
        key=lambda r: (r[1], -r[12], -r[10], -r[2], r[0]),
    )


def setores(d, *, resumo=False):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    linhas = {(r[0], d["resumo"][r[1]]["modelo"]): r for r in ordenar(d) if r[1]}
    grupos = defaultdict(dict)
    if not resumo:
        w.writerow(
            (
                "dia_evidencia",
                "mes_renavam",
                "segmento",
                "codigo_ibge",
                "municipio",
                "uf",
                "modelo",
                "iprf_municipal_modelo",
                "frota_municipal_modelo",
                "organizacao",
                "vinculo",
                "fonte",
            )
        )
    for c, m, setor, org, tipo, fonte in d["setores"]:
        r = linhas.get((c, m))
        uf, cidade = d["mapa"][c]
        if not resumo:
            w.writerow(
                (
                    d["dia"],
                    d["meses"][0],
                    setor,
                    c,
                    cidade,
                    uf,
                    m,
                    r[12] if r else None,
                    r[2] if r else None,
                    org,
                    tipo,
                    fonte,
                )
            )
        if r:
            for nome in (m, lacunas.TOTAL):
                grupos[setor, nome][c, m] = r[12]
    if resumo:
        w.writerow(
            (
                "dia_evidencia",
                "mes_renavam",
                "segmento",
                "modelo",
                "municipios",
                "pares_distintos",
                "iprf_mediano",
            )
        )
        for (s, m), pares in sorted(grupos.items()):
            w.writerow(
                (
                    d["dia"],
                    d["meses"][0],
                    s,
                    m,
                    len({c for c, _ in pares}),
                    len(pares),
                    median([Decimal(str(n)) for n in pares.values()]).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    ),
                )
            )
    return out.getvalue()


def ranking(d):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        (
            "mes",
            "modelo",
            "codigo_ibge",
            "municipio",
            "uf",
            "iprf",
            "frota",
            "ano_valido",
            "cinco_ou_mais",
            "pontos_idade",
            "pontos_volume",
            "pontos_historico",
            "janelas",
            "anuncios",
            "segmentos_contextuais",
        )
    )
    setores = defaultdict(set)
    for c, m, s, *_ in d["setores"]:
        setores[c, m].add(s)
    vistos = defaultdict(int)
    for r in ordenar(d):
        c, i = r[:2]
        if not i or vistos[i] >= 10:
            continue
        vistos[i] += 1
        m = d["resumo"][i]["modelo"]
        uf, cidade = d["mapa"][c]
        pts = iprf.componentes(r[8], r[13], r[10], r[15], r[16])
        w.writerow(
            (
                d["meses"][0],
                m,
                c,
                cidade,
                uf,
                r[12],
                r[2],
                r[8],
                r[10],
                *(round(x, 2) for x in pts),
                r[14],
                r[6],
                " | ".join(sorted(setores[c, m])),
            )
        )
    return out.getvalue()


def mensal(db, mes, indice):
    info = db.execute(
        """SELECT e.modelos,i.repetida FROM iprf_mensal i JOIN renavam_edicoes e USING(mes,sha256)
        WHERE i.versao=%s AND i.mes=%s""",
        (iprf.VERSAO, mes),
    ).fetchone()
    if not info or not 0 <= indice <= len(info[0]):
        raise ValueError("Competência ou modelo inválido")
    modelo = ([lacunas.TOTAL] + info[0])[indice]
    locais = {c: (uf, n) for (uf, _), (c, n) in geografia().items()}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        (
            "mes",
            "edicao_repetida",
            "modelo",
            "codigo_ibge",
            "municipio",
            "uf",
            "iprf_v1",
            "frota",
            "validos",
            "cinco_ou_mais",
            "anos_limitados",
            "janelas",
            "coincidencias",
            "exposicao",
        )
    )
    for r in iprf.carregar(db, mes).values():
        if r.i == indice and r.frota:
            uf, nome = locais[r.codigo]
            w.writerow(
                (
                    mes,
                    int(info[1]),
                    modelo,
                    r.codigo,
                    nome,
                    uf,
                    r.pontos,
                    r.frota,
                    r.validos,
                    r.cinco,
                    r.anos_limitados,
                    r.janelas,
                    r.coincidencias,
                    r.exposicao,
                )
            )
    return out.getvalue()
