"""Anúncios e triagem de desmobilizações no sudeste do Pará."""

import hashlib
import re
from unicodedata import normalize
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import para
from .fontes_axor import km_descricao, texto, valor
from .normalizacao import tracao

MARABA = "Marabá"
PARAUAPEBAS = "Parauapebas"
CANAA = "Canaã dos Carajás"
CIDADES = {"maraba": MARABA, "parauapebas": PARAUAPEBAS, "canaa-dos-carajas": CANAA}
LOJAS = {
    "primecar": ("Prime Car Veículos", "primecarveiculos.com.br", MARABA),
    "novaveiculos": ("Nova Veículos", "www.novaveiculosmab.com.br", MARABA),
    "soseminovos": ("Só Seminovos", "soseminovos.com.br", MARABA),
    "nunescar": ("Nunes Car Multimarcas", "www.nunescar.com.br", PARAUAPEBAS),
}
REVENDEDORAS = {
    "rota-veiculos-maraba": ("Rota Veículos Marabá", MARABA),
    "serranaveiculos": ("Serrana_Veiculos", PARAUAPEBAS),
    "walterveiculos": ("Walter_Veiculos", PARAUAPEBAS),
    "cassioveiculos": ("Cassio Veiculos", PARAUAPEBAS),
    "lvkveiculos": ("LVK_Veiculos", PARAUAPEBAS),
}
CANAA_LOJAS = {
    "canaa-veiculos": "Canaa Veiculos",
    "pioneira-veiculos-e-locacoes": "Pioneira Veiculos e Locacoes",
}
FONTES = {
    **{k: (nome, "Revenda") for k, (nome, _, _) in LOJAS.items()},
    "carroquente": ("Carro Quente", "Marketplace"),
    "booscar": ("Booscar", "Marketplace"),
    "mfrural": ("MF Rural", "Marketplace"),
    "umuarama": ("Umuarama Seminovos", "Revenda"),
    "lenarge": ("Renova Lenarge", "Transportadora"),
    "tora": ("Tora Seminovos", "Transportadora"),
    "sidertrans": ("Sidertrans", "Transportadora"),
    "schindler": ("Schindler Transportes", "Transportadora"),
    "mapadoleilao": ("Mapa do Leilão", "Leilão"),
    "ativosvale": ("Rede de Ativos Vale", "Desmobilização"),
}
VALE = "https://leiloei.com/busca/redeColaborativa/vale"
UMUARAMA = "https://www.umuaramaseminovos.com.br/umuarama-seminovos-"
CONSULTAS = {
    **{
        (fonte, "carajas/estoque"): f"https://{host}/Veiculos"
        for fonte, (_, host, _) in LOJAS.items()
    },
    **{
        ("carroquente", "carajas/" + loja): "https://carroquente.com.br/revenda/" + loja
        for loja in REVENDEDORAS
    },
    **{
        (
            "booscar",
            "carajas/" + loja,
        ): "https://booscar.com.br/lojas/pa/canaa-dos-carajas/" + loja
        for loja in CANAA_LOJAS
    },
    **{
        (
            "mfrural",
            "carajas/" + slug,
        ): "https://www.mfrural.com.br/produtos/1-53/caminhoes/para/" + slug
        for slug in CIDADES
    },
    ("umuarama", "carajas/canaa-dos-carajas"): UMUARAMA + "canaa-dos-carajas/seminovos",
    ("umuarama", "carajas/parauapebas"): UMUARAMA + "para-parauapebas/seminovos",
    ("lenarge", "carajas/frota"): "https://renova.lenarge.com.br/catalogo/",
    ("tora", "carajas/frota"): "https://toraseminovos.com.br/veiculos/",
    ("sidertrans", "carajas/frota"): "https://sidertrans.com.br/seminovos/",
    ("schindler", "carajas/frota"): "https://schindlertransportes.com.br/seminovos/",
    **{
        ("mapadoleilao", "carajas/" + slug): "https://mapadoleilao.com.br/cidade/"
        + slug
        + "-pa"
        for slug in CIDADES
    },
    ("ativosvale", "carajas/mineracao"): VALE,
}
ACESSORIOS = re.compile(
    r"\b(?:sucata|peças?|pneus?|componentes?|cabine avulsa|motor avulso|implemento avulso|fora de estrada)\b|^(?:báscula|motor|câmbio|cabine|eixo|caçamba) (?:para |de )?",
    re.IGNORECASE,
)
LOCAL = re.compile(
    r"\b(?:localização(?: do veículo)?|local do veículo|veículo em|retirada em)\s*:?\s*(?:location_on )?([^,;\n]{1,74}?)\s*(?:/| - | · )\s*([A-Z]{2})\b",
    re.IGNORECASE,
)


