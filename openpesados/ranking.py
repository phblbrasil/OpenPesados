"""Top 20 nacional de caminhões a partir dos cinco rankings da Fenabrave."""

import csv
import re
import subprocess
from pathlib import Path

from .fontes import documento, salvar
from .mercado import EDICOES, FENABRAVE, ler_segmento

PERIODO = "2026-11"
# Totais acumulados nas imagens das páginas 39 e 40 da edição 287.
TOTAIS = {
    "Semi-Leve": 2371,
    "Leve": 5421,
    "Médio": 13512,
    "Semi-Pesado": 32569,
    "Pesado": EDICOES[PERIODO][1],
}
DADOS = Path(__file__).resolve().parents[1] / "dados"
ARQUIVO = DADOS / "top20.csv"


def ranking():
    with ARQUIVO.open(encoding="utf-8") as arquivo:
        return list(csv.DictReader(arquivo))


def mapa_buscas():
    with (DADOS / "buscas_top20.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def selecionar(linhas):
    if len({r["modelo"] for r in linhas}) != 50:
        raise ValueError("São necessários 50 modelos distintos")
    campo = "emplacamentos_acumulados"
    ordem = sorted(linhas, key=lambda r: -r[campo])
    # Um modelo não publicado pode empatar com o décimo do seu segmento.
    limite = max(r[campo] for r in linhas if r["posicao"] == 10)
    if ordem[19][campo] <= max(limite, ordem[20][campo]):
        raise ValueError("As listas por segmento não definem um Top 20 inequívoco")
    resultado = []
    for i, r in enumerate(ordem[:20]):
        if not i or r[campo] != ordem[i - 1][campo]:
            geral = i + 1
        resultado.append(
            {
                "ate": r["ate"],
                "posicao_geral": geral,
                "segmento": r["segmento"],
                "posicao_segmento": r["posicao"],
                "modelo": r["modelo"],
                "emplacamentos_mes": r["emplacamentos_mes"],
                campo: r[campo],
            }
        )
    return resultado


def extrair(texto):
    if texto.count("acumulado até " + EDICOES[PERIODO][0]) != 2:
        raise ValueError("Período ou páginas incorretos")
    partes = re.split(r"(?m)^\s*(" + "|".join(TOTAIS) + r")\s*$", texto)
    if partes[1::2] != list(TOTAIS):
        raise ValueError("Segmentos incompletos ou fora de ordem")
    linhas = []
    for segmento, tabela in zip(partes[1::2], partes[2::2], strict=True):
        registros = ler_segmento(tabela, PERIODO, TOTAIS[segmento])
        valores = [r["emplacamentos_acumulados"] for r in registros]
        if valores != sorted(valores, reverse=True):
            raise ValueError("Acumulados fora de ordem")
        linhas.extend(dict(r, segmento=segmento) for r in registros)
    return selecionar(linhas)


if __name__ == "__main__":
    nome = PERIODO.replace("-", "_") + "_02.pdf"
    pdf = documento(nome, FENABRAVE + nome, EDICOES[PERIODO][2])
    texto = subprocess.check_output(
        ["pdftotext", "-layout", "-f", "39", "-l", "40", pdf, "-"], encoding="utf-8"
    )
    salvar(ARQUIVO, extrair(texto))
