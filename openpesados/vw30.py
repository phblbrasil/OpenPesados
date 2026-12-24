"""VW 30.320 nas três regiões com menor cobertura. A UF vem do veículo."""

import json
import re
from urllib.error import HTTPError
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import frotistas, nacional, ofertas_uf, para, redes, setores
from .fontes_axor import texto, valor
from .geografia import ESTADOS, REGIOES
from .normalizacao import tracao
from .redes import conferir
from .uso import normalizar

PREFIXO = "marcas/vw30/"
RADAR = "https://truckradarapp.com.br"
BELCAR = "https://www.belcarcaminhoes.com.br/estoque"
LOJAS = {
    "belcar_go": (BELCAR, "Belcar Caminhões"),
    "granfer_ms": ("https://www.granfercaminhoes.com.br/seminovos/", "Granfer"),
    "rezende_am_rr": (
        "https://www.rezendecaminhoes.com.br/seminovos",
        "Rezende Caminhões",
    ),
}
PATIOS = (
    "recife-pe",
    "parauapebas-pa",
    "primavera-do-leste-mt",
    "cuiaba-mt",
    "goiania-go",
)
CENTRO = {"MT": 51, "MS": 50, "DF": 53, "GO": 52}
UFS = [u for u, r in REGIOES.items() if r in ("Norte", "Nordeste", "Centro-Oeste")]
CONSULTAS = {
    "truckradar": {
        PREFIXO + uf: RADAR + "/caminhoes/estado/" + uf.lower() for uf in UFS
    },
    "olx": {
        PREFIXO + uf: ofertas_uf.OLX.partition("?")[0]
        + "/estado-"
        + uf.lower()
        + "?q=bitruck"
        for uf in UFS
    },
    "vamos": {
        PREFIXO + c: "https://vamos.com.br/caminhoes-usados/" + c for c in PATIOS
    },
    "mercadocaminhoes": {
        PREFIXO + uf: para.MERCADO + "buscar?state_id=" + str(n)
        for uf, n in CENTRO.items()
    },
    **{f: {PREFIXO + "alertas": u} for f, (u, _) in LOJAS.items()},
}


def priorizar(plano, linhas, frota):
    """Menos origens primeiro. O desempate usa a frota da UF."""
    from .alocacao import vendedor

    lojas = {uf: set() for uf in UFS}
    for r in linhas:
        if r["modelo"] == redes.VW_30 and r["uf"] in lojas:
            lojas[r["uf"]].add(vendedor(r))

    def prioridade(busca):
        uf = busca[-2:].upper()
        if not busca.startswith(PREFIXO) or uf not in lojas:
            return (-1, 0)
        return (len(lojas[uf]), -frota[redes.VW_30, uf])

    resultado = plano.copy()
    for f in CONSULTAS.keys() & plano.keys():
        resultado[f] = {b: plano[f][b] for b in sorted(plano[f], key=prioridade)}
    return resultado


def alvo(nome):
    nome = re.sub(
        r"^Volkswagen Caminhões (?:Constellation Pesados )?",
        "Volkswagen ",
        nome,
        flags=re.IGNORECASE,
    )
    return ofertas_uf.modelo(nome) == redes.VW_30


def integral(s):
    return nacional.compativel(redes.VW_30, "", s) and not re.search(
        r"\b(?:agio|locacao|aluguel|entrada de|assumir parcelas|consorcio|(?:26|31) ?320|30 ?280)\b",
        normalizar(s),
    )


def alertas(fonte, p):
    # Não transformar interesse, preço sob consulta ou sede da loja em oferta.
    conferir(LOJAS[fonte][1] in texto(p.title))
    if fonte == "belcar_go":
        links = p.select(".product-list a[data-car-link-id][href]")
        conferir(links)
        nomes = {}
        for a in links:
            codigo = a["data-car-link-id"]
            conferir(
                re.fullmatch("[a-f0-9]{24}", codigo)
                and a["href"] == "?view=" + codigo
                and a.h2
            )
            nomes[codigo] = texto(a.h2)
        return sum(alvo(n) for n in nomes.values())
    titulos = {
        texto(t)
        for t in p.select("main h2,main h3,main h4,article h2,article h3,article h4")
    }
    sinais = {t for t in titulos if alvo(t) or alvo("Volkswagen " + t)}
    vazio = (
        "não temos seminovos disponíveis"
        if fonte == "granfer_ms"
        else "Nenhum seminovo publicado"
    ) in texto(p)
    conferir(not (sinais and vazio))
    # O primeiro estoque em formato desconhecido requer conferência.
    conferir(
        vazio or sinais or any(re.search(r"\b(?:19|20)\d{2}\b", t) for t in titulos)
    )
    return len(sinais)


