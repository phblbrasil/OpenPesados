"""Uma listagem por loja, com verificação dos detalhes. O histórico de ofertas individuais fica fora do Git."""

import json
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .fontes import LOCAL, abrir, salvar, verificar_acesso
from .piloto import piloto

TREVISO = "https://trevisoseminovos.com.br/15/Estoque.aspx"
CAMPO = "https://www.caminhoesusadosseminovos.com.br/15/estoque.aspx?marca=30&tipo=1"
CAMINHO = "https://www.dafcaminho.com.br/seminovos"


def preco_brl(texto):
    valor = re.fullmatch(r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})", texto)
    if valor and int(valor[1].replace(".", "")) > 0:
        return valor[1].replace(".", "") + "." + valor[2]
    return ""


def tracao(texto):
    opcoes = set(re.findall(r"\b[468]\s*[x×]\s*[24]\b", texto.lower()))
    normalizadas = {re.sub(r"\s", "", t.replace("×", "x")) for t in opcoes}
    if len(normalizadas) == 1:
        valor = normalizadas.pop()
        if valor in {"6x2", "6x4"}:
            return valor
    return ""


def estoque(soup, base):
    cards = soup.select("a.card[href]")
    if not cards:
        raise ValueError("Não há anúncios no estoque. Revise o layout.")
    for card in cards:
        titulo = card.select_one(".card__title").get_text(strip=True)
        dados = re.fullmatch(r"VOLVO (FH \d{3}) (\d{4})/(\d{4})", titulo)
        atributos = [s.get_text(strip=True) for s in card.select("strong")]
        if not dados or "Cavalo Mecânico" not in atributos:
            continue
        km = next((s for s in atributos if s.isdecimal()), "")
        preco = card.select_one(".card__sell__value")
        yield {
            "modelo": "VOLVO/" + dados[1],
            "tracao": tracao(" ".join(atributos)),
            "ano_informado": dados[3],
            "tipo_ano": "modelo",
            "km": km,
            "preco_brl": preco_brl(preco.get_text(strip=True)) if preco else "",
            "url": urljoin(base, card["href"]),
            "descricao": None,
        }


def caminho(soup, base):
    produtos = {}
    for script in soup.select('script[type="application/ld+json"]'):
        bloco = json.loads(script.get_text())
        if isinstance(bloco, dict):
            for item in bloco.get("@graph", []):
                if item.get("@type") == "Product":
                    produtos[item["url"]] = item
    cards = soup.select('a[href^="/seminovos/"]')
    if not produtos or not cards:
        raise ValueError("Estoque ou JSON-LD ausente na DAF Caminho. Revise o layout.")
    for card in cards:
        url = urljoin(base, card["href"])
        ficha = produtos.get(url)
        if not ficha or ficha.get("category") != "Cavalo mecânico":
            continue
        if ficha.get("brand", {}).get("name") != "DAF":
            continue
        texto = " ".join(card.stripped_strings)
        dados = re.search(r"Quilometragem (\d+) Ano (\d{4})\b", texto)
        oferta = ficha.get("offers", {})
        descricao = ficha.get("description", "")
        if not dados or oferta.get("availability") != "https://schema.org/InStock":
            continue
        valor = re.search(r"R\$\s*[\d.]+,\d{2}", texto)
        preco = preco_brl(valor[0]) if valor else ""
        if oferta.get("priceCurrency") != "BRL" or (
            preco and Decimal(preco) != Decimal(str(oferta.get("price", 0)))
        ):
            preco = ""
        yield {
            "modelo": "DAF/" + ficha["model"],
            "tracao": tracao(ficha["name"] + " " + descricao),
            "ano_informado": dados[2],
            "tipo_ano": "nao_especificado",
            "km": dados[1],
            "preco_brl": preco,
            "url": url,
            "descricao": descricao,
        }


FONTES = {
    "treviso": (TREVISO, estoque),
    "campo_mourao": (CAMPO, estoque),
    "caminho": (CAMINHO, caminho),
}


