"""Define a prioridade de coleta a partir de emplacamentos e frota cadastrada."""

import csv
from collections import Counter
from pathlib import Path

from .fontes import salvar


def selecionar(ranking, frota):
    periodo = max(r["ate"] for r in ranking)
    atuais = sorted(
        (r for r in ranking if r["ate"] == periodo), key=lambda r: int(r["posicao"])
    )
    volumes = Counter()
    meses = set()
    for r in frota:
        meses.add(r["mes"])
        if len(meses) > 1:
            raise ValueError("Use um único mês de estoque de frota por seleção.")
        volumes[r["modelo"], r["tracao"]] += int(r["frota"])

    candidatos = []
    for r in atuais:
        modelo = r["modelo"]
        seis_dois = volumes[modelo, "6x2"]
        seis_quatro = volumes[modelo, "6x4"]
        if seis_dois + seis_quatro:
            candidatos.append(
                {
                    "modelo": modelo,
                    "posicao": int(r["posicao"]),
                    "acumulado": int(r["emplacamentos_acumulados"]),
                    "frota_6x2": seis_dois,
                    "frota_6x4": seis_quatro,
                }
            )
    if len(candidatos) < 4:
        raise ValueError("Menos de quatro modelos mapeados. Revise o catálogo.")
    extra = max(candidatos[3:], key=lambda c: c["frota_6x2"] + c["frota_6x4"])
    return [dict(**r, criterio="emplacamentos") for r in candidatos[:3]] + [
        dict(**extra, criterio="frota")
    ]


def piloto():
    with (
        open("dados/emplacamentos.csv", encoding="utf-8") as novos,
        open("dados/frota.csv", encoding="utf-8") as frota,
    ):
        return selecionar(list(csv.DictReader(novos)), csv.DictReader(frota))


if __name__ == "__main__":
    salvar(Path("dados/piloto.csv"), piloto())
