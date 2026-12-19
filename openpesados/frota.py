"""Agrega a frota em fluxo sem descompactar o arquivo inteiro no disco."""

import csv
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from .fontes import documento, salvar

URL = (
    "https://dados.transportes.gov.br/dataset/12686da0-3d71-4499-b432-d270f785c907/"
    "resource/453f37c0-f01a-4193-b7ac-7b0c38901be7/download/"
    "i_frota_por_uf_municipio_marca_e_modelo_ano_outubro_2026.zip"
)
SHA256 = "07ff65465feac1925e41a478d29b5e54644095ab0fc2949152d86a6dc4563f82"


def catalogo():
    modelos = {}
    with open("dados/modelos.csv", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            registro = linha["registro"].encode()
            if registro in modelos or linha["tracao"] not in {"6x2", "6x4"}:
                raise ValueError(f"Verifique o mapeamento de {registro}")
            modelos[registro] = linha["modelo"], linha["tracao"]
    return modelos


def contar(arquivo, modelos):
    cabecalho = next(arquivo).decode("utf-8-sig").strip()
    if (
        cabecalho
        != "UF;Município;Marca Modelo;Ano Fabricação Veículo CRV;Qtd. Veículos"
    ):
        raise ValueError("Layout inesperado no RENAVAM")
    contagens = Counter()
    for linha in arquivo:
        uf, _, registro, _, quantidade = linha.split(b";")
        if registro in modelos:
            inteiro, _, fracao = quantidade.strip().partition(b".")
            if not inteiro.isdigit() or fracao.strip(b"0"):
                raise ValueError(f"Quantidade inválida para {registro}")
            contagens[*modelos[registro], uf.decode()] += int(inteiro)
    return contagens


def main():
    with ZipFile(documento("frota.zip", URL, SHA256)) as zip_frota:
        (nome,) = zip_frota.namelist()
        with zip_frota.open(nome) as f:
            contagens = contar(f, catalogo())
    nacional = Counter()
    regioes = []
    for (modelo, tracao, uf), volume in sorted(contagens.items()):
        nacional[modelo, tracao] += volume
        regioes.append(
            {
                "mes": "2026-10",
                "modelo": modelo,
                "tracao": tracao,
                "uf": uf,
                "frota": volume,
            }
        )
    salvar(Path("dados/frota_uf.csv"), regioes)
    salvar(
        Path("dados/frota.csv"),
        [
            {"mes": "2026-10", "modelo": m, "tracao": t, "frota": n}
            for (m, t), n in nacional.most_common()
        ],
    )


if __name__ == "__main__":
    main()
