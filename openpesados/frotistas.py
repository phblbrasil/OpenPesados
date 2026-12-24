"""Estoque público da Unidas e da Vamos. A ficha valida a entrada no Top 20."""

import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import axor2545
from .analise import REGIOES
from .marketplaces import texto
from .normalizacao import preco_brl, tracao
from .ranking import segmentos_mercado

UNIDAS = "https://seminovospesados.unidas.com.br/estoque"
VAMOS = "https://vamos.com.br/seminovos-vamos"
FONTES = {"unidas": "Unidas Seminovos Pesados", "vamos": "Vamos Seminovos"}
CATEGORIAS = {
    "Caminhões": "Caminhão",
    "Cavalos mecânicos": "Cavalo mecânico",
    "Carretas": "Carreta",
    "Máquinas": "Máquina",
    "Equipamentos": "Equipamento",
    "Ônibus": "Ônibus",
}
# O nome da família e a potência são necessários. Ex.: FMX 540 não é FH 540.
MARCAS = {
    "VOLKSWAGEN": "VW TRUCK E BUS",
    "MERCEDES BENZ": "M.BENZ",
    "VOLVO": "VOLVO",
    "SCANIA": "SCANIA",
    "DAF": "DAF",
}


def identificar(marca, titulo, segmentos):
    fabricante = MARCAS.get(marca.upper().replace("-", " "))
    if not fabricante:
        return
    texto = titulo.upper()
    if fabricante == "VW TRUCK E BUS":
        codigos = {
            f"{a}.{b}"
            for a, b in re.findall(r"(?<!\d)(\d{2}|9)[. -]?(\d{3})(?!\d)", texto)
        }
    elif fabricante == "M.BENZ":
        if axor2545.CODIGO.search(axor2545.grafia(titulo)):
            if axor2545.MODELO in segmentos and axor2545.confirmar(
                titulo, exigir_tracao=False
            ):
                return axor2545.MODELO
            return None
        codigos = {
            f"{a} {b}{s}"
            for a, b, s in re.findall(
                r"\b(ATEGO|ACCELO|AXOR|ATRON|ACTROS)[ -]*(\d{4}|817)(?:[ -]*(S)\b)?\b",
                texto,
            )
        }
    else:
        codigos = {
            a + b
            for a, b in re.findall(
                r"\b(FHX?|FMX?|VMX?|XF|CF|[RPGS])[ -]*(?:FT[TS]?[ -]*)?(\d{3})\b", texto
            )
        }
    if len(codigos) != 1:
        return
    codigo = codigos.pop().replace(" ", "")
    return next(
        (
            m
            for m in segmentos
            if m.split("/")[0] == fabricante
            and m.split("/")[1].replace(" ", "") == codigo
        ),
        None,
    )


def valor(s):
    s = s.strip()
    if s in ("", "Sob consulta", "Consulte", "R$ 0", "R$ 0,00"):
        return None
    reais = preco_brl(s if "," in s else s + ",00")
    if not reais:
        raise ValueError("Preço em formato desconhecido")
    return int(Decimal(reais) * 100)


def campo(s):
    s = " ".join(s.split())
    if (
        not s
        or len(s) > 160
        or s[0] in "=+-@"
        or re.search(r"(?:https?://|@|\d{10,})", s)
    ):
        raise ValueError("Campo de catálogo inválido")
    return s


def anos(par):
    if par == "0":
        return None, None
    if not re.fullmatch(r"(?:19|20)\d{2}/(?:19|20)\d{2}", par):
        raise ValueError("Ano fora do formato")
    return tuple(map(int, par.split("/")))


