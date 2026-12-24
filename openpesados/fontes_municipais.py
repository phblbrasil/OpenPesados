"""Buscas por município com conferência da localidade antes da inclusão."""

import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from . import (
    axor2545,
    buscas_regionais,
    frotas_regionais,
    ofertas_marcas,
    portais_regionais,
    revendas_regionais,
    vitrines,
)
from .estoques import proxima, sessao
from .fontes_axor import texto, valor
from .locais_anuncios import cidade_trucadao, ibge, via_url
from .maquinas import BASE, dados
from .marketplaces import produto_trucadao
from .norte_nordeste import SCV, item
from .setores import INDISPONIVEL
from .uso import normalizar

NAP = "https://napista.com.br/busca/pesados/pesados/"
# Referências comerciais de prospecção. Não atribuir a cidade do vendedor ao veículo.
CANAIS = {
    **frotas_regionais.CANAIS,
    **revendas_regionais.CANAIS,
    "macponta": (
        "Concessionária",
        "Ponta Grossa",
        "PR",
        "https://macpontacaminhoes.com.br/seminovo/",
    ),
    "pblopes": (
        "Concessionária",
        "Maringá",
        "PR",
        "https://www.seminovospblopes.com.br/17/Estoque.aspx",
    ),
    "pgcaminhoes": (
        "Revenda",
        "Ponta Grossa",
        "PR",
        "https://www.pontagrossacaminhoes.com.br/19/default.aspx",
    ),
    "vemig": ("Revenda", "Belo Horizonte", "MG", "https://www.vemig.com.br/Caminhoes"),
    "transpanorama": (
        "Frota",
        "Maringá",
        "PR",
        "https://www.transpanoramaseminovos.com.br/caminhoes/",
    ),
    "peregrina": (
        "Frota",
        "",
        "",
        "https://www.transperegrina.com.br/seminovos/categoria/caminhoes",
    ),
}


@dataclass
class Resultado:
    paginas: list = field(default_factory=list)
    cartoes: int = 0
    ofertas: list = field(default_factory=list)
    pistas: list = field(default_factory=list)
    avisos: list = field(default_factory=list)


def catalogo(f, s):
    base = CANAIS[f][3]
    if f == "peregrina":
        for a in s.select("li.preowned a.card-link[href]"):
            yield texto(a.select_one("h2")), urljoin(base, a["href"]), texto(a)
    elif f == "macponta":
        for a in s.select(".seminovo-item"):
            yield (
                texto(a.select_one("h2")),
                urljoin(base, a.select_one("a[href]")["href"]),
                texto(a),
            )
    elif f == "vemig":
        for a in s.select(".result-item"):
            campos = list(a.stripped_strings)
            yield (
                " ".join((campos[1], campos[0], campos[2])),
                urljoin(base, a.select_one('a[href$="/detalhes"]')["href"]),
                texto(a),
            )
    elif f == "transpanorama":
        for a in s.select(".js-item-product"):
            link = a.select_one('a[href*="/produtos/"]')
            if link:
                yield (
                    texto(a).split("|")[0],
                    urljoin(base, link["href"]).split("?")[0],
                    texto(a),
                )
    else:
        for a in s.select('a[href^="DetalhesVeiculo.aspx?veiculo="]'):
            if a.get_text(strip=True) == "MAIS DETALHES":
                continue
            if a.get_text(strip=True):
                yield next(a.stripped_strings), urljoin(base, a["href"]), texto(a)


