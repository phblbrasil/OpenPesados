"""Vitrines nacionais de VW 30.320 e Accelo 817. A UF é a da oferta."""

import hashlib
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import redes, setores, vitrines
from .fontes_axor import texto
from .geografia import ESTADOS
from .normalizacao import tracao
from .redes import conferir
from .uso import normalizar

FONTES = {
    "olx": ("OLX", "Marketplace"),
    "mercadolivre": ("Mercado Livre", "Marketplace"),
}
OLX = "https://www.olx.com.br/autos-e-pecas/caminhoes?q="
VW = "https://lista.mercadolivre.com.br/veiculos/caminhoes/volkswagen/"
ML = "https://caminhao.mercadolivre.com.br/"
PREFIXO = "marcas/uf/"
CONSULTAS = {
    "olx": {PREFIXO + "817": OLX + "accelo%20817", PREFIXO + "30320": OLX + "30.320"},
    "mercadolivre": {
        PREFIXO + "vw": VW,
        PREFIXO + "bau": ML + "MLB-5488359497-vw-30320-2024-completo-bau-bitruck-_JM",
        PREFIXO + "chassi": ML
        + "MLB-7738772578-caminho-bitruck-8x2-vw-30320-2025-teto-alto-no-chassi-_JM",
    },
}
ALVOS = (redes.VW_30, redes.ACCELO_817)


def modelo(nome):
    nome = re.sub(r"^M\.\s*Benz\s*/", "Mercedes-Benz ", nome, flags=re.IGNORECASE)
    nome = re.sub(r"^Caminhão Bitruck (?:8x2 )?", "", nome, flags=re.IGNORECASE)
    alvo = redes.modelo(nome)
    if alvo in ALVOS and not re.search(
        r"\b(?:815|816|915|1016|1117|26[. -]?320|30[. -]?280|31[. -]?320)\b", nome
    ):
        return alvo
    return None


def codigo(fonte, url):
    u = urlsplit(url)
    conferir(u.scheme == "https" and not u.query and not u.fragment)
    if fonte == "olx":
        conferir(u.netloc in {uf.lower() + ".olx.com.br" for uf in ESTADOS})
        m = re.fullmatch(
            r"/[a-z0-9-]+/autos-e-pecas/caminhoes/[a-z0-9-]+-(\d{9,12})", u.path
        )
    else:
        conferir(fonte == "mercadolivre" and url.startswith(ML))
        m = re.fullmatch(r"/MLB-(\d+)-[a-z0-9-]+-_JM", u.path)
    conferir(m)
    return m[1]


def validar(r):
    ident = codigo(r["fonte"], r["url"])
    conferir(re.fullmatch(ident + r"(?::[a-f0-9]{20})?", r["codigo"]))
    return True


def vendedor(r):
    try:
        validar(r)
    except (KeyError, ValueError):
        return r["fonte"]
    _, _, id_loja = r["codigo"].partition(":")
    return r["fonte"] + ("/" + id_loja if id_loja else "")


def anuncio(fonte, url, p):
    ident = codigo(fonte, url)
    conferir({a["href"] for a in p.select("link[rel=canonical][href]")} == {url})
    (obj,) = [
        o
        for s in p.select('script[type="application/ld+json"]')
        if isinstance(o := json.loads(s.text), dict)
        and o.get("@type") == ("Product" if fonte == "olx" else "Vehicle")
    ]
    loja = None
    if fonte == "olx":
        dados = json.loads(p.select_one("script#__ADVIEW_STATE__").text)
        (a,) = (
            q["state"]["data"] for q in dados["queries"] if q["queryKey"][0] == "ad"
        )
        conferir(
            str(a["listId"]) == str(obj["identifier"]) == ident
            and obj["url"] == url
            and a["category"] == 2040
        )
        conferir(a["subject"] == obj["name"] and a["showPrice"])
        if a.get("professionalAd") is True:
            loja = a["user"].get("publicAccountId")
        desc = texto(BeautifulSoup(a.get("body") or "<div></div>", "html.parser"))
        # Algumas revendas encerram o texto com uma lista do restante do estoque.
        desc = re.split(
            r"\btemos outros modelos\b", desc, maxsplit=1, flags=re.IGNORECASE
        )[0].strip()
    else:
        a = obj["offers"]
        conferir(obj["sku"] == obj["productID"] == "MLB" + ident and a["url"] == url)
        conferir(obj["name"] == texto(p.select_one("main h1")))
        if "Loja com identidade verificada" in texto(p.select_one("main")):
            lojas = {
                x["href"]
                for x in p.select('a[href*="_CustId_"]')
                if re.fullmatch(
                    r"https://lista\.mercadolivre\.com\.br/veiculos/_CustId_\d+",
                    x["href"],
                )
            }
            if len(lojas) == 1:
                loja = lojas.pop()
        desc = texto(p.select_one(".ui-pdp-description__content"))
    if loja:
        # Manter somente uma chave opaca para comparar lojas do mesmo portal.
        ident += ":" + hashlib.sha256((fonte + "/" + loja).encode()).hexdigest()[:20]
    return ident, obj, a, desc


def descricao(r, p):
    ident, _, _, desc = anuncio(r["fonte"], r["url"], p)
    conferir(ident == r["codigo"])
    return desc


