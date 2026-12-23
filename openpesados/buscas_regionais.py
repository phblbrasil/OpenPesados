"""Busca por modelo e praça nas vitrines públicas e validação das fichas."""

import re
from collections import Counter
from math import ceil
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .fontes import salvar
from .geografia import REGIOES
from .indicadores import ler as ler_csv
from .maquinas import BASE, dados
from .portais_regionais import napista, regionais, salvador
from .ranking import DADOS, mapa_buscas
from .vitrines import endereco, maquinas, trucadao

NORTE_NE = {"Norte", "Nordeste"}
MAX_FICHAS = 10


def versoes():
    return [*mapa_buscas(), *ler_csv("versoes_regionais.csv")]


def descobrir(ler):
    """Congela somente filtros publicados. Ausência ou falha nunca esvazia o mapa inteiro."""
    saida = []
    for b in versoes():
        url = endereco(b)
        pagina = BeautifulSoup(ler(url), "html.parser")
        v = dados(pagina)
        if b["fonte"] == "maquinas":
            if not v["veiculos"]:
                raise ValueError("Sem vitrine de referência para " + b["busca"])
            for a in pagina.select('a[href^="venda-em-"]'):
                rota = a["href"]
                m = re.fullmatch(
                    r"venda-em-([a-z]{2})/caminhao/"
                    + b["marca"]
                    + "/"
                    + re.escape(url.removeprefix(BASE + "venda/")),
                    rota,
                )
                if m and m[1].upper() in REGIOES:
                    saida.append(
                        {
                            "fonte": b["fonte"],
                            "busca": b["busca"],
                            "uf": m[1].upper(),
                            "pagina": 1,
                        }
                    )
        else:
            total = int(v["totalAnuncios"])
            if total > 20:
                if not any(
                    urljoin(url, a["href"]) == url + "&page=2"
                    for a in pagina.select("a[href]")
                ):
                    raise ValueError("Paginação não confirmada")
                saida.append(
                    {"fonte": b["fonte"], "busca": b["busca"], "uf": "", "pagina": 2}
                )
            if total and b not in mapa_buscas():
                saida.append(
                    {"fonte": b["fonte"], "busca": b["busca"], "uf": "", "pagina": 1}
                )
    if not saida or len({tuple(r.values()) for r in saida}) != len(saida):
        raise ValueError("Mapa de rotas vazio ou repetido")
    salvar(DADOS / "rotas_regionais.csv", saida)


def rotas():
    tabela = {(b["fonte"], b["busca"]): b for b in versoes()}
    for r in ler_csv("rotas_regionais.csv"):
        b = tabela[r["fonte"], r["busca"]]
        uf = r["uf"]
        url = endereco(b)
        pagina = int(r["pagina"])
        if b["fonte"] == "maquinas":
            if uf not in REGIOES:
                raise ValueError("UF inválida")
            url = (
                f"{BASE}venda-em-{uf.lower()}/caminhao/{b['marca']}/"
                + url.removeprefix(BASE + "venda/")
            )
        elif pagina == 2:
            url += "&page=2"
        yield dict(
            b, uf=uf, pagina=pagina, url=url, chave=f"{b['busca']}/{uf or pagina}"
        )


def plano(tabela):
    prioridades = {
        (r["modelo"], r["uf"]): r["prioridade"] for r in tabela if r["uf"] in REGIOES
    }
    filtros = []
    for b in rotas():
        m = b["modelo"]
        alvos = {
            u: q
            for (modelo, u), q in prioridades.items()
            if m == modelo
            and q > 0
            and (not b["uf"] or (u == b["uf"] and (q >= 0.5 or REGIOES[u] in NORTE_NE)))
        }
        if alvos:
            filtros.append(dict(b, alvos=alvos))
    for uf, slug in PRACAS.items():
        modelos = {
            m: q
            for (m, u), q in prioridades.items()
            if u == uf and q > 0 and modelo_rural(m) == m
        }
        if modelos:
            filtros.append(
                {
                    "fonte": "mfrural",
                    "busca": slug,
                    "uf": uf,
                    "url": RURAL + slug,
                    "chave": "caminhoes/" + uf,
                    "modelos": modelos,
                    "alvos": {uf: max(modelos.values())},
                }
            )
    filtros.extend(regionais(prioridades))
    saldo_uf = Counter()
    for r in tabela:
        if r["uf"] in REGIOES:
            saldo_uf[r["uf"]] += r["saldo"]
    # Atender antes as UFs com maior déficit agregado em cada portal.
    return sorted(
        filtros,
        key=lambda b: (min(saldo_uf[u] for u in b["alvos"]), -max(b["alvos"].values())),
    )


def confirmar(modelo, item):
    descricao = (item.get("dscObservacao") or "").upper()
    if modelo == "M.BENZ/AXOR 3344S":
        return bool(
            re.search(r"\b3344[ -]*S\b", descricao)
            and item["tracao"] == "Cavalo 6x4"
            and item["carroceria"] == "Cavalo Mecânico"
            and not re.search(r"3344[ -]*[KP]\b|6X2", descricao)
        )
    if modelo == "VW TRUCK E BUS/METEOR 29.520":
        return "METEOR" in descricao and "CONSTELLATION" not in descricao
    if modelo == "VW TRUCK E BUS/25.420":
        return "METEOR" not in descricao and item["carroceria"] == "Cavalo Mecânico"
    return True