def direto(f, alvos, ler):
    # Uma referência de estoque sem confirmação municipal não vira observação de preço.
    base = CANAIS[f][3]
    res = Resultado([base])
    if f == "pblopes":
        itens = []
        cliente = sessao()
        post = None
        total = None
        for i in range(12):
            s = BeautifulSoup(cliente(base, post), "html.parser")
            cards = list(catalogo(f, s))
            faixa = re.search(r"Exibindo (\d+) - (\d+) de (\d+)", texto(s))
            if (
                not faixa
                or int(faixa[1]) != 1 + len(itens)
                or int(faixa[2]) != len(itens) + len(cards)
                or total not in (None, int(faixa[3]))
            ):
                raise ValueError("Paginação da concessionária divergente")
            total = int(faixa[3])
            itens.extend(cards)
            if i:
                res.paginas.append(base)
            if len(itens) == total:
                break
            post = proxima(s)
        else:
            res.avisos.append("limite de 12 páginas")
    else:
        s = BeautifulSoup(ler(base), "html.parser")
        itens = list(catalogo(f, s))
    if not itens:
        raise ValueError("Catálogo sem cartões reconhecidos")
    res.cartoes = len({url for _, url, _ in itens})
    modelos = list(dict.fromkeys(a["modelo"] for a in alvos))
    vistos = set()
    for nome, url, cartao in itens:
        marca = ofertas_marcas.modelo(nome.split("//")[0])
        if (
            marca not in modelos
            or url in vistos
            or INDISPONIVEL.search(normalizar(cartao))
        ):
            continue
        if (
            urlsplit(url).scheme != "https"
            or urlsplit(url).netloc != urlsplit(base).netloc
        ):
            continue
        vistos.add(url)
        res.pistas.append(
            [
                marca,
                url,
                "revisar lote e localização"
                if f == "peregrina"
                else "revisar ficha e localização",
            ]
        )
    res.pistas.sort(key=lambda x: modelos.index(x[0]))
    return res


def napista(uf, alvos, ler, vistos):
    base = NAP + uf.lower()
    pagina = BeautifulSoup(ler(base), "html.parser")
    res = Resultado()
    cidades = {a["codigo_ibge"] for a in alvos}
    pares = {(a["modelo"], a["codigo_ibge"]) for a in alvos}

    def visitar(u, s, cod=None):
        vitrine = dados(s)["searchResult"]
        locais = {}

        def selecionar(m, v):
            c = ibge(uf, v["location"]["city"])
            if (m, c) not in pares or (cod and c != cod):
                return False
            locais[v["id"]] = c
            return True

        termo = vitrine["nlTerms"]
        if not cod and termo != f"pesados em {uf}":
            raise ValueError("UF divergente")
        b = {"termo": termo, "uf": uf, "modelos": {m for m, _ in pares}}
        n, novas = portais_regionais.napista(
            b, s, ler, vistos, nacional=True, selecionar=selecionar
        )
        res.paginas.append(u)
        res.cartoes += n
        for r in novas:
            res.ofertas.append((r, locais[r["codigo"]]))
            vistos.add(("napista", r["codigo"]))

    visitar(base, pagina)
    links = {}
    for a in pagina.select("a[href]"):
        href = a["href"]
        m = re.fullmatch("/busca/pesados/pesados/" + uf.lower() + "/([a-z0-9-]+)", href)
        if m and (c := ibge(uf, m[1])) in cidades:
            links[c] = urljoin(base, href)
    for c in dict.fromkeys(a["codigo_ibge"] for a in alvos):
        if c in links:
            visitar(links[c], BeautifulSoup(ler(links[c]), "html.parser"), c)
    return res


def maquinas(b, alvos, ler, vistos):
    uf = b["uf"]
    rotulos = {
        "26654": ("DAF XF 530 FTT",),
        "26655": ("DAF XF 480 FTS",),
        "24853": ("DAF XF 480 FTT",),
    }
    b = dict(b, rotulos=rotulos.get(b["busca"], ()))

    def confirmar(v):
        rotulo = v["modelo"]["dscModelo"]
        if b["marca"] == "daf":
            t = vitrines.tracao(v["tracao"] or "", piloto=False)
            if ("FTT" in rotulo and t != "6x4") or ("FTS" in rotulo and t != "6x2"):
                return False
        return buscas_regionais.confirmar(b["modelo"], v)

    cidades = {a["codigo_ibge"] for a in alvos}
    res = Resultado()

    def visitar(url, s, cidade=None):
        vs = dados(s)["veiculos"]
        res.paginas.append(url)
        res.cartoes += len(vs)
        if not vs:
            if "filtro" not in dados(s):
                raise ValueError("Filtro ausente")
            return

        def selecionar(v):
            codigo = str(v["id"])
            c = via_url(urljoin(BASE, v["urlVeiculoPortal"]), uf, codigo)
            return (
                c in cidades
                and (not cidade or c == cidade)
                and ("maquinas", codigo) not in vistos
            )

        for r in vitrines.maquinas(
            b, s, ler, selecionar=selecionar, confirmar=confirmar
        ):
            if r and r["uf"] == uf:
                c = via_url(r["url"], uf, r["codigo"])
                if c in cidades:
                    res.ofertas.append(
                        (dict(r, modelo=b["modelo"], tipo_ano="modelo"), c)
                    )
                    vistos.add(("maquinas", r["codigo"]))

    s = BeautifulSoup(ler(b["url"]), "html.parser")
    visitar(b["url"], s)
    if len(dados(s)["veiculos"]) < 20:
        return res
    links = {}
    for a in s.select('a[href^="venda-em-"]'):
        href = a["href"]
        m = re.fullmatch(
            r"venda-em-([\w%-]+)-"
            + uf.lower()
            + r"/caminhao/[\w/%.-]+/modelo/"
            + b["busca"],
            href,
        )
        if m and ".." not in href and (c := ibge(uf, unquote(m[1]))) in cidades:
            links[c] = BASE + href
    for alvo in alvos:
        c = alvo["codigo_ibge"]
        if c in links:
            try:
                html = ler(links[c])
            except ValueError:
                res.avisos.append("filtro municipal indisponível " + c)
                continue
            visitar(links[c], BeautifulSoup(html, "html.parser"), c)
    return res


