"""Amostras de vitrines públicas. Não guardar descrições ou dados de contato."""

import hashlib
import json
import re
from decimal import Decimal
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from .normalizacao import modelo_estoque, preco_brl, revisar_atributos, tracao

CARRETAS = "https://www.caminhoesecarretas.com.br/"
BUSCAS_TRUCADAO = tuple(
    "https://www.trucadao.com.br/venda/caminhoes-usados"
    f"?marcas={marca}&modelos={modelo}&tipos=cavalo-mecanico"
    for marca, modelo in (
        ("volvo", "FH-540"),
        ("volvo", "FH-500"),
        ("volvo", "FH-460"),
        ("daf", "XF-530"),
    )
)
ROTA_TRUCADAO = re.compile(
    r"/cavalo-mecanico/(volvo|daf)/[a-z]{2}/(fh-540|fh-460|fh-500|xf-530)/(\d+)/?"
)
ROTA_CARRETAS = re.compile(
    r"/veiculo/[\w-]+/[a-z]{2}/caminhao/(?:volvo|daf)/[\w-]+/(\d{4})/[\w-]+/cavalo-mecanico/[\w-]+/(\d+)/?"
)

# Textos genéricos de catálogo anexados à descrição do vendedor. Se o texto
# mudar, a triagem volta a considerar a descrição integral.
RODAPES = {
    "VOLVO/FH 540": (
        496,
        "e90d3b3b372067892f77ce0ec54c3513d5520afd563aa576673abb99cc86f661",
    ),
    "VOLVO/FH 460": (
        615,
        "e284f05a602801298e6fab8ba15c4dda62865524e560d7cff138fd5c7fd73236",
    ),
}


def descricao_trucadao(modelo, descricao):
    if modelo in RODAPES:
        tamanho, esperado = RODAPES[modelo]
        if hashlib.sha256(descricao[-tamanho:].encode()).hexdigest() == esperado:
            return descricao[:-tamanho].rstrip()
    return descricao


def listar_trucadao(ler):
    """Validar todas as listagens antes de consultar fichas. Até duas páginas por modelo."""
    paginas = 0
    cards = {}
    for busca in BUSCAS_TRUCADAO:
        filtro = parse_qs(urlsplit(busca).query)
        total = None
        for pagina in (1, 2):
            url = busca if pagina == 1 else busca + "&page=2"
            soup = BeautifulSoup(ler(url), "html.parser")
            paginas += 1
            faixa = re.search(
                r"Produtos:\s*20 de (\d+)", " ".join(soup.stripped_strings)
            )
            if not faixa or total not in (None, int(faixa[1])):
                raise ValueError("Total de resultados instável no Trucadão")
            total = int(faixa[1])
            itens = soup.select('a[href^="/cavalo-mecanico/"]')
            esperado = min(20, total - 20 * (pagina - 1))
            if len(itens) != esperado:
                raise ValueError("Listagem incompleta do Trucadão")
            for card in itens:
                rota = ROTA_TRUCADAO.fullmatch(card["href"])
                if (
                    not rota
                    or [rota[1]] != filtro["marcas"]
                    or [rota[2].upper()] != filtro["modelos"]
                ):
                    raise ValueError("Resultado fora do filtro no Trucadão")
                if rota[3] in cards:
                    raise ValueError("Anúncio repetido na paginação do Trucadão")
                cards[rota[3]] = str(card)
            if total <= 20 or pagina == 2:
                break
            if not any(
                urljoin(busca, a["href"]) == busca + "&page=2"
                for a in soup.select("a[href]")
            ):
                raise ValueError("Segunda página ausente no Trucadão")
    return paginas, "".join(cards.values())


def texto(no, seletor):
    elemento = no.select_one(seletor)
    return " ".join(elemento.get_text(" ", strip=True).split()) if elemento else ""


def carretas(soup, base, buscar=None):
    """A vitrine informa o valor pedido. Fichas sem acesso ficam fora da triagem de preços."""
    cards = soup.select(".item:has(a.product-img[href*='/veiculo/'])")
    if not cards:
        raise ValueError("Vitrine de Caminhões e Carretas ausente")
    for card in cards:
        titulo = texto(card, ".detalhe-modelo").upper()
        modelo = modelo_estoque(titulo)
        atributos = [e.get_text(strip=True) for e in card.select(".caracteristica-seo")]
        anos = re.fullmatch(r"\d{4}/(\d{4})", texto(card, ".detalhe-ano"))
        eixos = tracao(" ".join(atributos))
        if not modelo or not anos or not eixos or "Cavalo Mecânico" not in atributos:
            continue
        url = urljoin(base, card.select_one("a.product-img[href]")["href"])
        rota = ROTA_CARRETAS.fullmatch(urlsplit(url).path)
        if not rota or rota[1] != anos[1]:
            raise ValueError("Endereço ou ano inesperado na vitrine")
        yield {
            "modelo": modelo,
            "tracao": eixos,
            "ano_informado": anos[1],
            "tipo_ano": "modelo",
            "km": "",
            "url": url,
            "preco_brl": preco_brl(texto(card, ".detalhe-preco .price")),
            "descricao": "",
            "revisao": revisar_atributos(titulo, eixos, atributos) or "sem_ficha",
        }


