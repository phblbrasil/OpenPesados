"""Fase 2. Estatísticas descritivas por dia, modelo, tração e ano-modelo."""

import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median, quantiles
from urllib.parse import urlsplit

from .maquinas import ROTA
from .ranking import mapa_buscas, ranking

REGIOES = {
    uf: regiao
    for regiao, estados in {
        "Norte": "AC AM AP PA RO RR TO",
        "Nordeste": "AL BA CE MA PB PE PI RN SE",
        "Centro-Oeste": "DF GO MS MT",
        "Sudeste": "ES MG RJ SP",
        "Sul": "PR RS SC",
    }.items()
    for uf in estados.split()
}


def localidade(r):
    """Só usar UF explícita do anúncio. A sede de uma rede não localiza o caminhão."""
    if r.get("uf_fonte") in REGIOES:
        return r["uf_fonte"]
    if r["fonte"] not in {"trucadao", "maquinas", "carretas"}:
        return ""
    partes = urlsplit(r["url"]).path.split("/")
    uf = partes[3].upper() if len(partes) > 3 else ""
    return uf if uf in REGIOES else ""


def origem(r):
    # Um marketplace sem identificação verificável de loja conta como um bloco.
    if r["fonte"] == "maquinas" and (
        caminho := ROTA.fullmatch(urlsplit(r["url"]).path)
    ):
        return "maquinas/" + caminho["loja"]
    return r["fonte"]


def resumir(linhas):
    grupos = defaultdict(list)
    for r in linhas:
        if r["status"] != "candidato" or r["tipo_ano"] != "modelo" or not r["km"]:
            continue
        if int(r["km"]) < 10000 and int(r["dia"][:4]) - int(r["ano_informado"]) >= 2:
            continue
        chave = (r["dia"], r["modelo"], r["tracao"], int(r["ano_informado"]))
        grupos[chave].append(r)
    resultado = []
    for (dia, modelo, eixos, ano), itens in sorted(grupos.items()):
        kms = Counter(int(r["km"]) for r in itens)
        unicos = [r for r in itens if kms[int(r["km"])] == 1]
        blocos = Counter(origem(r) for r in unicos)
        n = len(unicos)
        maior = max(blocos.values(), default=0)
        motivo = ""
        if n < 5:
            motivo = "Menos de 5 ofertas"
        elif len(blocos) < 3 or 2 * maior > n:
            motivo = "Origem concentrada"
        q1 = q2 = q3 = None
        if not motivo:
            valores = [float(r["preco_anunciado_brl"]) for r in unicos]
            q1, _, q3 = quantiles(valores, n=4, method="inclusive")
            q2 = median(valores)
        resultado.append(
            {
                "dia": dia,
                "modelo": modelo,
                "tracao": eixos,
                "ano": ano,
                "ofertas": n,
                "excluidas": len(itens) - n,
                "origens": len(blocos),
                "maior_origem": maior,
                "q1": q1,
                "mediana": q2,
                "q3": q3,
                "motivo": motivo,
            }
        )
    return resultado


def preparar(dados):
    for visita in dados.get("visitas_frotistas", []):
        dados["coletas"].append(dict(visita, origem="site"))
    for r in dados["historico"]:
        r["uf"] = localidade(r)
        r["regiao"] = REGIOES.get(r["uf"], "Não informada")
    dados["analise"] = resumir(
        r for r in dados["historico"] if r.get("origem") not in {"top20", "frotista"}
    )
    previstas = Counter(b["modelo"] for b in mapa_buscas())
    dados["ranking"] = [
        dict(r, buscas_previstas=previstas[r["modelo"]]) for r in ranking()
    ]
    with (Path(__file__).resolve().parents[1] / "dados/emplacamentos.csv").open(
        encoding="utf-8"
    ) as arquivo:
        dados["mercado"] = [
            r for r in csv.DictReader(arquivo) if r["ate"].startswith("2026-")
        ]
    with (Path(__file__).resolve().parents[1] / "dados/transferencias_fh.csv").open(
        encoding="utf-8"
    ) as arquivo:
        dados["usados"] = list(csv.DictReader(arquivo))
    return dados
