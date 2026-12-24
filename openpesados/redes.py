"""Estoques de concessionárias, locadoras e canais de desmobilização."""

import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, maquinas, ofertas_marcas, setores
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .uso import normalizar
from .vitrines import CAVALO, RIGIDO

AXOR = ofertas_marcas.AXOR
ACCELO = "M.BENZ/ACCELO 1117"
VW = "VW TRUCK E BUS/18.260"
ACCELO_817 = "M.BENZ/ACCELO 817"
VW_31 = "VW TRUCK E BUS/31.320"
VW_30 = "VW TRUCK E BUS/30.320"
ALVOS = (AXOR, ACCELO, VW, ACCELO_817, VW_31, VW_30)
VUC = "https://www.vuclocadora.com.br/venda-de-seminovos.html"
LOJA = "rondonopolis/mt/loja/seminovos-botuvera"
BOTUVERA = maquinas.BASE + LOJA + "/veiculo/9752"
DENIGRIS = "https://www.denigris.com.br/seminovos"
SAVAR = "https://www.savarcaminhoesusados.com.br/seminovos"
AB = "https://www.grupoab.com.br/vw-caminhoes-onibus/seminovos/"
VENDA = "https://vendatruck.com.br/caminhoes/"
FONTES = {
    "savar": ("Savar Caminhões Usados", "Concessionária"),
    "denigris": ("De Nigris Mercedes-Benz", "Concessionária"),
    "ab_vw": ("AB Abolição Volkswagen", "Concessionária"),
    "vuc": ("VUC Locadora", "Locadora"),
    "vendatruck": ("Venda Truck", "Marketplace"),
}
CONSULTAS = {
    "savar": {"marcas/savar": SAVAR},
    "denigris": {"marcas/nacional/denigris": DENIGRIS},
    "ab_vw": {"marcas/ab-vw": AB},
    "maquinas": {"marcas/botuvera": BOTUVERA},
    "vuc": {"marcas/vuc": VUC},
    "vendatruck": {
        "marcas/mb-1117": VENDA + "mercedes-benz/mb-1117/",
        "marcas/caminhoes": VENDA,
    },
}
ROTAS = {
    "savar": ("www.savarcaminhoesusados.com.br", r"/seminovos/[a-z0-9-]+-(\d+)"),
    "denigris": ("www.denigris.com.br", r"/seminovos/([a-z0-9-]+-[a-zA-Z0-9]+)"),
    "ab_vw": (
        "www.grupoab.com.br",
        r"/vw-caminhoes-onibus/seminovos/veiculo-(\d+)-[a-z0-9-]+/",
    ),
    "vuc": ("www.vuclocadora.com.br", r"/venda-de-seminovos\.html#sppb-addon-(\d+)"),
    "vendatruck": ("vendatruck.com.br", r"/carros/[a-z0-9-]+/"),
}


def conferir(condicao):
    if not condicao:
        raise ValueError("Catálogo ou ficha divergente")


def endereco(fonte, url):
    u = urlsplit(url)
    if fonte == "maquinas":
        host = "www.maquinasdeconstrucao.com.br"
        padrao = r"/veiculo/rondonopolis/mt/caminhao/(?:volkswagen|mercedes-benz)/[a-z0-9-]+/\d{4,6}/(?:[\w,-]+/){1,4}seminovos-botuvera/(\d+)/?"
    else:
        host, padrao = ROTAS[fonte]
    m = re.fullmatch(padrao, u.path + ("#" + u.fragment if u.fragment else ""))
    conferir(u.scheme == "https" and u.netloc == host and not u.query and m)
    return m[1] if m.groups() else None


def modelo(nome):
    if axor2545.com_marca(nome):
        return AXOR
    s = normalizar(nome.replace("×", "x")).removeprefix("caminhao ")
    s = s.removeprefix("caminhoes ")
    s = re.sub(r"^mercedes benz mb ", "mercedes benz ", s)
    s = re.sub(r"^volkswagen vw ", "volkswagen ", s)
    # O Grupo AB repete o código comercial antes da versão pontuada.
    s = re.sub(r"^volkswagen 18260 (?:constellation )?18 260\b", "volkswagen 18 260", s)
    m = ofertas_marcas.modelo(s)
    if m in ALVOS:
        return m
    # Somente para selecionar a ficha. A família deve ser conferida antes da inclusão.
    if re.match(r"^(?:mercedes benz|mb) 1117\b", s):
        return ACCELO
    if re.match(r"^(?:mercedes benz|mb) 2545 ?s\b", s):
        return AXOR
    return None


