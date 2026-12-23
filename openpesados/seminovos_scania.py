"""Vitrine pública e fichas de cavalos mecânicos da rede Scania."""

import re
from time import sleep
from urllib.parse import urljoin

from .canais_norte import SCANIA, conferir, km, linha
from .fontes_axor import texto, valor
from .uso import normalizar
from .vitrines import CAVALO

# A localização deve constar no cartão e na ficha da loja que oferta a unidade.
CIDADES = {
    "porto velho": "RO",
    "vilhena": "RO",
    "ji parana": "RO",
    "manaus": "AM",
    "belem": "PA",
    "ananindeua": "PA",
    "maraba": "PA",
    "santarem": "PA",
    "parauapebas": "PA",
    "redencao": "PA",
    "araguaina": "TO",
    "palmas": "TO",
    "imperatriz": "MA",
    "sao luis": "MA",
    "teresina": "PI",
    "fortaleza": "CE",
    "mossoro": "RN",
    "natal": "RN",
    "recife": "PE",
    "jaboatao dos guararapes": "PE",
    "petrolina": "PE",
    "salvador": "BA",
    "feira de santana": "BA",
    "barreiras": "BA",
    "vitoria da conquista": "BA",
    "aracaju": "SE",
    "maceio": "AL",
    "joao pessoa": "PB",
    "campina grande": "PB",
    "boa vista": "RR",
    "rio branco": "AC",
    "macapa": "AP",
}


def vitrine(pagina):
    """Paginar pelos botões públicos e conferir o total antes de processar fichas."""
    titulo = (
        pagina.locator("h1").filter(has_text=re.compile(r"^\d+\s+veículos?$")).first
    )
    total = int(titulo.inner_text(timeout=12000).split()[0])
    if pagina.locator("#cmp.show").count():
        pagina.locator("#select-tech").click(timeout=6500)
    lotes = []
    vistos = set()
    while len(vistos) < total:
        cards = pagina.locator(".resultlist-item")
        cards.first.wait_for(state="attached", timeout=12000)
        atual = cards.first.locator("a[href*='vehicle=']").first.get_attribute("href")
        conferir(atual and atual not in vistos)
        lote = cards.evaluate_all("els => els.map(el => el.outerHTML).join('')")
        ids = cards.evaluate_all(
            """els => els.map(el => el.querySelector('a[href*="vehicle="]').getAttribute('href'))"""
        )
        conferir(len(set(ids)) == len(ids) > 0 and vistos.isdisjoint(ids))
        vistos.update(ids)
        lotes.append(lote)
        if len(vistos) >= total:
            break
        sleep(1)
        pagina.locator(f'button.page-link[data-page="{len(lotes) + 1}"]').first.click(
            timeout=7500
        )
        pagina.wait_for_function(
            """old => {
          const a=document.querySelector('.resultlist-item a[href*="vehicle="]');
          return a && a.getAttribute('href')!==old;
        }""",
            arg=atual,
            timeout=14000,
        )
    conferir(len(vistos) == total)
    return f'<section data-total="{total}">' + "".join(lotes) + "</section>"


def localidade(loja):
    return next(
        (
            uf
            for cidade, uf in CIDADES.items()
            if normalizar(loja).endswith(" " + cidade)
        ),
        None,
    )


def cartoes(p):
    cards = p.select(".resultlist-item")
    conferir(len(cards) == int(p.select_one("section[data-total]")["data-total"]))
    for card in cards:
        nome = texto(card.select_one(".rl-i-title"))
        href = card.select_one('a[href*="vehicle="]')["href"]
        if not localidade(texto(card.select_one(".vd_value.height-auto"))):
            nome = ""
        yield nome, urljoin(SCANIA, href), card


def ficha(nome, url, c, a, p, ler):
    conferir(texto(p.select_one("h2.vd-price")) == nome)
    dados = {
        normalizar(texto(k)): texto(v)
        for k, v in zip(p.select(".th-content"), p.select(".td-content"), strict=True)
    }
    conferir(
        dados["marca"] + " " + dados["modelo"] == nome
        and dados["numero de ordem"] in texto(a.select_one(".rl-i_title_subheadline"))
    )
    preco = valor(texto(a.select_one(".vehicle_price")))
    conferir(preco and preco == valor(" ".join(texto(x) for x in p.select("h2"))))
    loja = texto(a.select_one(".vd_value.height-auto"))
    conferir(texto(p.select_one(".contactdetails .dealer-name span")) == loja)
    uf = localidade(loja)
    ano = int(dados["ano modelo"])
    fab = int(dados["ano de producao"])
    resumo = [texto(x) for x in a.select(".vd_value")]
    conferir(ano - fab in (0, 1) and str(ano) in resumo and "Cavalo Mecânico" in resumo)
    conferir(
        dados["quilometragem"] in resumo
        and "cavalo mecanico" in normalizar(dados["tipo de estrutura"])
    )
    return linha(
        url,
        c,
        uf,
        nome,
        ano,
        km(dados["quilometragem"]),
        preco,
        tipo=CAVALO,
        eixos=dados["configuracao de eixos"],
        criterio="loja_da_ficha",
    )