def municipio(cidade):
    slug = normalize("NFD", cidade.casefold()).encode("ascii", "ignore").decode()
    return CIDADES.get("-".join(slug.split()), "")


def normalizar(titulo):
    titulo = re.sub(r"\b(3344\s*S)(?=6[Xx]4T?\b)", r"\1 ", titulo, flags=re.IGNORECASE)
    # Há revendas que apresentam modelo e marca em ordem inversa no cartão.
    titulo = re.sub(
        r"\b(XF\s*(?:FT[ST]\s*)?530)\s+DAF\b", r"DAF \1", titulo, flags=re.IGNORECASE
    )
    return re.sub(r"\b6[Xx]4T\b", "6x4", titulo)


def alvo(titulo):
    if ACESSORIOS.search(titulo):
        return None
    titulo = normalizar(titulo)
    modelo = para.identificar(titulo)
    if modelo == para.AXOR and tracao(titulo, piloto=False) != "6x4":
        return None
    return modelo


def alvo_lote(titulo):
    return alvo(re.sub(r"^lote\s+\d+\s*[-:–]?\s*", "", titulo, flags=re.IGNORECASE))


def endereco(base, href, padrao):
    url = urljoin(base, href)
    partes = urlsplit(url)
    if (
        partes.scheme != "https"
        or partes.netloc != urlsplit(base).netloc
        or partes.query
        or partes.fragment
        or not re.fullmatch(padrao, partes.path)
    ):
        raise ValueError("Link fora do catálogo")
    return url


def quantidade(s, padrao):
    m = re.search(padrao, s, re.IGNORECASE)
    if not m:
        raise ValueError("Total do catálogo não localizado")
    return int(m[1])


def conferir(total, cartoes):
    if len(cartoes) != total:
        raise ValueError("Catálogo incompleto ou com identificadores repetidos")


def triagem(url, codigo, modelo, cidade, motivo, nome):
    return {
        "url": url,
        "codigo": codigo,
        "modelo": modelo,
        "tracao": tracao(normalizar(nome), piloto=False),
        "municipio": cidade,
        "motivo": motivo,
    }


def venda(url, codigo, nome, anos, km, preco, descricao, *, loja=None):
    """A sede do anunciante é útil na busca, mas não comprova a cidade do bem."""
    modelo = alvo(nome)
    if not modelo or para.INATIVO.search(descricao):
        return None
    locais = {
        (municipio(c.split(" - ")[-1].strip()), uf.upper())
        for c, uf in LOCAL.findall(descricao)
    }
    if not locais:
        # Só guardar uma ficha sem município se vier de uma unidade local.
        return (
            triagem(url, codigo, modelo, "", "verificar_local", nome) if loja else None
        )
    if len(locais) != 1:
        return None
    cidade, uf = locais.pop()
    if not cidade or uf != "PA":
        return None
    r = para.oferta(url, codigo, normalizar(nome), anos, km, preco)
    if r is None:
        return triagem(url, codigo, modelo, cidade, "ficha_incompleta", nome)
    return dict(r, municipio=cidade)


