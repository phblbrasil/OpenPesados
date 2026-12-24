"""Estoques nacionais. Cada cartão precisa de uma ficha pública compatível."""

import json
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, redes, setores, vitrines
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .normalizacao import tracao
from .redes import conferir
from .uso import normalizar

PREFIXO = "marcas/nacional/"
ALVOS = (redes.VW_30, redes.VW_31, redes.ACCELO_817, redes.AXOR)
FONTES = {
    "maquinalista": ("Maquinalista", "Marketplace"),
    "acv": ("ACV Caminhões", "Revenda"),
    "rodorental": ("Rodorental", "Locadora"),
    "maggi": ("Maggi Mobility", "Locadora"),
}
ROTAS = {
    "maquinalista": (
        "www.maquinalista.com",
        r"/anuncio/(?:caminhao|caminhoes)-[a-z0-9-]+-(\d+)/",
    ),
    "acv": ("acvcaminhoes.com.br", r"/\?estoque=([a-z0-9-]+)"),
    "rodorental": ("rodorental.com.br", r"/produto/([a-z0-9-]+)/"),
    "maggi": ("maggimobility.com.br", r"/seminovos/(?:[a-z0-9-]+/){3}\d{4}/(\d+)"),
}
MAGGI = "https://maggimobility.com.br/seminovos"
RODO = "https://rodorental.com.br/categoria-produto/movimentacao-e-transporte/caminhao/"
ML = "https://www.maquinalista.com/caminhoes/"
FILTROS = {
    PREFIXO + codigo: {
        "fonte": "maquinas",
        "busca": codigo,
        "marca": marca,
        "titulo": titulo,
        "modelo": modelo,
    }
    for codigo, marca, titulo, modelo in [
        ("26459", "volkswagen", "VW 30320", redes.VW_30),
        ("1889", "volkswagen", "VW 31320", redes.VW_31),
        ("26127", "mercedes-benz", "MB 817", redes.ACCELO_817),
    ]
}
CONSULTAS = {
    "querotruck": {
        PREFIXO + termo: "https://querotruck.com.br/anuncios?page=1&titleContains="
        + termo
        for termo in ("817", "2545", "30320", "31320")
    },
    "denigris": {PREFIXO + "denigris": redes.DENIGRIS},
    "acv": {PREFIXO + "acv": "https://acvcaminhoes.com.br/?page_id=456"},
    "maggi": {PREFIXO + "maggi": MAGGI},
    "rodorental": {PREFIXO + "rodorental": RODO},
    "maquinas": {k: vitrines.endereco(b) for k, b in FILTROS.items()},
    "maquinalista": {
        PREFIXO + marca + "/" + str(n): ML
        + marca
        + "/"
        + (f"?page={n}" if n > 1 else "")
        for n in range(1, 30, 7)
        for marca in ("mercedes-benz", "volkswagen")
    },
}


def codigo(fonte, url):
    u = urlsplit(url)
    host, rota = ROTAS[fonte]
    m = re.fullmatch(rota, u.path + ("?" + u.query if u.query else ""))
    conferir(u.scheme == "https" and u.netloc == host and not u.fragment and m)
    return m[1]


def validar(r):
    chave = codigo(r["fonte"], r["url"])
    if r["fonte"] == "maquinalista":
        conferir(re.fullmatch(chave + r":[a-z0-9-]+", r["codigo"]))
    else:
        conferir(chave == r["codigo"])
    return True


def loja(r):
    try:
        validar(r)
    except (KeyError, ValueError):
        return "maquinalista"
    slug = r["codigo"].split(":")[1]
    return {
        "bhloc": "bhloc",
        "vorax-maquinas": "voraxmaquinas",
        "rodorental-maquinas-pesadas": "rodorental",
        "5x-maquinas": "maquinas/5x-maquinas-",
    }.get(slug, "maquinalista/" + slug)


