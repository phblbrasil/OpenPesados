"""Sensibilidade das medianas do piloto à retirada de uma origem por vez."""

import argparse
import csv
import sys
from collections import Counter
from datetime import date
from statistics import median

from .analise import MIN_OFERTAS, MIN_ORIGENS, grupos_piloto, motivo_insuficiencia, origem


def diagnosticar(linhas):
    for (dia, modelo, tracao, ano), ofertas, excluidas in grupos_piloto(linhas):
        blocos = Counter(map(origem, ofertas))
        n = len(ofertas)
        maior = max(blocos.values(), default=0)
        motivo = motivo_insuficiencia(n, blocos)
        # Cada nova oferta viria de uma origem diferente e ainda ausente.
        faltam = max(0, MIN_OFERTAS - n, MIN_ORIGENS - len(blocos), 2 * maior - n)
        desvios = []
        if not motivo:
            pares = [(origem(r), float(r["preco_anunciado_brl"])) for r in ofertas]
            referencia = median(preco for _, preco in pares)
            for retirada in blocos:
                restantes = blocos.copy()
                removidas = restantes.pop(retirada)
                if motivo_insuficiencia(n - removidas, restantes):
                    continue
                nova = median(preco for fonte, preco in pares if fonte != retirada)
                desvios.append(abs(nova - referencia) / referencia * 100)
        yield {
            "dia": dia,
            "modelo": modelo,
            "tracao": tracao,
            "ano": ano,
            "ofertas": n,
            "excluidas_km_repetido": excluidas,
            "origens": len(blocos),
            "maior_origem": maior,
            "motivo": motivo,
            "faltam_no_minimo": faltam,
            "retiradas_testadas": 0 if motivo else len(blocos),
            "retiradas_com_mediana": len(desvios),
            "variacao_max_abs_pct": round(max(desvios), 2) if desvios else None,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("amostra", help="CSV amostra_localizada exportado pelo painel")
    parser.add_argument("--dia", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    with open(args.amostra, encoding="utf-8-sig", newline="") as arquivo:
        linhas = [r for r in csv.DictReader(arquivo) if r["dia"] == args.dia.isoformat()]
    if len({(r["fonte"], r["codigo"]) for r in linhas}) != len(linhas):
        parser.error("Há anúncios repetidos por fonte e código no dia selecionado.")
    grupos = list(diagnosticar(linhas))
    if not grupos:
        parser.error("Nenhum grupo elegível para esse dia.")
    saida = csv.DictWriter(sys.stdout, fieldnames=list(grupos[0]), lineterminator="\n")
    saida.writeheader()
    saida.writerows(sorted(grupos, key=lambda r: r["faltam_no_minimo"]))


if __name__ == "__main__":
    main()