def detalhe(url, ler):
    try:
        return BeautifulSoup(ler(url), "html.parser")
    except HTTPError as exc:
        if exc.code not in (404, 410):
            raise
        return None


def vamos(base, ler):
    uf = base[-2:].upper()
    itens = []
    vistos = set()
    for cards in frotistas.listar_vamos(ler, base, limite=8):
        for r in cards:
            conferir(r["codigo"] not in vistos)
            vistos.add(r["codigo"])
            if (
                r["uf"] != uf
                or r["categoria"] != "Caminhão"
                or r["status"] != "vitrine"
                or r["unidade"] != "km"
                or (r["leitura"] or 0) < 1000
                or not (alvo(r["titulo"]) or alvo(r["titulo"] + " " + r["versao"]))
                or not integral(r["versao"])
            ):
                continue
            p = detalhe(r["url"], ler)
            if not p or not frotistas.ficha_vamos(r, p):
                continue
            desc = p.select_one(".edt-observacoes, .edt-description")
            if desc and not integral(texto(desc)):
                continue
            locais = [
                texto(t.strong)
                for t in p.select(".edt-specs li:has(span):has(strong)")
                if texto(t.span) == "Cidade"
            ]
            if len(locais) != 1 or not locais[0].endswith(" (" + uf + ")"):
                continue
            cidade = locais[0].rsplit(" (", 1)[0]
            itens.append(
                dict(
                    r,
                    modelo=redes.VW_30,
                    cidade=cidade,
                    ano_informado=r["ano_modelo"],
                    tipo_ano="modelo",
                    km=r["leitura"],
                )
            )
    return len(vistos), itens


def mercado(uf, p, ler):
    def montar(url, codigo, nome, ano, km, preco):
        if (
            alvo(nome)
            and integral(nome)
            and preco
            and (setores.odometro(km) or 0) >= 1000
        ):
            return redes.registro(
                redes.VW_30, nome, codigo, url, ano, km, preco, uf, ""
            )

    return para.mercado(
        p,
        lambda u: BeautifulSoup(ler(u), "html.parser"),
        estado=ESTADOS[uf],
        ibge=str(CENTRO[uf]),
        reconhecer=alvo,
        montar=montar,
    )


UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def identidade(url):
    m = re.fullmatch(re.escape(RADAR) + r"/anuncio/[a-z0-9-]+-(" + UUID + ")", url)
    conferir(m)
    return m[1]


def origem(r):
    """O código inclui a loja e o ID originais do espelho Caminhões e Carretas."""
    chave, loja, numero = r["codigo"].split(":")
    conferir(
        chave == identidade(r["url"])
        and re.fullmatch("[a-z0-9-]+", loja)
        and numero.isdecimal()
    )
    return loja, numero


