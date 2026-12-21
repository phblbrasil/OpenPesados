"""Normalização e triagem de ofertas públicas. Anúncios individuais ficam fora do Git."""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .fontes import LOCAL, abrir, salvar, verificar_acesso
from .frotistas import FONTES as FROTISTAS
from .maquinas import FTS, maquinas
from .marketplaces import BUSCAS_TRUCADAO, CARRETAS, carretas, trucadao
from .normalizacao import modelo_estoque, preco_brl, revisar_atributos, tracao
from .piloto import piloto
from .rodolatina import BASE as RODOLATINA
from .rodolatina import rodolatina

TREVISO = "https://trevisoseminovos.com.br/15/Estoque.aspx"
CAMPO = "https://www.caminhoesusadosseminovos.com.br/15/estoque.aspx?marca=30&tipo=1"
CAMINHO = "https://www.dafcaminho.com.br/seminovos"


def estoque(soup, base, buscar=None):
    cards = soup.select("a.card[href]")
    if not cards:
        raise ValueError("Não há anúncios no estoque. Revise o layout.")
    for card in cards:
        titulo = card.select_one(".card__title").get_text(strip=True)
        dados = re.fullmatch(r"(.+) (\d{4})/(\d{4})", titulo)
        atributos = [s.get_text(strip=True) for s in card.select("strong")]
        if (
            not dados
            or not modelo_estoque(dados[1])
            or "Cavalo Mecânico" not in atributos
        ):
            continue
        km = next((s for s in atributos if s.isdecimal()), "")
        preco = card.select_one(".card__sell__value")
        eixos = tracao(" ".join(atributos))
        yield {
            "modelo": modelo_estoque(dados[1]),
            "titulo_estoque": titulo,
            "revisao": revisar_atributos(titulo, eixos, atributos),
            "tracao": eixos,
            "ano_informado": dados[3],
            "tipo_ano": "modelo",
            "km": km,
            "preco_brl": preco_brl(preco.get_text(strip=True)) if preco else "",
            "url": urljoin(base, card["href"]),
            "descricao": None,
        }


def caminho(soup, base, buscar=None):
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


@dataclass(frozen=True)
class Fonte:
    nome: str
    canal: str
    url: str
    parser: Callable


FONTES = {
    "trucadao": Fonte("Trucadão", "Marketplace", BUSCAS_TRUCADAO[0], trucadao),
    "maquinas": Fonte("Máquinas de Construção", "Marketplace", FTS, maquinas),
    "rodolatina": Fonte("Rodolatina", "Revenda", RODOLATINA, rodolatina),
    "luvep": Fonte(
        "Luvep",
        "Concessionária",
        "https://www.luvepseminovos.com.br/15/Estoque.aspx",
        estoque,
    ),
    "carretas": Fonte("Caminhões e Carretas", "Marketplace", CARRETAS, carretas),
    "treviso": Fonte("Treviso", "Concessionária", TREVISO, estoque),
    "campo_mourao": Fonte("Campo Mourão", "Revenda", CAMPO, estoque),
    "caminho": Fonte("DAF Caminho", "Concessionária", CAMINHO, caminho),
    "nors": Fonte(
        "Nors São Paulo",
        "Concessionária",
        "https://www.autosuecoseminovos.com.br/15/Estoque.aspx",
        estoque,
    ),
    "dipesul": Fonte(
        "Dipesul",
        "Concessionária",
        "https://www.dipesulseminovos.com.br/15/Estoque.aspx",
        estoque,
    ),
    "laponia": Fonte(
        "Lapônia",
        "Concessionária",
        "https://www.laponiaseminovos.com.br/15/Estoque.aspx",
        estoque,
    ),
    "nordica": Fonte(
        "Nórdica",
        "Concessionária",
        "https://www.nordicaseminovos.com.br/15/Estoque.aspx",
        estoque,
    ),
    "artur": Fonte(
        "Artur Caminhões",
        "Revenda",
        "https://www.arturcaminhoes.com.br/15/Estoque.aspx",
        estoque,
    ),
    "mf": Fonte(
        "MF Caminhões",
        "Revenda",
        "https://www.mfcaminhoes.com.br/15/Estoque.aspx?marca=30&tipo=1",
        estoque,
    ),
    "ln": Fonte(
        "LN Caminhões",
        "Revenda",
        "https://www.lncaminhoes.com.br/15/estoque.aspx",
        estoque,
    ),
    "ccm": Fonte(
        "CCM Caminhões",
        "Revenda",
        "https://www.ccmcaminhoes.com.br/15/Estoque.aspx?tipo=1",
        estoque,
    ),
    "santarita": Fonte(
        "Santa Rita Caminhões",
        "Revenda",
        "https://www.santaritacaminhoes.com.br/15/Estoque.aspx?tipo=1",
        estoque,
    ),
    "gil": Fonte(
        "Gil Caminhões",
        "Revenda",
        "https://www.gilcaminhoes.com/15/Estoque.aspx",
        estoque,
    ),
    "imperio": Fonte(
        "Império Caminhões",
        "Revenda",
        "https://www.imperiocaminhoes.com.br/15/Estoque.aspx",
        estoque,
    ),
    "vilson": Fonte(
        "Vilson Caminhões",
        "Revenda",
        "https://www.vilsoncaminhoesecarretas.com.br/15/Estoque.aspx",
        estoque,
    ),
    "geracao": Fonte(
        "Geração Caminhões",
        "Revenda",
        "https://www.geracaocaminhoesecarretas.com.br/15/Estoque.aspx",
        estoque,
    ),
    "sten": Fonte(
        "Sten Caminhões",
        "Revenda",
        "https://www.stencaminhoes.com.br/15/Estoque.aspx",
        estoque,
    ),
}


