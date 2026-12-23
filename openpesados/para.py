"""Buscas complementares de três versões no Pará, fora das cotas por modelo."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .fontes_axor import texto, valor
from .normalizacao import tracao
from .vitrines import CAVALO, INDEFINIDO

AXOR = "M.BENZ/AXOR 3344S"
XF = "DAF/XF 530"
METEOR = "VW TRUCK E BUS/METEOR 29.520"
SUPER = "https://superpesadosbrasil.com.br/"
MERCADO = "https://www.mercadocaminhoes.com.br/"
SELECT = "https://selectrucks.com.br/"
ESTOQUE_SELECT = SELECT + "seminovos-mercedes-benz/pagina/todos?est_m="
REVEMAR = "https://www.seminovosrevemar.com.br/"
ESTOQUE_REVEMAR = REVEMAR + "seminovos-usados-multimarcas?unit="
MARCAS = ("Mercedes-Benz", "DAF", "Volkswagen")
UNIDADES = {"3002": "Ananindeua", "3016": "Marabá", "3216": "Belém"}
CONSULTAS = {
    ("mercadocaminhoes", "para/estado"): MERCADO + "buscar?state_id=15",
    ("superpesados", "para/cavalos"): SUPER + "anuncios/cavalo-mecanico",
    **{
        ("superpesados", "para/" + marca.lower()): SUPER + "marca/" + marca.lower()
        for marca in MARCAS
    },
    **{
        ("selectrucks", "para/" + marca.lower()): ESTOQUE_SELECT + marca
        for marca in MARCAS
    },
    **{
        ("revemar", "para/" + unidade): ESTOQUE_REVEMAR + unidade
        for unidade in UNIDADES
    },
}
FICHA_SELECT = re.compile(
    re.escape(SELECT) + r"caminhao-seminovo-usado/[a-z0-9-]+-(\d+)"
)
FICHA_REVEMAR = re.compile(
    re.escape(REVEMAR) + r"seminovo-usado/[a-z0-9-]+-(\d+)(?:\?r=\d+)?"
)
INATIVO = re.compile(
    r"\b(vendid[oa]|reservad[oa]|indisponível|encerrad[oa]|expirad[oa]|leilão|sucata|sinistrado|lote|conjunto)\b|\+ (?:carreta|implemento)",
    re.IGNORECASE,
)


def identificar(nome):
    s = re.sub(r"[-/ ]+", " ", nome.upper())
    if INATIVO.search(nome) or re.search(
        r"\b(?:CONSTELLATION|ACTROS|ATRON|CF|XF ?480|28[. ]?480|3344 ?[KP])\b", s
    ):
        return None
    opcoes = []
    if (
        re.search(r"\bAXOR\b", s)
        and re.search(r"\b3344 *S\b", s)
        and not re.search(r"\b(?:DAF|VW|VOLKSWAGEN)\b", s)
    ):
        opcoes.append(AXOR)
    if re.search(r"\bDAF +XF *(?:FT[ST] *)?530\b", s):
        opcoes.append(XF)
    if (
        re.search(r"\bMETEOR\b", s)
        and re.search(r"\b29[. ]?520\b", s)
        and not re.search(r"\b(?:DAF|MERCEDES|AXOR|29[. ]?530)\b", s)
    ):
        opcoes.append(METEOR)
    return opcoes[0] if len(opcoes) == 1 else None


def oferta(url, codigo, nome, anos, km, preco):
    modelo = identificar(nome)
    nome = re.sub(r"([468][xX][246])T\b", r"\1", nome)
    eixos = tracao(nome, piloto=False)
    if not modelo or not preco or (modelo == AXOR and eixos != "6x4"):
        return None
    if not eixos and re.search(r"\b[468]\s*[x×]\s*[246]\b", nome, re.IGNORECASE):
        return None
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:\.\d{3})+)", km):
        return None
    ano = re.fullmatch(r"(20\d\d)(?:\s*/\s*(20\d\d))?", anos)
    if not ano or ano[2] and int(ano[2]) - int(ano[1]) not in (0, 1):
        return None
    return {
        "codigo": codigo,
        "url": url,
        "uf": "PA",
        "modelo": modelo,
        "tracao": eixos,
        "tipo_veiculo": CAVALO
        if modelo == AXOR or "CAVALO MEC" in nome.upper()
        else INDEFINIDO,
        "carroceria": "",
        "ano_informado": int(ano[2] or ano[1]),
        "tipo_ano": "modelo" if ano[2] else "informado",
        "km": int(km.replace(".", "")) or None,
        "exibido_centavos": preco,
    }


def mercado(
    pagina, abrir, *, estado="Pará", ibge="15", reconhecer=identificar, montar=oferta
):
    opcoes = pagina.select('select[name="state_id"] option[selected]')
    bloco = pagina.select_one(".mob-search-results")
    total = re.match(r"(\d+) veículos? encontrados?\b", texto(bloco))
    if (
        not total
        or not opcoes
        or any(o.get("value") != ibge or texto(o) != estado for o in opcoes)
    ):
        raise ValueError("Filtro estadual do Mercado Caminhões não confirmado")
    cards = bloco.select(".mob-hcard")
    if (
        len(cards) > int(total[1])
        or not cards
        and (int(total[1]) or "Nenhum anúncio encontrado" not in texto(bloco))
    ):
        raise ValueError("Resultados ausentes no Mercado Caminhões")
    novos = []
    for card in cards:
        link = card.select_one('a[href^="/caminhoes/"]')
        if not link:
            continue  # A página estadual também lista implementos.
        local = texto(card.select_one(".mob-hcard__details span:last-child"))
        if not local.endswith(", " + estado):
            raise ValueError("Anúncio fora do estado selecionado")
        nome = (
            texto(card.select_one(".mob-hcard__make"))
            + " "
            + texto(card.select_one(".mob-hcard__model"))
        )
        if not reconhecer(nome) or INATIVO.search(texto(card)):
            continue
        rota = re.fullmatch(r"/caminhoes/[a-z0-9-]+/[a-z0-9-]+/(\d+)", link["href"])
        if not rota:
            raise ValueError("Rota de caminhão desconhecida")
        url = urljoin(MERCADO, link["href"])
        ficha = abrir(url)
        titulo = ficha.select_one("h1.vehicle-title")
        canonica = ficha.select_one('link[rel="canonical"]')
        if (
            not canonica
            or canonica.get("href") not in (url, url.replace("//www.", "//"))
            or not titulo
            or not texto(titulo).upper().startswith(nome.upper())
        ):
            continue
        corpo = texto(titulo.parent)
        info = re.search(
            r"Preço (R\$ [\d.,]+) Ano (\d{4}) Quilometragem ([\d.]+) km", corpo
        )
        if (
            not info
            or INATIVO.search(corpo)
            or f"Localização {local.removesuffix(', ' + estado)} - {estado}"
            not in corpo.partition("Descrição")[0]
            or valor(info[1]) != valor(texto(card.select_one(".mob-hcard__price")))
            or f"{info[2]} • {info[3]} km" not in texto(card)
        ):
            continue
        item = montar(
            url, rota[1], corpo.partition("Preço ")[0], info[2], info[3], valor(info[1])
        )
        if item:
            novos.append(item)
    return len(cards), novos


def superpesados(base, abrir, vistos):
    novos = []
    urls = set()
    # A mesma oferta pode aparecer tanto na categoria quanto na página de marca.
    for pagina in range(1, 4):
        vitrine = abrir(base if pagina == 1 else f"{base}/{pagina}")
        cards = vitrine.select("section.products article.products_item")
        if not cards:
            raise ValueError("Catálogo do Super Pesados Brasil ausente")
        for card in cards:
            link = card.select_one("a[href][title]")
            if not link or not re.fullmatch(
                re.escape(SUPER) + r"anuncio/[a-z0-9-]+", link["href"]
            ):
                raise ValueError("Link de anúncio inesperado")
            url, nome = link["href"], link["title"]
            urls.add(url)
            local = texto(card.select_one(".location"))
            if (
                not local.endswith("/PA")
                or url in vistos
                or INATIVO.search(texto(card))
                or not re.search(r"\b(?:axor|meteor|daf +xf)", nome, re.IGNORECASE)
                or texto(card.select_one(".condition")) != "Usado"
            ):
                continue
            ficha = abrir(url)
            vistos.add(url)
            canonica = ficha.select_one('link[rel="canonical"]')
            s = texto(ficha.select_one(".product_info")).partition(
                "Enviar uma Proposta"
            )[0]
            dados = re.search(
                r"ANÚNCIO: ([A-Z0-9-]+) VISITAS: [\d.]+ QUILOMETRAGEM ([\d.]+) KM ANO/MODELO (\d{4})/",
                s,
            )
            preco = valor(texto(card))
            if (
                not dados
                or not canonica
                or canonica.get("href") != url
                or texto(ficha.h1).upper() != nome.upper()
                or INATIVO.search(s)
                or f"LOCALIZAÇÃO {local} Por R$" not in s
                or valor(s.rpartition("LOCALIZAÇÃO ")[2]) != preco
                or texto(card.select_one(".km")) != dados[2] + " KM"
                or texto(card.select_one(".year")) != dados[3]
            ):
                continue
            # Alguns títulos trazem apenas a família. Usar a versão declarada na
            # descrição desta oferta, nunca a dos veículos relacionados.
            descricao = s.partition(texto(ficha.h1))[2].partition("ANÚNCIO:")[0]
            item = oferta(
                url, dados[1], nome + " " + descricao, dados[3], dados[2], preco
            )
            if item:
                novos.append(item)
        if not vitrine.select_one(f'.paginator a[href="{base}/{pagina + 1}"]'):
            break
    return len(urls), novos


def total_encontrado(pagina, seletor):
    m = re.fullmatch(r"(\d+) veículos? encontrados?", texto(pagina.select_one(seletor)))
    if not m:
        raise ValueError("Total de veículos ausente")
    return int(m[1])


def selectrucks(url, render):
    pagina = render(url)
    marca = url.split("=")[-1]
    cards = pagina.select(f'article.est-card[data-marca="{marca}"]')
    # O HTML inclui também os cartões ocultos das outras marcas.
    if texto(pagina.select_one(".est-achip span")) != marca or len(
        cards
    ) != total_encontrado(pagina, "p.est-count"):
        raise ValueError("Filtro de marca incompleto")
    novos = []
    for card in cards:
        local = texto(card.select_one(".est-loc"))
        if not local.endswith(" (PA)") or card.get("data-tipo") != "Seminovo":
            continue
        nome = texto(card.select_one(".est-tt"))
        if versao := card.select_one(".est-ver"):
            nome += " " + texto(versao)
        if not identificar(nome) or INATIVO.search(texto(card)):
            continue
        link = urljoin(SELECT, card.select_one("a.est-cta")["href"])
        rota = FICHA_SELECT.fullmatch(link)
        info = re.match(
            r"(\d{4}/\d{4}) ([\d.]+) km\b", texto(card.select_one(".est-specs"))
        )
        if not rota or not info:
            raise ValueError("Cartão da SelecTrucks incompleto")
        ficha = render(link)
        tecnica = texto(ficha.select_one("dl.ein-fg"))
        preco = valor(texto(ficha.select_one(".ein-preco-v")))
        if (
            texto(ficha.select_one("h1.ein-h1")).upper() != nome.upper()
            or texto(ficha.select_one(".ein-meta")) != f"{local} {info[0]}"
            or f"Cidade {local}" not in tecnica
            or f"Ano {info[1]} KM {info[2]} km" not in tecnica
            or int(card["data-preco"]) * 100 != preco
            or INATIVO.search(texto(ficha).partition("Ficha técnica")[0])
        ):
            continue
        item = oferta(link, rota[1], nome, info[1], info[2], preco)
        if item and tracao(tecnica, piloto=False) == item["tracao"]:
            novos.append(item)
    return len(cards), novos


def estoque_revemar(pagina, unidade):
    filtro = pagina.select('#list-filters input[name="unit_id[]"][checked]')
    if (
        len(filtro) != 1
        or filtro[0]["value"] != unidade
        or UNIDADES[unidade] not in texto(filtro[0].parent)
    ):
        raise ValueError("Unidade da Revemar divergente")
    total = total_encontrado(pagina, ".vehicleCounterText")
    modelos = pagina.select('#list-filters input[name="brand_model_id[]"]')
    quantidades = [re.search(r"\((\d+)\)$", texto(e.parent)) for e in modelos]
    if not all(quantidades) or sum(int(q[1]) for q in quantidades) != total:
        raise ValueError("Contagem por modelo incompleta")
    alvo = any(
        re.search(
            r"\b(?:AXOR|3344|XF|METEOR|29[. -]?520)", m["data-value"], re.IGNORECASE
        )
        for m in modelos
    )
    return total, alvo


def revemar(url, render):
    pagina = render(url)
    total, alvo = estoque_revemar(pagina, url.split("=")[-1])
    if not alvo:
        return total, []
    cards = pagina.select("#list-cars > div.card")
    if len(cards) != total:
        raise ValueError("Estoque da unidade incompleto")
    novos = []
    for card in cards:
        nome = texto(card.select_one("h5.title"))
        if not identificar(nome) or INATIVO.search(texto(card)):
            continue
        link = urljoin(REVEMAR, card.select_one("a.img")["href"])
        rota = FICHA_REVEMAR.fullmatch(link)
        info = re.match(
            r"(\d{4} / \d{4}) ([\d.]+) Km\b", texto(card.select_one(".infos"))
        )
        if not rota or not info:
            raise ValueError("Ficha da Revemar sem identificação")
        ficha = render(link)
        campos = [texto(c) for c in ficha.select(".inline-data-binding")]
        # As lojas do menu, o rodapé e o filtro de unidade não localizam o veículo.
        descricao = texto(ficha.select_one("p .inline-data-binding"))
        locais = re.findall(
            r"\b(?:veículo em|localização:|local do veículo:) [\w .'-]+/([A-Z]{2})\b",
            descricao,
            re.IGNORECASE,
        )
        preco = valor(texto(card.select_one(".price")))
        if (
            [uf.upper() for uf in locais] != ["PA"]
            or INATIVO.search(descricao)
            or nome not in campos
            or info[1] not in campos
            or info[2] + " Km" not in campos
            or valor(texto(ficha.select_one(".valueFirstPrice"))) != preco
        ):
            continue
        item = oferta(link, rota[1], nome, info[1], info[2], preco)
        if item:
            novos.append(item)
    return total, novos


def preparar(aba, url):
    if url.startswith(ESTOQUE_SELECT):
        seletor = ".est-achip span"
    elif FICHA_SELECT.fullmatch(url):
        seletor = ".ein-meta"
    elif FICHA_REVEMAR.fullmatch(url):
        seletor = ".valueFirstPrice"
    elif url.startswith(ESTOQUE_REVEMAR):
        unidade = url.removeprefix(ESTOQUE_REVEMAR)
        if unidade not in UNIDADES:
            raise ValueError("Unidade fora do Pará")
        seletor = f'#list-filters input[name="unit_id[]"][value="{unidade}"][checked]'
    else:
        raise ValueError("Página não reconhecida")
    aba.locator(seletor).first.wait_for(state="attached", timeout=15000)
    if url.startswith(ESTOQUE_REVEMAR):
        # O contador e os filtros são preenchidos em momentos diferentes.
        aba.locator(".vehicleCounterText").filter(
            has_text=re.compile(r"\d+ veículos? encontrados?")
        ).first.wait_for(state="attached", timeout=10000)
        # Só expandir as páginas se o filtro de modelos indicar um candidato.
        total, alvo = estoque_revemar(
            BeautifulSoup(aba.content(), "html.parser"), unidade
        )
        cards = aba.locator("#list-cars > div.card")
        for _ in range(6):
            n = cards.count()
            if not alvo or n >= total:
                break
            aba.locator(".btnLoadMore").click(timeout=4000)
            cards.nth(n).wait_for(state="attached", timeout=6000)


def pesquisar(fonte, busca, ler, render, vistos):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    url = CONSULTAS[fonte, busca]
    if fonte == "superpesados":
        return superpesados(url, abrir, vistos)
    if fonte == "mercadocaminhoes":
        return mercado(abrir(url), abrir)
    if fonte == "selectrucks":
        return selectrucks(url, render)
    return revemar(url, render)