def confirmar_familia(alvo, nome, descricao):
    s = normalizar(nome + " " + descricao)
    if alvo == ACCELO_817:
        conferir(re.search(r"\baccelo 817\b", s))
        conferir(not re.search(r"\b(?:1117|atron|atego|axor|actros)\b", s))
    if alvo == ACCELO:
        # Aceitar a grafia Acello somente com o código 1117 no título e na descrição.
        conferir(
            re.search(r"\baccelo 1117\b", s)
            or re.search(r"\bacello 1117\b", normalizar(descricao))
        )
        conferir(not re.search(r"\b(?:atron|atego|axor|actros)\b", s))
    if alvo == AXOR:
        conferir(axor2545.confirmar(nome + " " + descricao, exigir_tracao=False))
        conferir(not re.search(r"\b(?:actros|ls|2544|6x4|4x2|8x2)\b", s))


def registro(
    alvo, nome, codigo, url, anos, km, preco, uf, desc, *, tracao="", carroceria=""
):
    conferir(alvo in ALVOS and modelo(nome) == alvo and uf in {*REGIOES, "NI"})
    confirmar_familia(alvo, nome, desc)
    s = normalizar(nome + " " + desc)
    conferir(
        not setores.INDISPONIVEL.search(s)
        and not re.search(
            r"\b(?:zero km|zero quilometro|0km|veiculo 0 km|sem uso|somente entrada|sucata)\b",
            s,
        )
    )
    ano, tipo_ano = setores.ano(anos)
    leitura = setores.odometro(str(km))
    conferir(preco and preco > 0 and leitura and leitura > 1)
    eixo = ofertas_marcas.eixos(nome)
    conferir(not eixo or not tracao or eixo == tracao)
    eixo = tracao or eixo
    if alvo == AXOR:
        conferir(eixo == "6x2")
    return {
        "modelo": alvo,
        "codigo": codigo,
        "url": url,
        "uf": uf,
        "ano_informado": ano,
        "tipo_ano": tipo_ano,
        "km": leitura,
        "exibido_centavos": preco,
        "tracao": eixo,
        "carroceria": carroceria,
        "tipo_veiculo": CAVALO if alvo == AXOR else RIGIDO,
    }


def canonica(p, url):
    conferir({x["href"] for x in p.select("link[rel=canonical][href]")} == {url})


def descricao(fonte, p, codigo, url):
    if fonte == "ab_vw":
        # A URL canônica é genérica. O próprio álbum contém o identificador do estoque.
        fotos = p.select("img.gtc_main_img[src]")
        conferir(
            fotos
            and all(
                urlsplit(x["src"]).path.split("/")[-1].startswith(codigo + "_")
                for x in fotos
            )
        )
        return ""
    if fonte == "vuc":
        canonica(p, VUC)
        (bloco,) = p.select(f"#sppb-addon-{codigo} .sppb-addon-text-block")
        dados = campos_vuc(bloco)
        return dados.get("carroceria", "")
    canonica(p, url)
    if fonte == "savar":
        return unidade_savar(p, codigo, url).get("observacoes") or ""
    if fonte == "denigris":
        v = maquinas.dados(p)["dynamicPageContent"]
        conferir(v["slug"] == codigo)
        return v.get("note") or ""
    conferir(
        {x["href"] for x in p.select("link[rel=shortlink][href]")}
        == {"https://vendatruck.com.br/?p=" + codigo}
    )
    return texto(p.select_one(".vdp .about"))


def denigris(p, ler):
    paginas = 1
    itens = []
    base = None
    total = None
    while True:
        data = maquinas.dados(p)["dynamicContentsData"]
        (chave,) = [
            k.removesuffix("_pagination")
            for k in data
            if k.endswith("_pagination")
            and isinstance(data.get(k.removesuffix("_pagination")), list)
        ]
        info = data[chave + "_pagination"]
        if paginas == 1:
            base = chave
            total = info["total"]
            quantidade = info["pageCount"]
        conferir(
            chave == base
            and re.fullmatch(r"[\w-]+", chave)
            and info["page"] == paginas
            and info["total"] == total
            and info["pageCount"] == quantidade
            and 1 <= quantidade <= 15
        )
        links = {
            urljoin(DENIGRIS, a["href"]): a
            for a in p.select('a[href*="/seminovos/"]')
            if a.select_one("h3")
        }
        for v in data[chave]:
            url = DENIGRIS + "/" + v["slug"]
            conferir(url in links)
            nome = "Mercedes-Benz " + v["name"]
            if (
                v["kind"] != "Caminhões"
                or v["zero-km"]
                or not v["slug"].startswith("mercedes-benz-")
            ):
                nome = ""
            itens.append((nome, url, (v, links[url])))
        if paginas == quantidade:
            break
        paginas += 1
        p = BeautifulSoup(ler(f"{DENIGRIS}?{chave}%5Bpage%5D={paginas}"), "html.parser")
    conferir(len(itens) == total)
    # A ordenação pode repetir o último anúncio na página seguinte.
    unicos = {}
    for item in itens:
        anterior = unicos.setdefault(item[1], item)
        conferir(texto(anterior[2][1]) == texto(item[2][1]))
    return list(unicos.values())