def axor(b, alvos, ler, vistos):
    url = vitrines.endereco(b)
    pagina = BeautifulSoup(ler(url), "html.parser")
    res = Resultado([url], len(dados(pagina)["produtos"]))
    ufs = {a["uf"] for a in alvos}
    cidades = {a["codigo_ibge"] for a in alvos}

    def confirmar(r, s, campos):
        produto = produto_trucadao(s, r["url"], r["codigo"])
        v = [
            p["value"]
            for p in produto["additionalProperty"]
            if p["name"] == "Localização"
        ]
        nome = f"{campos['Marca']} {campos['Modelo']} {r['tracao']}"
        if (
            len(v) == 1
            and axor2545.confirmar(nome)
            and (c := cidade_trucadao(r["uf"], v[0])) in cidades
        ):
            res.ofertas.append((dict(r, modelo=b["modelo"], tipo_ano="modelo"), c))

    def selecionar(v):
        return v["estadoSigla"][-2:] in ufs and ("trucadao", str(v["id"])) not in vistos

    list(vitrines.trucadao(b, pagina, ler, selecionar=selecionar, conferir=confirmar))
    return res


def mapa_scv(xml, alvos, vistos):
    pares = {(a["modelo"], a["codigo_ibge"]): i for i, a in enumerate(alvos)}
    links = {}
    for n in ElementTree.fromstring(xml).iterfind(".//{*}loc"):
        url = n.text or ""
        if not url.startswith(SCV + "caminhao/") or not re.fullmatch(
            "[a-z0-9/-]+", url[len(SCV) :]
        ):
            continue
        t = url[len(SCV) :].split("/")
        if (
            len(t) not in (9, 10, 11)
            or not re.fullmatch("[a-f0-9-]{36}", t[-1])
            or ("scvirtual", t[-1]) in vistos
        ):
            continue
        c = ibge(t[2].upper(), t[1])
        m = ofertas_marcas.modelo(" ".join(t[3:5]).replace("-", " "))
        if (m, c) in pares:
            links[url] = (pares[m, c], m, c)
    return sorted(links.items(), key=lambda x: (x[1][0], x[0]))


def ficha_scv(url, s, m, c):
    t = url[len(SCV) :].split("/")
    nome = texto(s.h1)
    conteudo = texto(s)
    info = re.search(
        r"Salvar (\d{4})(?:/(\d{4}))? · ([\d.]+) km · ([\w .'-]+)/([A-Z]{2})", conteudo
    )
    venda = re.search(r"Tração: [468]x[246] (R\$ [\d.]+) Fale com a revenda", conteudo)
    if (
        not info
        or not venda
        or not valor(venda[1])
        or not info[3].replace(".", "").isdigit()
        or info[1] != t[5]
        or info[5] != t[2].upper()
        or ibge(info[5], info[4]) != c
        or f"{info[4]}/{info[5]}" not in texto(s.title)
        or valor(texto(s.title)) != valor(venda[1])
        or ofertas_marcas.modelo(nome) != m
        or INDISPONIVEL.search(normalizar(conteudo))
        or (m == axor2545.MODELO and not axor2545.confirmar(nome))
    ):
        return None
    return item(
        url,
        t[-1],
        m,
        info[5],
        nome,
        info[2] or info[1],
        info[3],
        valor(venda[1]),
        vitrines.RIGIDO if "DELIVERY" in nome.upper() else vitrines.INDEFINIDO,
    )
