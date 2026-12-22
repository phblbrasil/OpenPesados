"""Fichas individuais das buscas nacionais por marca."""

import json
import re
from html import unescape
from urllib.parse import urljoin, urlsplit

from . import setores
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .normalizacao import revisar_atributos, tracao
from .uso import normalizar
from .vitrines import CAVALO, INDEFINIDO, RIGIDO

AXOR = "M.BENZ/AXOR 2545S"
FONTES = {
    "selectrucks": ("SelecTrucks", "Concessionária"),
    "codema": ("Seminovos Scania · Codema, Cavese e Suvesa", "Concessionária"),
    "carrosp": ("CarroSP", "Marketplace"),
    "rodoeverton": ("Rodoeverton Seminovos", "Catálogo de transportadora"),
    "g10": ("G10 Seminovos", "Catálogo de transportadora"),
}
ROTAS = {
    "selectrucks": ("selectrucks.com.br", r"/caminhao-seminovo-usado/[a-z0-9-]+-(\d+)"),
    "codema": ("www.codemaseminovos.com.br", r"/estoque/[a-z0-9-]+-(\d+)"),
    "carrosp": (
        "www.carrosp.com.br",
        r"/comprar/(?:mercedes-benz|scania|volkswagen)/[a-z0-9./-]+/(\d+)/",
    ),
    "rodoeverton": (
        "www.rodoevertonseminovos.com.br",
        r"/19/DetalhesVeiculo\.aspx\?veiculo=(\d+)",
    ),
    "g10": ("www.g10seminovos.com.br", r"/produtos/([a-z0-9-]+)/"),
}


def modelo(nome):
    s = normalizar(nome.replace("×", "x"))
    s = re.sub(r"^scania scania ", "scania ", s)
    s = re.sub(r"^vw volkswagen ", "vw ", s)
    s = re.sub(r"^volkswagen delivery prime ", "volkswagen delivery ", s)
    s = re.sub(r"\b[ab]?([468]x[246])[tr]?\b", r"\1", s)
    if s.startswith("daf xf "):
        s = re.sub(r"\b(fts|ftt)(?=480\b|530\b)", r"\1 ", s)
        if revisar_atributos(s.upper(), tracao(s, False), ""):
            return None
    if re.search(r"\b2545", s):
        if not re.search(r"\baxor 2545 ?s\b", s) or re.search(
            r"\b(?:actros|ls|l s|25(?:40|44|46|48|50|51|53))\b", s
        ):
            return None
        if re.search(r"\b[468]\s*x\s*[246]\b", s) and tracao(s, False) != "6x2":
            return None
    return setores.modelo(s)


def eixos(s):
    s = re.sub(r"\b[ab]?([468]x[246])[tr]?\b", r"\1", s.lower().replace("×", "x"))
    return tracao(s, False)


def endereco(fonte, base, href):
    url = urljoin(base, href)
    if fonte == "g10":
        url = url.split("?", 1)[0]
    host, rota = ROTAS[fonte]
    partes = urlsplit(url)
    alvo = partes.path + ("?" + partes.query if partes.query else "")
    m = re.fullmatch(rota, alvo)
    if not (
        m
        and partes.netloc == host
        and partes.scheme == "https"
        and not partes.fragment
        and ".." not in partes.path
    ):
        raise ValueError("Endereço de ficha fora do catálogo")
    return m[1], url


def codema_nome(titulo):
    # RH é a forma usada pela loja na vitrine. A ficha precisa confirmar R.
    return re.sub(r"^(?:scania )?rh ?(\d{3})\b", r"scania r\1", normalizar(titulo))


def cartoes(fonte, base, p):
    if fonte == "selectrucks":
        cards = p.select("article.est-card")
        if not cards or not re.fullmatch(
            rf"{len(cards)} veículos? encontrados?", texto(p.select_one("p.est-count"))
        ):
            raise ValueError("Catálogo incompleto")
        for card in cards:
            if card.get("data-tipo") == "Seminovo":
                nome = " ".join(texto(n) for n in card.select(".est-tt,.est-ver"))
                yield card.select_one("a.est-cta")["href"], nome, card
    elif fonte == "codema":
        cards = p.select("a.c-stock-card__body-vdp-link[href]")
        if not cards or not re.search(
            rf"\b{len(cards)} resultados?\b", normalizar(texto(p))
        ):
            raise ValueError("Estoque Scania incompleto")
        for card in cards:
            yield (
                card["href"],
                codema_nome(texto(card.select_one(".c-stock-card__title"))),
                card,
            )
    elif fonte == "carrosp":
        # A vitrine repete o mesmo veículo nas versões para celular e computador.
        links = {}
        for a in p.select('a[href*="/comprar/"]'):
            u = urljoin(base, a["href"])
            titulo = texto(a)
            if re.match(
                r"^(?:mercedes[- ]benz|scania|volkswagen)\b", titulo, re.IGNORECASE
            ):
                links[u] = (titulo, a)
        if not links:
            raise ValueError("Vitrine CarroSP ausente")
        for url, (titulo, a) in links.items():
            yield url, titulo, a
    elif fonte == "rodoeverton":
        cards = p.select(".cards .card")
        if not cards:
            raise ValueError("Estoque da transportadora ausente")
        for card in cards:
            yield (
                card.select_one("a.card-link")["href"],
                texto(card.select_one(".card-title")),
                card,
            )
    elif fonte == "g10":
        links = p.select(".js-item-product a.js-item-name[href]")
        if not links:
            raise ValueError("Catálogo de caminhões ausente")
        for a in links:
            yield a["href"], texto(a), a
    else:
        raise ValueError("Fonte desconhecida")


