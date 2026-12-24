"""Sinais públicos de renovação da Friobom. Nenhum identifica um chassi do lote."""

import re
from urllib.parse import urlsplit

from .fontes_axor import texto
from .redes import conferir
from .uso import normalizar

EMPRESAS = {
    "d": "Friobom Distribuidora",
    "t": "B & M Transportes (Friobom Transportes)",
    "m": "Friobom (marca a conferir)",
}
CANAIS = {
    "mahoje_friobom": "https://mahoje.com.br/?s=friobom",
    "monaco_blog": "https://www.monacodiesel.com.br/blog",
}
DISTRIBUIDORA = re.compile(
    r"\b(?:frio ?bom distribuidora|distribuidora frio ?bom|basto mesquita distribuicao e logistica|12 ?464 ?051 ?0001 ?53)\b"
)
TRANSPORTADORA = re.compile(r"\b(?:frio ?bom transportes|51 ?462 ?874 ?0001 ?00)\b")
MARCA = re.compile(r"\bfrio ?bom\b")
VENDA = re.compile(
    r"\b(?:desmobiliza\w*|desfazimento|leil(?:ao|oes|oa\w*)|semi ?novos?|a venda|vende|vendo|vendemos|"
    r"venda (?:direta|de|da|dos)|renovacao (?:de|da) frota|ex frota|alienacao)\b"
)
ENTREGA = re.compile(
    r"\b(?:entrega\w*|adquiri\w*|adquire|compra\w*|recebe\w*|incorpora\w*)\b"
)
VEICULO = re.compile(
    r"\b(?:caminhao|caminhoes|frota|bitrucks?|veiculos?|constellation|carretas?)\b"
)
NEGATIVA = re.compile(
    r"\b(?:nao|nunca|sem vinculo|jamais|ideal para|presta servicos? (?:a|para))\b"
)
ROTULOS = {
    "v": "revisar_desmobilizacao",
    "l": "revisar_desmobilizacao_menciona_lote_77",
    "e": "revisar_entrega",
    "h": "revisar_entrega_77",
}
INDEFINIDO = "Versão a conferir"


def identidade(s):
    if TRANSPORTADORA.search(s):
        return "m" if DISTRIBUIDORA.search(s) else "t"
    if DISTRIBUIDORA.search(s):
        return "d"
    if MARCA.search(s):
        return "m"
    return ""


def sinal(s, identificador, padroes, *, leilao=False, proprio=False):
    """Uma publicação ou um lote por vez. O número 77 sozinho não identifica a entrega."""
    empresa = identidade(s) or ("d" if proprio else "")
    if not empresa or NEGATIVA.search(s):
        return None
    modelos = [m for m, ex in padroes.items() if ex.search(s)]
    if (
        not modelos
        and not VEICULO.search(s)
        and not (proprio and re.search(r"\bsemi ?novos?\b", s))
    ):
        return None
    modelo = modelos[0] if len(modelos) == 1 else INDEFINIDO
    # Desconsiderar CNPJs ao conferir versões conflitantes sem marca repetida.
    sem_documentos = TRANSPORTADORA.sub("", DISTRIBUIDORA.sub("", s))
    if len(set(re.findall(r"\b(\d{2}) ?(\d{3})\b", sem_documentos))) > 1:
        modelo = INDEFINIDO
    lote = bool(
        re.search(r"\b77 (?:novos )?(?:caminhoes|veiculos|volkswagen|vw)\b", s)
        and re.search(r"\bmonaco\b", s)
        and re.search(r"\b(?:2025|25 anos)\b", s)
    )
    if leilao or VENDA.search(s):
        if (
            not leilao
            and not modelos
            and re.search(
                r"\bvenda (?:direta )?de (?:alimentos|congelados|bebidas|produtos)\b", s
            )
        ):
            return None
        tipo = "l" if lote else "v"
        situacao = "possivel_desmobilizacao"
    elif ENTREGA.search(s) and (lote or modelos or "caminh" in s):
        tipo = "h" if lote else "e"
        situacao = "outro"
    else:
        return None
    return f"fr-{empresa}-{tipo}-{identificador}", modelo, situacao


def publicacoes(fonte, p):
    if fonte == "mahoje_friobom":
        conferir(
            "friobom" in normalizar(texto(p.h1))
            and "maranhao hoje" in normalizar(texto(p.title))
        )
        cards = p.select("article.grid-post")
        conferir(cards)
        for card in cards:
            a = card.select_one("h2.post-title a[href]")
            conferir(a)
            yield a["href"], normalizar(texto(card))
    else:
        conferir("blog vw monaco diesel" in normalizar(texto(p.h1)))
        cards = p.select(".card .card-body h2")
        conferir(cards)
        for titulo in cards:
            a = titulo.find_parent("a", href=True)
            conferir(a)
            yield a["href"], normalizar(texto(a))


def noticias(fonte, p, padroes, chave):
    for url, s in publicacoes(fonte, p):
        u = urlsplit(url)
        if (
            u.scheme != "https"
            or u.netloc != urlsplit(CANAIS[fonte]).netloc
            or not re.fullmatch(r"/(?:blog/)?[\w-]+/?", u.path)
        ):
            continue
        item = sinal(s, chave(u.path), padroes)
        if item:
            yield (*item, "https://" + u.netloc + u.path)