def produto(p, url):
    (d,) = [
        x
        for s in p.select('script[type="application/ld+json"]')
        if isinstance(x := json.loads(s.text), dict) and x.get("@type") == "Product"
    ]
    o = d["offers"]
    conferir(d["url"] == o["url"] == url and d["category"] == "Caminhões")
    conferir(o["seller"]["@type"] == "Organization")
    m = re.fullmatch(
        r"https://www\.maquinalista\.com/([a-z0-9-]+)/", o["seller"]["url"]
    )
    conferir(m and p.select_one(f'a[href="https://maquinalista.com/{m[1]}"]'))
    return d, codigo("maquinalista", url) + ":" + m[1]


def descricao(r, p):
    f = r["fonte"]
    validar(r)
    if f == "maquinalista":
        d, chave = produto(p, r["url"])
        conferir(chave == r["codigo"])
        return d["description"]
    if f == "maggi":
        slug = urlsplit(r["url"]).path.removeprefix("/seminovos/")
        conferir(
            any(
                f'["slug","{slug}","c"]' in a.text.replace(chr(92) + '"', '"')
                for a in p.select("script")
            )
        )
        return texto(p.select_one(".vehicle-description__text"))
    conferir({a["href"] for a in p.select("link[rel=canonical][href]")} == {r["url"]})
    if f == "acv":
        return texto(p.select_one(".type-estoque p.wp-block-paragraph"))
    return texto(
        p.select_one(".summary .woocommerce-product-details__short-description")
    )


def compativel(alvo, nome, desc):
    s = normalizar(nome + " " + desc)
    if setores.INDISPONIVEL.search(s) or re.search(
        r"\b(?:zero (?:km|quilometro)|0km|0 km sem uso|sem uso|sucata|somente entrada)\b",
        s,
    ):
        return False
    if alvo == redes.AXOR:
        return axor2545.confirmar(nome + " " + desc)
    if alvo == redes.ACCELO_817:
        return not re.search(r"\b(?:1117|atego|axor|actros|atron)\b", s)
    codigos = re.findall(
        r"\b(?:v w|vw|volkswagen|constellation) (?:constellation )?(\d{2}) ?(\d{3})\b",
        s,
    )
    return all(alvo.endswith(a + "." + b) for a, b in codigos)


def maquinas(busca, p, ler):
    b = FILTROS[busca]

    def confirmar(a):
        return a["vlrPreco"] and compativel(
            b["modelo"], b["titulo"], a.get("dscObservacao") or ""
        )

    itens = []
    for r in vitrines.maquinas(b, p, ler, confirmar=confirmar):
        if not r or r["tipo_veiculo"] != vitrines.RIGIDO:
            continue
        if (r["km"] or 0) < 1000:
            r["km"] = None
        itens.append(dict(r, modelo=b["modelo"], tipo_ano="modelo"))
    return len(vitrines.dados(p)["veiculos"]), itens


def render_maggi(pg):
    """Conservar os cartões públicos de cada página antes de mudar de página."""
    seletor = 'a[href^="/seminovos/"]'
    pg.locator(seletor).first.wait_for(state="attached", timeout=16000)
    partes = []
    for n in range(1, 11):
        partes.extend(
            pg.locator(seletor).evaluate_all("nodes => nodes.map(n => n.outerHTML)")
        )
        proxima = pg.locator('button[aria-label="Go to next page"]:enabled')
        if not proxima.count():
            return "".join(partes)
        anterior = pg.locator(seletor).first.get_attribute("href")
        proxima.click(timeout=4000)
        pg.wait_for_function(
            "([s,h]) => document.querySelector(s)?.getAttribute('href') !== h && !!document.querySelector(s)",
            arg=[seletor, anterior],
            timeout=7000,
        )
    raise ValueError("Paginação incompleta da Maggi")