def revenda(fonte, url, abrir):
    _, _, cidade = LOJAS[fonte]
    pagina = abrir(url)
    if not texto(pagina.h1).endswith(" em " + cidade + "/PA"):
        raise ValueError("Unidade divergente")
    total = quantidade(texto(pagina), r"\b(\d+) veículos? encontrados?")
    cards = pagina.select(".result-item")
    conferir(total, cards)
    novos = []
    for card in cards:
        titulo = (
            texto(card.select_one(".vehicle-brand-text"))
            + " "
            + texto(card.select_one(".result-item-sub-title"))
        )
        if not alvo(titulo) or para.INATIVO.search(texto(card)):
            continue
        link = endereco(
            url,
            card.select_one('a[href*="/Veiculo/"]')["href"],
            r"/Veiculo/[\w().-]+/\d+/detalhes",
        )
        ficha = abrir(link)
        nome = texto(ficha.select_one("h1.vd-title").parent)
        corpo = texto(ficha).partition("Envie sua proposta")[0]
        dados = re.search(r"Ano (\d{4}/\d{4}) .*? Km ([\d.]+)\b", corpo)
        preco = valor(texto(ficha.select_one(".precoVeiculo")))
        canonica = ficha.select_one('link[rel="canonical"]')
        if (
            not canonica
            or canonica["href"] not in (link, link.replace("//www.", "//"))
            or alvo(nome) != alvo(titulo)
            or not dados
            or dados[1] not in texto(card)
            or dados[2] + " km" not in texto(card)
            or preco != valor(texto(card))
            or para.INATIVO.search(corpo)
        ):
            continue
        obs = ficha.select_one(".vd-description, .vehicle-description, .observacoes")
        r = venda(
            link,
            link.split("/")[-2],
            nome,
            dados[1],
            dados[2],
            preco,
            texto(obs) if obs else "",
            loja=cidade,
        )
        if r:
            novos.append(r)
    return total, novos


def carroquente(url, abrir):
    loja, cidade = REVENDEDORAS[url.split("/")[-1]]
    pagina = abrir(url)
    s = texto(pagina)
    if (
        texto(pagina.h1) != loja
        or cidade + " - PA" not in s.partition("Código da loja")[0]
    ):
        raise ValueError("Revenda divergente")
    total = quantidade(s, r"Código da loja: \d+ (\d+) veículos? no estoque")
    # Quando o estoque zera, o portal exibe sugestões de outras lojas.
    if total == 0 and "ofertas selecionadas" in s:
        return 0, []
    if not total or "ESTOQUE DA REVENDA" not in s:
        raise ValueError("Estoque da revenda não confirmado")
    cards = pagina.select("div.car.zoom > a[href]")
    conferir(total, cards)
    novos = []
    for card in cards:
        nome = texto(card.select_one(".cq-search-card-title"))
        if not alvo(nome) or para.INATIVO.search(texto(card)):
            continue
        link = endereco(url, card["href"], r"/[\w-]+/[\w-]+/[\w-]+")
        ficha = abrir(link)
        corpo = texto(ficha)
        dados = re.search(r"Ano Modelo (\d{4}) .*?Quilometragem ([\d.]+)\s*km", corpo)
        preco = valor(texto(ficha.select_one("#ad-price")))
        if (
            not texto(ficha.h1).startswith(nome + " em ")
            or not dados
            or preco != valor(texto(card.h3))
            or dados[1] not in texto(card)
            or dados[2].replace(".", "") + " km" not in texto(card).replace(".", "")
            or para.INATIVO.search(corpo.partition("VEÍCULOS DA REVENDA")[0])
        ):
            continue
        trecho = corpo.partition("Sobre este veículo")[2].partition("Carregando mapa")[
            0
        ]
        r = venda(
            link,
            link.split("/")[-1],
            nome,
            dados[1],
            dados[2],
            preco,
            trecho,
            loja=cidade,
        )
        if r:
            r["tipo_ano"] = "modelo"
            novos.append(r)
    return total, novos