def ficha(fonte, url, p, card=None):
    from .nacional import compativel

    ident, obj, a, desc = anuncio(fonte, url, p)
    nome = obj["name"].strip()
    alvo = modelo(nome)
    conferir(alvo and compativel(alvo, nome, desc))
    conferir(
        not re.search(
            r"\b(?:agio|para locacao|para aluguel|entrada de|repasse de financiamento|assumir parcelas|cota de consorcio)\b",
            normalizar(nome + " " + desc),
        )
    )
    conferir(
        not re.search(
            r"anuncio (?:pausado|finalizado|expirado|removido|encerrado|indisponivel)",
            normalizar(texto(p)),
        )
    )
    oferta = obj["offers"]
    preco = int(oferta["price"])
    conferir(
        oferta["priceCurrency"] == "BRL"
        and preco > 0
        and preco == float(oferta["price"])
    )
    if fonte == "olx":
        local = a["location"]
        uf, cidade = local["uf"], local["municipality"]
        conferir(uf.lower() + ".olx.com.br" == urlsplit(url).hostname and cidade)
        campos = {v["name"]: v["value"] for v in a["properties"]}
        ano, km = int(campos["regdate"]), int(campos["mileage"])
        conferir(
            setores.preco(a["priceValue"])
            == setores.preco(texto(card.select_one("h3.olx-adcard__price")))
            == preco * 100
        )
        conferir(
            texto(card.select_one("h2")) == nome
            and nome in texto(p)
            and a["priceValue"] in texto(p)
        )
        conferir(
            cidade in texto(card)
            and f"{km:,} km {ano}".replace(",", ".") in texto(card)
        )
        conferir(km > 1)
        if km < 1000:
            km = None
    else:
        conferir(
            oferta["availability"] == "https://schema.org/InStock"
            and obj["itemCondition"] == "https://schema.org/UsedCondition"
        )
        conferir(
            setores.preco(texto(p.select_one(".ui-pdp-price__second-line")))
            == preco * 100
        )
        campos = {
            texto(x.select_one("th")): texto(x.select_one("td"))
            for x in p.select("main tr:has(th):has(td)")
        }
        conferir(
            campos["Marca"] == obj["brand"] == "Volkswagen"
            and modelo("Volkswagen " + campos["Modelo"].removeprefix("VW "))
            == alvo
            == redes.VW_30
        )
        ano, km = int(campos["Ano"]), setores.odometro(campos["Quilômetros"])
        conferir(
            km
            and texto(p.select_one(".ui-pdp-subtitle")).startswith(
                f"{ano} | " + campos["Quilômetros"]
            )
        )
        cidade, estado = texto(p.select_one(".ui-pdp-media__title--plain")).rsplit(
            ", ", 1
        )
        (uf,) = (k for k, v in ESTADOS.items() if v == estado)
        if uf == "SP" and cidade.startswith("São Paulo Zona "):
            cidade = "São Paulo"
        if card:
            conferir(texto(card) == nome)
    # O ano isolado não distingue fabricação de modelo. Não resolver contradições por inferência.
    anos = {int(x) for x in re.findall(r"\b20[012]\d\b", nome + " " + desc)}
    conferir(1900 <= ano <= 2100 and all(abs(x - ano) <= 1 for x in anos))
    if alvo == redes.ACCELO_817:
        conferir(
            not re.search(r"\baccelo[ -]?(?:815|816|915|1016|1117)\b", desc.casefold())
        )
    if alvo == redes.VW_30:
        conferir(not re.search(r"\b(?:(?:26|31)[. -]?320|30[. -]?280)\b", desc))
    if len(set(re.findall(r"R\$\s*([\d.]+)(?:,\d{2})?", desc))) > 1:
        raise ValueError("Várias configurações com preços diferentes")
    eixo = tracao(nome + " " + desc, False)
    conferir(
        eixo
        or not re.search(r"\b[468]\s*[x×]\s*[246]\b", (nome + " " + desc).casefold())
    )
    r = vitrines.registro(url, ident, uf, vitrines.RIGIDO, "", eixo, ano, km, preco)
    return dict(r, modelo=alvo, tipo_ano="informado", cidade=cidade)


def pesquisar(fonte, base, html, ler, *, uf_vw=None):
    p = BeautifulSoup(html, "html.parser")
    if fonte == "olx":
        cards = {
            a["href"]: a.find_parent("section")
            for a in p.select('section.olx-adcard a[href*="/caminhoes/"]:has(h2)')
        }
        vazio = normalizar(texto(p))
        conferir(
            cards
            or "nenhum resultado" in vazio
            or "nenhum anuncio foi encontrado" in vazio
        )
        if uf_vw:
            conferir(normalizar(texto(p.h1)).endswith(" " + normalizar(ESTADOS[uf_vw])))
    elif base == VW:
        cards = {
            a["href"].partition("#")[0]: a
            for a in p.select('a[href^="https://caminhao.mercadolivre.com.br/MLB-"]')
        }
        conferir(cards)
    else:
        cards = {base: None}
    itens = []
    for url, card in cards.items():
        if uf_vw:
            titulo = texto(card.select_one("h2"))
            if (
                modelo(titulo) != redes.VW_30
                or urlsplit(url).hostname != uf_vw.lower() + ".olx.com.br"
                or re.search(
                    r"\b(?:agio|aluguel|locacao|leilao|entrada)\b", normalizar(titulo)
                )
            ):
                continue
        if card and not modelo(
            texto(card.select_one("h2") if fonte == "olx" else card)
        ):
            continue
        if fonte == "olx" and re.search(r"\b[01] km 20\d{2}\b", texto(card)):
            continue
        codigo(fonte, url)
        try:
            detalhe = p if url == base else BeautifulSoup(ler(url), "html.parser")
        except HTTPError as e:
            if e.code not in (404, 410):
                raise
            continue
        try:
            itens.append(ficha(fonte, url, detalhe, card))
        except ValueError:
            continue
    return len(cards), itens
