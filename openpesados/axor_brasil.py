"""Vitrines nacionais de Axor. Só consulta detalhes de códigos candidatos."""

import hashlib
import re
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, redes, setores, venda_direta
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .redes import conferir
from .uso import normalizar
from .vitrines import CAVALO

PREFIXO = "marcas/axor-br/"
FONTES = {
    "sta_mb": ("STA Caminhões", "Concessionária"),
    "blustar": ("BluStar Mercedes-Benz", "Concessionária"),
    "mardisa": ("Mardisa Mercedes-Benz", "Concessionária"),
    "br_ourinhos": ("BR Caminhões Ourinhos", "Revenda"),
    "carga_pesada": ("Carga Pesada Caminhões", "Revenda"),
    "fcv": ("FCV Caminhões", "Revenda"),
    "mugen": ("Mugen Caminhões", "Revenda"),
    "del_rico": ("Del Rico Transportadora", "Catálogo de transportadora"),
    "joanini": ("Joanini Seminovos", "Catálogo de transportadora"),
}
BASES = {
    "sta_mb": "https://stacaminhoes.com.br/veiculos-seminovos/",
    "blustar": "https://blustar.com.br/seminovos",
    "mardisa": "https://comercial.mardisa.com.br/seminovos",
    "br_ourinhos": "https://www.brcaminhoessp.com.br/estoque",
    "carga_pesada": "https://www.cpcaminhoes.com.br/estoque",
    "fcv": "https://fcvcaminhoes.com.br/seminovos",
    "mugen": "https://www.mugencaminhoes.com.br/estoque",
    "del_rico": "https://delricotrans.com.br/usados-a-venda",
    "joanini": "https://joaniniseminovos.com.br/",
    "mfrural": "https://www.mfrural.com.br/gtsltda9135/1-53/caminhoes",
}
CONSULTAS = {
    f: {PREFIXO + ("gts" if f == "mfrural" else f): url} for f, url in BASES.items()
}
# O NaPista devolve o termo interpretado, que pode não seguir a ordem da URL.
TERMOS = {
    "pesados/axor-2545": "pesados axor 2545",
    "2545s/axor": "2545s axor",
    "pesados/2545-mercedes-benz": "pesados 2545 mercedes benz",
    "pesados/mb-2545": "pesados mb 2545",
    "pesados/axor-25-45": "pesados axor 25 45",
}
CAMINHOS = {
    "sta_mb": r"/produto/([a-z0-9-]+)/",
    "blustar": r"/seminovo/[a-z0-9-]+-([a-f0-9]{8})",
    "mardisa": r"/seminovos/[a-z0-9-]+-(\d+)",
    "br_ourinhos": r"/veiculo/([a-z0-9-]+)",
    "carga_pesada": r"/estoque/detalhes/(\d+)/[a-zA-Z0-9_-]+",
    "fcv": r"/anuncio/caminh%C3%A3o/[a-z0-9-]+/\d{4}/(\d+)",
    "mugen": r"/estoque/([a-z0-9-]+/[a-z0-9-]+)",
    "mfrural": r"/detalhe/(\d+)/[a-z0-9-]+/?",
    "del_rico": r"/usados-a-venda",
    "joanini": r"/",
}
ROTAS = {f: (urlsplit(BASES[f]).netloc, CAMINHOS[f]) for f in FONTES}
BLOCOS = {"joanini": ".gs .cc", "del_rico": ".card-usado"}
SELETORES = {
    "blustar": ("article.est-card", "a.est-cta"),
    "br_ourinhos": ('a[href*="/veiculo/"]', None),
    "carga_pesada": (".txtDestaquesHome", "a[href]"),
    "fcv": (".car-listing", "a[href]"),
    "mugen": ("article.truck-card", "a[href*='/estoque/']"),
    "mfrural": ("li.products__container-item", "a[href*='/detalhe/']"),
}


def referencia(bloco):
    return hashlib.sha256(normalizar(texto(bloco)).encode()).hexdigest()


def cartoes(fonte, p):
    if fonte in BLOCOS:
        for bloco in p.select(BLOCOS[fonte]):
            yield BASES[fonte], bloco
    elif fonte == "sta_mb":
        for link in p.select("a[href*='/produto/']"):
            if texto(link):
                yield link["href"], link.find_parent(class_="elementor-widget-wrap")
    elif fonte == "mardisa":
        for h in p.select('a[href*="/seminovos/"] h3'):
            link = h.find_parent("a")
            yield link["href"], link
    else:
        bloco, seletor = SELETORES[fonte]
        for card in p.select(bloco):
            link = card.select_one(seletor) if seletor else card
            conferir(link)
            yield link["href"], card


def endereco(fonte, href):
    url = urljoin(BASES[fonte], quote(href, safe="/:%?#"))
    u = urlsplit(url)
    rota = re.fullmatch(CAMINHOS[fonte], u.path)
    conferir(
        u.scheme == "https"
        and u.netloc == urlsplit(BASES[fonte]).netloc
        and not u.query
        and not u.fragment
        and rota
    )
    return url, rota[1]


