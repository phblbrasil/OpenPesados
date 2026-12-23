"""Triagem dos quatro modelos nas vitrines do Norte e Nordeste."""

import json
import re
from collections import Counter
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, ofertas_marcas
from .fontes import verificar_acesso
from .fontes_axor import texto
from .para import INATIVO
from .setores import INDISPONIVEL
from .uso import normalizar

FOCO = (axor2545.MODELO, "M.BENZ/ACCELO 1117", "VW TRUCK E BUS/18.260", "SCANIA/R560")
# A região de operação da loja não determina o município do veículo.
CANAIS = {
    "fendaw_to": ("Revenda", "", "", "https://fendawcaminhoes.com.br/estoque"),
    "aragao_ce": ("Revenda", "", "", "https://www.aragaocaminhoes.com.br/estoque/"),
    "renatruck_ne": ("Intermediação", "", "", "https://renatruckcaminhoes.com/"),
    "rezende_norte": (
        "Concessionária",
        "",
        "",
        "https://www.rezendecaminhoes.com.br/seminovos",
    ),
}
DINAMICOS = {"fendaw_to", "aragao_ce"}
ROTAS = {
    "fendaw_to": r"/veiculo/[a-z0-9-]+-[0-9a-f]{8}",
    "aragao_ce": r"/caminhoes/[a-z0-9-]+/[a-z0-9-]+/\d{4}/\d+/",
    "renatruck_ne": r"/caminhoes/[a-z0-9-]+/",
    "rezende_norte": r"/seminovos/[a-z0-9-]+/?",
}


def renderizar(aba, url):
    verificar_acesso(url)
    resposta = aba.goto(url, wait_until="domcontentloaded", timeout=30000)
    if resposta and resposta.status in (401, 403, 429):
        raise PermissionError("Acesso restrito")
    if not resposta or resposta.status != 200 or aba.url != url:
        raise ValueError("Página de estoque divergente")
    if url.startswith(CANAIS["fendaw_to"][3]):
        seletor = 'a[href^="/veiculo/"]'
    elif url.startswith(CANAIS["aragao_ce"][3]):
        seletor = 'main a.block[href^="/caminhoes/"]'
    else:
        seletor = 'main h1, main :text-is("Veículo Vendido"), h2:text-is("Detalhes do Veículo")'
    aba.locator(seletor).first.wait_for(state="attached", timeout=16000)
    return BeautifulSoup(aba.content(), "html.parser")


def endereco(fonte, href):
    base = CANAIS[fonte][3]
    url = urljoin(base, href)
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or u.netloc != urlsplit(base).netloc
        or u.query
        or u.fragment
        or not re.fullmatch(ROTAS[fonte], u.path)
    ):
        raise ValueError("Ficha fora da rota conhecida")
    return url


def identificar(titulo):
    s = normalizar(titulo.replace("×", "x"))
    s = re.sub(r"\b(accelo) 11 17\b", r"\1 1117", s)
    s = re.sub(r"^mercedes benz (?:mb |mercedes benz )", "mercedes benz ", s)
    s = re.sub(r"\baccelo1117\b", "accelo 1117", s)
    s = re.sub(r"^(?=axor|accelo)", "mercedes benz ", s)
    s = re.sub(r"^constellation ", "volkswagen constellation ", s)
    s = re.sub(r"\b([468]) x ([246])\b", r"\1x\2", s)
    s = re.sub(r"^scania r ?560(?=[ab]\b)", "scania r 560 ", s)
    if re.search(
        r"\b(?:actros|atego|atron|meteor|sucata|sinistro|leilao|lote|0 km|zero km)\b", s
    ):
        return None
    modelo = ofertas_marcas.modelo(s)
    if modelo in FOCO:
        return modelo


def titulo_aragao(no):
    # A família aparece no título e também no início da versão.
    nome = normalizar(texto(no)).split()
    referencia = no.parent if no.name == "h3" else no
    versao = normalizar(texto(referencia.find_next_sibling("p"))).split()
    for n in range(min(len(nome), len(versao)), 0, -1):
        if nome[-n:] == versao[:n]:
            return " ".join(nome + versao[n:])
    return " ".join(nome + versao)


def conferir_aragao(s, modelo):
    """A ficha pode marcar indisponibilidade mesmo quando o cartão continua visível."""
    for script in s.select('script[type="application/ld+json"]'):
        dados = json.loads(script.get_text())
        for item in dados if isinstance(dados, list) else [dados]:
            if not isinstance(item, dict) or item.get("@type") != "Vehicle":
                continue
            oferta = item.get("offers") or {}
            if identificar(item.get("name", "")) != modelo or oferta.get(
                "availability"
            ) not in ("https://schema.org/InStock", "http://schema.org/InStock"):
                return False
    return True


