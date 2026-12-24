"""Triagem dos quatro modelos nas vitrines do Norte e Nordeste."""

import json
import re
from collections import Counter
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, ofertas_marcas
from .fontes import verificar_acesso
from .fontes_axor import texto
from .geografia import REGIOES
from .locais_anuncios import ibge
from .para import INATIVO
from .setores import INDISPONIVEL
from .uso import normalizar

FOCO = (axor2545.MODELO, "M.BENZ/ACCELO 1117", "VW TRUCK E BUS/18.260", "SCANIA/R560")
AGROADS = {
    "Bahia": (
        "BA",
        "https://www.agroads.com.br/maquinaria-agricola/caminhoes-usados-em-bahia-brasil/",
    ),
    "Pará (PA)": (
        "PA",
        "https://www.agroads.com.br/maquinaria-agricola/caminhoes-usados-em-para-(pa)-brasil/",
    ),
}
# A região de operação da loja não determina o município do veículo.
CANAIS = {
    "agroads": (
        "Marketplace",
        "",
        "",
        "https://www.agroads.com.br/maquinaria-agricola/caminhoes-usados/",
    ),
    "novo_mundo": (
        "Concessionária",
        "",
        "",
        "https://www.novomundocaminhoes.com.br/usados",
    ),
    "wlm_trukados": (
        "Concessionária",
        "",
        "",
        "https://www.seminovos.wlmscania.com.br/estoque",
    ),
    "gs_recife": ("Revenda", "", "", "https://www.gscaminhoes.com.br/estoque"),
    "comtrasil": ("Frota", "", "", "https://www.comtrasil.com.br/semi-novos/"),
    "portal_caminhoneiro": (
        "Marketplace",
        "",
        "",
        "https://portaldocaminhoneiro.com.br/classificados",
    ),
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
    "agroads": r"/[a-z0-9-]+_\d+\.html",
    "novo_mundo": r"/usado/\d+",
    "wlm_trukados": r"/estoque/[a-z0-9-]+-\d+",
    "gs_recife": r"/veiculo/\d+",
    "comtrasil": r"/portfolio/[a-z0-9-]+/",
    "portal_caminhoneiro": r"/classificados/[a-z0-9]{10}",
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
    nome = re.split(r"\bplaca\b", titulo, flags=re.IGNORECASE)[0]
    s = normalizar(nome.replace("×", "x"))
    s = re.sub(r"^mercedes bens ", "mercedes benz ", s)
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


def local_wlm(no):
    m = re.fullmatch(r"Trukados (.+) \(([A-Z]{2})\)", texto(no), re.IGNORECASE)
    return (m[1], m[2].upper()) if m else ("", "")


def local_ficha(fonte, s):
    if fonte == "wlm_trukados":
        return local_wlm(s.select_one("h2"))
    if fonte == "agroads":
        cidade, _, estado = texto(s.select_one("dl dd")).rpartition(", ")
        return cidade, AGROADS[estado][0] if estado in AGROADS else ""
    trecho = texto(s.select_one("p"))
    m = re.search(r"\bem (.+?)/([A-Z]{2})\b", trecho)
    return m.groups() if m else ("", "")


# A lista pública do Portal informa explicitamente se há mais páginas.
PORTAL_LISTA = "https://portaldocaminhoneiro.com.br/api/anuncios?q=&tipo=&uf=&marca=&anoMin=&anoMax=&precoMin=&precoMax=&ordem=recentes&pagina="
# Isolar a oferta de sugestões de outros veículos e de "direitos reservados".
FICHAS = {
    "agroads": "#producto_datos",
    "portal_caminhoneiro": "article#corpo",
    "wlm_trukados": ".vehicle-stock-details",
    "gs_recife": "main .grid:has(aside)",
    "novo_mundo": ".product_details_area",
    "comtrasil": "div:has(> .header-base):has(> .section-item)",
}


def catalogo_agroads(abrir, resultado):
    vistos = set()
    for estado, (uf, base) in AGROADS.items():
        for numero in range(1, 13):
            url = base if numero == 1 else base + f"_pag_{numero}"
            s = abrir(url)
            resultado.paginas.append(url)
            pagina = re.search(r"Página (\d+) de (\d+)\b", texto(s))
            itens = s.select(".lista li .flexi")
            if (
                not itens
                or not pagina
                or int(pagina[1]) != numero
                or not numero <= int(pagina[2]) <= 12
            ):
                raise ValueError("Catálogo estadual incompleto")
            for item in itens:
                a = item.select_one("a.titulo[href]")
                link = endereco("agroads", a["href"])
                cidade, _, rotulo = texto(item.select_one(".adicional")).rpartition(
                    " - "
                )
                if rotulo != estado or link in vistos:
                    raise ValueError("UF divergente ou anúncio repetido na Agroads")
                vistos.add(link)
                yield link, texto(a), texto(item.parent), (cidade, uf)
            if numero == int(pagina[2]):
                break


def cartoes(fonte, s):
    """Os catálogos nacionais com filial ou cidade exigem checagem de local."""
    if fonte == "portal_caminhoneiro":
        if (
            not isinstance(s, dict)
            or not isinstance(s.get("temMais"), bool)
            or not isinstance(s.get("itens"), list)
        ):
            raise ValueError("Paginação do Portal inválida")
        for item in s["itens"]:
            nome = item["titulo"]
            caminhao = item["tipo"] in ("Caminhão", "Cavalo mecânico")
            yield (
                "/classificados/" + item["id"],
                nome if caminhao else "",
                nome,
                (item["cidade"] or "", item["uf"] or ""),
            )
    elif fonte == "wlm_trukados":
        for card in s.select(".vehicles-container .card"):
            links = [
                a["href"]
                for a in card.select("a[href]")
                if texto(a) == "Mais informações"
            ]
            if len(links) != 1:
                raise ValueError("Ficha WLM sem link único")
            yield (
                links[0],
                texto(card.select_one("h3")),
                texto(card),
                local_wlm(card.select_one("p.text-capitalize")),
            )
    elif fonte == "gs_recife":
        links = s.select('a[href^="/veiculo/"]')
        total = re.search(
            r"\b(\d+) veículos? disponíve(?:is|l)\b", texto(s), re.IGNORECASE
        )
        if not total or int(total[1]) != len(links):
            raise ValueError("Vitrine GS incompleta")
        for a in links:
            yield a["href"], texto(a.select_one("h3")), texto(a), None
    elif fonte == "novo_mundo":
        for card in s.select(".car_product_item"):
            a = card.select_one('h3 a[href^="usado/"]')
            yield a["href"], texto(a), texto(card), None
    elif fonte == "comtrasil":
        for card in s.select(".maso-item"):
            a = card.select_one("h3 a[href]")
            yield a["href"], texto(a), texto(card), None
    elif fonte == "fendaw_to":
        total = re.search(r"\bVeículos (\d+) Implementos\b", texto(s))
        links = s.select('a[href^="/veiculo/"]')
        if not total or int(total[1]) != len(links):
            raise ValueError("Vitrine Fendaw incompleta")
        for a in links:
            yield (
                a["href"],
                texto(a.parent.select_one("h3")),
                texto(a.parent.parent),
                None,
            )
    elif fonte == "aragao_ce":
        for a in s.select('main a.block[href^="/caminhoes/"]'):
            yield (
                a["href"],
                titulo_aragao(a.parent.select_one("h3")),
                texto(a.parent),
                None,
            )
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
                None,
            )
    else:
        for a in s.select('main a[href^="/seminovos/"]'):
            yield a["href"], texto(a.select_one("h2,h3") or a), texto(a), None


