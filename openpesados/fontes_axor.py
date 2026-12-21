"""Confere oferta e ficha do Axor. Não conserva textos livres nem contatos."""

import json
import re
from decimal import Decimal
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .analise import REGIOES
from .normalizacao import preco_brl
from .vitrines import CAVALO, INDEFINIDO, RIGIDO, dados, endereco, trucadao

FILTRO = {
    "fonte": "trucadao",
    "marca": "mercedes-benz",
    "busca": "axor-3344",
    "titulo": "Axor 3344",
}
LOJAS = {
    "bhloc": "BH Loc",
    "voraxmaquinas": "Vorax Máquinas",
}
# Nome, canal, página de entrada e elemento que representa um veículo.
FONTES = {
    "trucadao": ("Trucadão", "Marketplace", endereco(FILTRO), ""),
    "mfrural": (
        "MF Rural",
        "Marketplace",
        "https://www.mfrural.com.br/busca/mercedes-axor-3344-6x4",
        'div.card:has(a[href*="/detalhe/"])',
    ),
    "uberlandia": (
        "Caminhões Uberlândia",
        "Revenda",
        "https://www.caminhoesuberlandia.com.br/produtos/cavalos-mecanicos/",
        "article.produto",
    ),
    "alpavi": (
        "Alpavi",
        "Revenda",
        "https://alpavicaminhoes.com.br/Veiculos",
        "div.result-item",
    ),
    "rnv": (
        "RNV Autos",
        "Revenda",
        "https://rnvautos.com.br/caminhoes/",
        "a.vehicle-card",
    ),
    "denigris": (
        "De Nigris",
        "Concessionária",
        "https://www.denigris.com.br/seminovos",
        'a[href^="/seminovos/"]',
    ),
    "cosmar": (
        "Cosmar",
        "Concessionária",
        "https://www.cosmar.com.br/seminovos",
        'a[href^="/seminovos/"]',
    ),
    **{
        k: (
            v,
            "Revenda",
            f"https://{k}.emestoque.com.br/estoque/caminhao/mercedes-benz",
            'div.content:has(a[href^="/anuncio/"])',
        )
        for k, v in LOJAS.items()
    },
}


def texto(no):
    if no is None:
        raise ValueError("Campo obrigatório ausente")
    return " ".join(no.get_text(" ", strip=True).split())


def campo(padrao, conteudo):
    m = re.search(padrao, conteudo, re.IGNORECASE)
    if not m:
        raise ValueError("Formato da ficha mudou")
    return m[1]


def versao(s):
    s = re.sub(r"(?<=\d)\s*[X×]\s*(?=\d)", "X", s.upper())
    return bool(
        re.search(r"\b3344[\s-]*S\b", s)
        and re.search(r"\b6\s*[X×]\s*4(?:E[56])?\b", s)
        and not re.search(
            r"\b3344[\s-]*[KP]\b|\b(?:4X2|6X2|6X6|8X[24])\b|\bAXOR\s+(?!3344)\d{4}", s
        )
    )


def valor(s):
    valores = set(re.findall(r"R\$\s*[\d.]+(?:,\d{2})?", s))
    if len(valores) != 1:
        return None
    brl = valores.pop()
    reais = preco_brl(brl if "," in brl else brl + ",00")
    return int(Decimal(reais) * 100) if reais else None


def km_descricao(s):
    return {
        int(n.replace(".", ""))
        for n in re.findall(
            r"\b(\d{1,3}(?:\.\d{3})+|\d{4,7})\s*KMS?\b", s, re.IGNORECASE
        )
    }


def avaliar(r, descricao, tipo_ano="modelo"):
    """A versão está identificada. Ainda pode haver restrições à comparação."""
    km = r["km"]
    preco = r["exibido_centavos"]
    if re.search(r"\b(?:lote|unidades|média de)\b", descricao, re.IGNORECASE):
        status = "lote"
    elif re.search(
        r"\b(?:caçamba|basculante|munck|plataforma)\b", descricao, re.IGNORECASE
    ):
        status = "com_implemento"
    elif re.search(
        r"\b(?:canavieiro|repasse|sinistrado|leilão)\b", descricao, re.IGNORECASE
    ):
        status = "condicao_atipica"
    elif re.search(
        r"\b(?:entrada de|parcela de|consórcio)\b", descricao, re.IGNORECASE
    ):
        status = "entrada_ou_parcelas"
    elif not preco or preco < 1000000:
        status = "preco_atipico" if preco else "sem_preco"
    elif not km:
        status = "km_ausente"
    elif km_descricao(descricao) - {km}:
        status = "km_divergente"
    elif not 10000 <= km <= 3000000:
        status = "km_atipico"
    elif tipo_ano != "modelo":
        status = "ano_nao_confirmado"
    elif r["tipo_veiculo"] != CAVALO or r["carroceria"]:
        status = "tipo_nao_confirmado"
    elif not r["uf"]:
        status = "sem_uf"
    else:
        status = "exploratorio"
    return dict(r, status=status, tipo_ano=tipo_ano)


