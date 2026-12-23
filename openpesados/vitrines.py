"""Buscas por versão nos dois portais. Só as fichas conferidas entram na ampliação."""

import re
from decimal import Decimal
from urllib.parse import quote, urlencode, urljoin

from bs4 import BeautifulSoup

from . import axor2545
from .analise import REGIOES
from .maquinas import BASE, dados
from .marketplaces import produto_trucadao, texto
from .normalizacao import preco_brl, tracao
from .ranking import mapa_buscas, ranking

TRUCADAO = "https://www.trucadao.com.br/venda/caminhoes-usados"
CAVALO = "Cavalo mecânico"
RIGIDO = "Caminhão rígido"
INDEFINIDO = "Não informado"


def buscas():
    segmentos = {r["modelo"]: r["segmento"] for r in ranking()}
    return [dict(r, segmento=segmentos[r["modelo"]]) for r in mapa_buscas()]


def endereco(b):
    if b["fonte"] == "maquinas":
        nome = quote(b["titulo"].lower(), safe="")
        return f"{BASE}venda/caminhao/{b['marca']}/{nome}/modelo/{b['busca']}"
    if b["fonte"] == "trucadao":
        return TRUCADAO + "?" + urlencode({"marcas": b["marca"], "modelos": b["busca"]})
    raise ValueError("Portal desconhecido")


def tipo_maquinas(configuracao, carroceria):
    if not configuracao or not carroceria:
        return INDEFINIDO
    if configuracao.startswith("Cavalo") != (carroceria == "Cavalo Mecânico"):
        return "Em revisão"
    return CAVALO if carroceria == "Cavalo Mecânico" else RIGIDO


def familia(titulo, descricao):
    # O catálogo MB do portal reaproveita números entre linhas, inclusive Atron.
    nome = titulo.split("/")[1].split()[0]
    familias = set(
        re.findall(r"\b(ACCELO|ATEGO|ATRON|AXOR|ACTROS)\b", descricao.upper())
    )
    return familias == {nome}


def registro(url, codigo, uf, tipo, carroceria, eixos, ano, km, valor):
    if uf not in REGIOES or not 1900 <= int(ano) <= 2100:
        raise ValueError("UF ou ano inválido")
    if carroceria and not re.fullmatch(r"[\wÀ-ÿ][\wÀ-ÿ ./()-]{0,55}", carroceria):
        raise ValueError("Carroceria não reconhecida")
    return {
        "codigo": codigo,
        "uf": uf,
        "tipo_veiculo": tipo,
        "carroceria": carroceria or "",
        "tracao": eixos,
        "ano_informado": int(ano),
        "km": int(km) if str(km).isdecimal() and int(km) > 0 else None,
        "exibido_centavos": int(Decimal(valor) * 100) if valor else None,
        "url": url,
    }


def maquinas(b, pagina, ler, *, selecionar=None, confirmar=None):
    itens = dados(pagina)["veiculos"]
    links = {
        a["href"].lstrip("/")
        for a in pagina.select("a[href]")
        if a["href"].lstrip("/").startswith("veiculo/")
    }
    if not 1 <= len(itens) <= 20 or len(links) != len(itens):
        raise ValueError("Vitrine de Máquinas ausente ou incompleta")
    for v in itens:
        codigo = str(v["id"])
        caminho = v["urlVeiculoPortal"].lstrip("/")
        uf = v["siglaEstado"]
        rotulo = v["modelo"]["dscModelo"]
        chave = rotulo.lower().replace(" ", "-")
        if (
            str(v["modelo"]["id"]) != b["busca"]
            or rotulo not in (b["titulo"], *b.get("rotulos", ()))
            or caminho not in links
            or not codigo.isdecimal()
            or not re.fullmatch(
                r"veiculo/[\w-]+/[a-z]{2}/caminhao/[\w-]+/[\w-]+/\d{4,6}/(?:[\w.,|'-]+/){1,5}\d+",
                caminho,
            )
            or ".." in caminho.split("/")
            or "." in caminho.split("/")
            or caminho.split("/")[2:6] != [uf.lower(), "caminhao", b["marca"], chave]
            or caminho.split("/")[6][-4:] != str(v["anoModelo"])
            or caminho.split("/")[-1] != codigo
        ):
            raise ValueError("Resultado de Máquinas fora da busca")
        if selecionar and not selecionar(v):
            continue
        url = BASE + caminho
        ficha = BeautifulSoup(ler(url), "html.parser")
        a = dados(ficha)["veiculo"]
        if any(a[k] != v[k] for k in ("id", "urlVeiculoPortal", "siglaEstado")):
            raise ValueError("Identidade da ficha divergente")
        if not (a["indAtivo"] and a["indPublicado"] and a["indComercializar"] == "V"):
            yield None
            continue
        titulo = f"{rotulo} {a['anoFabrica']}/{a['anoModelo']}"
        if not titulo.startswith(b["marca"].upper() + " "):
            titulo = b["marca"].upper() + " " + titulo
        if (
            texto(ficha, "h1").upper() != titulo
            or a["modelo"]["dscModelo"] != rotulo
            or any(
                a[k] != v[k]
                for k in (
                    "anoFabrica",
                    "anoModelo",
                    "carroceria",
                    "tracao",
                    "nroKilometragem",
                )
            )
            or int(a["anoModelo"]) - int(a["anoFabrica"]) not in (0, 1)
            or b["marca"] == "mercedes-benz"
            and not familia(b["modelo"], a.get("dscObservacao") or "")
        ):
            yield None
            continue
        if confirmar and not confirmar(a):
            yield None
            continue
        preco = preco_brl(texto(ficha, 'p[class*="_preco__"]'))
        if v["vlrPreco"] != a["vlrPreco"] or Decimal(
            str(a["vlrPreco"] or 0)
        ) != Decimal(preco or "0"):
            yield None
            continue
        tipo = tipo_maquinas(a["tracao"], a["carroceria"])
        yield registro(
            url,
            codigo,
            uf,
            tipo,
            "" if a["carroceria"] == "Cavalo Mecânico" else a["carroceria"],
            tracao(a["tracao"] or "", piloto=False),
            a["anoModelo"],
            a["nroKilometragem"],
            preco,
        )