def umuarama(url, cidade, abrir):
    cards = {}
    for pagina in range(1, 9):
        atual = abrir(url if pagina == 1 else f"{url}?page={pagina}")
        total = quantidade(
            texto(atual), r"Estoque de seminovos (\d+) veículos? encontrados?"
        )
        if total == 0 and "Não encontramos veículos com esses filtros" not in texto(
            atual
        ):
            raise ValueError("Estoque vazio não confirmado")
        for card in atual.select("article.ds-vcard"):
            link = endereco(
                url,
                card.select_one("a[href]")["href"],
                re.escape(urlsplit(url).path) + r"/[\w-]+-\d+",
            )
            if texto(card.select_one(".ds-vcard__location")) != cidade + " · PA":
                raise ValueError("Veículo de outra unidade")
            cards[link] = card
        if len(cards) >= total or not atual.select_one(
            f'a[href$="?page={pagina + 1}"]'
        ):
            break
    conferir(total, cards)
    novos = []
    for link, card in cards.items():
        titulo = texto(card)
        if not alvo(titulo) or para.INATIVO.search(titulo):
            continue
        ficha = abrir(link).select_one("article.ds-vdp")
        corpo = texto(ficha)
        nome = texto(ficha.h1)
        dados = re.search(r"Ficha do veículo Ano (\d{4}/\d{4}) Km ([\d.]+) km", corpo)
        preco = valor(texto(ficha.select_one(".ds-vdp__prices")))
        if (
            not dados
            or alvo(nome) != alvo(titulo)
            or nome not in titulo
            or dados[1] + " " + dados[2] + " km" not in titulo
            or "Loja " + cidade not in corpo
            or para.INATIVO.search(corpo)
            or preco != valor(texto(card.select_one(".ds-vcard__price")))
        ):
            continue
        r = venda(
            link,
            link.split("-")[-1],
            nome,
            dados[1],
            dados[2],
            preco,
            corpo.partition("Sobre este veículo")[2],
            loja=cidade,
        )
        if r:
            novos.append(r)
    return total, novos


def transportadora(fonte, url, abrir):
    pagina = abrir(url)
    if fonte == "tora":
        cards = {
            endereco(url, a["href"], r"/seminovos/[\w-]+/"): texto(
                a.find_parent("div", class_="row")
            )
            for a in pagina.select("h3.title a[href]")
        }
    else:
        cards = {
            endereco(url, a["href"], r"/[\w-]+/?"): texto(list(a.parents)[3])
            for a in pagina.select("a[href]")
            if texto(a) == "Ver detalhes"
        }
    if not cards:
        raise ValueError("Catálogo da transportadora indisponível")
    novos = []
    for link, card in cards.items():
        modelo = alvo(card)
        if not modelo or para.INATIVO.search(card):
            continue
        ficha = abrir(link)
        if fonte == "tora":
            nome = texto(ficha.select_one("h3.price-box-3"))
            s = texto(ficha).partition("Ficha Técnica")[2].partition("Relacionados")[0]
            dados = re.search(r"Ano (\d{4}/\d{4}) .*?Km ([\d.]+)\b", s)
            preco = valor(s.partition("Descrição")[0])
            anunciado = valor(card.replace("Valor: ", "R$ "))
        else:
            s = (
                texto(ficha)
                .partition("Retornar ao catálogo")[2]
                .partition("Quer saber mais")[0]
            )
            nome = (
                texto(ficha)
                .partition("Retornar ao catálogo")[0]
                .split("Tenho interesse")[-1]
            )
            dados = re.search(
                r"Ano: (\d{4}(?:/\d{4})?).*?(?:Km:|Quilometragem:) ([\d.]+)\b",
                s,
                re.IGNORECASE,
            )
            investimento = s.partition("Descrição")[0]
            preco = valor(re.sub(r"(\d+) mil\b", r"\1.000", investimento))
            anunciado = valor(card)
        if alvo(nome) != modelo or para.INATIVO.search(s) or not s:
            continue
        codigo = link.rstrip("/").split("/")[-1]
        # Um caminhão da frota nacional só é regional quando o vendedor
        # declara a localização individual. Não usar a sede da transportadora.
        anos, km = dados.groups() if dados else ("", "")
        if (
            not dados
            or anos not in card
            or preco != anunciado
            or (fonte == "tora" and km + " km" not in card)
        ):
            preco = None
        r = venda(link, codigo, nome, anos, km, preco, s)
        if r:
            novos.append(r)
    return len(cards), novos


def mfrural(url, cidade, abrir):
    pagina = abrir(url)
    bloco = pagina.select_one(".categorias__produtos__section")
    if bloco is None or texto(bloco.h1) != f"Caminhões em {cidade} - PA":
        raise ValueError("Filtro municipal do MF Rural divergente")
    # As seções de depoimentos e de notícias também contêm cartões.
    cards = bloco.select('li.products__container-item a[href*="/detalhe/"]')
    s = texto(pagina)
    if not cards and "Caminhões por cidade Filtrar Caminhões em " + cidade in s:
        return 0, []
    total = quantidade(s, rf"Caminhões em {cidade} \((\d+)\)")
    conferir(total, cards)
    novos = [r for card in cards if (r := ficha_mfrural(url, cidade, card, abrir))]
    return total, novos