def conferir_trucadao(item, ficha, campos):
    if item["tipo_veiculo"] != CAVALO or item["tracao"] not in ("", "6x4"):
        return None
    pre = ficha.select_one("section pre")
    descricao = texto(pre) if pre else ""
    if not versao(descricao):
        return None
    if any(
        int(ano) != item["ano_informado"]
        for ano in re.findall(r"\b20\d{2}/(20\d{2})\b", descricao)
    ):
        return None
    item["tracao"] = "6x4"
    return avaliar(item, campos.get("Configuração", "") + " " + descricao)


def ler_trucadao(url, ler):
    # Só segue a segunda página se a vitrine a publicar.
    paginas = [BeautifulSoup(ler(url), "html.parser")]
    total = int(dados(paginas[0])["totalAnuncios"])
    if total > 20:
        segunda = url + "&page=2"
        if not any(
            urljoin(url, a["href"]) == segunda for a in paginas[0].select("a[href]")
        ):
            raise ValueError("Segunda página ausente")
        paginas.append(BeautifulSoup(ler(segunda), "html.parser"))
    vistos = set()
    linhas = []
    for numero, p in enumerate(paginas, 1):
        d = dados(p)
        ids = {i["id"] for i in d["produtos"]}
        if (
            int(d["totalAnuncios"]) != total
            or vistos & ids
            or len(ids) != len(d["produtos"])
        ):
            raise ValueError("Paginação instável")
        vistos.update(ids)
        linhas.extend(
            r
            for r in trucadao(FILTRO, p, ler, numero=numero, conferir=conferir_trucadao)
            if r
        )
    return len(vistos), linhas


