"""Séries oficiais e distribuições descritivas da oferta de cada frotista."""

import csv
from collections import Counter, defaultdict
from statistics import median, quantiles

from .ranking import DADOS, PERIODO


def ler(nome):
    with (DADOS / nome).open(encoding="utf-8") as arquivo:
        return list(csv.DictReader(arquivo))


def panorama(ranking, extras, serie, frota):
    meses = range(1, int(PERIODO[-2:]) + 1)
    ano = PERIODO[:4]
    observados = {}
    for r in serie:
        chave = r["modelo"], r["ate"]
        if chave in observados:
            raise ValueError("Mês repetido para o modelo")
        observados[chave] = int(r["emplacamentos_mes"])
    configuracoes = defaultdict(Counter)
    for r in frota:
        configuracoes[r["modelo"]][r["tracao"]] += int(r["frota"])
    resultado = {}
    for modelo, nome in list(extras.items()) + [
        (r["modelo"], r["modelo"].replace("/", " ").replace("VW TRUCK E BUS ", "VW "))
        for r in ranking
    ]:
        valores = [observados.get((modelo, f"{ano}-{mes:02d}")) for mes in meses]
        anterior, atual = valores[-2:]
        resultado[modelo] = {
            "nome": nome,
            "mensais": valores,
            "variacao": (atual - anterior) / anterior
            if anterior and atual is not None
            else None,
            "frota": configuracoes[modelo],
        }
    return resultado


def por_rede(linhas):
    """Cada distribuição pertence a uma única rede, carroceria, ano e configuração."""
    grupos = defaultdict(list)
    for r in linhas:
        if (
            r.get("origem") not in {"frotista", "complementar"}
            or r["status"] != "exploratorio"
        ):
            continue
        if not (
            r["tracao"] and r["km"] and r["valor_exibido_brl"] and r["ano_informado"]
        ):
            continue
        if r["tipo_veiculo"] not in ("Cavalo mecânico", "Caminhão rígido"):
            continue
        if (
            r["km"] <= 1
            or r["km"] > 3000000
            or (r["km"] < 10000 and int(r["dia"][:4]) - r["ano_informado"] >= 2)
        ):
            continue
        chave = (
            r["dia"],
            r["modelo"],
            r["fonte"],
            r["tracao"],
            r["ano_informado"],
            r["tipo_veiculo"],
            r["carroceria"],
        )
        grupos[chave].append(r)
    resultado = []
    for (dia, modelo, fonte, eixos, ano, tipo, carroceria), itens in sorted(
        grupos.items()
    ):
        km = Counter(r["km"] for r in itens)
        unicos = [r for r in itens if km[r["km"]] == 1]
        if not unicos:
            continue
        q1 = q2 = q3 = km_mediana = distintos = frequencia = None
        if len(unicos) >= 5:
            precos = [float(r["valor_exibido_brl"]) for r in unicos]
            q1, q2, q3 = quantiles(precos, n=4, method="inclusive")
            km_mediana = median(r["km"] for r in unicos)
            contagem = Counter(precos)
            distintos, frequencia = len(contagem), max(contagem.values())
        resultado.append(
            {
                "dia": dia,
                "modelo": modelo,
                "fonte": fonte,
                "tracao": eixos,
                "ano": ano,
                "tipo": tipo,
                "carroceria": carroceria,
                "n": len(unicos),
                "km": km_mediana,
                "q1": q1,
                "mediana": q2,
                "q3": q3,
                "precos_distintos": distintos,
                "frequencia_maxima": frequencia,
            }
        )
    return resultado