def ficha_mfrural(url, cidade, card, abrir, *, loja=None):
    nome = texto(card.select_one(".card-imagem-text"))
    if not alvo(nome):
        return None
    link = endereco(url, card["href"], r"/detalhe/\d+/[\w-]+")
    ficha = abrir(link)
    local = texto(ficha.select_one(".tipo-cidade"))
    obs = texto(ficha.select_one(".descricao-texto"))
    if (
        texto(card.select_one(".products__container-link span")) != cidade + " - PA"
        or local != f"Tipo: Usado {cidade}/PA"
        or texto(ficha.h1) != nome
        or ficha.select_one('link[rel="canonical"]')["href"] != link
        or (loja and not ficha.find("a", href=loja))
        or "Fale com o anunciante" not in texto(ficha)
        or para.INATIVO.search(texto(card))
    ):
        return None
    anos = re.search(r"\bAno[: ]+(\d{4}(?:/\d{4})?)\b", nome, re.IGNORECASE)
    kms = km_descricao(obs + " " + nome)
    preco = valor(
        " ".join(texto(a) for a in ficha.select("strong") if "R$" in texto(a))
    )
    return venda(
        link,
        link.split("/")[-2],
        nome,
        anos[1] if anos else "",
        str(kms.pop()) if len(kms) == 1 else "",
        preco if preco == valor(texto(card)) else None,
        f"Veículo em {cidade}/PA, {obs}",
    )


def sem_ficha(fonte, url, abrir):
    """Publicações resumidas sem endereço individual de ficha."""
    pagina = abrir(url)
    if fonte == "booscar":
        loja = CANAA_LOJAS[url.split("/")[-1]]
        if not texto(pagina.title).startswith(f"{loja} em {CANAA}, PA:"):
            raise ValueError("Loja do Booscar divergente")
        total = quantidade(texto(pagina.h1), r"(\d+) carros? no ar")
        cards = pagina.select("article")
        conferir(total, cards)
        if not total:
            return 0, []
    else:
        seletor = (
            "div.dslc-project"
            if fonte == "schindler"
            else "div.elementor-col-25.elementor-top-column"
        )
        cards = pagina.select(seletor)
        if not cards or "Seminovos" not in texto(pagina.title):
            raise ValueError("Vitrine da transportadora ausente")
    registros = {}
    for card in cards:
        nome = texto(card)
        if (
            not nome
            or "NOME ." in nome
            or not re.search(
                r"\b(?:consultar|contato|ver detalhes)\b", nome, re.IGNORECASE
            )
        ):
            continue
        # Identifica a publicação, sem salvar foto, texto livre ou contato.
        foto = card.select_one("img[src]")
        chave = nome + "|" + (urlsplit(foto["src"]).path if foto else "")
        codigo = hashlib.sha256(chave.encode()).hexdigest()[:24]
        registros[codigo] = nome
    if not registros:
        raise ValueError("Nenhuma publicação identificada na vitrine")
    novos = []
    for codigo, nome in registros.items():
        modelo = alvo(nome)
        if not modelo:
            continue
        locais = LOCAL.findall(nome)
        if not locais:
            novos.append(triagem(url, codigo, modelo, "", "verificar_local", nome))
        elif len(locais) == 1:
            local, uf = locais[0]
            if uf.upper() == "PA" and (cidade := municipio(local)):
                novos.append(
                    triagem(url, codigo, modelo, cidade, "ficha_incompleta", nome)
                )
    return len(registros), novos


