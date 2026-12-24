"""Canais de ofertas no Norte e Nordeste. O estoque ampliado da Scania é separado."""

import json
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import ofertas_marcas as fichas
from . import para, portais_regionais, redes
from .fontes_axor import texto, valor
from .geografia import ESTADOS
from .uso import normalizar
from .vitrines import CAVALO, INDEFINIDO, RIGIDO, registro

UFS = {
    "BA": 29,
    "TO": 17,
    "PA": 15,
    "MA": 21,
    "CE": 23,
    "PE": 26,
    "RO": 11,
    "AM": 13,
    "RN": 24,
    "PB": 25,
    "PI": 22,
    "SE": 28,
    "AL": 27,
    "AC": 12,
    "AP": 16,
    "RR": 14,
}
SCANIA_R = (
    "SCANIA/R 460",
    "SCANIA/R560",
    "SCANIA/R 420",
    "SCANIA/R 450",
    "SCANIA/R 540",
)
VW_ADICIONAIS = ("VW TRUCK E BUS/31.320", "VW TRUCK E BUS/30.320")
ACCELO_817 = "M.BENZ/ACCELO 817"
PRINCIPAIS = (redes.AXOR, redes.ACCELO, redes.VW, *SCANIA_R, *VW_ADICIONAIS, ACCELO_817)
# Nomes adicionais literais. Não converter R 450 em R 460 nem RN em R.
OUTROS = {
    f"SCANIA/{serie} {pot}"
    for serie in ("R", "G", "RN", "RH", "GN")
    for pot in (410, 420, 440, 450, 460, 480, 500, 540, 560)
    if serie != "R" or pot not in (420, 450, 460, 540, 560)
}
BRAVO = "https://seminovos.bravocm.com.br/veiculos/"
RECHE = "https://recheseminovos.com.br/estoque?categoria=caminhao"
SCANIA = "https://www.seminovosscania.com.br/fahrzeuge?vs=1&sectio=1&contry=BR&referrer=startseite"
LOJAS = {
    "cavalheiro": ("www.seminovoscavalheiro.com.br", "Vilhena", "RO"),
    "daniel_rn": ("www.danielcaminhoes.com.br", "Mossoró", "RN"),
}
FONTES = {
    "bravo_ba": ("Seminovos Bravo", "Concessionária"),
    "reche_am": ("Reche Seminovos", "Locadora"),
    "cavalheiro": ("Seminovos Cavalheiro", "Catálogo de transportadora"),
    "daniel_rn": ("Daniel Caminhões e Carretas", "Revenda"),
    "rede_scania": ("Seminovos Scania Brasil", "Rede de concessionárias"),
}
ROTAS = {
    "bravo_ba": ("seminovos.bravocm.com.br", r"/veiculos/([a-z0-9-]+)/"),
    "reche_am": ("recheseminovos.com.br", r"/estoque/([a-z0-9-]+-[a-f0-9]{8})"),
    "rede_scania": (
        "www.seminovosscania.com.br",
        r"/fahrzeug\?[a-zA-Z0-9.+_%-]+&vehicle=(\d+)&referrer=fahrzeuge",
    ),
    **{
        f: (s[0], r"/15/DetalhesVeiculo\.aspx\?&veiculo=(\d+)")
        for f, s in LOJAS.items()
    },
}
PREFIXO = "marcas/norte/"
CONSULTAS = {
    "bravo_ba": {PREFIXO + "bravo": BRAVO},
    "reche_am": {PREFIXO + "reche": RECHE},
    "cavalheiro": {
        PREFIXO
        + "caminhoes": "https://www.seminovoscavalheiro.com.br/15/Estoque.aspx?tipo=1"
    },
    "daniel_rn": {
        PREFIXO
        + "caminhoes": "https://www.danielcaminhoes.com.br/15/estoque.aspx?tipo=1"
    },
    "rede_scania": {PREFIXO + "cavalos": SCANIA},
    # O filtro anterior do Pará busca outras versões. As chaves são distintas.
    "mercadocaminhoes": {
        PREFIXO + uf: para.MERCADO + "buscar?state_id=" + str(i)
        for uf, i in UFS.items()
    },
    "napista": {},
}
FILTROS = {}
for uf in UFS:
    for termo, alvos in (
        ("scania", (*SCANIA_R, *sorted(OUTROS))),
        ("volkswagen", (redes.VW, *VW_ADICIONAIS)),
        ("mercedes-benz-accelo", (redes.ACCELO, ACCELO_817)),
        ("mercedes-benz-axor", (redes.AXOR,)),
    ):
        prefixo = "pesados/" if termo.startswith("mercedes") else ""
        caminho = prefixo + uf.lower() + "/" + termo
        chave = PREFIXO + caminho
        CONSULTAS["napista"][chave] = portais_regionais.NAPISTA + caminho
        FILTROS[chave] = {
            "uf": uf,
            "modelos": alvos,
            "termo": (prefixo + termo).replace("/", " ").replace("-", " ")
            + " em "
            + uf,
        }