def baixar(url):
    verificar_acesso(url)
    with abrir(url) as resposta:
        return resposta.read().decode("utf-8")


def triagem(item, descricao):
    """Sinais de inconsistência para revisão. Não certifica o anúncio."""
    if not descricao:
        return "sem_descricao"
    if re.search(
        r"assumir|transferir dívida|entrada mais|de entrada|entrada de R\$|\d+ parcelas de",
        descricao,
        re.IGNORECASE,
    ):
        return "entrada_ou_parcelas"
    potencia = item["modelo"].split()[-1]
    for numero in re.findall(
        r"\b(?:FH|XF(?: FTT| FTS)?)\s*(\d{3})\b", descricao, re.IGNORECASE
    ):
        if numero != potencia:
            return "modelo_divergente"
    if not tracao(item["tracao"] + " " + descricao):
        return "tracao_divergente"
    if not item["km"]:
        return "km_ausente"
    for km in re.findall(
        r"\b(\d{1,3}(?:\.\d{3})+|\d{5,7})\s*km\b", descricao, re.IGNORECASE
    ):
        if int(km.replace(".", "")) != int(item["km"]):
            return "km_divergente"
    return "candidato"


def conferir(item, buscar):
    descricao = item.pop("descricao")
    if not item["preco_brl"]:
        return "sem_preco"
    if descricao is None:
        if not re.fullmatch(
            r"/15/DetalhesVeiculo\.aspx\?&?veiculo=\d+",
            urlsplit(item["url"]).path + "?" + urlsplit(item["url"]).query,
        ):
            raise ValueError("Caminho inesperado na ficha de estoque")
        ficha = BeautifulSoup(buscar(item["url"]), "html.parser")
        preco = ficha.select_one(".vehicle__sell__value")
        titulo = ficha.select_one(".vehicle__title")
        if not preco or preco_brl(preco.get_text(strip=True)) != item["preco_brl"]:
            return "preco_divergente"
        esperado = item["modelo"].replace("/", " ")
        if not titulo or not re.fullmatch(
            esperado + r" \d{4}/" + item["ano_informado"], titulo.get_text(strip=True)
        ):
            return "modelo_ou_ano_divergente"
        detalhes = ficha.select_one(".vehicle__details__content")
        descricao = detalhes.get_text(" ", strip=True) if detalhes else ""
    return triagem(item, descricao)


def extrair(fonte, html, data, buscar=baixar):
    base, ler = FONTES[fonte]
    alvos = {r["modelo"] for r in piloto()}
    vistos = {}
    for item in ler(BeautifulSoup(html, "html.parser"), base):
        if item["modelo"] not in alvos or not item["tracao"]:
            continue
        url = item["url"]
        if (
            urlsplit(url).scheme != "https"
            or urlsplit(url).netloc != urlsplit(base).netloc
        ):
            raise ValueError("URL de anúncio fora do domínio de origem")
        if url in vistos and vistos[url] != item:
            raise ValueError("Dados divergentes para o mesmo anúncio")
        vistos[url] = item

    linhas = []
    for item in vistos.values():
        status = conferir(item, buscar)
        exibido = item.pop("preco_brl")
        linhas.append(
            dict(
                data_coleta=data,
                fonte=fonte,
                **item,
                status=status,
                valor_exibido_brl=exibido,
                preco_anunciado_brl=exibido if status == "candidato" else "",
            )
        )
    return linhas


def main():
    data = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    destino = LOCAL / "anuncios" / f"{data}.csv"
    if destino.exists():
        print(f"Já existe uma coleta para hoje em {destino}")
        return
    linhas = []
    for fonte, (url, _) in FONTES.items():
        linhas.extend(extrair(fonte, baixar(url), data))
    salvar(destino, linhas)
    print(dict(Counter(r["status"] for r in linhas)))


if __name__ == "__main__":
    main()