def ficha_denigris(alvo, nome, url, cartao, p):
    v, link = cartao
    codigo = endereco("denigris", url)
    desc = descricao("denigris", p, codigo, url)
    item = maquinas.dados(p)["dynamicPageContent"]
    conferir(
        all(
            v[k] == item[k]
            for k in (
                "slug",
                "name",
                "kind",
                "model",
                "brand",
                "km",
                "price",
                "zero-km",
                "fabrication-year",
                "model-year",
            )
        )
    )
    conferir(
        item["zero-km"] is False and item["name"] in [texto(x) for x in p.select("h2")]
    )
    ano, modelo_ano = item["fabrication-year"], item["model-year"]
    t = texto(link)
    conferir(
        item["name"] == texto(link.select_one("h3"))
        and f"Ano de fabricação {ano} Ano do modelo {modelo_ano}" in t
        and f"Quilometragem {item['km']} " in t
    )
    preco = valor(t)
    conferir(preco == item["price"] * 100)
    return registro(
        alvo, nome, codigo, url, f"{ano}/{modelo_ano}", item["km"], preco, "NI", desc
    )


def ab(p):
    cards = p.select(".gab-seminovos-explorer_results .gab-pcp")
    conferir(
        cards
        and re.search(
            rf"\b{len(cards)} (?:caminhao encontrado|caminhoes encontrados)\b",
            normalizar(texto(p)),
        )
    )
    saida = []
    for card in cards:
        link = card.select_one("a.gab-pcp_title")
        saida.append((texto(link), urljoin(AB, link["href"]), card))
    return saida


def ficha_ab(alvo, nome, url, card, p):
    codigo = endereco("ab_vw", url)
    desc = descricao("ab_vw", p, codigo, url)
    campos = {}
    for x in p.select(".gab-vehicle-specs_row"):
        k = normalizar(texto(x.select_one(".gab-vehicle-specs_label")))
        item = texto(x.select_one(".gab-vehicle-specs_value"))
        conferir(campos.setdefault(k, item) == item)
    titulo = campos["marca"] + " " + campos["modelo"]
    t = texto(card)
    preco = valor(campos["preco"])
    conferir(
        normalizar(nome)
        == normalizar(texto(p.select_one("main h1")))
        == normalizar(titulo)
    )
    conferir(campos["ano"] in t and campos["km"] + " Km" in t and valor(t) == preco)
    return registro(
        alvo, titulo, codigo, url, campos["ano"], campos["km"], preco, "NI", desc
    )


def completar_savar(pagina):
    # O portal acrescenta os próximos cartões quando o último fica visível.
    links = pagina.locator('a[href^="/seminovos/"]')
    links.first.wait_for(state="attached", timeout=12000)
    for _ in range(12):
        total = pagina.locator("h3").first.inner_text()
        if len(
            savar_links(BeautifulSoup(pagina.content(), "html.parser"))
        ) == quantidade_savar(total):
            return
        n = links.count()
        pagina.mouse.wheel(0, 25000)
        links.nth(n).wait_for(state="attached", timeout=5500)
    raise ValueError("Paginação da Savar incompleta")


def quantidade_savar(t):
    m = re.search(r"\bencontramos\s*(\d+)\s*caminh(?:ao|oes)\b", normalizar(t))
    conferir(m)
    return int(m[1])


def savar_links(p):
    return {
        x["href"]: x.parent
        for x in p.select('a[href^="/seminovos/"]')
        if x.parent.select_one("h5")
    }


def savar(p):
    links = savar_links(p)
    conferir(links and len(links) == quantidade_savar(texto(p.h3)))
    cards = []
    for caminho, card in links.items():
        marca = (
            "Mercedes-Benz"
            if caminho.startswith("/seminovos/mercedes-benz-")
            else "Volkswagen"
            if caminho.startswith("/seminovos/volkswagen-")
            else ""
        )
        nome = (
            marca
            + " "
            + texto(card.select_one("h5"))
            + " "
            + texto(card.select_one("h4"))
            if marca
            else ""
        )
        cards.append((nome, urljoin(SAVAR, caminho), card))
    return cards


