"""Estoque da fábrica. A ficha só abre a partir do próprio catálogo."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import ofertas_marcas, redes
from .fontes import verificar_acesso
from .fontes_axor import texto, valor
from .redes import conferir
from .uso import normalizar

BASE = "https://www.volksconfia.com.br/"
LINK = 'a[href^="/vehicle/"]'


def cartoes(p):
    cards = {}
    for a in p.select(LINK):
        m = re.fullmatch(r"/vehicle/(\d+)", a["href"])
        conferir(m)
        card = a.find_parent("div", class_="p-3")
        nome = texto(card.h3)
        # O portal é multimarcas. A marca só será confirmada na ficha técnica.
        s = normalizar(nome)
        if re.match(r"^(?:constellation )?(?:18 ?260|30 ?320)\b", s):
            nome = "Volkswagen " + nome
        if re.match(r"^(?:axor|accelo)\b", s):
            nome = "Mercedes-Benz " + nome
        cards[m[1]] = (nome, card)
    conferir(cards and len(cards) == len(p.select(LINK)))
    return cards


def ficha(codigo, nome, card, p):
    secao = next(
        (x for x in p.select("h2") if normalizar(texto(x)) == "ficha tecnica"), None
    )
    conferir(secao)
    campos = {
        normalizar(texto(x.span)): texto(x.select("span")[1])
        for x in secao.parent.select("div.flex")
        if len(x.select("span")) == 2
    }
    titulo = texto(p.h1)
    marca = normalizar(campos["marca"])
    alvo = redes.modelo(nome)
    conferir(
        marca
        in (
            ("vw", "volkswagen")
            if alvo in (redes.VW, redes.VW_30)
            else ("mercedes benz", "mb")
        )
    )
    if not re.match(r"^(?:vw|volkswagen|mercedes benz|mb)\b", normalizar(titulo)):
        titulo = marca + " " + titulo
    preco = valor(texto(p.h1.parent))
    conferir(preco and preco == valor(texto(card)))
    fabricacao, modelo = campos["ano de fabricacao"], campos["ano do modelo"]
    ano = re.search(r"\bano do modelo (\d{4})\b", normalizar(texto(card)))
    conferir(ano and ano[1] in (fabricacao, modelo))
    item = redes.registro(
        alvo,
        titulo,
        codigo,
        urljoin(BASE, "vehicle/" + codigo),
        fabricacao + "/" + modelo,
        campos["distancia percorrida"],
        preco,
        "NI",
        campos.get("implemento", ""),
        tracao=ofertas_marcas.eixos(campos.get("eixos", "")),
    )
    item["ano_cartao"] = int(ano[1])
    return item


def proxima(pagina):
    botao = pagina.get_by_role("button", name="Próxima", exact=True)
    if botao.is_disabled():
        return False
    href = pagina.locator(LINK).first.get_attribute("href")
    conferir(re.fullmatch(r"/vehicle/\d+", href))
    pagina.wait_for_timeout(1050)
    botao.click(timeout=4000)
    pagina.locator(f'a[href="{href}"]').first.wait_for(state="detached", timeout=7000)
    pagina.locator(LINK).first.wait_for(timeout=8000)
    return True


def coletar(pagina):
    pagina.locator(LINK).first.wait_for(timeout=16000)
    aviso = pagina.get_by_role("button", name="Rejeitar", exact=True)
    if aviso.count():
        aviso.click(timeout=5000)
    vistos, itens, paginas = set(), [], {}
    for numero in range(30):
        cards = cartoes(BeautifulSoup(pagina.content(), "html.parser"))
        conferir(vistos.isdisjoint(cards))
        vistos.update(cards)
        for codigo, (nome, card) in cards.items():
            if not redes.modelo(nome):
                continue
            url = urljoin(BASE, "vehicle/" + codigo)
            verificar_acesso(url)
            pagina.locator(f'a[href="/vehicle/{codigo}"]').click(timeout=5000)
            pagina.wait_for_url(url, timeout=8000)
            pagina.get_by_text("Ficha Técnica", exact=True).first.wait_for(timeout=8000)
            html = pagina.content()
            try:
                item = ficha(codigo, nome, card, BeautifulSoup(html, "html.parser"))
            except ValueError:
                pass
            else:
                itens.append(item)
                paginas[url] = html
            pagina.get_by_text("Voltar para ofertas", exact=True).first.click(
                timeout=5000
            )
            pagina.locator(LINK).first.wait_for(timeout=8000)
            # Ao voltar, a loja pode retornar à primeira página do catálogo.
            primeiro = f'a[href="/vehicle/{next(iter(cards))}"]'
            if not pagina.locator(primeiro).count():
                for _ in range(numero):
                    conferir(proxima(pagina))
            conferir(pagina.locator(primeiro).count())
        if not proxima(pagina):
            return len(vistos), itens, paginas
    raise ValueError("Paginação da VolksConfia excedeu o limite")
