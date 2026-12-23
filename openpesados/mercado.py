"""Rankings públicos de veículos novos e usados, com períodos independentes."""

import re
import subprocess
from pathlib import Path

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
    "2026-01": (
        "Janeiro/2026",
        2703,
        "0300494d57f731299645439742fda9484d5cc35637ec7902ae5cb59ce696dbe4",
    ),
    "2026-02": (
        "Fevereiro/2026",
        5481,
        "e7d962b956607b7f0005ad0edda8faad5dc2e397381f003bb3b0e257f01808cd",
    ),
    "2026-03": (
        "Março/2026",
        9618,
        "2127128785ae5266c384b83e0627299d2e37176f01c3d12fe366f40e708a4515",
    ),
    "2026-04": (
        "Abril/2026",
        13208,
        "c0645d4fe2ee5254881a8ba029ef954d345531814278d7a6875f012f89229184",
    ),
    "2026-05": (
        "Maio/2026",
        16151,
        "09bb4774998a7cec362b38d54689c3a9a0e97543d9e396fd832ad5529d485d0c",
    ),
    "2026-06": (
        "Junho/2026",
        20636,
        "8c9f0e6ce9b0ebd43a201f13eb827de8fcd73543d8adffee671e058aa187ffb7",
    ),
    "2026-07": (
        "Julho/2026",
        26013,
        "996d04f814bd176381a50bbc373c5c55a83e56d491eec05ff369e4df297b5a53",
    ),
    "2026-08": (
        "Agosto/2026",
        30321,
        "299260bb4bdcf7754fe1d58bd41916368c19e749445d42c3b70e48ac2f1ee630",
    ),
    "2026-09": (
        "Setembro/2026",
        34769,
        "5b2e267ea04bd82393b96c7ffb8b61d4abc95373d0c422a7f7e664ab5d6b00af",
    ),
    "2026-10": (
        "Outubro/2026",
        38908,
        "5dd0aa3829e0ed34d628b3c5360f63dd3b8670b57d01af4b5379db122777fb64",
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
    linhas = ler_segmento(secoes[1], periodo, total)
    for linha in linhas:
        linha["total_pesados"] = total
    return linhas


def ler_segmento(tabela, periodo, total):
    linhas = []
    for linha in tabela.splitlines():
        if not re.match(r"\s*\d+[º°]", linha):
            continue
        ordem, resto = " ".join(linha.split()).replace(" = ", " ").split(maxsplit=1)
        modelo, _, mes, acumulado, participacao = resto.rsplit(maxsplit=4)
        quantidade = int(acumulado.replace(".", ""))
        percentual = float(participacao.removesuffix("%").replace(",", "."))
        if not 0 <= percentual <= 100 or (
            total is not None and abs(percentual - 100 * quantidade / total) > 0.0051
        ):
            raise ValueError(f"Participação incompatível em {modelo}")
        linhas.append(
            {
                "ate": periodo,
                "posicao": int(ordem[:-1]),
                "modelo": modelo,
                "emplacamentos_mes": 0 if mes == "0,00" else int(mes.replace(".", "")),
                "emplacamentos_acumulados": quantidade,
            }
        )
    if [r["posicao"] for r in linhas] != list(range(1, 11)):
        raise ValueError("Ranking incompleto ou fora de ordem")
    return linhas


def transferencias(html):
    from bs4 import BeautifulSoup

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


BOLETINS_USADOS = [
    "vendas-de-veiculos-usados-recuam-no-inicio-de-2025",
    "mercado-de-veiculos-usados-mantem-ritmo-de-alta-em-fevereiro",
    "setor-de-carros-usados-acelera-em-marco",
    "vendas-de-veiculos-usados-tem-alta",
    "vendas-de-carros-usados-crescem-em-maio",
    "mercado-de-veiculos-usados-mantem-estabilidade-em-junho",
    "mercado-de-carros-usados-cresce-107-em-julho",
    "mercado-de-veiculos-usados-cresce-64-no-ano-fenauto-espera",
    "segmento-de-veiculos-usados-registra-pequena-retracao-em-setembro",
    "mercado-de-veiculos-usados-registra-oscilacao-em-outubro",
    "venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde",
]


def familias(html, mes):
    """Somente famílias com contagem explícita. Conferir competência e data do boletim."""
    from bs4 import BeautifulSoup

    texto = " ".join(
        " ".join(BeautifulSoup(html, "html.parser").stripped_strings).split()
    )
    meses = [
        "janeiro",
        "fevereiro",
        "março",
        "abril",
        "maio",
        "junho",
        "julho",
        "agosto",
        "setembro",
        "outubro",
        "novembro",
        "dezembro",
    ]
    if meses[mes - 1] not in texto.lower() or not re.search(
        rf"Press releases \d{{2}} {meses[mes]} 2026", texto, re.IGNORECASE
    ):
        raise ValueError("Período inesperado na série da FENAUTO")
    # Delimitadores curtos impedem capturar o valor da próxima família
    # quando a lista menciona um nome sem quantidade (Cargo em julho).
    nomes = {
        "VOLVO FH": r"Volvo\s*[-–]?\s*FH",
        "MERCEDES-BENZ AXOR": r"(?:M\.\s*Benz|Mercedes-Benz)\s*[-–]?\s*Axor",
        "MERCEDES-BENZ ATEGO": r"(?:M\.\s*Benz|Mercedes-Benz)\s*[-–]?\s*Atego",
        "FORD CARGO": r"Ford\s*[-–]?\s*Cargo",
        "FORD F4000": r"Ford\s*[-–]?\s*F4000",
    }
    resultado = {}
    for nome, padrao in nomes.items():
        entre = (
            r"[\s(:–-]*(?:(?:garantiu o primeiro lugar do segmento com|lidera com)\s+)?"
        )
        valores = re.findall(
            rf"\b{padrao}\b{entre}(\d{{1,3}}\.\d{{3}})\b", texto, re.IGNORECASE
        )
        if len(valores) > 1:
            raise ValueError("Transferências ambíguas para " + nome)
        if valores:
            resultado[nome] = int(valores[0].replace(".", ""))
    if not resultado:
        raise ValueError("Boletim sem transferências reconhecidas")
    return resultado


def familia_fh(html, mes):
    valores = familias(html, mes)
    if "VOLVO FH" not in valores:
        raise ValueError("Transferências Volvo FH ausentes")
    return valores["VOLVO FH"]


def serie_familias():
    linhas = []
    for mes, slug in enumerate(BOLETINS_USADOS, 1):
        url = "https://www.fenauto.org.br/news/" + slug
        arquivo = "usados.html" if mes == 11 else f"fenauto_2026_{mes:02}.html"
        html = documento(arquivo, url).read_text(encoding="utf-8")
        for familia, valor in familias(html, mes).items():
            linhas.append(
                {
                    "mes": f"2026-{mes:02}",
                    "familia": familia,
                    "transferencias": valor,
                    "fonte": url,
                }
            )
    return linhas


def salvar_familias():
    serie = serie_familias()
    salvar(Path("dados/transferencias_familias.csv"), serie)
    # Preserva a série publicada anteriormente para seus consumidores.
    salvar(
        Path("dados/transferencias_fh.csv"),
        [r for r in serie if r["familia"] == "VOLVO FH"],
    )


def main():
    novos = []
    for periodo, (_, _, sha) in EDICOES.items():
        nome = periodo.replace("-", "_") + "_02.pdf"
        url = FENABRAVE + ("2026_10_02%202.pdf" if periodo == "2026-10" else nome)
        pdf = documento(nome, url, sha)
        texto = subprocess.check_output(
            ["pdftotext", "-layout", "-f", "40", "-l", "40", pdf, "-"], encoding="utf-8"
        )
        novos.extend(emplacamentos(texto, periodo))
    usados = transferencias(
        documento("usados.html", FENAUTO).read_text(encoding="utf-8")
    )
    salvar_familias()
    salvar(Path("dados/emplacamentos.csv"), novos)
    salvar(Path("dados/transferencias.csv"), usados)


if __name__ == "__main__":
    main()
