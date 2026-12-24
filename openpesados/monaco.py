"""Sinais comerciais da rede. Uma oferta genérica de usados não comprova recompra."""

import re
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from .fontes_axor import texto
from .redes import conferir
from .uso import normalizar

BASE = "https://www.monacodiesel.com.br"
MAPA = BASE + "/sitemap.xml"
# Grafia usada pela própria rede nas URLs da unidade de Bacabal.
LOJAS = {
    c: BASE + "/monaco-diesel-" + slug
    for c, slug in (("bacabal", "babacal"), ("sao_luis", "sao-luis"))
}
NEGOCIO = re.compile(
    r"\b(?:recompr\w*|buy ?back|trade in|seminovos?|semi novos?|repasse|usados?|avaliacao|renovacao de frota)\b"
)
RECOMPRA = re.compile(r"\b(?:recompr(?:a|amos|ar)|buy ?back|trade in)\b")
TROCA = re.compile(
    r"\b(?:(?:aceitamos|recebemos|avaliamos) (?:o )?(?:seu )?(?:caminhao|veiculo|usado)|(?:usado|caminhao|veiculo) (?:na troca|como entrada|como parte do pagamento))\b"
)


def classificar(valor):
    s = normalizar(valor)
    if re.search(
        r"\b(?:nao|sem) (?:ha |oferecemos |fazemos |programa de |garantia de )?(?:recompra|buy ?back|trade in|aceitamos|recebemos|avaliamos)\b",
        s,
    ):
        return ""
    if RECOMPRA.search(s):
        return "revisar_recompra"
    if TROCA.search(s):
        return "revisar_troca"
    if re.search(r"\b(?:semi ?novos?|repasse|estoque de usados|venda de usados)\b", s):
        return "seminovos"
    return ""


def paginas(xml):
    try:
        raiz = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise ValueError("Mapa da rede inválido") from exc
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    conferir(raiz.tag == ns + "urlset")
    urls = {t.text for t in raiz.findall(f"{ns}url/{ns}loc") if t.text}
    conferir(set(LOJAS.values()) <= urls)
    for u in sorted(urls):
        if not u or not u.startswith(BASE + "/"):
            continue
        caminho = u[len(BASE) :]
        if not re.fullmatch(r"/[a-z0-9/-]+", caminho):
            continue
        if (
            caminho.startswith("/blog/")
            or (
                not caminho.startswith("/monaco-diesel-")
                or any(u.startswith(l + "/") for l in LOJAS.values())
            )
            and NEGOCIO.search(normalizar(caminho))
        ):
            yield u


def fontes(ler, abrir):
    def loja(base):
        p = abrir(base)
        conferir(
            "monaco diesel" in normalizar(texto(p.title)) and p.find("a", href=base)
        )
        for a in p.select("a[href]"):
            u = urljoin(base, a["href"])
            if urlsplit(u).netloc != "www.monacodiesel.com.br" or not re.fullmatch(
                re.escape(BASE) + r"/[a-z0-9/-]+", u
            ):
                continue
            yield u, classificar(texto(a) + " " + urlsplit(u).path)
        for t in p.select("h1,h2,h3,option,img[alt]"):
            yield base, classificar(t.get("alt") or texto(t))

    def mapa():
        urls = list(paginas(ler(MAPA)))
        conferir(urls)
        for u in urls:
            yield u, classificar(urlsplit(u).path)
        # Priorizar campanhas comerciais. Links do mapa continuam visíveis mesmo com falha na ficha.
        for u in sorted(
            urls, key=lambda x: not NEGOCIO.search(normalizar(urlsplit(x).path))
        )[:12]:
            p = abrir(u)
            area = (
                p.select_one(".post-content") if "/blog/" in u else p.select_one("main")
            )
            yield u, classificar(texto(area))

    return {"monaco_" + k: loja(v) for k, v in LOJAS.items()} | {"monaco_mapa": mapa()}
