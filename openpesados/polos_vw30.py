"""Estoque e variação municipal do VW 30.320, sem atribuir veículos a empresas."""

import csv
import gzip
import itertools
from collections import Counter, defaultdict

from .compras_vw30 import UFS
from .fontes import salvar
from .lotes import REGIONAL
from .redes import VW_30
from .renavam import PASTA, carregar, sequencia
from .serie_renavam import geografia


def roteiro(fim, pasta=PASTA):
    if fim not in set(sequencia("2026-12")) or fim < "2026-01":
        raise ValueError("A edição final deve ser de 2026")
    historico = defaultdict(Counter)
    meses = [m for m in sequencia(fim) if m >= "2024-12"]
    for mes in meses:
        edicao = carregar(mes, pasta)
        indice = edicao.modelos.index(VW_30)
        for (uf, local), vetor in edicao.locais.items():
            if uf in UFS and vetor[indice]:
                codigo, cidade = geografia()[uf, local]
                historico[uf, codigo, cidade][mes] += vetor[indice]

    fabricacao = defaultdict(Counter)
    dados = gzip.decompress(edicao.detalhe).decode("utf-8")
    for r in csv.DictReader(dados.splitlines()):
        uf = r["uf"]
        if uf in UFS and r["modelo"] == VW_30:
            if r["mes"] != fim:
                raise ValueError("Competência da fabricação divergente")
            local = uf, *geografia()[uf, r["municipio"]]
            fabricacao[local][r["ano_fabricacao"]] += int(r["frota"])
    if set(fabricacao) - historico.keys():
        raise ValueError("Município ausente na série")

    linhas = []
    for local, serie in historico.items():
        if sum(fabricacao[local].values()) != serie[fim]:
            raise ValueError("Estoque municipal divergente")
        picos = [(serie[m] - serie[a], m) for a, m in itertools.pairwise(meses)]
        pico, mes = max(picos, key=lambda par: par[0])
        linhas.append(
            {
                "uf": local[0],
                "codigo_ibge": local[1],
                "municipio": local[2],
                "frota_dez_2024": serie["2024-12"],
                "frota_dez_2025": serie["2025-12"],
                "mes_final": fim,
                "frota_final": serie[fim],
                "saldo_2025": serie["2025-12"] - serie["2024-12"],
                "saldo_2026": serie[fim] - serie["2025-12"],
                "fabricados_2025": fabricacao[local]["2025"],
                "fabricados_2026": fabricacao[local]["2026"],
                "mes_maior_alta": mes if pico > 0 else "",
                "maior_alta_mensal": max(0, pico),
            }
        )
    return sorted(
        linhas,
        key=lambda r: (r["uf"], -r["saldo_2026"], -r["saldo_2025"], r["municipio"]),
    )


if __name__ == "__main__":
    fim = max(p.name for p in (PASTA / "mensal").glob("2026-??"))
    salvar(REGIONAL.with_name("vw30320_municipios.csv"), roteiro(fim))