def catalogo():
    fontes = {k: {"nome": f.nome, "canal": f.canal} for k, f in FONTES.items()}
    fontes.update(
        {k: {"nome": nome, "canal": "Frotista"} for k, nome in FROTISTAS.items()}
    )
    return fontes


def baixar(url):
    verificar_acesso(url)
    with abrir(url) as resposta:
        return resposta.read().decode("utf-8")


def triagem(item, descricao):
    """Sinais de inconsistência para revisão. Não certifica o anúncio."""
    if not descricao:
        return "sem_descricao"
    if re.search(
        r"assumir|transferir dívida|entrada mais|de entrada|entrada de R\$|\d+ parcelas de|saldo devedor",
        descricao,
        re.IGNORECASE,
    ):
        return "entrada_ou_parcelas"
    if re.search(
        r"\b(?:s[oó] vende engatado|valor do conjunto|com (?:a )?carreta inclusa|somente (?:o )?conjunto)\b",
        descricao,
        re.IGNORECASE,
    ):
        return "com_implemento"
    if re.search(
        r"\b(?:recuperado de sinistro|sinistrado|repasse sem garantia|repasse,? s/ garantia)\b",
        descricao,
        re.IGNORECASE,
    ):
        return "condicao_atipica"
    potencia = item["modelo"].split()[-1]
    for numero in re.findall(
        r"\b(?:FH|XF(?: FTT| FTS)?)\s*(\d{3})\b", descricao, re.IGNORECASE
    ):
        if numero != potencia:
            return "modelo_divergente"
    if not tracao(item["tracao"] + " " + descricao):
        return "tracao_divergente"
    for reais in re.findall(
        r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{2}))?\b", descricao, re.IGNORECASE
    ):
        declarado = reais[0].replace(".", "") + "." + (reais[1] or "00")
        if item.get("preco_brl") and Decimal(declarado) != Decimal(item["preco_brl"]):
            return "preco_divergente"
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
    esperado = item.pop("titulo_estoque", None)
    revisao = item.pop("revisao", "")
    if not item["preco_brl"]:
        return "sem_preco"
    if revisao:
        return revisao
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
        if not titulo or titulo.get_text(strip=True) != esperado:
            return "modelo_ou_ano_divergente"
        detalhes = ficha.select_one(".vehicle__details__content")
        descricao = detalhes.get_text(" ", strip=True) if detalhes else ""
    return triagem(item, descricao)


def extrair(fonte, html, data, buscar=baixar):
    fonte_atual = FONTES[fonte]
    base = fonte_atual.url
    alvos = {r["modelo"] for r in piloto()}
    vistos = {}
    for item in fonte_atual.parser(BeautifulSoup(html, "html.parser"), base, buscar):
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
        if (
            status == "candidato"
            and int(item["km"]) < 10000
            and int(data[:4]) - int(item["ano_informado"]) >= 2
        ):
            status = "km_atipico"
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
    from .estoques import coletar_fonte

    data = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    destino = LOCAL / "anuncios" / f"{data}.csv"
    if destino.exists():
        print(f"Já existe uma coleta para hoje em {destino}")
        return
    linhas = []
    for fonte in FONTES:
        _, ofertas = coletar_fonte(fonte, data)
        linhas.extend(ofertas)
    salvar(destino, linhas)
    print(dict(Counter(r["status"] for r in linhas)))


if __name__ == "__main__":
    main()