def ficha_radar(url, p, uf=None):
    ident = identidade(url)
    redes.canonica(p, url)
    (v,) = [
        o
        for t in p.select('script[type="application/ld+json"]')
        if isinstance(o := json.loads(t.text), dict) and o.get("@type") == "Vehicle"
    ]
    nome = texto(p.h1)
    conferir(
        v["name"] == nome
        and alvo(nome)
        and v["brand"]["name"] == "Volkswagen"
        and alvo("Volkswagen " + v["model"])
    )
    desc = v.get("description") or ""
    conferir(integral(nome + " " + desc))
    corpo = p.h1.find_parent("aside")
    conferir(corpo)
    (local,) = [
        texto(t) for t in corpo.select("p") if re.fullmatch(r".+ / [A-Z]{2}", texto(t))
    ]
    cidade, estado = local.rsplit(" / ", 1)
    conferir(estado in UFS and uf in (None, estado))
    uf = estado
    # Confirmar a origem no próprio registro público, sem seguir links livres.
    padrao = (
        r'"listingId":"'
        + ident
        + r'","source":"caminhoesecarretas","sourceName":null,"url":'
        r'"https://www\.caminhoesecarretas\.com\.br/veiculo/[a-z0-9-]+/'
        + uf.lower()
        + r'/caminhao/volkswagen/(?:vw-)?30-?320/(\d{4,6})/(?:[\w.,-]+/){1,3}([a-z0-9-]+)/(\d+)"'
    )
    ((ano_url, loja, numero),) = {
        m
        for t in p.select("script")
        for m in re.findall(padrao, t.text.replace('\\"', '"'))
    }
    valores = {texto(t): texto(t.parent.dd) for t in p.select("dt") if t.parent.dd}
    ano = int(v["vehicleModelDate"])
    conferir(
        valores["Ano"] == str(ano) == ano_url[-4:]
        and valores["Modelo"] == v["model"]
        and valores["Categoria"] == "Caminhão"
    )
    km = setores.odometro(valores.get("Quilometragem", ""))
    conferir(
        km
        and km >= 1000
        and v["mileageFromOdometer"]["unitCode"] == "KMT"
        and v["mileageFromOdometer"]["value"] == km
    )
    oferta = v["offers"]
    preco = valor(texto(corpo))
    conferir(
        preco
        and oferta["priceCurrency"] == "BRL"
        and oferta["price"] * 100 == preco
        and oferta["availability"] == "https://schema.org/InStock"
    )
    r = redes.registro(
        redes.VW_30,
        nome,
        ident + ":" + loja + ":" + numero,
        url,
        str(ano),
        km,
        preco,
        uf,
        desc,
        tracao=tracao(valores.get("Tração", ""), False),
    )
    return dict(r, cidade=cidade), desc


def radar(base, uf, ler):
    links = {}
    total = None
    url = base
    for i in range(1, 13):
        p = BeautifulSoup(ler(url), "html.parser")
        redes.canonica(p, base)
        conferir(texto(p.h1).endswith(" " + ESTADOS[uf]))
        m = re.search(
            r"(\d+) anúncios? encontrad[oa]s?(?: · página (\d+) de (\d+))?", texto(p)
        )
        conferir(m and int(m[2] or 1) == i and total in (None, int(m[1])))
        total = int(m[1])
        cards = p.select('a[href^="/anuncio/"]')
        conferir(len(cards) == min(24, total - 24 * (i - 1)))
        for a in cards:
            href = urljoin(base, a["href"])
            conferir(href not in links)
            links[href] = a
        if len(links) == total:
            break
        url = base + "?pagina=" + str(i + 1)
        conferir(p.find("a", href=url.removeprefix(RADAR)))
    conferir(len(links) == total)
    itens = []
    for url, a in links.items():
        if not alvo(texto(a)):
            continue
        identidade(url)
        card = texto(a.parent.parent)
        if "C&C" not in card:
            continue
        p = detalhe(url, ler)
        if not p or texto(a) != texto(p.h1):
            continue
        try:
            r, _ = ficha_radar(url, p, uf)
        except ValueError:
            continue
        if (
            valor(card) == r["exibido_centavos"]
            and r["cidade"] + " / " + uf in card
            and str(r["ano_informado"]) in card
            and f"{r['km']:,} km".replace(",", ".") in card
        ):
            itens.append(r)
    return total, itens


def pesquisar(fonte, busca, ler, render):
    base = CONSULTAS[fonte][busca]
    chave = busca.removeprefix(PREFIXO)
    if fonte == "vamos":
        return vamos(base, ler)
    if fonte == "truckradar":
        return radar(base, chave, ler)
    html = render(base) if base == BELCAR else ler(base)
    if fonte == "olx":
        return ofertas_uf.pesquisar(fonte, base, html, ler, uf_vw=chave)
    p = BeautifulSoup(html, "html.parser")
    if fonte == "mercadocaminhoes":
        return mercado(chave, p, ler)
    return alertas(fonte, p), []