def montar(
    codigo,
    url,
    categoria,
    marca,
    titulo,
    versao,
    uf,
    par,
    leitura,
    unidade,
    preco,
    eixos,
):
    fab, ano = anos(par)
    if uf and uf not in REGIOES:
        raise ValueError("UF inválida")
    if unidade not in ("km", "h", "") or leitura and not leitura.isdecimal():
        raise ValueError("Medida inválida")
    return {
        "codigo": codigo,
        "url": url,
        "categoria": categoria,
        "marca": campo(marca) if marca else "",
        "titulo": campo(titulo),
        "versao": campo(versao) if versao else "",
        "uf": uf,
        "ano_fabricacao": fab,
        "ano_modelo": ano,
        "leitura": int(leitura) if leitura and unidade else None,
        "unidade": unidade,
        "exibido_centavos": preco,
        "tracao": tracao(eixos, piloto=False),
        "tipo_veiculo": "Não informado",
        "carroceria": "",
        "modelo": None,
        "segmento": None,
        "status": "vitrine" if preco else "sem_preco",
    }


def cartao_unidas(a):
    caminho = a["href"]
    if not re.fullmatch(r"/pesados/[a-z0-9-]+", caminho):
        raise ValueError("Rota inesperada da Unidas")

    def filtro(k):
        return texto(a, f'[fs-cmsfilter-field="{k}"]')

    categoria = filtro("tipo")
    if categoria not in ("Caminhão", "Máquina", "Implemento"):
        raise ValueError("Categoria desconhecida na Unidas")
    titulo = texto(a, "h1[card-nome-do-carro]")
    local, medida, ano = a.select(".div-attribute")
    uf = filtro("uf")
    if not uf or texto(local, ".textos-menores:last-child") != uf:
        raise ValueError("UF incompatível")
    numeros = medida.select(".textos-menores:not(.w-condition-invisible)")
    leitura = numeros[0].get_text(strip=True)
    unidade = numeros[1].get_text(strip=True).lower() if len(numeros) > 1 else ""
    par = "".join(n.get_text(strip=True) for n in ano.select(".textos-menores"))
    exibido = texto(a, ".h3-valor:not(.hidden)")
    preco = valor("R$ " + exibido if exibido[:1].isdigit() else exibido)
    r = montar(
        hashlib.sha256(caminho.encode()).hexdigest(),
        urljoin(UNIDAS, caminho),
        categoria,
        texto(a, "h1[card-marca-do-carro]"),
        titulo,
        "",
        uf,
        par,
        leitura,
        unidade,
        preco,
        titulo + " " + filtro("eixo"),
    )
    auxiliar = texto(a, ".h3-valor.hidden")
    # O filtro guarda reais inteiros. Centavos ausentes nele não são divergência.
    if preco and auxiliar and str(preco // 100) != auxiliar:
        r["status"] = "preco_divergente"
    return r


def listar_unidas(ler):
    url = UNIDAS
    for i in range(1, 65):
        x = BeautifulSoup(ler(url), "html.parser")
        itens = x.select("a.div-card-caminhao[href]")
        pag = x.select_one(".w-pagination-wrapper")
        if not pag or not itens or len(itens) != len(x.select('a[href^="/pesados/"]')):
            raise ValueError("Estoque incompleto na Unidas")
        prox = pag.select_one("a.w-pagination-next[href]")
        if not 1 <= len(itens) <= 18 or (prox and len(itens) != 18):
            raise ValueError("Quantidade de cartões incompatível na Unidas")
        yield [cartao_unidas(a) for a in itens]
        if not prox:
            return
        if not re.fullmatch(r"\?[0-9a-f]+_page=" + str(i + 1), prox["href"]):
            raise ValueError("Paginação inesperada na Unidas")
        url = urljoin(UNIDAS, prox["href"])
    raise ValueError("Estoque acima do limite de páginas")


def cartao_vamos(a):
    caminho = a.select_one("a.est-cta[href]")["href"]
    if (
        not re.fullmatch(r"/seminovo/[a-z0-9-]+-\d+", caminho)
        or a.select_one(".est-tt a[href]")["href"] != caminho
        or not re.fullmatch(
            r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", a["data-id"]
        )
    ):
        raise ValueError("Identificador ou rota inesperada na Vamos")
    titulo = texto(a, ".est-tt")
    versao = texto(a, ".est-ver")
    marca = a["data-marca"]
    if a["data-tipo"] != "Seminovo" or titulo != campo(marca + " " + a["data-modelo"]):
        raise ValueError("Título ou condição divergente na Vamos")
    par = texto(a, ".i-ano")
    leitura = re.fullmatch(r"([\d.]+)\s*(km|h)", texto(a, ".i-km"), re.IGNORECASE)
    if (
        not leitura
        or leitura[1].replace(".", "") != a["data-km"]
        or par.split("/")[-1] != a["data-ano"]
    ):
        raise ValueError("Ano ou medição divergente na Vamos")
    local = re.search(r"\(([A-Z]{2})\)$", texto(a, ".est-loc"))
    preco = valor(texto(a, ".est-preco"))
    r = montar(
        a["data-id"],
        urljoin(VAMOS, caminho),
        CATEGORIAS[a["data-categoria"]],
        marca,
        titulo,
        versao,
        local[1] if local else "",
        par,
        a["data-km"],
        leitura[2].lower(),
        preco,
        titulo + " " + versao,
    )
    if Decimal(a["data-preco"] or 0) * 100 != (preco or 0):
        r["status"] = "preco_divergente"
    return r


def listar_vamos(ler, base=VAMOS, *, limite=64):
    total = None
    url = base
    for i in range(1, limite + 1):
        x = BeautifulSoup(ler(url), "html.parser")
        faixa = re.search(
            r"\b([\d.]+) veículos encontrados\b", " ".join(x.stripped_strings)
        )
        if not faixa or total not in (None, int(faixa[1].replace(".", ""))):
            raise ValueError("Total de resultados ausente ou instável na Vamos")
        total = int(faixa[1].replace(".", ""))
        itens = x.select("article.est-card")
        if not itens or len(itens) != min(48, total - 48 * (i - 1)):
            raise ValueError("Vitrine incompleta na Vamos")
        yield [cartao_vamos(a) for a in itens]
        if 48 * i >= total:
            return
        caminho = base.removeprefix("https://vamos.com.br")
        prox = x.select_one(f'a[href="{caminho}/pagina/{i + 1}"]')
        if not prox:
            raise ValueError("Página seguinte ausente na Vamos")
        url = urljoin(base, prox["href"])
    raise ValueError("Estoque acima do limite de páginas")


def ficha_vamos(r, x):
    if not any(n.get("href") == r["url"] for n in x.select('link[rel="canonical"]')):
        raise ValueError("Endereço divergente na Vamos")
    produtos = []
    for bloco in x.select('script[type="application/ld+json"]'):
        obj = json.loads(bloco.get_text())
        produtos.extend(obj if isinstance(obj, list) else [obj])
    item = next((o for o in produtos if o.get("@type") == "Vehicle"), None)
    if not item:
        raise ValueError("Ficha sem veículo na Vamos")
    oferta = item["offers"]
    titulo = texto(x, "h1.edt-title")
    spec = {
        li.span.text: li.strong.text
        for li in x.select(".edt-specs li:has(span):has(strong)")
    }
    km = item.get("mileageFromOdometer") or {}
    if (
        oferta.get("availability") != "https://schema.org/InStock"
        or titulo.casefold() != item["name"].casefold()
        or (item["brand"]["name"] + " " + item["model"]).casefold()
        != r["titulo"].casefold()
        or texto(x, ".edt-sub").casefold() != r["versao"].casefold()
        or spec.get("Ano") != f"{r['ano_fabricacao']}/{r['ano_modelo']}"
        or str(item["productionDate"]) != str(r["ano_fabricacao"])
        or str(item["vehicleModelDate"]) != str(r["ano_modelo"])
        or oferta["availableAtOrFrom"]["address"].get("addressRegion") != r["uf"]
        or r["unidade"] != "km"
        or km.get("unitCode") != "KMT"
        or km.get("value") != r["leitura"]
        or oferta.get("priceCurrency") != "BRL"
        or Decimal(str(oferta.get("price") or 0)) * 100 != (r["exibido_centavos"] or 0)
        or valor(texto(x, ".edt-preco")) != r["exibido_centavos"]
    ):
        return False
    r["tracao"] = tracao(titulo + " " + r["versao"] + " " + r["tracao"], piloto=False)
    r["tipo_veiculo"] = (
        "Cavalo mecânico" if r["categoria"] == "Cavalo mecânico" else "Caminhão rígido"
    )
    return True


def ficha_unidas(r, x):
    info = x.select_one(".div-grid-veiculo-infos")
    if not info:
        raise ValueError("Ficha sem dados na Unidas")
    campos = [n.get_text(strip=True) for n in info.select(".div-veiculo-info")]
    if (
        texto(x, "h1") != r["titulo"]
        or not campos
        or campos[0] != f"{r['ano_fabricacao']}/{r['ano_modelo']}"
        or r["leitura"] is not None
        and not any(re.fullmatch(str(r["leitura"]) + r"KMH?", n) for n in campos)
        or valor(texto(x, ".div-preco:not(.dektop-none)")) != r["exibido_centavos"]
    ):
        return False
    partes = r["titulo"].upper().split(" - ")
    r["tracao"] = tracao(" ".join([r["titulo"], r["tracao"], *campos]), piloto=False)
    if re.search(r"\b(?:FTT|FTS|CAVALO MEC[ÂA]NICO)\b", r["titulo"], re.IGNORECASE):
        r["tipo_veiculo"] = "Cavalo mecânico"
    elif (
        len(partes) >= 4
        and re.fullmatch(r"[468]X[246]", partes[1])
        and partes[-1].isdecimal()
    ):
        r["carroceria"] = " - ".join(partes[2:-1]).capitalize()
        r["tipo_veiculo"] = "Caminhão rígido"
    return True


def conferir(r, segmentos, ler, parser):
    if r["categoria"] not in {"Caminhão", "Cavalo mecânico"}:
        return
    modelo = identificar(r["marca"], r["titulo"] + " " + r["versao"], segmentos)
    if not modelo:
        return
    if not r["ano_modelo"] or not parser(
        r, BeautifulSoup(ler(r["url"]), "html.parser")
    ):
        r["status"] = "ficha_divergente"
        return
    if modelo == axor2545.MODELO:
        if not axor2545.confirmar(" ".join((r["titulo"], r["versao"], r["tracao"]))):
            r["status"] = "ficha_divergente"
            return
        r["tracao"] = "6x2"
    r["modelo"] = modelo
    r["segmento"] = segmentos[modelo]
    if r["status"] == "vitrine":
        r["status"] = "exploratorio"
        if r["unidade"] != "km" or not r["leitura"]:
            r["status"] = "km_ausente"
        elif r["leitura"] <= 1 or r["leitura"] > 3000000:
            r["status"] = "km_atipico"
        elif r["exibido_centavos"] < 1000000:
            r["status"] = "preco_atipico"


def marcar_repeticoes(itens):
    def chave(r):
        return (
            r["modelo"],
            r["ano_modelo"],
            r["tracao"],
            r["uf"],
            r["leitura"],
            r["exibido_centavos"],
        )

    validos = [
        r
        for r in itens
        if r["modelo"] and r["tracao"] and r["uf"] and r["status"] == "exploratorio"
    ]
    contagem = Counter(map(chave, validos))
    for r in validos:
        if contagem[chave(r)] > 1:
            r["status"] = "possivel_duplicata"


def coletar(fonte, ler):
    listar, parser = {
        "vamos": (listar_vamos, ficha_vamos),
        "unidas": (listar_unidas, ficha_unidas),
    }[fonte]
    itens = []
    paginas = 0
    for pagina in listar(ler):
        paginas += 1
        itens.extend(pagina)
    if not itens or any(
        len({r[k] for r in itens}) != len(itens) for k in ("codigo", "url")
    ):
        raise ValueError("Paginação vazia ou anúncio repetido no estoque")
    segmentos = segmentos_mercado()
    for r in itens:
        conferir(r, segmentos, ler, parser)
    marcar_repeticoes(itens)
    return paginas, itens