def trucadao(b, pagina, ler, *, numero=1, conferir=None, selecionar=None):
    vitrine = dados(pagina)
    itens = vitrine["produtos"]
    total = int(vitrine["totalAnuncios"])
    cards = {a["href"]: a for a in pagina.select("a[href]:has(h4)")}
    if (
        len(itens) != min(20, total - 20 * (numero - 1))
        or len(cards) != len(itens)
        or vitrine["semResultados"] != (total == 0)
        or not re.search(
            rf"Produtos: {20 if total else 0} de {total}\b",
            " ".join(pagina.stripped_strings),
        )
    ):
        raise ValueError("Vitrine do Trucadão incompleta")
    for v in itens:
        rota = v["urlAnuncio"]
        codigo = str(v["id"])
        uf = v["estadoSigla"][-2:]
        marca = b["marca"].replace("-", " ")
        nome = b["titulo"].casefold()
        if (
            not re.fullmatch(
                r"/(?:cavalo-mecanico|caminhao[\w-]*)/[a-z-]+/[a-z]{2}/[\w-]+/\d+", rota
            )
            or rota not in cards
            or rota.lower().split("/")[2:]
            != [b["marca"], uf.lower(), b["busca"].lower(), codigo]
            or v["modeloNome"].strip().casefold() != nome
            or v["marcaNome"].lower() != marca
        ):
            raise ValueError("Resultado do Trucadão fora da busca")
        if selecionar and not selecionar(v):
            continue
        url = urljoin(TRUCADAO, rota)
        ficha = BeautifulSoup(ler(url), "html.parser")
        prod = produto_trucadao(ficha, url, codigo)
        campos = {
            r.th.get_text(strip=True): r.td.get_text(strip=True)
            for r in ficha.select("tr:has(th):has(td)")
        }
        props = {p["name"]: str(p["value"]) for p in prod.get("additionalProperty", [])}
        oferta = prod["offers"]
        anos = v["ano"] or ""
        ano = props.get("Ano", "")
        preco = preco_brl(texto(cards[rota], ".price"))
        if (
            not re.fullmatch(r"\d{2}/\d{2}", anos)
            or not re.fullmatch(r"\d{4}", ano)
            or ano[-2:] != anos[:2]
            or campos.get("Ano") != anos
            or oferta.get("availability") != "https://schema.org/InStock"
            or campos.get("Tipo") != v["tipoNome"]
            or campos.get("Situação") not in ("Usado", "Semi-Novo")
            or campos.get("Marca", "").lower() != marca
            or campos.get("Modelo", "").casefold() != nome
            or prod["model"].strip().casefold() != nome
            or prod["brand"]["name"].lower() != marca
            or preco_brl(texto(ficha, ".price-desktop")) != preco
            or preco
            and (
                oferta.get("priceCurrency") != "BRL"
                or Decimal(str(oferta.get("price") or 0)) != Decimal(preco)
            )
        ):
            yield None
            continue
        ano_modelo = int(ano) + (anos[:2] != anos[-2:])
        if str(ano_modelo)[-2:] != anos[-2:]:
            yield None
            continue
        tipo = (
            CAVALO
            if campos["Tipo"] == "Cavalo Mecânico"
            else RIGIDO
            if campos["Tipo"].startswith("Caminhão")
            else INDEFINIDO
        )
        eixos = tracao(campos.get("Configuração", "") + " " + b["titulo"], piloto=False)
        if b.get("modelo") == axor2545.MODELO and eixos != "6x2":
            yield None
            continue
        item = registro(
            url,
            codigo,
            uf,
            tipo,
            campos.get("Carroceria", ""),
            eixos,
            ano_modelo,
            campos.get("Km / Horas"),
            preco,
        )
        yield conferir(item, ficha, campos) if conferir else item


def consultar(b, ler):
    pagina = BeautifulSoup(ler(endereco(b)), "html.parser")
    parser = maquinas if b["fonte"] == "maquinas" else trucadao
    vistos = {}
    itens = list(parser(b, pagina, ler))
    for item in itens:
        if item and vistos.setdefault(item["codigo"], item) != item:
            raise ValueError("Fichas conflitantes")
    return len(itens), list(vistos.values())
