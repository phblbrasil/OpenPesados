"""Triagem de lotes públicos. Nunca transforma lances em preços de venda."""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .fontes_axor import texto
from .redes import ACCELO, AXOR, VW, conferir
from .uso import normalizar

LEILO = "https://leilo.com.br/leilao/pesados/"
TODOS = "https://todosleiloes.com.br/veiculos/marca/"
FAMILIAS = {
    "axor": "mercedes-benz/axor",
    "accelo": "mercedes-benz/accelo",
    "constellation": "volkswagen/constellation",
}
ROTAS = {
    "leilo": ("leilo.com.br", r"/lote/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/"),
    "todosleiloes": ("todosleiloes.com.br", r"/lote/([a-z0-9]{15,36})"),
}


def alvo(nome):
    s = normalizar(nome)
    if re.search(r"\b(?:actros|atego|atron|ls)\b", s):
        return None
    if re.search(r"\baxor 2545 ?s\b", s) and not re.search(r"\b(?:6x4|4x2|8x2)\b", s):
        return AXOR
    if re.search(r"\baccelo 1117\b", s):
        return ACCELO
    if re.search(r"\b(?:volkswagen|vw|constellation)\b", s) and re.search(
        r"\b18 ?260\b", s
    ):
        return VW
    return None


def banco(vendedor):
    s = normalizar(vendedor)
    for nome, padrao in (
        ("Banco Mercedes-Benz", "banco mercedes benz"),
        ("Banco Volkswagen", "banco volkswagen"),
        ("Banco TRATON", "banco traton"),
    ):
        if re.fullmatch(padrao + r"(?: s ?a)?", s):
            return nome
    return None


def vendedor(fonte, p):
    if fonte == "leilo":
        campo = p.select_one('[class$="__vendedor"] strong')
        return banco(texto(campo)) if campo else None
    for rotulo in p.select("dl dt"):
        if normalizar(texto(rotulo)) == "comitente":
            return banco(texto(rotulo.find_next_sibling("dd")))
    return None


def catalogo(fonte, base, html, ler):
    """Mantém apenas a URL pública do lote, sem o caminho de retorno."""
    host, rota = ROTAS[fonte]
    cards = {}
    for numero in range(1, 11):
        p = BeautifulSoup(html, "html.parser")
        cabecalho = normalizar(texto(p.select_one("h1")))
        esperado = (
            "pesados" if fonte == "leilo" else normalizar(base.removeprefix(TODOS))
        )
        conferir(cabecalho == "leilao de " + esperado)
        antes = len(cards)
        for a in p.select('a[href^="/lote/"]'):
            rota_lote = urlsplit(a["href"]).path
            m = re.fullmatch(rota, rota_lote)
            conferir(m)
            nome = texto(a.select_one("h2") or a)
            if m[1] not in cards or alvo(nome):
                cards[m[1]] = (nome, f"https://{host}{rota_lote}")
        conferir(
            len(cards) > antes
            or (
                not cards
                and re.search(r"\b(?:0 lotes|nenhum lote)\b", normalizar(texto(p)))
            )
        )
        if fonte == "leilo":
            total = re.search(r"\b(\d+) lotes? \d+ em estoque\b", normalizar(texto(p)))
            conferir(total and int(total[1]) == len(cards))
            return cards
        proximas = {
            urljoin(base, a["href"])
            for a in p.select("a[href]")
            if normalizar(texto(a)) == "proxima"
        }
        if not proximas:
            return cards
        seguinte = base + f"?pagina={numero + 1}"
        conferir(proximas == {seguinte} and numero < 10)
        html = ler(seguinte)
    raise ValueError("Excesso de páginas de lotes")


def pesquisar(fonte, base, html, ler, vistos):
    cards = catalogo(fonte, base, html, ler)
    lotes = []
    for codigo, (nome, url) in cards.items():
        modelo = alvo(nome)
        if not modelo or (fonte, codigo) in vistos:
            continue
        p = BeautifulSoup(ler(url), "html.parser")
        conferir(alvo(texto(p.select_one("h1"))) == modelo)
        if fonte == "todosleiloes":
            conferir(
                {x["href"] for x in p.select("link[rel=canonical][href]")} == {url}
            )
        origem = vendedor(fonte, p)
        if origem:
            lotes.append(
                {"codigo": codigo, "modelo": modelo, "url": url, "banco": origem}
            )
            vistos.add((fonte, codigo))
    return len(cards), lotes
