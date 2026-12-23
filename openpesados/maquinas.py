"""Listagens regionais e fichas do marketplace Máquinas de Construção."""

import json
import re
from decimal import Decimal
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .normalizacao import modelo_estoque, preco_brl, revisar_atributos, tracao

BASE = "https://www.maquinasdeconstrucao.com.br/"
FTS = BASE + "venda/caminhao/daf/daf%20xf%20530%20fts/modelo/24945"
TITULOS_FTS = {"DAF XF FTS 530", "DAF XF 530 FTS"}
TITULOS_FTT = {"DAF XF FTT 530", "DAF XF 530 FTT"}
REGIONAIS = {
    **{uf: "volvo/marca/30" for uf in ("ba", "ce", "df", "rj", "rn")},
    **{uf: "daf/marca/936" for uf in ("ro", "pe")},
}
ROTA = re.compile(
    r"/veiculo/[\w-]+/(?P<uf>[a-z]{2})/caminhao/(?:volvo|daf)/"
    r"(?P<titulo>volvo-fh-(?:460|500|540)|daf-xf-(?:ft[ts]-530|530-ft[ts]))/"
    r"\d{4,6}/[\w-]+/"
    r"cavalo-mecanico/(?P<loja>[\w.|-]+(?:/[\w-]+)?)/(?P<id>\d+)/?"
)


def dados(soup):
    bloco = soup.select_one('script#__NEXT_DATA__[type="application/json"]')
    if not bloco:
        raise ValueError("Dados públicos ausentes em Máquinas de Construção")
    return json.loads(bloco.get_text())["props"]["pageProps"]


def listar(primeira, buscar):
    """Uma página por busca. No FTS seguir também os filtros de UF da página nacional."""
    yield primeira, "", True
    for link in primeira.select('a[href*="venda-em-"]'):
        uf = re.fullmatch(
            r"/?venda-em-([a-z]{2})/caminhao/daf/caminhao/daf/"
            r"(?:daf%20xf%20fts%20530/modelo/26656|"
            r"daf%20(?:xf105%20530|xf%20530%20fts)/modelo/24945)",
            link["href"],
        )
        if uf:
            yield (
                BeautifulSoup(buscar(urljoin(BASE, link["href"])), "html.parser"),
                uf[1],
                True,
            )
    for uf, filtro in REGIONAIS.items():
        url = f"{BASE}venda-em-{uf}/caminhao/caminhao/{filtro}"
        yield BeautifulSoup(buscar(url), "html.parser"), uf, False


def selecionar(pagina, uf, fts):
    registros = dados(pagina).get("veiculos")
    if not isinstance(registros, list):
        raise ValueError("Listagem de Máquinas ausente. Verifique a URL do filtro.")
    links = {a["href"].lstrip("/") for a in pagina.select("a[href]")}
    for v in registros:
        titulo = v["modelo"]["dscModelo"]
        # O filtro 24945 reúne XF105 e XF 530. Só o segundo entra no piloto.
        if titulo in TITULOS_FTS:
            if v["tracao"] != "Cavalo 6x2":
                continue
            modelo = "DAF/XF 530"
        elif fts:
            continue
        elif titulo in TITULOS_FTT:
            if v["tracao"] != "Cavalo 6x4":
                continue
            modelo = "DAF/XF 530"
        else:
            modelo = modelo_estoque(titulo)
        eixos = tracao(v["tracao"] or "")
        if not modelo or not eixos or v["carroceria"] != "Cavalo Mecânico":
            continue
        if modelo not in {"DAF/XF 530", "VOLVO/FH 460", "VOLVO/FH 500", "VOLVO/FH 540"}:
            continue
        caminho = v["urlVeiculoPortal"].lstrip("/")
        rota = ROTA.fullmatch("/" + caminho)
        if (
            not rota
            or caminho not in links
            or rota["titulo"] != titulo.lower().replace(" ", "-")
            or rota["id"] != str(v["id"])
            or rota["uf"] != v["siglaEstado"].lower()
            or uf
            and uf != rota["uf"]
        ):
            raise ValueError("URL, UF ou código incompatível com a listagem")
        yield {
            "url": BASE + caminho,
            "modelo": modelo,
            "tracao": eixos,
            "ano_informado": str(v["anoModelo"]),
            "tipo_ano": "modelo",
            "km": str(v["nroKilometragem"] or ""),
            "titulo": titulo,
            "anos": f"{v['anoFabrica']}/{v['anoModelo']}",
            "preco": v["vlrPreco"] or 0,
        }


def conferir_ficha(item, ficha, codigo):
    veiculo = dados(ficha)["veiculo"]
    if (
        str(veiculo["id"]) != codigo
        or BASE + veiculo["urlVeiculoPortal"].lstrip("/") != item["url"]
    ):
        raise ValueError("Identificador incompatível com a ficha")
    if not veiculo["indAtivo"] or not veiculo["indPublicado"]:
        return
    preco = Decimal(str(item.pop("preco")))
    titulo = item.pop("titulo")
    anos = item.pop("anos")
    h1 = (
        " ".join(ficha.h1.get_text(" ", strip=True).split()).upper() if ficha.h1 else ""
    )
    mostrado = ficha.select_one('p[class*="_preco__"]')
    valor = preco_brl(mostrado.get_text(strip=True)) if mostrado else ""
    revisao = revisar_atributos(titulo, item["tracao"], [veiculo["combustivel"]])
    if (
        h1 != f"{titulo} {anos}"
        or titulo != veiculo["modelo"]["dscModelo"]
        or str(veiculo["anoModelo"]) != item["ano_informado"]
    ):
        revisao = "modelo_ou_ano_divergente"
    elif (
        tracao(veiculo["tracao"] or "") != item["tracao"]
        or veiculo["carroceria"] != "Cavalo Mecânico"
    ):
        revisao = "tracao_divergente"
    elif (
        Decimal(str(veiculo["vlrPreco"] or 0)) != preco
        or Decimal(valor or "0") != preco
    ):
        revisao = "preco_divergente"
    elif str(veiculo["nroKilometragem"] or "") != item["km"]:
        revisao = "km_divergente"
    if not item["km"].isdecimal():
        item["km"] = ""
    return dict(
        item,
        preco_brl=f"{preco:.2f}" if preco > 0 else "",
        revisao=revisao,
        descricao=veiculo.get("dscObservacao") or "",
    )


def maquinas(soup, base, buscar):
    vistos = {}
    for pagina, uf, fts in listar(soup, buscar):
        for item in selecionar(pagina, uf, fts):
            codigo = item["url"].rstrip("/").rsplit("/", 1)[-1]
            if vistos.setdefault(codigo, item) != item:
                raise ValueError("Oferta conflitante em duas buscas regionais")
    for codigo, item in vistos.items():
        ficha = BeautifulSoup(buscar(item["url"]), "html.parser")
        linha = conferir_ficha(item, ficha, codigo)
        if linha:
            yield linha
