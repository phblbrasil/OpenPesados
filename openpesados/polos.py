"""Série municipal de estoque. Variação líquida não identifica transações."""

from collections import Counter
from zipfile import ZipFile

from . import frota, lotes
from .fontes import documento, salvar
from .geografia import SIGLAS

POLOS = (
    ("VOLVO/VM 360", "AM", "MANAUS"),
    ("VOLVO/VM 360", "BA", "CAETITE"),
    ("SCANIA/R560", "GO", "RIO VERDE"),
    ("SCANIA/R560", "MT", "RONDONOPOLIS"),
    ("M.BENZ/AXOR 3344S", "PA", "PARAUAPEBAS"),
    ("M.BENZ/AXOR 3344S", "GO", "MAURILANDIA"),
    ("M.BENZ/AXOR 3344S", "MS", "CAMPO GRANDE"),
)
EDICOES = (
    (
        "2024-12",
        "frota_dezembro_2024.zip",
        "https://dados.transportes.gov.br/dataset/12686da0-3d71-4499-b432-d270f785c907/resource/fac336c0-c30c-44b6-bd12-666eee01cce5/download/i_frota_por_uf_municipio_marca_e_modelo_ano_dezembro_2024.zip",
        "8a914d93d29515fbde2417b9080a08996dc801da16e502fe0221a04a7b3ea90f",
    ),
    (
        "2025-12",
        "frota_dezembro_2025.zip",
        "https://dados.transportes.gov.br/dataset/12686da0-3d71-4499-b432-d270f785c907/resource/37055ff5-4aa3-4b73-a7b3-e0e9d5955279/download/i_frota_por_uf_municipio_marca_e_modelo_ano_dezembro_2025.zip",
        "563eb30cffbd3dec9d2ff834ac00c6d8200ecaa652bf500464a7d0f89bf6ecb6",
    ),
    ("2026-10", "frota.zip", frota.URL, frota.SHA256),
)


def resumir(contagens):
    totais = Counter()
    for (modelo, tracao, estado, ano, cidade), n in contagens.items():
        chave = modelo, SIGLAS[estado], cidade
        if chave not in POLOS:
            continue
        totais[chave] += n
        totais[chave, ano] += n
        if tracao == "6x4":
            totais[chave, "6x4"] += n
            if ano in ("2025", "2026"):
                totais[chave, "recentes_6x4"] += n
    if not all(totais[p] for p in POLOS):
        raise ValueError("Polo ausente. Verifique as grafias e o catálogo da edição")
    return totais


def serie(edicoes):
    linhas = []
    anterior = None
    for mes, totais in edicoes:
        for chave in POLOS:
            modelo, uf, cidade = chave
            linhas.append(
                {
                    "mes": mes,
                    "modelo": modelo,
                    "uf": uf,
                    "municipio": cidade,
                    "frota": totais[chave],
                    "saldo_desde_edicao_anterior": totais[chave] - anterior[chave]
                    if anterior is not None
                    else None,
                    "fabricados_2025": totais[chave, "2025"],
                    "fabricados_2026": totais[chave, "2026"],
                    "frota_6x4": totais[chave, "6x4"],
                    "fabricados_2025_2026_6x4": totais[chave, "recentes_6x4"],
                }
            )
        anterior = totais
    return linhas


def edicoes():
    catalogo = frota.mercado(frota.catalogo())
    alvo = {p[0] for p in POLOS}
    modelos = {k: v for k, v in catalogo.items() if v[0] in alvo}
    for mes, nome, url, sha in EDICOES:
        with ZipFile(documento(nome, url, sha)) as z:
            (arquivo,) = z.namelist()
            with z.open(arquivo) as f:
                yield (
                    mes,
                    resumir(frota.contar(f, modelos, por_ano=True, por_municipio=True)),
                )


if __name__ == "__main__":
    salvar(lotes.FROTA_POLOS, serie(edicoes()))
