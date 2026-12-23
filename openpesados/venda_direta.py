"""Vitrines nacionais de venda direta e de renovação. Sem atribuir a origem pelo canal."""

import hashlib
import json
import re
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import bancos, ofertas_marcas, redes, setores, volksconfia
from .fontes_axor import texto, valor
from .redes import conferir
from .uso import normalizar
from .vitrines import RIGIDO

PREFIXO = "marcas/direta/"
FONTES = {
    "addiante": ("Addiante Seminovos", "Locadora"),
    "volksconfia": ("VolksConfia", "Loja da montadora"),
    "cosmar": ("Cosmar Mercedes-Benz", "Concessionária"),
    "peres_diesel": ("Peres Diesel Mercedes-Benz", "Concessionária"),
    "tiete": ("Tietê Volkswagen", "Concessionária"),
    "sulpasso": ("Sulpasso Volkswagen", "Concessionária"),
}
ESTOQUES = {
    "addiante": "https://addianteseminovos.com.br/seminovos/veiculos",
    "volksconfia": volksconfia.BASE,
    "cosmar": "https://www.cosmar.com.br/seminovos",
    "peres_diesel": "https://www.peresdieselseminovos.com.br/19/Estoque.aspx",
    "tiete": "https://www.tiete.com.br/?page_id=2485",
    "sulpasso": "https://www.sulpassocaminhoes.com.br/seminovos.html",
}
CONSULTAS = {f: {PREFIXO + f: url} for f, url in ESTOQUES.items()}
CONSULTAS["leilo"] = {PREFIXO + "pesados": bancos.LEILO}
CONSULTAS["todosleiloes"] = {
    PREFIXO + nome: bancos.TODOS + caminho for nome, caminho in bancos.FAMILIAS.items()
}
ROTAS = {
    "addiante": ("addianteseminovos.com.br", r"/seminovos/[a-z0-9-]+"),
    "volksconfia": ("www.volksconfia.com.br", r"/vehicle/(\d+)"),
    "cosmar": ("www.cosmar.com.br", r"/seminovos/[a-z0-9-]+-(\d+)"),
    "peres_diesel": (
        "www.peresdieselseminovos.com.br",
        r"/19/DetalhesVeiculo\.aspx\?veiculo=(\d+)",
    ),
    "tiete": ("www.tiete.com.br", r"/seminovos/([a-z0-9-]+-\d+)"),
    "sulpasso": (
        "www.sulpassocaminhoes.com.br",
        r"/seminovos/16-seminovos/produtos/(\d+)-[a-z0-9-]+\.html",
    ),
}
ATEGO = ("M.BENZ/ATEGO 1719", "M.BENZ/ATEGO 2429", "M.BENZ/ATEGO 3033")


def endereco(fonte, href):
    url = urljoin(ESTOQUES[fonte], href)
    u = urlsplit(url)
    host, rota = ROTAS[fonte]
    m = re.fullmatch(rota, u.path + ("?" + u.query if u.query else ""))
    conferir(u.scheme == "https" and u.netloc == host and not u.fragment and m)
    return url, m[1] if m.groups() else None


def nome_com_marca(nome):
    s = normalizar(nome).removeprefix("caminhao ")
    if re.match(r"^(?:axor|accelo|atego)\b", s):
        return "Mercedes-Benz " + s
    if re.match(r"^(?:constellation )?18 ?260\b", s):
        return "Volkswagen " + s
    return s


def cartoes(fonte, p):
    if fonte == "peres_diesel":
        yield from ofertas_marcas.cartoes("rodoeverton", ESTOQUES[fonte], p)
    elif fonte == "tiete":
        for card in p.select("li.used-models-card"):
            yield (
                card.select_one("a[href]")["href"],
                texto(card.select_one(".card__title")),
                card,
            )
    elif fonte == "sulpasso":
        for a in p.select('a[href*="/16-seminovos/produtos/"]'):
            card = a.find_parent(class_="uk-card-body")
            yield a["href"], texto(card.h3), card
    elif fonte in ("cosmar", "addiante"):
        for h in p.select('a[href*="/seminovos/"] h3'):
            a = h.find_parent("a")
            yield a["href"], texto(h), a