def veiculo(p, fonte):
    candidatos = []
    for bloco in p.select('script[type="application/ld+json"]'):
        j = json.loads(bloco.get_text())
        for v in j if isinstance(j, list) else [j]:
            tipo = v.get("@type")
            if fonte == "codema" and isinstance(tipo, list) and "Car" in tipo:
                candidatos.append(v)
            if fonte == "carrosp" and tipo == "Vehicle":
                candidatos.append(v)
            if (
                fonte == "g10"
                and tipo == "WebPage"
                and v.get("mainEntity", {}).get("@type") == "Product"
            ):
                candidatos.append(v["mainEntity"])
    (item,) = candidatos
    return item


def descricao(fonte, p):
    if fonte == "selectrucks":
        bloco = p.select_one(".ein-sobre > .ein-desc")
    elif fonte == "codema":
        return (veiculo(p, fonte).get("description") or "").split(
            "Telefones para contatos"
        )[0]
    elif fonte == "carrosp":
        bloco = next(
            (
                x.find_next_sibling("p")
                for x in p.select("h2")
                if normalizar(texto(x)) == "descricao"
            ),
            None,
        )
    elif fonte == "rodoeverton":
        bloco = p.select_one(".product-description .desc-text")
    else:
        bloco = p.select_one("div.product-description")
    return texto(bloco) if bloco else ""


def selec(p, card):
    nome = texto(p.select_one("h1.ein-h1"))
    local, anos, km = [texto(x) for x in p.select(".ein-meta li")]
    tecnica = texto(p.select_one("dl.ein-fg"))
    dinheiro = valor(texto(p.select_one(".ein-preco-v")))
    uf = re.search(r"\(([A-Z]{2})\)$", local)
    if not (
        uf
        and local == texto(card.select_one(".est-loc"))
        and texto(card.select_one(".est-specs")).startswith(f"{anos} {km} ")
        and f"Ano {anos} KM {km}" in tecnica
        and f"Cidade {local}" in tecnica
        and dinheiro == int(card["data-preco"]) * 100
        and eixos(tecnica) == eixos(nome)
    ):
        raise ValueError("Ficha técnica da SelecTrucks divergente")
    return nome, anos, km, dinheiro, uf[1], eixos(tecnica), INDEFINIDO