def conferir_ficha(fonte, cartao, ficha, url):
    titulo = texto(ficha.find("h1"))
    corpo = texto(ficha)
    if re.search(
        r"anúncio (?:pausado|inativo|encerrado)|veículo vendido|produto indisponível",
        corpo,
        re.IGNORECASE,
    ):
        return None
    preco = valor(texto(cartao))
    uf = carroceria = descricao = ""
    tipo = INDEFINIDO
    tipo_ano = "modelo"
    km = None
    if fonte in LOJAS:
        codigo = campo(r"/anuncio/(\d+)-", url)
        if int(campo(r"Código:\s*(\d+)", corpo)) != int(codigo):
            return None
        ano = int(campo(r"\bAno: (\d{4})", corpo))
        if (
            f"Ano Fabricação: {ano}" not in texto(cartao)
            or f"Ano Fabricação: {ano}" not in corpo
        ):
            return None
        tipo_ano = "fabricacao"
        if "Carroceria: Cavalo" in corpo:
            tipo = CAVALO
        uf = campo(r"Localização: [^/]+/ ([A-Z]{2}) ", corpo)
        km = int(campo(r"Km rodados: ([\d.]+) km", corpo).replace(".", "")) or None
        descricao = campo(r"Descrição do anúncio (.*?) Informações Gerais", corpo)
        exibido = valor(campo(r"Valor (R\$ [\d.,]+)", corpo))
    elif fonte == "mfrural":
        codigo = campo(r"/detalhe/(\d+)/", url)
        local = texto(ficha.select_one(".tipo-cidade"))
        if "Usado" not in local or "Fale com o anunciante" not in corpo:
            return None
        uf = campo(r"/([A-Z]{2})$", local)
        ano = int(campo(r"\bAno (\d{4})", titulo))
        tipo_ano = "informado"
        descricao = texto(ficha.select_one(".descricao-texto"))
        if "3344 Cavalo" in corpo:
            tipo = CAVALO
        kms = km_descricao(descricao + " " + titulo)
        km = next(iter(kms)) if len(kms) == 1 else None
        exibido = valor(
            " ".join(texto(t) for t in ficha.select("strong") if "R$" in texto(t))
        )
    elif fonte == "uberlandia":
        codigo = campo(r"_p(\d+)$", url)
        ano = int(campo(r"Ano do modelo (\d{4})", corpo))
        tipo = CAVALO
        exibido = valor(texto(ficha.select_one(".preco--ficha")))
    elif fonte in ("alpavi", "rnv"):
        produto = next(
            p
            for p in (
                json.loads(t.string)
                for t in ficha.select('script[type="application/ld+json"]')
            )
            if p.get("@type") in ("Car", "Vehicle")
        )
        oferta = produto["offers"]
        if (
            oferta["availability"] != "https://schema.org/InStock"
            or oferta["priceCurrency"] != "BRL"
        ):
            return None
        codigo = campo(r"/(\d+)/(?:detalhes)?$", url)
        ano = int(produto["vehicleModelDate"].split("/")[-1])
        titulo = produto["name"] + " " + produto["model"]
        descricao = produto["description"]
        hodometro = produto["mileageFromOdometer"]
        km = int(hodometro["value"]) if hodometro["unitCode"] == "KMT" else None
        exibido = int(Decimal(str(oferta["price"])) * 100)
        if fonte == "rnv":
            if (
                km_descricao(texto(cartao)) != {km}
                or f"Quilometragem {km:,} km".replace(",", ".") not in corpo
            ):
                return None
            if "cavalo mecânico" in corpo.lower():
                tipo = CAVALO
        elif re.search("caçamba|basculante", descricao, re.IGNORECASE):
            tipo = RIGIDO
            carroceria = "Basculante"
    else:  # Os portais das concessionárias usam os mesmos campos.
        codigo = campo(r"/seminovos/([\w-]+)$", url)
        ano = int(campo(r"Ano do modelo (\d{4})", corpo))
        exibido = valor(campo(r"(?i)por (R\$ [\d.,]+)", corpo))
        km_info = re.search(r"Quilometragem ([\d.]+)", corpo)
        km = int(km_info[1].replace(".", "")) if km_info else None
    if (
        not versao(titulo)
        or "AXOR" not in titulo.upper()
        or str(ano) not in texto(cartao)
        or uf
        and (uf not in REGIOES or uf not in texto(cartao))
    ):
        return None
    r = {
        "codigo": codigo,
        "ano_informado": ano,
        "km": km or None,
        "uf": uf,
        "exibido_centavos": exibido,
        "tipo_veiculo": tipo,
        "carroceria": carroceria,
        "url": url,
    }
    item = avaliar(r, descricao, tipo_ano)
    if exibido != preco:
        item["status"] = "preco_divergente"
    elif fonte in LOJAS and "Tração: Truck-Trucado" in corpo:
        item["status"] = "tracao_divergente"
    return item


def consultar(busca, ler):
    fonte = busca["fonte"]
    _, _, url, seletor = FONTES[fonte]
    if fonte == "trucadao":
        return ler_trucadao(url, ler)
    entrada = BeautifulSoup(ler(url), "html.parser")
    paginas = [entrada]
    if fonte in LOJAS:
        if not entrada.select(seletor):
            raise ValueError("Sem vitrine de caminhões")
        rotas = sorted(
            {
                a["href"]
                for a in entrada.select("a[href]")
                if re.fullmatch(
                    r"/estoque/caminhao/mercedes-benz/axor-3344-s-6x4-[a-z0-9-]+",
                    a["href"],
                )
            }
        )
        paginas = [BeautifulSoup(ler(urljoin(url, r)), "html.parser") for r in rotas]
    vistos = {}
    for pagina in paginas:
        cards = pagina.select(seletor)
        if not cards:
            raise ValueError("Vitrine ausente")
        for cartao in cards:
            if not re.search(r"\b3344(?:S)?\b", texto(cartao), re.IGNORECASE):
                continue
            link = cartao if cartao.name == "a" else cartao.select_one("a[href]")
            alvo = urljoin(url, link["href"])
            u = urlsplit(alvo)
            if (
                u.scheme != "https"
                or u.netloc != urlsplit(url).netloc
                or u.query
                or u.fragment
                or not re.fullmatch(r"/[\w/().-]+", u.path)
                or ".." in u.path
            ):
                raise ValueError("Endereço fora da vitrine")
            vistos[alvo] = cartao
    if len(vistos) > 40:
        raise ValueError("Vitrine acima do limite por janela")
    itens = []
    for alvo, cartao in vistos.items():
        if not versao(texto(cartao)) and fonte != "rnv":
            continue
        ficha = BeautifulSoup(ler(alvo), "html.parser")
        if r := conferir_ficha(fonte, cartao, ficha, alvo):
            itens.append(r)
    return len(vistos), itens
