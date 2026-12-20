"""Percorre as listagens públicas sem misturar falhas com páginas vazias."""

import re
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

from bs4 import BeautifulSoup

from .anuncios import FONTES, estoque, extrair
from .fontes import AGENTE, verificar_acesso
from .maquinas import maquinas
from .marketplaces import listar_trucadao, trucadao


def sessao():
    cliente = build_opener(HTTPCookieProcessor())

    def ler(url, post=None):
        verificar_acesso(url)
        pedido = Request(url, data=post, headers={"User-Agent": AGENTE})
        with cliente.open(pedido, timeout=60) as resposta:
            return resposta.read().decode("utf-8")

    return ler


def proxima(soup):
    """Usa apenas o botão público de próxima página dos estoques ASP.NET."""
    for a in soup.select("form a[href]"):
        if a.get_text(strip=True) != "Próxima":
            continue
        alvo = re.fullmatch(
            r"javascript:__doPostBack\('(ctl00\$body\$DataPager\d+\$ctl\d+\$ctl\d+)',''\)",
            a["href"],
        )
        if alvo:
            dados = {
                campo["name"]: campo.get("value", "")
                for campo in a.find_parent("form").select(
                    'input[type="hidden"][name^="__"]'
                )
            }
            dados.update(__EVENTTARGET=alvo[1], __EVENTARGUMENT="")
            return urlencode(dados).encode()
    raise ValueError("Paginação incompleta. Não encontrei o botão Próxima.")


def coletar_fonte(fonte, dia, ler=None):
    ler = ler or sessao()
    url, parser = FONTES[fonte].url, FONTES[fonte].parser
    if parser is trucadao:
        paginas, html = listar_trucadao(ler)
        return paginas, extrair(fonte, html, dia, ler)
    if parser is maquinas:
        paginas = 1

        def consultar(link):
            nonlocal paginas
            if "/veiculo/" not in link:
                paginas += 1
            return ler(link)

        linhas = extrair(fonte, ler(url), dia, consultar)
        return paginas, linhas
    html = ler(url)
    if parser is not estoque:
        return 1, extrair(fonte, html, dia, ler)

    # As fichas individuais só são consultadas após conferir toda a paginação.
    inicio = 1
    total = None
    cards = {}
    for pagina in range(1, 21):
        soup = BeautifulSoup(html, "html.parser")
        faixa = re.search(
            r"Exibindo\s+(\d+)\s*-\s*(\d+)\s+de\s+(\d+)",
            " ".join(soup.stripped_strings),
        )
        if not faixa:
            raise ValueError("Não encontrei a contagem do estoque")
        de, ate, n = map(int, faixa.groups())
        itens = soup.select("a.card[href]")
        if (
            de != inicio
            or not de <= ate <= n
            or total not in (None, n)
            or len(itens) != ate - de + 1
        ):
            raise ValueError("Faixas, contagens ou ordem das páginas inconsistentes")
        total = n
        for card in itens:
            if card["href"] in cards:
                raise ValueError("Uma ficha se repetiu na paginação")
            cards[card["href"]] = str(card)
        if ate == total:
            return pagina, extrair(fonte, "".join(cards.values()), dia, ler)
        if pagina == 20:
            break
        inicio = ate + 1
        html = ler(url, proxima(soup))
    raise ValueError("Estoque acima do limite de páginas por execução")
