"""Distribuição diária de anúncios pelos 29 modelos da pesquisa e pelas UFs do Renavam."""

import argparse
import json
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path
from statistics import median

from .geografia import ESTADOS, REGIOES
from .indicadores import ler
from .ranking import DADOS, ranking

SEM_UF = "Sem UF"


def base_frota():
    from .complementares import MODELOS

    frota = Counter()
    for r in ler("frota_mercado.csv"):
        if r["mes"] != "2026-10" or r["uf"] not in {*REGIOES, "NI"}:
            raise ValueError("Verifique a competência e as UFs do Renavam")
        frota[r["modelo"], r["uf"]] += int(r["frota"])
    if {m for m, _ in frota} != {r["modelo"] for r in ranking()} | set(MODELOS):
        raise ValueError("Catálogo do Renavam incompleto")
    return frota


def cruzar(linhas, dia, frota=None):
    """Uma ficha por portal e código na data. Sem alocar casos de UF desconhecida."""
    if frota is None:
        frota = base_frota()
    modelos = sorted({m for m, _ in frota})
    oferta = defaultdict(list)
    vistos = set()
    for r in linhas:
        m = r["modelo"]
        if r["dia"] != dia or m not in modelos:
            continue
        chave = r["fonte"], r["codigo"]
        if chave in vistos:
            continue
        vistos.add(chave)
        uf = r.get("uf")
        oferta[m, uf if uf in REGIOES else "NI"].append(r)
    grupos = {
        reg: [u for u, k in REGIOES.items() if k == reg]
        for reg in sorted(set(REGIOES.values()))
    }
    grupos[SEM_UF] = ["NI"]
    n = {m: sum(len(oferta[m, u]) for u in REGIOES) for m in modelos}
    referencia = median(n.values())
    resultado = []
    for m in modelos:
        total = sum(frota.get((m, u), 0) for u in REGIOES)
        if not total:
            raise ValueError("Modelo sem frota com UF")
        for regiao, ufs in grupos.items():
            for sigla in [*ufs, ""]:
                chaves = [sigla] if sigla else ufs
                registros = sum(frota.get((m, u), 0) for u in chaves)
                anuncios = [r for u in chaves for r in oferta[m, u]]
                a = len(anuncios)
                parte = regiao != SEM_UF
                peso = registros / total if parte else None
                observado = a / n[m] if parte and n[m] else None
                esperado = peso * n[m] if peso is not None else None
                saldo = a - esperado if esperado is not None else None
                # Somente o planejamento usa um piso para modelos raros.
                prioridade = (
                    max(0, peso * max(referencia, n[m]) - a)
                    if peso is not None
                    else None
                )
                resultado.append(
                    {
                        "dia": dia,
                        "mes_frota": "2026-10",
                        "modelo": m,
                        "regiao": regiao,
                        "uf": sigla,
                        "frota": registros,
                        "anuncios": a,
                        "com_preco": sum(
                            r["valor_exibido_brl"] is not None for r in anuncios
                        ),
                        "candidatos_ou_exploratorios": sum(
                            r["status"] in ("exploratorio", "candidato")
                            for r in anuncios
                        ),
                        "novos_regionais": sum(
                            r["origem"] == "regional" for r in anuncios
                        ),
                        "pct_frota": round(100 * peso, 4) if peso is not None else None,
                        "pct_anuncios": round(100 * observado, 4)
                        if observado is not None
                        else None,
                        "esperados": round(esperado, 5)
                        if esperado is not None
                        else None,
                        "saldo": round(saldo, 5) if saldo is not None else None,
                        "prioridade": round(prioridade, 5)
                        if prioridade is not None
                        else None,
                    }
                )
    return resultado


def por_dia(historico):
    grupos = defaultdict(list)
    for r in historico:
        if r.get("dia") and r.get("modelo"):
            grupos[r["dia"]].append(r)
    frota = base_frota()
    return {dia: cruzar(registros, dia, frota) for dia, registros in grupos.items()}


def cobertura_regional(historico=None):
    """A página aberta recebe apenas as contagens. O painel usa o histórico do dia."""
    if historico is None:
        linhas = ler("amostra_uf.csv")
        if len({r["dia"] for r in linhas}) != 1:
            raise ValueError("A publicação deve ter uma única data")
    else:
        linhas = [r for regs in por_dia(historico).values() for r in regs if r["uf"]]
    datas = defaultdict(lambda: defaultdict(list))
    for r in linhas:
        datas[r["dia"]][r["modelo"]].append(
            [
                r["uf"],
                int(r["frota"]),
                int(r["anuncios"]),
                float(r["esperados"] or 0),
                int(r["novos_regionais"]),
                float(r["prioridade"] or 0),
            ]
        )
    html = (
        Path(__file__).with_name("cobertura_regional.html").read_text(encoding="utf-8")
    )
    dados = {"datas": datas, "estados": ESTADOS, "regioes": REGIOES}
    return html.replace(
        "__COBERTURA__",
        json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        ),
    )


def linhas_dia(db, dia, marcador="?", *, base=False):
    from .analise import localidade

    tabela = "amostra_geral" if base else "amostra_localizada"
    cursor = db.execute(f"SELECT * FROM {tabela} WHERE dia={marcador}", (dia,))
    nomes = [k[0] for k in cursor.description]
    for linha in cursor:
        item = dict(zip(nomes, linha, strict=True))
        item["dia"] = str(item["dia"])
        item["uf"] = localidade(item)
        yield item


def exportar(db, dia, pasta=DADOS):
    from .fontes import salvar

    ofertas = list(linhas_dia(db, dia))
    if not ofertas:
        raise ValueError("Sem anúncios nesta data")
    tabela = cruzar(ofertas, dia)
    for nome, por_uf in (("uf", True), ("regiao", False)):
        dados = [r for r in tabela if bool(r["uf"]) == por_uf]
        salvar(pasta / f"amostra_{nome}.csv", dados)


def main():
    from .historico import conectar

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dia", type=date.fromisoformat)
    args = parser.parse_args()
    with closing(conectar()) as db:
        dia = (
            args.dia.isoformat()
            if args.dia
            else db.execute("SELECT max(dia) FROM amostra_regional").fetchone()[0]
        )
        exportar(db, dia)


if __name__ == "__main__":
    main()