def conferir(ok):
    if not ok:
        raise ValueError("Vitrine ou ficha regional divergente")


def modelo(nome):
    if para.INATIVO.search(nome):
        return None
    s = normalizar(nome)
    if s.startswith("scania "):
        ms = re.findall(r"\b(?:rn?|rh|gn?) ?\d{3}\b", s)
        if len(ms) != 1 or re.search(r"\b(?:volvo|mercedes|daf|vw|volkswagen)\b", s):
            return None
        m = re.match(r"scania (rn?|rh|gn?) ?(\d{3})\b", s)
        if not m or re.search(r"\b(?:4[1-8]0|500|540|560)\b", s[m.end() :]):
            return None
        nome_extra = "SCANIA/" + m[1].upper() + " " + m[2]
        if nome_extra in OUTROS:
            return nome_extra
    return fichas.modelo(nome)


def codigo(fonte, url):
    host, rota = ROTAS[fonte]
    u = urlsplit(url)
    m = re.fullmatch(rota, u.path + ("?" + u.query if u.query else ""))
    conferir(
        u.scheme == "https"
        and u.netloc == host
        and not u.fragment
        and ".." not in url
        and m
    )
    return m[1]


def km(s):
    m = re.fullmatch(r"(\d+|\d{1,3}(?:\.\d{3})+) ?km", s.lower())
    conferir(m)
    return int(m[1].replace(".", ""))