def produto_trucadao(ficha, url, codigo):
    for bloco in ficha.select('script[type="application/ld+json"]'):
        produto = json.loads(bloco.get_text())
        if not isinstance(produto, dict) or produto.get("@type") != "Product":
            continue
        if (
            str(produto.get("sku")) == codigo
            and produto.get("offers", {}).get("url") == url
        ):
            return produto
    raise ValueError("Ficha sem produto correspondente ao anúncio do Trucadão")


def ficha_trucadao(ficha, produto, url, modelo, anos, preco):
    campos = {
        r.th.get_text(strip=True): r.td.get_text(strip=True)
        for r in ficha.select("tr:has(th):has(td)")
    }
    props = {p["name"]: str(p["value"]) for p in produto.get("additionalProperty", [])}
    oferta = produto["offers"]
    if (
        campos.get("Tipo") != "Cavalo Mecânico"
        or oferta.get("availability") != "https://schema.org/InStock"
    ):
        return
    eixos = tracao(campos.get("Configuração", ""))
    if not eixos:
        return
    # O JSON-LD dá o primeiro ano com 4 dígitos. O ano-modelo vem do par na ficha.
    fabricacao = props.get("Ano", "")
    if not re.fullmatch(r"\d{4}", fabricacao) or fabricacao[-2:] != anos[:2]:
        raise ValueError("Ano de fabricação incompatível com a listagem")
    ano = int(fabricacao) + (anos[:2] != anos[-2:])
    if str(ano)[-2:] != anos[-2:]:
        return
    marca = produto.get("brand", {}).get("name", "").strip()
    modelo_json = f"{marca}/{produto.get('model', '').strip()}".upper()
    modelo_html = f"{campos.get('Marca', '')}/{campos.get('Modelo', '')}".upper()
    km = campos.get("Km / Horas", "")
    km = km if km.isdecimal() else ""
    revisao = ""
    if modelo != modelo_html or modelo != modelo_json or anos != campos.get("Ano"):
        revisao = "modelo_ou_ano_divergente"
    elif eixos != tracao(props.get("Configuração", "")):
        revisao = "tracao_divergente"
    elif campos.get("Situação") not in {"Usado", "Semi-Novo"}:
        revisao = "condicao_atipica"
    elif campos.get("Combustível", "").upper() == "GASOLINA":
        revisao = "combustivel_divergente"
    elif preco and (
        preco_brl(texto(ficha, ".price-desktop")) != preco
        or oferta.get("priceCurrency") != "BRL"
        or Decimal(str(oferta.get("price") or 0)) != Decimal(preco)
    ):
        revisao = "preco_divergente"
    elif km and props.get("Quilometragem") != km + " km":
        revisao = "km_divergente"
    return {
        "modelo": modelo,
        "tracao": eixos,
        "ano_informado": str(ano),
        "tipo_ano": "modelo",
        "km": km,
        "url": url,
        "preco_brl": preco,
        "revisao": revisao,
        "descricao": descricao_trucadao(modelo, texto(ficha, "section pre")),
    }


def trucadao(soup, base, buscar):
    """Conferir cada ficha em série no mesmo domínio."""
    cards = soup.select('a[href^="/cavalo-mecanico/"]')
    if not cards:
        raise ValueError("Busca do Trucadão sem cartões de cavalos mecânicos")
    vistos = {}
    for card in cards:
        rota = ROTA_TRUCADAO.fullmatch(card["href"])
        if not rota:
            continue
        modelo = (rota[1] + "/" + rota[2].replace("-", " ")).upper()
        titulo = "CAVALO MECÂNICO " + modelo.replace("/", " ")
        par = re.fullmatch(
            re.escape(titulo) + r" (\d{2}/\d{2})", texto(card, "h4").upper()
        )
        if not par:
            raise ValueError("Modelo ou ano inesperado no cartão do Trucadão")
        url = urljoin(base, rota[0])
        dados = (url, modelo, par[1], preco_brl(texto(card, ".price")))
        if vistos.setdefault(rota[3], dados) != dados:
            raise ValueError("Cartões divergentes no Trucadão")
    if not 1 <= len(vistos) <= 40 * len(BUSCAS_TRUCADAO):
        raise ValueError("Quantidade inesperada de resultados no Trucadão")
    for codigo, dados in vistos.items():
        url = dados[0]
        ficha = BeautifulSoup(buscar(url), "html.parser")
        produto = produto_trucadao(ficha, url, codigo)
        item = ficha_trucadao(ficha, produto, *dados)
        if item:
            yield item