def catalogo(fonte, abrir, resultado):
    if fonte == "agroads":
        yield from catalogo_agroads(abrir, resultado)
        return
    base = CANAIS[fonte][3]
    vistos = set()
    total = None
    parametro = "page" if fonte == "wlm_trukados" else "pagina"
    for numero in range(1, 13):
        url = base if numero == 1 else base + f"?{parametro}={numero}"
        if fonte == "portal_caminhoneiro":
            url = PORTAL_LISTA + str(numero)
        s = abrir(url)
        resultado.paginas.append(url)
        itens = list(cartoes(fonte, s))
        if not itens:
            if fonte == "portal_caminhoneiro":
                if numero != 1 or s["temMais"]:
                    raise ValueError("Página vazia na sequência de classificados")
                resultado.avisos.append("Estoque explicitamente vazio")
                return
            vazio = s.select_one('main [role="status"]')
            if (
                fonte == "rezende_norte"
                and vazio
                and "Nenhum seminovo publicado" in texto(vazio)
            ):
                resultado.avisos.append("Estoque explicitamente vazio")
                return
            raise ValueError("Vitrine sem cartões reconhecidos")
        for href, nome, cartao, local in itens:
            link = endereco(fonte, href)
            if link in vistos:
                raise ValueError("Ficha repetida na paginação")
            vistos.add(link)
            yield link, nome, cartao, local
        if fonte == "portal_caminhoneiro":
            if not s["temMais"]:
                return
            continue
        if fonte == "wlm_trukados":
            m = re.search(r"Localizados? (\d+) resultados?", texto(s), re.IGNORECASE)
            if (
                not m
                or (total is not None and total != int(m[1]))
                or len(vistos) > int(m[1])
            ):
                raise ValueError("Total WLM divergente")
            total = int(m[1])
            if len(vistos) == total:
                return
            continue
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
        if url.startswith(PORTAL_LISTA):
            return json.loads(ler(url))
        if fonte in DINAMICOS:
            return render(url)
        return BeautifulSoup(ler(url), "html.parser")

    ordem = list(dict.fromkeys(a["modelo"] for a in alvos if a["modelo"] in FOCO))
    pendentes = []
    descartes = Counter()
    for url, nome, cartao, local in catalogo(fonte, abrir, resultado):
        resultado.cartoes += 1
        if INDISPONIVEL.search(normalizar(cartao)) or INATIVO.search(cartao):
            descartes["indisponíveis ou fora do escopo"] += 1
            continue
        modelo = identificar(nome)
        if modelo in ordem:
            if local is not None:
                cidade, uf = local
                if REGIOES.get(uf) not in ("Norte", "Nordeste") or not ibge(uf, cidade):
                    descartes["candidatos fora da região ou sem município válido"] += 1
                    continue
            pendentes.append((ordem.index(modelo), modelo, url, nome, local))
    for _, modelo, url, nome, local in sorted(pendentes):
        s = abrir(url)
        resultado.paginas.append(url)
        ficha = s.select_one(FICHAS[fonte]) if fonte in FICHAS else s
        corpo = texto(ficha).split("Sugestões para você")[0]
        if INDISPONIVEL.search(normalizar(corpo)) or re.search(
            r"\b(?:sinistrad[oa]|sucata|recuperado de sinistro|zero km|0 km)\b",
            normalizar(corpo),
        ):
            descartes["fichas indisponíveis"] += 1
            continue
        if local is not None:
            cidade, uf = local_ficha(fonte, ficha)
            origem, estado = local
            if uf != estado or ibge(uf, cidade) != ibge(estado, origem):
                descartes["município divergente"] += 1
                continue
        h = ficha.select_one("main h1") or ficha.select_one("h1")
        if fonte == "novo_mundo":
            h = ficha.select_one(".product_list_right h3")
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
        motivo = "confirmar município no Norte ou Nordeste e condições da oferta"
        if modelo == axor2545.MODELO and not eixos:
            motivo = "confirmar tração 6x2 e município no Norte ou Nordeste"
        resultado.pistas.append([modelo, url, motivo])
    resultado.avisos.extend(f"{n} {motivo}" for motivo, n in descartes.items())
    return resultado