def cartoes(fonte, s):
    if fonte == "fendaw_to":
        total = re.search(r"\bVeículos (\d+) Implementos\b", texto(s))
        links = s.select('a[href^="/veiculo/"]')
        if not total or int(total[1]) != len(links):
            raise ValueError("Vitrine Fendaw incompleta")
        for a in links:
            yield a["href"], texto(a.parent.select_one("h3")), texto(a.parent.parent)
    elif fonte == "aragao_ce":
        for a in s.select('main a.block[href^="/caminhoes/"]'):
            yield a["href"], titulo_aragao(a.parent.select_one("h3")), texto(a.parent)
    elif fonte == "renatruck_ne":
        for card in s.select(".jet-listing-grid__item"):
            a = next(
                (
                    a
                    for a in card.select("a[href]")
                    if texto(a).lower() == "ver detalhes"
                ),
                None,
            )
            if not a:
                raise ValueError("Ficha Renatruck sem link")
            yield (
                a["href"],
                texto(card.select_one(".jet-listing-dynamic-field__content")),
                texto(card),
            )
    else:
        for a in s.select('main a[href^="/seminovos/"]'):
            yield a["href"], texto(a.select_one("h2,h3") or a), texto(a)


def catalogo(fonte, abrir, resultado):
    base = CANAIS[fonte][3]
    vistos = set()
    for numero in range(1, 13):
        url = base if numero == 1 else base + f"?pagina={numero}"
        s = abrir(url)
        resultado.paginas.append(url)
        itens = list(cartoes(fonte, s))
        if not itens:
            vazio = s.select_one('main [role="status"]')
            if (
                fonte == "rezende_norte"
                and vazio
                and "Nenhum seminovo publicado" in texto(vazio)
            ):
                resultado.avisos.append("Estoque explicitamente vazio")
                return
            raise ValueError("Vitrine sem cartões reconhecidos")
        for href, nome, cartao in itens:
            link = endereco(fonte, href)
            if link in vistos:
                raise ValueError("Ficha repetida na paginação")
            vistos.add(link)
            yield link, nome, cartao
        if fonte != "aragao_ce":
            return
        botoes = s.select("button.stock-pagination-page")
        if not botoes:
            if numero == 1:
                return
            raise ValueError("Paginação ausente")
        if texto(s.select_one("button.stock-pagination-page.is-active")) != str(numero):
            raise ValueError("Número de página divergente")
        if not any(texto(b) in ("»", str(numero + 1)) for b in botoes):
            return
    raise ValueError("Paginação excede o limite da coleta")


def monitorar(fonte, alvos, ler, render, resultado):
    def abrir(url):
        if fonte in DINAMICOS:
            return render(url)
        return BeautifulSoup(ler(url), "html.parser")

    ordem = list(dict.fromkeys(a["modelo"] for a in alvos if a["modelo"] in FOCO))
    pendentes = []
    descartes = Counter()
    for url, nome, cartao in catalogo(fonte, abrir, resultado):
        resultado.cartoes += 1
        if INDISPONIVEL.search(normalizar(cartao)) or INATIVO.search(cartao):
            descartes["indisponíveis ou fora do escopo"] += 1
            continue
        modelo = identificar(nome)
        if modelo in ordem:
            pendentes.append((ordem.index(modelo), modelo, url, nome))
    for _, modelo, url, nome in sorted(pendentes):
        s = abrir(url)
        resultado.paginas.append(url)
        corpo = texto(s).split("Sugestões para você")[0]
        if INDISPONIVEL.search(normalizar(corpo)) or re.search(
            r"\b(?:sinistrad[oa]|sucata|recuperado de sinistro|zero km|0 km)\b",
            normalizar(corpo),
        ):
            descartes["fichas indisponíveis"] += 1
            continue
        h = s.select_one("main h1") or s.select_one("h1")
        titulo = titulo_aragao(h) if fonte == "aragao_ce" else texto(h)
        if identificar(titulo) != modelo or INATIVO.search(titulo):
            descartes["modelo divergente"] += 1
            continue
        if fonte == "aragao_ce" and not conferir_aragao(s, modelo):
            descartes["cadastro divergente ou indisponível"] += 1
            continue
        eixos = set(
            re.findall(
                r"\b[ab]?([468]\s*x\s*[246])\b",
                normalizar((nome + " " + corpo).replace("×", "x")),
            )
        )
        eixos = {x.replace(" ", "") for x in eixos}
        if len(eixos) > 1 or (modelo == axor2545.MODELO and eixos and eixos != {"6x2"}):
            descartes["tração divergente"] += 1
            continue
        motivo = "confirmar município e condições da oferta"
        if modelo == axor2545.MODELO and not eixos:
            motivo = "confirmar tração 6x2 e município"
        resultado.pistas.append([modelo, url, motivo])
    resultado.avisos.extend(f"{n} {motivo}" for motivo, n in descartes.items())
    return resultado