def catalogo(f, base, p, ler):
    if f == "maggi":
        cards = p.select('a[href^="/seminovos/"]')
        conferir(cards)
        for a in cards:
            if texto(a).startswith("CAMINHAO "):
                yield texto(a).split(" PREÇO")[0], a
        return
    if f == "acv":
        cards = p.select('a[href*="?estoque="]')
        conferir(cards)
        for a in cards:
            yield codigo(f, urljoin(base, a["href"])).replace("-", " "), a
        return
    inicio = int(base.partition("?page=")[2] or "1")
    base = base.split("?")[0]
    for n in range(inicio, 51):
        if f == "maquinalista":
            cards = p.select('a[href^="/anuncio/"]:has(h2)')
            prox = base + f"?page={n + 1}"
            seletor = "h2"
        else:
            cards = p.select("li.product a.woocommerce-LoopProduct-link")
            prox = base + f"page/{n + 1}/"
            seletor = "h3"
        conferir(cards)
        for a in cards:
            yield texto(a.select_one(seletor)), a
        if f == "maquinalista" and inicio < 29 and n == inicio + 6:
            return
        if f == "maquinalista":
            # O botão Próxima aponta para a página 2 inclusive na 8. A última
            # página é informada separadamente pelo catálogo de cada marca.
            finais = {
                int(m[1])
                for a in p.select('a[href*="page="]')
                if (
                    m := re.fullmatch(
                        re.escape(base) + r"\?page=(\d+)", urljoin(base, a["href"])
                    )
                )
                and "ultima" in normalizar(texto(a))
            }
            if not finais and n == 1 and not p.select_one('a[href*="page="]'):
                return
            conferir(len(finais) == 1)
            if n >= finais.pop():
                return
        elif not any(urljoin(base, a["href"]) == prox for a in p.select("a[href]")):
            return
        p = BeautifulSoup(ler(prox), "html.parser")
    raise ValueError("Paginação incompleta")


def ficha(f, url, nome, card, p, alvo):
    r = {"fonte": f, "codigo": codigo(f, url), "url": url}
    uf, cidade, km, corpo = "NI", "", None, ""
    if f == "maquinalista":
        d, r["codigo"] = produto(p, url)
        o = d["offers"]
        conferir(
            o["availability"] == "https://schema.org/InStock"
            and o["itemCondition"] == "https://schema.org/UsedCondition"
        )
        conferir(o["priceCurrency"] == "BRL" and nome == d["name"] == texto(p.h1))
        campos = {x["name"]: x["value"] for x in d["additionalProperty"]}
        ano = campos["Ano"]
        conferir(ano == str(d["productionDate"]) and nome.endswith(" " + ano))
        uf, cidade = campos["Estado"], campos["Cidade"]
        t = texto(p.h1.parent)
        conferir(uf in REGIOES and f"{cidade} - {uf}" in t)
        preco = valor(t)
        conferir(preco == valor(texto(card)) == o["price"] * 100)
        # O atributo estruturado mistura horas e km. Exigir a unidade visível.
        m = re.search(r"([\d.]+) km\b", t.removeprefix(nome), re.IGNORECASE)
        if m:
            km = int(m[1].replace(".", ""))
            conferir(km == int(campos.get("Horas de Uso", "-1")))
    elif f == "maggi":
        t = texto(p.select_one(".vehicle-price-box"))
        nome = texto(p.h1).split()[0] + " " + texto(p.h1.parent.select_one("p"))
        m = re.search(r"Ano (\d{4}/\d{4}) KM (\d+)\b", t)
        conferir(m and f"{m[1]} {m[2]} km" in texto(card))
        ano, km = m[1], int(m[2])
        preco = valor(t)
        conferir(preco == valor(texto(card)))
    elif f == "rodorental":
        conferir(p.select_one(".product.instock .summary") and texto(p.h1) == nome)
        preco = valor(texto(p.select_one(".summary .price")))
        conferir(preco == valor(texto(card.select_one(".price"))))
        t = texto(p.select_one(".summary"))
        m = re.search(r"\bano (\d{4})\b", t, re.IGNORECASE)
        conferir(m and ("unidades" not in t or "por unidade" in t))
        ano = m[1]
        if "basculante" in nome.lower():
            corpo = "Basculante"
    else:
        nome = texto(p.h1)
        t = (
            texto(p.select_one(".type-estoque"))
            .split(nome, 1)[-1]
            .partition("FALE CONOSCO")[0]
        )
        m = re.search(r"Ano: (\d{4}/\d{4}) KM: ([\d.]+)", t)
        conferir(m)
        ano, km = m[1], int(m[2].replace(".", ""))
        preco = valor(t)
    desc = descricao(r, p)
    if f == "maquinalista":
        # Descrições geradas apenas com o título não confirmam o uso.
        conferir(normalizar(desc) != normalizar(nome))
        if km:
            horas = re.findall(r"([\d.]+)\s*(?:hrs?|horas?)\b", desc.casefold())
            conferir(all(int(x.replace(".", "")) != km for x in horas))
            aproximados = re.findall(r"(\d+) mil km\b", desc.casefold())
            if any(abs(int(x) * 1000 - km) > 1000 for x in aproximados):
                km = None
    if f in ("acv", "rodorental"):
        loc = re.search(
            r"(?:encontra-se|inspeção) em ([A-Za-zÀ-ÿ .'-]+)/([A-Z]{2})\b",
            desc,
            re.IGNORECASE,
        )
        if loc:
            cidade, uf = loc[1], loc[2].upper()
    conferir(redes.modelo(nome) == alvo and compativel(alvo, nome, desc))
    conferir(uf in {*REGIOES, "NI"} and preco and (km is None or km > 1))
    ano, tipo = setores.ano(ano)
    eixos = tracao(nome + " " + desc, False)
    conferir(
        eixos or not re.search(r"\b[468]\s*[x×]\s*[246]\b", (nome + " " + desc).lower())
    )
    if f == "acv" and p.select_one(".type-estoque.tracao-4x2"):
        conferir(not eixos or eixos == "4x2")
        eixos = "4x2"
    if alvo == redes.AXOR:
        conferir(eixos == "6x2")
    return dict(
        r,
        modelo=alvo,
        ano_informado=ano,
        tipo_ano=tipo,
        km=km,
        uf=uf,
        cidade=cidade,
        tipo_veiculo=vitrines.CAVALO if alvo == redes.AXOR else vitrines.RIGIDO,
        tracao=eixos,
        carroceria=corpo,
        exibido_centavos=preco,
    )


