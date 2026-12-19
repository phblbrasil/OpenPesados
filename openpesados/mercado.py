"""Rankings públicos de veículos novos e usados, com períodos independentes."""

import re
import subprocess
from pathlib import Path

from bs4 import BeautifulSoup

from .fontes import documento, salvar

FENABRAVE = "https://www.fenabrave.org.br/portal/files/"
FENAUTO = (
    "https://www.fenauto.org.br/news/"
    "venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde"
)
# O total aparece na camada gráfica da p. 40. Verificação visual e por participação.
EDICOES = {
    "2025-12": (
        "Dezembro/2025",
        49488,
        "a0be3dcbd504f3774d3facba7882eeccac82b683aeedd5ee1531cb1a05d43eab",
    ),
    "2026-11": (
        "Novembro/2026",
        42339,
        "df98679ac86f73b266f3b6fa1f4709f02b850664cddd0bd7fce127cfef9ca6ae",
    ),
}


def emplacamentos(texto, periodo):
    titulo, total, _ = EDICOES[periodo]
    if "acumulado até " + titulo not in texto:
        raise ValueError("Período incorreto")
    secoes = re.split(r"(?m)^\s*Pesado\s*$", texto)
    if len(secoes) != 2:
        raise ValueError("Seção Pesado ausente ou ambígua")
    linhas = []
    for linha in secoes[1].splitlines():
        if not re.match(r"\s*\d+[º°]", linha):
            continue
        ordem, resto = linha.split(maxsplit=1)
        modelo, _, _, acumulado, participacao = resto.rsplit(maxsplit=4)
        quantidade = int(acumulado.replace(".", ""))
        percentual = float(participacao.removesuffix("%").replace(",", "."))
        if abs(percentual - 100 * quantidade / total) > 0.0051:
            raise ValueError(f"Participação incompatível em {modelo}")
        linhas.append(
            {
                "ate": periodo,
                "posicao": int(ordem[:-1]),
                "modelo": modelo,
                "emplacamentos_acumulados": quantidade,
                "total_pesados": total,
            }
        )
    if [r["posicao"] for r in linhas] != list(range(1, 11)):
        raise ValueError("Ranking incompleto ou fora de ordem")
    return linhas


def transferencias(html):
    soup = BeautifulSoup(html, "html.parser")
    titulo = next(
        (
            p
            for p in soup.find_all("p")
            if p.get_text(strip=True) == "Comerciais Pesados"
        ),
        None,
    )
    lista = titulo.find_next("ol") if titulo else None
    if not lista or "novembro de 2026" not in soup.get_text(" ", strip=True).lower():
        raise ValueError("Verifique a publicação da FENAUTO")
    linhas = []
    for i, item in enumerate(lista.find_all("li"), 1):
        modelo, texto = item.get_text(" ", strip=True).split(":", 1)
        valor = re.match(r"\s*([\d.]+) unidades", texto)
        if not valor:
            raise ValueError("Formato de transferências desconhecido")
        linhas.append(
            {
                "mes": "2026-11",
                "posicao": i,
                "familia": modelo.strip(),
                "transferencias": int(valor[1].replace(".", "")),
            }
        )
    if len(linhas) != 3:
        raise ValueError("Esperados três modelos de usados")
    return linhas


def main():
    novos = []
    for periodo, (_, _, sha) in EDICOES.items():
        nome = periodo.replace("-", "_") + "_02.pdf"
        pdf = documento(nome, FENABRAVE + nome, sha)
        texto = subprocess.check_output(
            ["pdftotext", "-layout", "-f", "40", "-l", "40", pdf, "-"], encoding="utf-8"
        )
        novos.extend(emplacamentos(texto, periodo))
    usados = transferencias(
        documento("usados.html", FENAUTO).read_text(encoding="utf-8")
    )
    salvar(Path("dados/emplacamentos.csv"), novos)
    salvar(Path("dados/transferencias.csv"), usados)


if __name__ == "__main__":
    main()