def mapa(url, cidade, abrir):
    raiz = abrir(url)
    if f"em {cidade} - Pará".casefold() not in texto(raiz.h1).casefold():
        raise ValueError("Município do catálogo divergente")
    base = url + "/veiculos"
    if not raiz.select_one(f'a[href="{urlsplit(base).path}"]'):
        # Em cidades sem lotes de veículos a subpágina não existe. Só
        # aceitar o zero se o portal listar explicitamente apenas imóveis.
        if not raiz.select_one(
            f'a[href="{urlsplit(url).path}/imoveis"]'
        ) or "Leilões de Veículos Disponíveis" in texto(raiz):
            raise ValueError("Categoria de veículos não confirmada")
        return 0, []
    lotes = {}
    for pagina in range(1, 9):
        ficha = abrir(base if pagina == 1 else f"{base}?pagina={pagina}")
        if not texto(ficha.h1).casefold().endswith(f"em {cidade} (PA)".casefold()):
            raise ValueError("Filtro de cidade não aplicado")
        total = quantidade(texto(ficha), r"\b(\d+) Leilões disponíveis")
        for a in ficha.select('h3 a[href^="/leilao/"]'):
            link = endereco(base, a["href"], r"/leilao/[\w-]+-[a-f0-9]{32}")
            if (
                not texto(a.parent.parent)
                .casefold()
                .endswith(f"{cidade} / PA".casefold())
            ):
                raise ValueError("Cidade do lote divergente")
            lotes[link] = texto(a)
        if len(lotes) >= total or not ficha.select_one(
            f'a[href$="?pagina={pagina + 1}"]'
        ):
            break
    conferir(total, lotes)
    # Valores de avaliação, lances e propostas não são preços de anúncio.
    return total, [
        triagem(k, k.split("-")[-1], modelo, cidade, "lote", titulo)
        for k, titulo in lotes.items()
        if (modelo := alvo_lote(titulo))
    ]


def carregar_vale(aba):
    """Expandir a lista pública da Vale em vez de contar só a primeira tela."""
    contador = (
        aba.locator('p[role="status"]')
        .filter(has_text=re.compile(r"\d+ lotes? encontrados?"))
        .first
    )
    contador.wait_for(state="attached", timeout=12000)
    total = quantidade(contador.text_content(), r"(\d+) lotes? encontrados?")
    cards = aba.locator(".search-grid article")
    for _ in range(10):
        n = cards.count()
        if n >= total:
            break
        aba.get_by_role("button", name="Ver mais", exact=True).click(timeout=5000)
        cards.nth(n).wait_for(state="attached", timeout=8000)


def vale(pagina):
    s = texto(pagina)
    if "Filtros Rede de Ativos Vale SA" not in s:
        raise ValueError("Filtro da Rede de Ativos Vale ausente")
    total = quantidade(s, r"\b(\d+) lotes? encontrados?")
    cards = {}
    for card in pagina.select(".search-grid article"):
        a = card.select_one('a[aria-label^="Ver detalhes de "]')
        link = endereco(VALE, a["href"], r"/api/search/open/\d+")
        cards[link] = a["aria-label"].removeprefix("Ver detalhes de ")
    conferir(total, cards)
    novos = []
    for link, nome in cards.items():
        if not (modelo := alvo_lote(nome)):
            continue
        # A rede da Vale é nacional. Sem município no título, encaminhar
        # apenas para conferência, sem atribuir o lote ao Pará.
        locais = re.findall(
            r"\b(Marab[aá]|Parauapebas|Cana[aã] dos Caraj[aá]s)\s*(?:[-/·]|,|\()\s*PA\b",
            nome,
            re.IGNORECASE,
        )
        cidade = municipio(locais[0]) if len(locais) == 1 else ""
        novos.append(
            triagem(
                link,
                link.split("/")[-1],
                modelo,
                cidade,
                "lote" if cidade else "verificar_local",
                nome,
            )
        )
    return total, novos


def pesquisar(fonte, busca, ler, render):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    url = CONSULTAS[fonte, busca]
    if fonte in LOJAS:
        return revenda(fonte, url, abrir)
    if fonte == "carroquente":
        return carroquente(url, abrir)
    if fonte == "umuarama":
        return umuarama(url, CIDADES[busca.split("/")[1]], abrir)
    if fonte in ("lenarge", "tora"):
        return transportadora(fonte, url, abrir)
    if fonte == "mfrural":
        return mfrural(url, CIDADES[busca.split("/")[1]], abrir)
    if fonte in ("schindler", "sidertrans", "booscar"):
        return sem_ficha(fonte, url, abrir)
    if fonte == "mapadoleilao":
        return mapa(url, CIDADES[busca.split("/")[1]], abrir)
    return vale(render(url))