def querotruck(p, ler):
    from .norte_nordeste import QT, conferir_qt

    cards = {a["href"]: texto(a) for a in p.select('a[href^="/anuncio/"]')}
    conferir(cards or "Nenhum resultado encontrado" in texto(p))
    itens = []
    for href, card in cards.items():
        if not re.fullmatch(r"/anuncio/truck-[a-z0-9-]+-\d{8}", href):
            continue
        if not re.search(
            r"ACCELO|AXOR (?:202[5-9]|25)|2545|3[01][. -]?320", card.upper()
        ):
            continue
        url = urljoin(QT, href)
        detalhe = BeautifulSoup(ler(url), "html.parser")
        r = conferir_qt(url, card, detalhe, nacional=True)
        if not r or r["modelo"] not in ALVOS or not r["exibido_centavos"]:
            continue
        desc = (
            texto(detalhe)
            .partition("Descrição do vendedor ")[2]
            .partition("Características Ano")[0]
        )
        if compativel(r["modelo"], texto(detalhe.h1), desc):
            itens.append(r)
    return len(cards), itens


def pesquisar(f, busca, html, ler):
    p = BeautifulSoup(html, "html.parser")
    if f == "maquinas":
        return maquinas(busca, p, ler)
    if f == "querotruck":
        return querotruck(p, ler)
    base = CONSULTAS[f][busca]
    vistos = set()
    itens = []
    for nome, a in catalogo(f, base, p, ler):
        url = urljoin(base, a["href"])
        if f == "maquinalista":
            url = url.split("?")[0]
        if url in vistos:
            continue
        vistos.add(url)
        alvo = redes.modelo(nome)
        if alvo not in ALVOS or setores.INDISPONIVEL.search(normalizar(texto(a))):
            continue
        codigo(f, url)
        try:
            detalhe = ler(url)
        except HTTPError as e:
            if e.code not in (404, 410):
                raise
            continue
        try:
            itens.append(
                ficha(f, url, nome, a, BeautifulSoup(detalhe, "html.parser"), alvo)
            )
        except ValueError:
            continue
    return len(vistos), itens