def campos(fonte, p):
    """Isola a unidade e exclui as sugestões do rodapé."""
    if fonte in BLOCOS:
        return texto(p), texto(p), valor(texto(p))
    if fonte == "blustar":
        nome = texto(p.h1)
        return (
            nome,
            texto(p.select_one(".edt-specs")),
            valor(texto(p.select_one(".edt-preco"))),
        )
    if fonte == "sta_mb":
        produto = p.select_one("div.product")
        dados = " ".join(
            texto(t)
            for t in produto.select("h2,h3")
            if "R$" not in texto(t) and not t.find_parent("a")
        )
        return texto(produto.h2), dados, valor(texto(produto.select_one("p.price")))
    if fonte == "fcv":
        return (
            texto(p.select_one(".car_single_content_wrapper")),
            texto(p.select_one("ul.list-group")),
            valor(texto(p.select_one(".price"))),
        )
    if fonte == "carga_pesada":
        return texto(p.h2), texto(p.h2.parent), valor(texto(p.select_one("p.price")))
    if fonte == "mugen":
        return (
            texto(p.h1),
            texto(p.h1.find_parent("article")),
            valor(texto(p.h1.find_parent("article"))),
        )
    if fonte == "br_ourinhos":
        sobre = next(
            (h for h in p.select("h3") if normalizar(texto(h)) == "sobre o veiculo"),
            None,
        )
        conferir(sobre)
        return texto(p.h1), texto(sobre.parent), valor(texto(p.h1.parent.parent))
    if fonte == "mfrural":
        return (
            texto(p.h1),
            texto(p.select_one(".descricao-texto")),
            valor(texto(p.select_one(".preco-produto__item__preco__cheio__desconto"))),
        )
    raise ValueError("Fonte desconhecida")


def descricao(fonte, p, codigo):
    if fonte in BLOCOS:
        bloco = next(
            (b for b in p.select(BLOCOS[fonte]) if referencia(b) == codigo), None
        )
        return texto(bloco) if bloco else None
    if fonte == "mardisa":
        return venda_direta.descricao("cosmar", p, "")
    return campos(fonte, p)[1]


def ficha(fonte, card, p, url, codigo):
    if fonte == "mardisa":
        return venda_direta.concessionaria("cosmar", redes.AXOR, url, codigo, card, p)
    if fonte in ("sta_mb", "blustar", "br_ourinhos", "mfrural", "mugen"):
        redes.canonica(p, url)
    nome, detalhes, preco = campos(fonte, p)
    dados = nome + " " + detalhes
    conferir(axor2545.candidato(nome) and axor2545.confirmar(dados))
    conferir(axor2545.confirmar(dados + " " + texto(card)))
    s = normalizar(dados)
    conferir(
        not setores.INDISPONIVEL.search(s)
        and not re.search(r"\b(?:0 ?km|zero km|sem uso|sucata|entrada de)\b", s)
    )
    anos = re.search(r"\b(20\d\d\s*/\s*20\d\d)\b", dados) or re.search(
        r"\bano(?: modelo)? (20\d\d)\b", s
    )
    conferir(anos)
    ano, tipo = setores.ano(anos[1])
    km = re.search(
        r"\b(?:quilometragem|km)\s*:?\s*([\d.]+)\b", dados, re.IGNORECASE
    ) or re.search(r"\b([\d.]+)\s*km\b", dados, re.IGNORECASE)
    leitura = setores.odometro(km[1]) if km else None
    conferir(not km or (leitura and leitura > 1))
    if fonte == "blustar":
        anunciado = int(card["data-preco"]) * 100
    else:
        anunciado = valor(texto(card))
    conferir(not anunciado or preco == anunciado)
    conferir(
        preco
        or (
            fonte in BLOCOS
            and "R$" not in dados
            and (leitura or re.search(r"\b(?:consulte|sob consulta)\b", s))
        )
    )
    local = re.search(r"\bcidade [^0-9]+? ([a-z]{2}) ano\b", s)
    uf = local[1].upper() if local else "NI"
    conferir(uf in REGIOES or uf == "NI")
    return {
        "codigo": codigo,
        "url": url,
        "modelo": redes.AXOR,
        "tipo_veiculo": CAVALO,
        "carroceria": "",
        "uf": uf,
        "ano_informado": ano,
        "tipo_ano": tipo,
        "tracao": "6x2",
        "km": leitura,
        "exibido_centavos": preco,
    }


def pesquisar(fonte, html, ler):
    p = BeautifulSoup(html, "html.parser")
    cards = list(cartoes(fonte, p))
    if (
        not cards
        and fonte == "mardisa"
        and "nenhum item disponivel" in normalizar(texto(p))
    ):
        return 0, [], {}
    conferir(cards)
    if fonte == "blustar":
        conferir(
            re.fullmatch(
                rf"{len(cards)} veiculos? encontrados?",
                normalizar(texto(p.select_one(".est-count"))),
            )
        )
    if fonte == "mfrural":
        conferir(normalizar(texto(p.h1)) == "gts comercio de seminovos")
    vistos = set()
    itens = []
    paginas = {}
    for href, card in cards:
        chave = referencia(card) if fonte in BLOCOS else href
        if chave in vistos:
            continue
        vistos.add(chave)
        titulo = texto(card)
        if not axor2545.candidato(titulo) or setores.INDISPONIVEL.search(
            normalizar(titulo)
        ):
            continue
        if fonte in BLOCOS:
            url, codigo, conteudo, detalhe = href, chave, html, card
        else:
            url, codigo = endereco(fonte, href)
            try:
                conteudo = ler(url)
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                continue
            detalhe = BeautifulSoup(conteudo, "html.parser")
        try:
            item = ficha(fonte, card, detalhe, url, codigo)
        except ValueError:
            continue
        itens.append(item)
        paginas[url] = conteudo
    return len(vistos), itens, paginas