def unidade_savar(p, codigo, url):
    (v,) = [
        x
        for m in maquinas.dados(p)["modules"]
        if m["name"] == "Seminovos"
        for x in m["content"]
    ]
    conferir(
        str(v["id"]) == codigo
        and SAVAR + v["slug"] == url
        and v["is_new"] == 0
        and v["condition"] == "USED"
    )
    return v


def ficha_savar(alvo, nome, url, card, p):
    codigo = endereco("savar", url)
    desc = descricao("savar", p, codigo, url)
    v = unidade_savar(p, codigo, url)
    titulo = v["marca"] + " " + v["modelo"] + " " + v["versao"]
    conferir(normalizar(titulo) == normalizar(nome) == normalizar(v["titulo"]))
    conferir(normalizar(v["modelo"]) == normalizar(texto(p.h1)))
    anos = f"{v['ano_versao']}/{v['ano_modelo']}"
    t = texto(card).replace(" ", "").lower()
    cabecalho = texto(p.h1.parent.parent).replace(" ", "").lower()
    for x in (anos, str(v["km"]) + "km"):
        conferir(x in t and x in cabecalho)
    preco = valor(texto(card))
    conferir(preco == valor(texto(p.h1.parent.parent)) == int(v["preco"]) * 100)
    return registro(alvo, titulo, codigo, url, anos, v["km"], preco, "NI", desc)


def venda(p):
    links = p.select(
        '.jet-listing-grid__item[data-post-id] a.elementor-element[href*="/carros/"]'
    )
    conferir(links)
    saida = []
    for a in links:
        codigo = a.find_parent(attrs={"data-post-id": True})["data-post-id"]
        conferir(codigo.isdecimal())
        campos = [texto(x) for x in a.select(".jet-listing-dynamic-field__content")]
        saida.append((campos[1], a["href"], (codigo, campos, texto(a))))
    return saida


def ficha_venda(alvo, nome, url, cartao, p):
    codigo, campos, resumo = cartao
    desc = descricao("vendatruck", p, codigo, url)
    caixa = p.select_one(".vdp .buybox")
    titulo = texto(caixa.select_one("h1.bb-title"))
    conferir(nome == titulo and texto(caixa.select_one(".bb-brand")) in titulo)
    dados = [texto(x) for x in p.select(".vdp .specs .spec")]
    ano, km, local = (
        campos[3].removeprefix("Ano: "),
        campos[4].removeprefix("Km: "),
        campos[5],
    )
    cidade = texto(caixa.select_one(".bb-loc"))
    conferir(
        f"Ano {ano}" in dados
        and f"Km {km}" in dados
        and f"Localização {cidade}" in dados
        and cidade.startswith(local)
        and resumo.endswith(cidade)
    )
    conferir(texto(caixa.select_one(".bb-quick")).startswith(f"Ano {ano} Km {km} "))
    preco = valor(texto(caixa.select_one(".bb-price")))
    conferir(preco == valor(campos[2]) and re.search(rf"\bANO {ano}$", titulo))
    tracao = ofertas_marcas.eixos(" ".join(x for x in dados if x.startswith("Tração ")))
    carroceria = next(
        (x.removeprefix("Carroceria ") for x in dados if x.startswith("Carroceria ")),
        "",
    )
    return registro(
        alvo,
        titulo,
        codigo,
        url,
        ano,
        km,
        preco,
        cidade.split(" - ")[-1],
        desc,
        tracao=tracao,
        carroceria=carroceria,
    )


def campos_vuc(bloco):
    return {
        normalizar(texto(x)): str(x.next_sibling or "").strip(" :\n\t")
        for x in bloco.select("p strong")
        if normalizar(texto(x))
        in {"marca", "modelo", "ano", "quilometragem", "carroceria"}
    }


def vuc(p):
    canonica(p, VUC)
    fichas = []
    for bloco in p.select(".sppb-addon-text-block"):
        campos = campos_vuc(bloco)
        if "modelo" not in campos:
            continue
        # Cada bloco corresponde a uma ficha dentro da mesma página. A âncora
        # permite reabrir a unidade sem ler informações dos veículos vizinhos.
        nome = (
            campos["marca"].replace("Volkswagem", "Volkswagen") + " " + campos["modelo"]
        )
        fichas.append((nome, VUC + "#" + bloco.parent["id"], bloco))
    conferir(fichas and len({x[1] for x in fichas}) == len(fichas))
    return fichas