def linha(
    url,
    ident,
    uf,
    nome,
    ano,
    leitura,
    preco,
    *,
    tipo=INDEFINIDO,
    eixos="",
    ano_tipo="modelo",
    criterio="anuncio",
):
    alvo = modelo(nome)
    conferir(alvo in PRINCIPAIS or alvo in OUTROS or alvo == "VW TRUCK E BUS/11.180")
    conferir(uf in UFS and preco and preco > 0 and (leitura is None or leitura > 1))
    titulo = fichas.eixos(nome)
    conferir(not (eixos and titulo and titulo != eixos))
    eixos = eixos or titulo
    if alvo == redes.AXOR:
        conferir(eixos == "6x2")
        tipo = CAVALO
    if alvo in (redes.ACCELO, "VW TRUCK E BUS/11.180"):
        tipo = RIGIDO
    r = registro(url, ident, uf, tipo, "", eixos, ano, leitura, str(preco // 100))
    return dict(
        r, exibido_centavos=preco, modelo=alvo, tipo_ano=ano_tipo, criterio_uf=criterio
    )


def esquema(p, tipo):
    itens = [
        json.loads(t.string)
        for t in p.select('script[type="application/ld+json"]')
        if t.string
    ]
    achados = [x for x in itens if isinstance(x, dict) and x.get("@type") == tipo]
    conferir(len(achados) == 1)
    return achados[0]


def reche(p):
    lista = esquema(p, "ItemList")
    cards = {urljoin(RECHE, a["href"]): a for a in p.select('a[href*="/estoque/"]')}
    itens = lista["itemListElement"]
    conferir(len(cards) == len(itens) == int(lista["numberOfItems"]))
    for x in itens:
        a = cards[x["url"]]
        conferir(x["name"] in texto(a))
        yield x["name"], x["url"], a


def ficha_reche(nome, url, c, a, p, ler):
    x = esquema(p, "Product")
    oferta = x["offers"]
    conferir(
        x["name"] == nome
        and x["url"] == url
        and x["brand"]["name"] + " " + texto(p.h1) == nome
    )
    conferir(
        oferta["availability"] == "https://schema.org/InStock"
        and oferta["priceCurrency"] == "BRL"
        and x["itemCondition"] == "https://schema.org/UsedCondition"
        and oferta["itemCondition"] == x["itemCondition"]
    )
    props = {r["name"]: r for r in x["additionalProperty"]}
    ano = int(props["vehicleModelDate"]["value"])
    fab = int(props["anoFabricacao"]["value"])
    leitura = int(props["mileage"]["value"])
    preco = valor(texto(a))
    conferir(
        ano - fab in (0, 1)
        and props["mileage"]["unitCode"] == "KMT"
        and props["bodyType"]["value"] == "Caminhão"
    )
    conferir(preco and oferta["price"] == f"{preco // 100}.00" and preco % 100 == 0)
    local = p.find(string=re.compile("Esse veículo se encontra em", re.IGNORECASE))
    conferir(local)
    campo = local.parent.parent
    endereco = normalizar(texto(campo.select_one("p:last-of-type")))
    for t in (texto(a), texto(p.select_one("main"))):
        conferir(f"{fab} / {ano}" in t and f"{leitura:,} km".replace(",", ".") in t)
    conferir(preco == valor(texto(campo.parent)))
    # Só a loja explicitamente vinculada à unidade, nunca o endereço geral do rodapé.
    lojas = {urljoin(RECHE, t["href"]) for t in p.select('a[href^="/lojas/"]')}
    for loja in sorted(lojas):
        conferir(
            re.fullmatch(r"https://recheseminovos\.com\.br/lojas/[a-z0-9-]+", loja)
        )
        info = esquema(BeautifulSoup(ler(loja), "html.parser"), "AutoDealer")
        local = info["address"]
        if info["url"] == loja and normalizar(local["streetAddress"]) == endereco:
            conferir(
                local["addressLocality"] == "Manaus" and local["addressRegion"] == "AM"
            )
            return linha(url, c, "AM", nome, ano, leitura, preco)
    raise ValueError("Loja da oferta não confirmada")


def bravo(p):
    cards = p.select('a.item[href*="/veiculos/"]')
    conferir(cards)
    for a in cards:
        spans = a.select("span")
        conferir(len(spans) >= 3)
        if texto(spans[0]).endswith("BA"):
            yield texto(spans[2]), urljoin(BRAVO, a["href"]), a


def ficha_bravo(nome, url, c, a, p, ler):
    parte = p.select_one(".section-single-content .container-left")
    conferir(parte and texto(parte.h1) == nome)
    local = texto(parte.select_one(".single-contato h5"))
    conferir(local == texto(a.select_one("span")) and local.endswith("BA"))
    dados = {
        normalizar(texto(t.h3)): texto(t.p)
        for t in parte.select(".text")
        if t.h3 and t.p
    }
    ano = dados["ano modelo"]
    leitura = dados["quilometragem"]
    preco = valor(texto(parte.select_one(".price")))
    conferir(
        re.fullmatch(r"20\d\d", ano)
        and ano in texto(a)
        and leitura in texto(a)
        and valor(texto(a)) == preco
    )
    return linha(url, c, "BA", nome, int(ano), km(leitura), preco)


def total_loja(p):
    total = re.fullmatch(
        r"Localizados? (\d+) veículos?", texto(p.select_one("h1.search__params"))
    )
    conferir(total)
    return int(total[1])


def lojas(fonte, p, ler):
    # As vitrines gerais param na 12ª oferta. Abrir os filtros de marca publicados.
    base = next(iter(CONSULTAS[fonte].values()))
    total = total_loja(p)
    filtros = {}
    for a in p.select('a[href*="&marca="]'):
        url = urljoin(base, a["href"])
        conferir(re.fullmatch(re.escape(base) + r"&marca=\d+", url))
        campo = texto(a).rsplit(" ", 1)
        conferir(len(campo) == 2 and campo[1].isdigit())
        filtros[url] = (normalizar(campo[0]), int(campo[1]))
    conferir(sum(n for _, n in filtros.values()) == total)
    for url, (marca, quantidade) in filtros.items():
        if marca not in ("scania", "mercedes benz", "volkswagen"):
            continue
        vitrine = BeautifulSoup(ler(url), "html.parser")
        cards = vitrine.select('a.card[href*="DetalhesVeiculo.aspx"]')
        conferir(total_loja(vitrine) == quantidade == len(cards))
        for item in cards:
            nome = texto(item.select_one(".card__title"))
            yield nome, urljoin(base, item["href"]), item


def ficha_loja(nome, url, c, a, p, ler):
    _, cidade, uf = next(s for s in LOJAS.values() if s[0] == urlsplit(url).netloc)
    end = esquema(p, "AutoDealer")["address"]
    estado = normalizar(ESTADOS[uf])
    conferir(
        normalizar(end["addressRegion"]) == estado
        and normalizar(end["addressLocality"]) == normalizar(cidade)
    )
    local = normalizar(texto(p.select_one("address.vehicle__store__address")))
    conferir(normalizar(cidade) + " " + estado in local)
    conferir(texto(p.select_one(".vehicle__title")) == nome)
    dados = {
        normalizar(texto(t).removesuffix(texto(t.strong))): texto(t.strong)
        for t in p.select(".vehicle__technical__information h2")
        if t.strong
    }
    ano = int(dados["ano do modelo"])
    fab = int(dados["ano"])
    conferir(ano - fab in (0, 1) and nome.endswith(f"{fab}/{ano}"))
    eixos = fichas.eixos(dados["tracao"])
    conferir(eixos and eixos == fichas.eixos(texto(a)))
    preco = valor(texto(p.select_one(".vehicle__sell__value")))
    conferir(preco == valor(texto(a.select_one(".card__sell__value"))))
    leituras = [
        texto(t)
        for t in a.select(".card__technical__information__value")
        if re.fullmatch(r"[\d.]+", texto(t))
    ]
    odometro = dados.get("quilometragem")
    conferir(leituras == ([odometro] if odometro else []))
    leitura = km(odometro + " km") if odometro else None
    tipo = CAVALO if dados["tracao"].lower().startswith("cavalo ") else INDEFINIDO
    return linha(
        url,
        c,
        uf,
        nome,
        ano,
        leitura,
        preco,
        eixos=eixos,
        tipo=tipo,
        criterio="loja_da_ficha",
    )


def descricao(fonte, p):
    if fonte == "reche_am":
        return esquema(p, "Product").get("description", "")
    if fonte in LOJAS:
        el = p.select_one(".vehicle__details__content")
        return texto(el) if el else ""
    return ""


def pesquisar(fonte, busca, html, ler, vistos):
    p = BeautifulSoup(html, "html.parser")
    if fonte == "napista":
        return portais_regionais.napista(
            FILTROS[busca], p, ler, vistos, nacional=True, reconhecer=modelo
        )
    if fonte == "mercadocaminhoes":
        uf = busca.removeprefix(PREFIXO)

        def alvo(nome):
            m = modelo(nome)
            return m if m in PRINCIPAIS or m in OUTROS else None

        def montar(url, c, nome, ano, leitura, preco):
            return linha(
                url,
                c,
                uf,
                nome,
                int(ano),
                km(leitura + " km"),
                preco,
                ano_tipo="informado",
            )

        return para.mercado(
            p,
            lambda u: BeautifulSoup(ler(u), "html.parser"),
            estado=ESTADOS[uf],
            ibge=str(UFS[uf]),
            reconhecer=alvo,
            montar=montar,
        )
    if fonte in LOJAS:
        cards = lojas(fonte, p, ler)
        verificar = ficha_loja
    elif fonte == "bravo_ba":
        cards = bravo(p)
        verificar = ficha_bravo
    elif fonte == "reche_am":
        cards = reche(p)
        verificar = ficha_reche
    elif fonte == "rede_scania":
        from .seminovos_scania import cartoes, ficha

        cards = cartoes(p)
        verificar = ficha
    else:
        raise ValueError("Canal não mapeado")
    itens = []
    abertas = set()
    total = 0
    for nome, url, a in cards:
        total += 1
        alvo = modelo(nome)
        if (
            alvo not in PRINCIPAIS
            and alvo not in OUTROS
            and not (fonte == "reche_am" and alvo == "VW TRUCK E BUS/11.180")
        ):
            continue
        c = codigo(fonte, url)
        if (fonte, c) in vistos or c in abertas:
            continue
        abertas.add(c)
        try:
            detalhe = BeautifulSoup(ler(url), "html.parser")
        except HTTPError as exc:
            if exc.code in (404, 410):
                continue
            raise
        canonica = detalhe.select_one('link[rel="canonical"][href]')
        if canonica and canonica["href"] != url:
            continue
        if para.INATIVO.search(descricao(fonte, detalhe)):
            continue
        try:
            item = verificar(nome, url, c, a, detalhe, ler)
        except ValueError:
            # A ficha pode ter sido alterada depois da publicação do cartão.
            continue
        itens.append(item)
    return total, itens