def rede(fonte, url):
    # A mesma ficha é publicada pelo portal e por lojas que compartilham o catálogo.
    if fonte in {"maquinas", "carretas"} or "/detalhesveiculo.aspx?" in url.lower():
        return "maquinas"
    return fonte


def consultar(b, ler, vistos):
    pagina = BeautifulSoup(ler(b["url"]), "html.parser")
    if b["fonte"] == "napista":
        return napista(b, pagina, ler, vistos)
    if b["fonte"] == "salvador_seminovos":
        return salvador(b, pagina, ler, vistos)
    if b["fonte"] == "mfrural":
        return rural(b, pagina, ler, vistos)
    itens = dados(pagina)
    tentativas = Counter()

    def alvo(item):
        uf = (
            item["siglaEstado"]
            if b["fonte"] == "maquinas"
            else item["estadoSigla"][-2:]
        )
        if b["uf"] and uf != b["uf"]:
            raise ValueError("UF da vitrine diverge do filtro")
        if (b["fonte"], str(item["id"])) in vistos or uf not in b["alvos"]:
            return False
        tentativas[uf] += 1
        return tentativas[uf] <= min(MAX_FICHAS, ceil(b["alvos"][uf]) + 2)

    if b["fonte"] == "maquinas":
        cards = itens["veiculos"]
        if not cards:
            if not pagina.select('a[href*="veiculo/"]') and "filtro" in itens:
                return 0, []
            raise ValueError("Vitrine regional ausente")
        resultados = maquinas(
            b,
            pagina,
            ler,
            selecionar=alvo,
            confirmar=lambda v: confirmar(b["modelo"], v),
        )
    else:
        cards = itens["produtos"]
        if b["pagina"] == 2 and int(itens["totalAnuncios"]) <= 20 and not cards:
            return 0, []
        resultados = trucadao(b, pagina, ler, numero=b["pagina"], selecionar=alvo)
    novas = []
    for r in resultados:
        if r and r["uf"] in b["alvos"]:
            novas.append(dict(r, modelo=b["modelo"], tipo_ano="modelo"))
    return len(cards), novas


# Páginas estaduais de caminhões com cartões de anúncios observados.
RURAL = "https://www.mfrural.com.br/busca/caminhoes/categoria/53-caminhoes/estado/"
PRACAS = {
    "MA": "maranhao",
    "PI": "piaui",
    "BA": "bahia",
    "PE": "pernambuco",
    "CE": "ceara",
    "RN": "rio-grande-do-norte",
    "AL": "alagoas",
    "TO": "tocantins",
    "PA": "para",
    "RO": "rondonia",
}
FAMILIAS = {
    "VOLVO/FH": ("460", "500", "540"),
    "M.BENZ/ATEGO": ("1719", "2429", "3033"),
    "VOLVO/VM": ("290", "360"),
    "DAF/XF": ("480", "530"),
}


def modelo_rural(titulo):
    modelos = [
        f"{familia} {n}"
        for familia, numeros in FAMILIAS.items()
        for n in numeros
        if re.search(rf"\b{familia.split('/')[1]}[ -]*{n}\b", titulo, re.IGNORECASE)
    ]
    if len(modelos) == 1 and not re.search(
        r"\+|\b(?:sucata|lote|conjunto|leilão)\b", titulo, re.IGNORECASE
    ):
        return modelos[0]
    return None


def rural(b, pagina, ler, vistos):
    from .fontes_axor import FONTES, km_descricao, texto, valor
    from .normalizacao import tracao
    from .vitrines import INDEFINIDO, RIGIDO

    cards = pagina.select(FONTES["mfrural"][3])
    if not cards:
        raise ValueError("Sem vitrine de caminhões identificada")
    novas = []
    uf = b["uf"]
    for card in cards:
        titulo = texto(card)
        modelo = modelo_rural(titulo)
        if modelo not in b["modelos"] or f"/{uf}" not in titulo:
            continue
        url = card.select_one('a[href*="/detalhe/"]')["href"]
        m = re.fullmatch(r"https://www\.mfrural\.com\.br/detalhe/(\d+)/[a-z0-9-]+", url)
        if not m or ("mfrural", m[1]) in vistos:
            continue
        ficha = BeautifulSoup(ler(url), "html.parser")
        nome = texto(ficha.h1)
        local = texto(ficha.select_one(".tipo-cidade"))
        preco = valor(
            " ".join(texto(t) for t in ficha.select("strong") if "R$" in texto(t))
        )
        if (
            modelo_rural(nome) != modelo
            or "Usado" not in local
            or not local.endswith("/" + uf)
            or "Fale com o anunciante" not in texto(ficha)
            or not preco
            or preco != valor(titulo)
        ):
            continue
        anos = set(re.findall(r"\b(?:19[89]\d|20[0-2]\d)\b", nome))
        kms = km_descricao(texto(ficha.select_one(".descricao-texto")))
        novas.append(
            {
                "codigo": m[1],
                "modelo": modelo,
                "uf": uf,
                "ano_informado": int(anos.pop()) if len(anos) == 1 else None,
                "tipo_ano": "informado",
                "tipo_veiculo": RIGIDO if "ATEGO" in modelo else INDEFINIDO,
                "carroceria": "",
                "km": kms.pop() if len(kms) == 1 else None,
                "tracao": tracao(nome, piloto=False),
                "url": url,
                "exibido_centavos": preco,
            }
        )
    return len(cards), novas