def produto(p, url):
    for s in p.select('script[type="application/ld+json"]'):
        o = json.loads(s.get_text())
        if (
            isinstance(o, dict)
            and "Vehicle" in o.get("@type", [])
            and o.get("url") == url
        ):
            return o
    raise ValueError("Veículo ausente da ficha")


def unidades(p, url, modelo):
    """Cada oferta deve conferir com a unidade visível, inclusive nos grupos."""
    o = produto(p, url)
    grupo = o["offers"]
    conferir(o["itemCondition"] == "https://schema.org/UsedCondition")
    conferir(
        grupo["url"] == url and grupo["availability"] == "https://schema.org/InStock"
    )
    titulo = texto(p.h1)
    conferir(
        ofertas_marcas.modelo(titulo) == modelo == ofertas_marcas.modelo(o["name"])
    )
    agregado = grupo["@type"] == "AggregateOffer"
    if agregado:
        ofertas = grupo["offers"]
        blocos = [
            b for b in p.select("button") if " km" in texto(b) and "R$" in texto(b)
        ]
        conferir(len(ofertas) == int(grupo["offerCount"]) == len(blocos))
    else:
        conferir(grupo["@type"] == "Offer")
        ofertas, blocos = [grupo], [p.select_one("aside")]
    for oferta, bloco in zip(ofertas, blocos, strict=True):
        unidade = oferta["itemOffered"] if agregado else o
        km = unidade["mileageFromOdometer"]
        if (
            km["unitCode"] != "KMT"
            or not str(km["value"]).isdecimal()
            or int(km["value"]) <= 1
        ):
            continue
        if (
            oferta["priceCurrency"] != "BRL"
            or oferta["url"] != url
            or oferta["availability"] != "https://schema.org/InStock"
            or oferta["itemCondition"] != "https://schema.org/UsedCondition"
        ):
            continue
        trecho = texto(bloco)
        anos = re.search(r"\b(\d{4}/\d{4})\b", trecho)
        leitura = re.search(r"\b([\d.]+) km\b", trecho)
        preco = valor(trecho)
        if (
            not anos
            or not leitura
            or not preco
            or not re.fullmatch(r"\d+(?:\.\d{1,2})?", str(oferta["price"]))
            or Decimal(str(oferta["price"])) * 100 != preco
        ):
            continue
        ano, tipo = setores.ano(anos[1])
        if (
            int(unidade["vehicleModelDate"]) != ano
            or setores.odometro(leitura[1]) != int(km["value"])
            or (agregado and str(unidade["productionDate"]) != anos[1][:4])
        ):
            continue
        if setores.INDISPONIVEL.search(normalizar(titulo + " " + trecho)):
            continue
        # A URL pode representar várias unidades. Não guardar nem usar placas.
        chave = f"{url}|{ano}|{km['value']}"
        codigo = hashlib.sha256(chave.encode()).hexdigest()
        tracao = ofertas_marcas.eixos(o["driveWheelConfiguration"])
        conferir(tracao and ofertas_marcas.eixos(titulo) in ("", tracao))
        if modelo in ATEGO:
            yield {
                "modelo": modelo,
                "codigo": codigo,
                "url": url,
                "uf": "NI",
                "ano_informado": ano,
                "tipo_ano": tipo,
                "km": int(km["value"]),
                "exibido_centavos": preco,
                "tracao": tracao,
                "carroceria": "",
                "tipo_veiculo": RIGIDO,
            }
        else:
            yield redes.registro(
                modelo,
                titulo,
                codigo,
                url,
                anos[1],
                km["value"],
                preco,
                "NI",
                "",
                tracao=tracao,
            )


def descricao(fonte, p, url):
    if fonte == "addiante":
        return produto(p, url)["name"]
    if fonte == "volksconfia":
        # A descrição é institucional, válida para todo o estoque da loja.
        conferir(p.h1)
        return ""
    if fonte == "peres_diesel":
        return ofertas_marcas.descricao("rodoeverton", p)
    if fonte == "cosmar":
        for h in p.select("h2"):
            if normalizar(texto(h)) == "observacoes do vendedor":
                return texto(h.find_next_sibling())
    return ""


