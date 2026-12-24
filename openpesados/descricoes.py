"""Obtém apenas o campo descritivo da ficha. O texto existe só em memória."""

import hashlib
import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import (
    axor_brasil,
    canais_norte,
    maquinas,
    marketplaces,
    nacional,
    ofertas_marcas,
    ofertas_uf,
    redes,
    setores,
    venda_direta,
    vw30,
)
from .anuncios import FONTES, estoque
from .fontes import abrir, verificar_acesso
from .fontes_axor import texto
from .uso import Resultado, classificacao

# Cada origem adicional é aceita apenas com o domínio e o formato de ficha
# correspondentes. Não seguir URLs livres dos textos ou de contatos.
ROTAS = {
    **axor_brasil.ROTAS,
    **nacional.ROTAS,
    **canais_norte.ROTAS,
    "mercadocaminhoes": (
        "www.mercadocaminhoes.com.br",
        r"/caminhoes/[a-z0-9-]+/[a-z0-9-]+/(\d+)",
    ),
    **redes.ROTAS,
    **venda_direta.ROTAS,
    **ofertas_marcas.ROTAS,
    **setores.ROTAS,
    "trucadao": ("www.trucadao.com.br", r"/[\w./-]+/(\d+)/?"),
    "maquinas": ("www.maquinasdeconstrucao.com.br", r"/veiculo/[^?#]+/(\d+)/?"),
    "carretas": ("www.caminhoesecarretas.com.br", r"/veiculo/[^?#]+/(\d+)/?"),
    "vamos": ("vamos.com.br", r"/seminovo/[\w-]+-\d+"),
    "unidas": ("seminovospesados.unidas.com.br", r"/pesados/[\w-]+"),
    "mfrural": ("www.mfrural.com.br", r"/detalhe/(\d+)/[\w-]+/?"),
    "caminho": ("www.dafcaminho.com.br", r"/seminovos/[\w-]+-([A-Za-z0-9]+)/?"),
    "rodolatina": ("rodolatinaseminovos.com.br", r"/produto/([\w-]+)/?"),
    "napista": ("napista.com.br", r"/anuncios/([a-f0-9-]+)"),
    "scvirtual": (
        "www.socaminhoesvirtual.com.br",
        r"/caminhao/[\w./-]+/([a-f0-9-]{36})",
    ),
    "querotruck": ("querotruck.com.br", r"/anuncio/[\w-]+-(\d+)"),
    "avanthy": ("www.avanthycaminhoes.com.br", r"/semi-novos/([\w-]+)/?"),
    "salvador_seminovos": ("salvadorseminovos.com.br", r"/equipamentos/[\w-]+/"),
    "tiaomaquinas": ("tiaomaquinas.com.br", r"/maquina/[\w-]+"),
    "popagro": ("www.popagro.com.br", r"/[\w/-]+/detalhe/[\w-]+/([a-z0-9]+)"),
    "bhloc": ("bhloc.emestoque.com.br", r"/anuncio/(\d+)-[\w-]+"),
    "voraxmaquinas": ("voraxmaquinas.emestoque.com.br", r"/anuncio/(\d+)-[\w-]+"),
    "rnv": ("rnvautos.com.br", r"/veiculo/[\w/-]+/(\d+)/"),
    "alpavi": ("alpavicaminhoes.com.br", r"/Veiculo/[\w.()-]+/(\d+)/detalhes"),
    "uberlandia": ("www.caminhoesuberlandia.com.br", r"/produtos/[\w/-]+_p(\d+)"),
    **{
        k: (urlsplit(v.url).netloc, r"/15/DetalhesVeiculo\.aspx\?&?veiculo=(\d+)")
        for k, v in FONTES.items()
        if v.parser == estoque
    },
}
SELETORES = {
    "mfrural": ".descricao-texto",
    "bhloc": ".description-text",
    "voraxmaquinas": ".description-text",
    "rnv": "div.prose",
    "alpavi": ".vd-about",
    "uberlandia": ".ficha__desc .texto",
    "salvador_seminovos": ".detail-description",
    "tiaomaquinas": ".detail-description-text",
    "popagro": ".desc.description",
    "avanthy": "div.description",
    "rodolatina": ".woocommerce-product-details__short-description",
    "scvirtual": "article .descricao",
}


def validar_url(r):
    f, u = r["fonte"], urlsplit(r["url"])
    if f == "truckradar":
        vw30.origem(r)
        return True
    if f in ofertas_uf.FONTES:
        return ofertas_uf.validar(r)
    if f in nacional.ROTAS:
        return nacional.validar(r)
    if f in redes.ROTAS:
        codigo = redes.endereco(f, r["url"])
        conferir(r["codigo"] == codigo if codigo else r["codigo"].isdecimal())
        return True
    if f not in ROTAS:
        return False
    host, rota = ROTAS[f]
    caminho = u.path + ("?" + u.query if u.query else "")
    m = re.fullmatch(rota, caminho)
    if (
        u.scheme != "https"
        or host != u.netloc
        or u.fragment
        or not m
        or ".." in u.path
        or (m.groups() and m[1] != r["codigo"])
    ):
        raise ValueError("Endereço ou código de ficha divergente")
    if f == "unidas" and hashlib.sha256(u.path.encode()).hexdigest() != r["codigo"]:
        raise ValueError("Identificador da Unidas divergente")
    return True


def ler_ficha(url, *, limite=4 * 1024 * 1024):
    if url.startswith(redes.VUC + "#"):
        redes.endereco("vuc", url)
        url = redes.VUC
    verificar_acesso(url)
    with abrir(url) as resposta:
        if resposta.url != url or resposta.status != 200:
            raise ValueError("A ficha foi redirecionada")
        dados = resposta.read(limite)
        if len(dados) >= limite:
            raise ValueError("Resposta inesperada")
        return dados.decode("utf-8")