def ficha_vuc(alvo, nome, url, bloco, p):
    codigo = endereco("vuc", url)
    campos = campos_vuc(bloco)
    coluna = bloco.find_parent(class_="sppb-column")
    titulo, preco = [texto(x) for x in coluna.select("h2.sppb-addon-title")]
    conferir(modelo(titulo) == alvo and preco.startswith("R$"))
    return registro(
        alvo,
        nome,
        codigo,
        url,
        campos["ano"],
        campos["quilometragem"],
        valor(preco),
        "NI",
        descricao("vuc", p, codigo, url),
    )


def botuvera(p):
    dados = maquinas.dados(p)
    loja = dados["loja"]
    conferir(str(loja["id"]) == "9752" and loja["nomLogo"] == "Seminovos Botuverá")
    cards = []
    for v in dados["veiculo"]:
        conferir(
            str(v["idRevenda"]) == "9752"
            and v["nomeRevenda"] == loja["nomLogo"]
            and v["urlRevenda"].strip("/") == LOJA + "/veiculo/9752"
        )
        m = v["modelo"]
        nome = m["marca"]["dscMarca"] + " " + m["dscModelo"]
        if m["marca"]["tipo"]["dscTipoVeiculo"] != "CAMINHAO":
            continue
        cards.append((nome, urljoin(maquinas.BASE, v["urlVeiculoPortal"]), v))
    return cards


def ficha_botuvera(alvo, nome, url, card, p):
    codigo = endereco("maquinas", url)
    v = maquinas.dados(p)["veiculo"]
    conferir(
        str(v["id"]) == codigo
        and v["indAtivo"]
        and v["indPublicado"]
        and v["indComercializar"] == "V"
    )
    conferir(
        all(
            v[k] == card[k]
            for k in (
                "id",
                "idRevenda",
                "nomeRevenda",
                "urlRevenda",
                "urlVeiculoPortal",
                "siglaEstado",
                "anoFabrica",
                "anoModelo",
                "nroKilometragem",
                "vlrPreco",
                "tracao",
            )
        )
    )
    conferir(
        v["siglaEstado"] == "MT"
        and v["modelo"]["dscModelo"] == card["modelo"]["dscModelo"]
    )
    conferir(
        any(urljoin(maquinas.BASE, x["href"]) == BOTUVERA for x in p.select("a[href]"))
    )
    conferir(normalizar(v["modelo"]["dscModelo"]) in normalizar(texto(p.h1)))
    anos = f"{v['anoFabrica']}/{v['anoModelo']}"
    preco = valor(texto(p.select_one('p[class*="_preco__"]')))
    conferir(anos in texto(p.h1) and preco == v["vlrPreco"] * 100)
    return registro(
        alvo,
        nome,
        codigo,
        url,
        anos,
        v["nroKilometragem"],
        preco,
        "MT",
        v.get("dscObservacao") or "",
        tracao=ofertas_marcas.eixos(v["tracao"] or ""),
    )


FICHAS = {
    "savar": ficha_savar,
    "denigris": ficha_denigris,
    "ab_vw": ficha_ab,
    "maquinas": ficha_botuvera,
    "vuc": ficha_vuc,
    "vendatruck": ficha_venda,
}


def pesquisar(fonte, html, ler, vistos):
    p = BeautifulSoup(html, "html.parser")
    if fonte == "denigris":
        cards = denigris(p, ler)
    else:
        cards = {
            "ab_vw": ab,
            "savar": savar,
            "maquinas": botuvera,
            "vuc": vuc,
            "vendatruck": venda,
        }[fonte](p)
    itens = []
    paginas = {}
    for nome, url, cartao in sorted(cards, key=lambda x: modelo(x[0]) != AXOR):
        alvo = modelo(nome)
        if alvo not in ALVOS:
            continue
        codigo = endereco(fonte, url)
        if fonte == "vendatruck":
            codigo = cartao[0]
        if (fonte, codigo) in vistos or url in paginas:
            continue
        try:
            conteudo = html if fonte == "vuc" else ler(url)
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
            continue
        pagina = p if fonte == "vuc" else BeautifulSoup(conteudo, "html.parser")
        try:
            item = FICHAS[fonte](alvo, nome, url, cartao, pagina)
        except ValueError:
            # Uma divergência de versão ou preço exclui só aquela oferta.
            continue
        itens.append(item)
        paginas[url] = conteudo
    return len(cards), itens, paginas