def estruturada(p, card, url, fonte):
    v = veiculo(p, fonte)
    o = v["offers"]
    if (
        o["url"] != url
        or o["priceCurrency"] != "BRL"
        or not o["availability"].endswith("/InStock")
    ):
        raise ValueError("Oferta não disponível")
    preco = str(o["price"])
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", preco):
        raise ValueError("Preço estruturado fora do padrão em reais")
    reais, _, centavos = preco.partition(".")
    dinheiro = int(reais) * 100 + int(centavos.ljust(2, "0"))
    nome = unescape(v["name"])
    if fonte == "g10":
        s = normalizar(descricao(fonte, p))
        m = re.search(r"ano de fabricacao (\d{4}) ano do modelo (\d{4})", s)
        if not m or normalizar(texto(p.select_one("h1.product-name"))) != normalizar(
            nome
        ):
            raise ValueError("Ano ou modelo da frota divergente")
        km = re.search(r"quilometragem (\d+) km\b", s)
        return (
            nome,
            "/".join(m.groups()),
            km[1] if km else "",
            dinheiro,
            "NI",
            eixos(nome),
            INDEFINIDO,
        )
    km = str(v["mileageFromOdometer"]["value"])
    ano = str(v["vehicleModelDate"])
    if (
        not v["mileageFromOdometer"]["unitCode"] == "KMT"
        or not km.isdecimal()
        or int(km) <= 1
        or not (o.get("itemCondition") or v.get("itemCondition", "")).endswith(
            "/UsedCondition"
        )
    ):
        raise ValueError("Condição ou odômetro divergente")
    if fonte == "codema":
        anos = f"{v['productionDate']}/{ano}"
        titulo = codema_nome(texto(p.select_one("h1.vehicle-detail-version")))
        if not (
            v["url"] == url
            and modelo(titulo) == modelo(nome)
            and v["brand"]["name"].lower() == "scania"
            and modelo("Scania " + v["model"]) == modelo(nome)
            and texto(card.select_one(".c-stock-card__year")) == anos
            and setores.odometro(texto(card.select_one(".c-stock-card__km"))) == int(km)
            and valor(texto(card.select_one(".c-stock-card__price"))) == dinheiro
            and eixos(titulo) == eixos(v["vehicleConfiguration"])
        ):
            raise ValueError("Dados da concessionária divergentes")
        # A concessionária no cadastro pode ser diferente do local do veículo.
        cidade = normalizar(texto(card.select_one(".c-stock-card__location")))
        s = normalizar(v.get("description", ""))
        m = re.search(
            r"\bveiculo localizado "
            + re.escape(cidade)
            + r" (santa catarina|rio grande do sul|[a-z]{2})\b",
            s,
        )
        uf = (
            {"santa catarina": "SC", "rio grande do sul": "RS"}.get(m[1], m[1].upper())
            if m
            else "NI"
        )
        return (
            nome,
            anos,
            km,
            dinheiro,
            uf if uf in REGIOES else "NI",
            eixos(titulo),
            CAVALO,
        )
    visiveis = [texto(x) for x in p.select("p.mb-0")]
    uf = re.search(r"/([A-Z]{2})$", visiveis[3])
    if not (
        uf
        and modelo(texto(p.select_one("h1.desktop"))) == modelo(nome)
        and visiveis[1] == ano
        and valor(visiveis[0]) == dinheiro
        and re.search(
            rf"\b{int(km):,} km\b".replace(",", "."), visiveis[2], re.IGNORECASE
        )
    ):
        raise ValueError("Ficha do CarroSP divergente")
    return nome, ano, km, dinheiro, uf[1], eixos(nome), INDEFINIDO


def rodo(p, card):
    nome = texto(p.select_one("h1.product-model"))
    v = {
        texto(x.strong): texto(x).removeprefix(texto(x.strong)).strip()
        for x in p.select(".product-specs p")
        if x.strong
    }
    anos = v["Ano"] + "/" + v["Ano do Modelo"]
    dinheiro = valor(texto(p.select_one(".price-current")))
    if anos not in nome or valor(texto(card.select_one(".card-price"))) != dinheiro:
        raise ValueError("Ficha da transportadora divergente")
    tipo = CAVALO if v.get("Carroceria") == "Cavalo Mecânico" else INDEFINIDO
    return (
        nome,
        anos,
        v.get("Quilometragem", ""),
        dinheiro,
        "NI",
        eixos(v.get("Tração", "")),
        tipo,
    )


def ficha(fonte, url, codigo, titulo, card, p):
    if {x["href"] for x in p.select("link[rel=canonical][href]")} != {url}:
        raise ValueError("Endereço canônico divergente")
    if fonte == "selectrucks":
        dados = selec(p, card)
    elif fonte == "rodoeverton":
        dados = rodo(p, card)
    else:
        dados = estruturada(p, card, url, fonte)
    nome, anos, km, preco, uf, tracao_lida, tipo = dados
    alvo = modelo(titulo)
    if (
        not alvo
        or modelo(nome) != alvo
        or uf not in {*REGIOES, "NI"}
        or not preco
        or preco <= 0
    ):
        raise ValueError("Identificação ou preço divergente")
    if (eixos(titulo) and tracao_lida != eixos(titulo)) or (
        alvo == AXOR and tracao_lida != "6x2"
    ):
        raise ValueError("Tração divergente")
    desc = normalizar(descricao(fonte, p))
    if setores.INDISPONIVEL.search(desc) or re.search(
        r"\b(?:zero quilometro|0 km sem uso|somente entrada)\b", desc
    ):
        raise ValueError("Veículo indisponível ou fora da amostra")
    ano, tipo_ano = setores.ano(anos)
    leitura = setores.odometro(km)
    if km and (leitura or 0) <= 1:
        raise ValueError("Leitura ausente ou atípica no campo de quilometragem")
    if alvo.startswith(("M.BENZ/ACCELO", "M.BENZ/ATEGO")):
        tipo = RIGIDO
    if alvo == AXOR:
        tipo = CAVALO
    return {
        "codigo": codigo,
        "url": url,
        "uf": uf,
        "tipo_veiculo": tipo,
        "carroceria": "",
        "tracao": tracao_lida,
        "ano_informado": ano,
        "tipo_ano": tipo_ano,
        "km": leitura,
        "exibido_centavos": preco,
        "modelo": alvo,
    }