def concessionaria(fonte, modelo, url, codigo, card, p):
    obs = descricao(fonte, p, url)
    tracao = ""
    if fonte == "peres_diesel":
        redes.canonica(p, url)
        nome, anos, km, preco, _, tracao, _ = ofertas_marcas.rodo(p, card)
    elif fonte == "cosmar":
        redes.canonica(p, url)
        nome = nome_com_marca(texto(p.h2))
        m = re.search(
            r"\bkm rodados ([\d.]+) ano de fabricacao (\d{4}) ano do modelo (\d{4})\b",
            normalizar(texto(p).replace(".", "")),
        )
        conferir(m)
        km, anos, preco = m[1], m[2] + "/" + m[3], valor(texto(card))
        tracao = ofertas_marcas.eixos(obs)
    elif fonte == "tiete":
        campos = {
            normalizar(texto(li.span)): texto(li.strong)
            for li in p.select(".used-vehicles-showcase__content-info-list-item")
            if li.strong
        }
        nome = campos["marca"] + " " + campos["modelo"]
        km, anos = campos["quilometragem"], campos["ano modelo"]
        preco = valor(texto(p.select_one(".used-vehicles-showcase__price-value")))
        conferir(preco == valor(texto(card)))
    else:
        campos = {
            normalizar(texto(t)): texto(c)
            for t, c in zip(p.select(".el-title"), p.select(".el-content"), strict=True)
        }
        nome, km = campos["modelo"], campos["quilometragem"]
        ano = re.search(r"\b20\d\d(?:/20\d\d)?\b", nome)
        conferir(ano)
        anos = ano[0]
        preco = valor(campos["preco"].replace("R$:", "R$"))
        conferir(preco == valor(texto(card).replace("R$:", "R$")))
    return redes.registro(
        modelo, nome, codigo, url, anos, km, preco, "NI", obs, tracao=tracao
    )


def pesquisar(fonte, html, ler, vistos):
    p = BeautifulSoup(html, "html.parser")
    cards = list(cartoes(fonte, p))
    conferir(cards)
    if fonte == "addiante":
        total = re.search(
            r"\b(\d+) modelos? (\d+) unidades? disponive(?:is|l)", normalizar(texto(p))
        )
        conferir(total and int(total[1]) == len(cards))
        quantidade = int(total[2])
    else:
        quantidade = len(cards)
    itens = []
    for href, titulo, card in cards:
        nome = nome_com_marca(titulo)
        alvo = redes.modelo(nome)
        if fonte == "addiante":
            alvo = ofertas_marcas.modelo(nome)
        if alvo not in redes.ALVOS and not (fonte == "addiante" and alvo in ATEGO):
            continue
        if setores.INDISPONIVEL.search(normalizar(texto(card))):
            continue
        url, codigo = endereco(fonte, href)
        try:
            ficha = BeautifulSoup(ler(url), "html.parser")
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
            continue
        if fonte == "addiante":
            ofertas = list(unidades(ficha, url, alvo))
        else:
            try:
                ofertas = [concessionaria(fonte, alvo, url, codigo, card, ficha)]
            except (KeyError, ValueError):
                continue
        for item in ofertas:
            chave = (fonte, item["codigo"])
            if chave not in vistos:
                itens.append(item)
                vistos.add(chave)
    conferir(len(itens) <= quantidade)
    return quantidade, itens


def situacao(item, atuais, duplicada):
    if duplicada:
        return "republicacao_provavel"
    # Estoques de baixa km frequentemente têm várias unidades pelo mesmo preço.
    # Uma leitura próxima pede revisão, sem fundir unidades por valor ou por ano.
    if item["km"] < 10000:
        for outra in atuais:
            if not outra.get("km") or any(
                outra[k] != item[k] for k in ("modelo", "ano_informado")
            ):
                continue
            preco = outra.get("exibido_centavos") or round(
                (outra.get("valor_exibido_brl") or 0) * 100
            )
            if (
                abs(item["km"] - outra["km"]) <= 50
                and abs(item["exibido_centavos"] - preco) <= 10000
            ):
                return "revisar"
    return "incluida"