def produto(pagina, tipo):
    for script in pagina.select('script[type="application/ld+json"]'):
        item = json.loads(script.get_text())
        itens = item if isinstance(item, list) else item.get("@graph", [item])
        for v in itens:
            if v.get("@type") == tipo:
                yield v


def conferir(ok):
    if not ok:
        raise ValueError("A identidade ou o formato da ficha mudou")


def extrair(r, pagina):
    f, codigo, url = r["fonte"], r["codigo"], r["url"]
    if f == "truckradar":
        item, desc = vw30.ficha_radar(url, pagina, r.get("uf"))
        conferir(item["codigo"] == codigo)
        return desc
    if f in ofertas_uf.FONTES:
        return ofertas_uf.descricao(r, pagina)
    if f in nacional.ROTAS:
        return nacional.descricao(r, pagina)
    if f in axor_brasil.FONTES:
        return axor_brasil.descricao(f, pagina, codigo)
    if f in venda_direta.FONTES:
        return venda_direta.descricao(f, pagina, url)
    if f in setores.FONTES:
        return setores.descricao(r, pagina)
    if f in redes.FONTES:
        return redes.descricao(f, pagina, codigo, url)
    if f in canais_norte.FONTES:
        return canais_norte.descricao(f, pagina)
    if f == "mercadocaminhoes":
        titulo = pagina.select_one("h1.vehicle-title")
        conferir(titulo)
        return texto(titulo.parent).partition("Descrição")[2]
    canonicas = {
        a["href"] for a in pagina.select("link[rel=canonical][href]") if a["href"]
    }
    if canonicas and f != "avanthy":
        conferir(canonicas == {url})
    if f in ofertas_marcas.FONTES:
        conferir(canonicas)
        return ofertas_marcas.descricao(f, pagina)
    if f in ("maquinas", "carretas"):
        v = maquinas.dados(pagina)["veiculo"]
        conferir(
            str(v["id"]) == codigo
            and v["urlVeiculoPortal"].strip("/") == urlsplit(url).path.strip("/")
        )
        if not v["indAtivo"] or not v["indPublicado"]:
            return None
        return v.get("dscObservacao") or ""
    if f == "trucadao":
        v = marketplaces.produto_trucadao(pagina, url, codigo)
        if v["offers"].get("availability") != "https://schema.org/InStock":
            return None
        bloco = pagina.select_one("section pre.observacao, section pre")
        return (
            marketplaces.descricao_trucadao(r["modelo"], texto(bloco)) if bloco else ""
        )
    if f in FONTES and FONTES[f].parser == estoque:
        conferir(
            pagina.select_one(".vehicle__title")
            and pagina.select_one(".vehicle__sell__value")
        )
        bloco = pagina.select_one(".vehicle__details__content")
        return texto(bloco) if bloco else ""
    if f == "vamos":
        conferir(canonicas and pagina.find(attrs={"data-listing": codigo}))
        v = next(produto(pagina, "Vehicle"), {})
        conferir(
            v
            and texto(pagina.select_one(".edt-title")).casefold()
            == v["name"].casefold()
        )
        if v["offers"].get("availability") != "https://schema.org/InStock":
            return None
        # O resumo automático da Vamos é marca, preço, km e loja. Usar
        # somente observações individuais, sem os carros relacionados.
        bloco = pagina.select_one(".edt-observacoes, .edt-description")
        return texto(bloco) if bloco else ""
    if f == "unidas":
        conferir(pagina.h1)
        for titulo in pagina.select("h4"):
            if texto(titulo).startswith("Descrição do "):
                bloco = titulo.parent.find_next_sibling("div", class_="w-richtext")
                if bloco:
                    return texto(bloco)
        return ""
    if f == "caminho":
        v = next((p for p in produto(pagina, "Product") if p.get("url") == url), None)
        conferir(v)
        return v.get("description") or ""
    if f == "napista":
        v = maquinas.dados(pagina)["offer"]["offer"]
        conferir(str(v["id"]) == codigo)
        return v.get("description") or ""
    if f == "querotruck":
        corpo = texto(pagina)
        conferir(f"Código : {codigo}" in corpo)
        return corpo.partition("Descrição do vendedor ")[2].partition(
            "Características Ano"
        )[0]
    if f == "scvirtual" and not pagina.select_one("article"):
        return None
    if f == "rodolatina":
        conferir(canonicas)
        v = next(produto(pagina, "Product"), {})
        return (
            (v.get("description") or "")
            .partition("Falar com consultor")[0]
            .partition("CAMINHÕES RELACIONADOS")[0]
        )
    conferir(pagina.h1 and (canonicas or codigo in texto(pagina)))
    if f == "salvador_seminovos":
        conferir("listing-" + codigo in texto(pagina))
    if f == "tiaomaquinas":
        conferir(codigo in texto(pagina))
    bloco = pagina.select_one(SELETORES[f])
    return texto(bloco) if bloco else ""


def avaliar(r, ler=ler_ficha, ao_extrair=None):
    try:
        if not validar_url(r):
            return Resultado("sem_adaptador")
        pagina = BeautifulSoup(ler(r["url"]), "html.parser")
        descricao = extrair(r, pagina)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return Resultado("divergente")
    if descricao is None:
        return Resultado("indisponivel")
    if ao_extrair:
        ao_extrair(r, pagina, descricao)
    return classificacao(descricao)
