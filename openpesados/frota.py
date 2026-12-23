"""Agrega a frota em fluxo sem descompactar o arquivo inteiro no disco."""

import csv
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from .fontes import documento, salvar
from .geografia import REGIOES, SIGLAS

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


def contar(arquivo, modelos, *, por_ano=False, por_municipio=False, localidades=None):
    cabecalho = next(arquivo).decode("utf-8-sig").strip()
    if (
        cabecalho
        != "UF;Município;Marca Modelo;Ano Fabricação Veículo CRV;Qtd. Veículos"
    ):
        raise ValueError("Layout inesperado no RENAVAM")
    contagens = Counter()
    anterior = None
    for linha in arquivo:
        uf, municipio, registro, ano, quantidade = linha.split(b";")
        if localidades is not None and (uf, municipio) != anterior:
            anterior = uf, municipio
            localidades.add((uf.decode(), municipio.decode().strip()))
        if registro in modelos:
            inteiro, _, fracao = quantidade.strip().partition(b".")
            if not inteiro.isdigit() or fracao.strip(b"0"):
                raise ValueError(f"Quantidade inválida para {registro}")
            chave = (*modelos[registro], uf.decode())
            if por_ano:
                chave += (ano.decode().strip(),)
            if por_municipio:
                chave += (municipio.decode().strip(),)
            contagens[chave] += int(inteiro)
    return contagens


def mercado(piloto):
    modelos = piloto.copy()
    with open("dados/modelos_mercado.csv", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            registro = linha["registro"].encode()
            if registro in modelos or linha["tracao"] not in {
                "4x2",
                "4x4",
                "6x2",
                "6x4",
                "8x2",
                "8x4",
                "Não informada",
            }:
                raise ValueError("Registro duplicado ou tração inesperada")
            modelos[registro] = linha["modelo"], linha["tracao"]
    return modelos


def main():
    piloto = catalogo()
    recorte = set(piloto.values())
    with ZipFile(documento("frota.zip", URL, SHA256)) as zip_frota:
        (nome,) = zip_frota.namelist()
        with zip_frota.open(nome) as f:
            todos = contar(f, mercado(piloto), por_ano=True)
    contagens = Counter()
    linhas = []
    for (modelo, tracao, estado, ano), n in sorted(todos.items()):
        if (modelo, tracao) in recorte:
            contagens[modelo, tracao, estado] += n
        if modelo == "SCANIA/R420":
            continue  # Modelo de controle, fora da seleção atual de Mercado.
        uf = SIGLAS[estado]
        linhas.append(
            {
                "mes": "2026-10",
                "modelo": modelo,
                "tracao": tracao,
                "uf": uf,
                "regiao": REGIOES.get(uf, "Sem UF"),
                "ano_fabricacao": ano,
                "frota": n,
            }
        )
    salvar(Path("dados/frota_mercado.csv"), linhas)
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
