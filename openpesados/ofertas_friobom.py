"""Triagem de ofertas locais. Nem uma coincidência exata comprova propriedade."""

import csv
import re
from collections import Counter
from datetime import datetime
from functools import cache
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import compras_vw30, friobom, leiloes, ofertas_uf, refrigerados, rntrc
from .descricoes import ler_ficha
from .fontes_axor import texto
from .historico import FUSO
from .redes import conferir
from .saidas_friobom import CIDADES, FIM, INICIO, PASTA, atualizar, catalogo
from .uso import normalizar

OLX = "https://www.olx.com.br/autos-e-pecas/caminhoes/estado-ma"
POP = "https://www.popagro.com.br/produtos/caminhoes-e-carretas/caminhoes/ma-"
CAMPOS = (
    "fonte",
    "url",
    "municipio",
    "modelo",
    "fabricacao_ou_ano",
    "tipo_ano",
    "evento",
    "origem",
    "versao",
)


def seguro(base, href, rota):
    conferir(re.fullmatch(rota, href))
    return urljoin(base, href)


@cache
def padroes():
    expressoes = {}
    for m in set(catalogo().values()):
        nome = normalizar(m.split("/")[1]).removeprefix("meteor ")
        if m.startswith("VW "):
            marca = r"(?:vw|volkswagen|constellation|delivery|worker|meteor)"
        else:
            marca, nome = re.fullmatch(r"([a-z]+) ?(\d+s?)", nome).groups()
            if marca == "r":
                marca = r"scania r"
        codigo = nome.replace(" ", " ?").replace("s", " ?s")
        expressoes[m] = re.compile(r"\b" + marca + r"\b.{0,24}\b" + codigo + r"\b")
    return expressoes


def modelo(titulo):
    s = normalizar(titulo)
    s = re.sub(r"\b(fh|vm|xf|axor|atego|accelo|scania r)(?=\d)", r"\1 ", s)
    if re.search(r"\b(?:onibus|sucata|eod|ore|pecas)\b", s):
        return ""
    # Grafia encontrada em Imperatriz. Exige também a designação numérica.
    s = re.sub(r"\bcostellatio\b", "constellation", s)
    achados = [
        m
        for m, rx in padroes().items()
        if rx.search(s)
        or (
            m.startswith("VW ")
            and re.search(
                r"\b"
                + m.split("/")[1].replace(".", " ?")
                + r"\b.{0,20}\b(?:vw|volkswagen|constellation|delivery|worker|meteor)\b",
                s,
            )
        )
    ]
    return achados[0] if len(achados) == 1 else ""


def oferta(
    fonte,
    url,
    cidade,
    titulo,
    ano,
    tipo="informado",
    evento="",
    vendedor="",
    descricao="",
):
    m = modelo(titulo)
    if (
        cidade not in CIDADES
        or not m
        or not ano.isdigit()
        or not 1900 <= int(ano) < 2025
    ):
        return
    pessoa = friobom.identidade(normalizar(vendedor or titulo))
    origem = friobom.EMPRESAS.get(pessoa, "outro vendedor" if vendedor else "")
    versao = " ".join(
        re.findall(r"\b(?:[468]x[24]|rob|worker|crm|drc|4p)\b", normalizar(titulo))
    )
    registro = dict(
        zip(
            CAMPOS,
            (fonte, url, cidade, m, ano, tipo, evento, origem, versao),
            strict=True,
        )
    )

    frio = refrigerados.pista(
        fonte,
        url,
        titulo,
        ano,
        cidade,
        "MA",
        descricao,
        fabricacao=tipo == "fabricacao",
        vendedor=vendedor,
    )
    if frio:
        registro["_frio"] = frio
    return registro


def olx(abrir):
    p = abrir(OLX)
    cards = p.select('section.olx-adcard a[href*="/caminhoes/"]:has(h2)')
    conferir(cards)
    for link in cards:
        card = link.find_parent("section")
        cidade = normalizar(
            texto(card.select_one(".olx-adcard__location")).split(",")[0]
        ).upper()
        url = link["href"]
        ano = card.select_one('[aria-label^="Ano "]')
        if (
            cidade not in CIDADES
            or not ano
            or urlsplit(url).hostname != "ma.olx.com.br"
        ):
            yield None
            continue
        ofertas_uf.codigo("olx", url)
        yield oferta("olx", url, cidade, texto(link.h2), texto(ano))


def pop(abrir, cidade):
    base = POP + cidade.lower().replace(" ", "-")
    p = abrir(base)
    conferir("caminhoes em " + cidade.lower() + " ma" in normalizar(texto(p.title)))
    cards = p.select('a[href*="/detalhe/"]:has(h2)')
    total = re.search(r"(\d+) produtos? encontrados", texto(p))
    conferir(total and (cards or int(total[1]) == 0))
    for card in cards:
        ano = re.search(r"\bano (\d{4})\b", normalizar(texto(card.h2)))
        locais = {
            normalizar(texto(x)).upper() for x in card.select("span") if "/" in texto(x)
        }
        if not ano or cidade + " MA" not in locais:
            yield None
            continue
        url = seguro(base, card["href"], r"/[a-z0-9-][a-z0-9/-]*/detalhe/[a-z0-9/-]+")
        yield oferta("popagro", url, cidade, texto(card.h2), ano[1])


def eu(abrir):
    base = compras_vw30.LEILOES["eu_ma"][1]
    for card in compras_vw30.cartoes("eu_ma", abrir):
        url = seguro(base, card["href"], r"/lote/\d+-[a-z0-9-]+")
        locais = [texto(t) for t in card.select("span") if " / MA" in texto(t)]
        local = (
            re.fullmatch(r"(.+) / MA · (\d{4})(/\d{4})?", locais[0])
            if len(locais) == 1
            else None
        )
        if not local:
            yield None
            continue
        yield oferta(
            "eu_leilao",
            url,
            normalizar(local[1]).upper(),
            texto(card.h3),
            local[2],
            "fabricacao" if local[3] else "informado",
        )


def lote(url, p):
    campos = [
        texto(t)
        for t in p.select(
            '[class*="informacoes-lote-"][class$="__item"],[class*="informacoes-lote-"][class$="__section"]'
        )
    ]
    local = " ".join(
        normalizar(x) for x in campos if x.startswith(("Localização ", "Descrição "))
    )
    cidades = [
        c
        for c in CIDADES
        if re.search(r"\b(?:localizacao|local) " + c.lower() + r" ma\b", local)
    ]
    anos = [r for x in campos if (r := re.fullmatch(r"Ano (\d{4})/(\d{4})", x))]
    if len(cidades) != 1 or len(anos) != 1:
        return
    vendedor = p.select_one('[class$="__vendedor"] strong')
    meta = p.select_one('[class*="cabecalho-leilao-"][class$="__meta"]')
    data = re.search(r"\d{2}/\d{2}/\d{4}", texto(meta)) if meta else None
    evento = datetime.strptime(data[0], "%d/%m/%Y").date().isoformat() if data else ""
    return oferta(
        "leilo",
        url,
        cidades[0],
        texto(p.h1),
        anos[0][1],
        "fabricacao",
        evento,
        texto(vendedor) if vendedor else "",
        " ".join(x for x in campos if x.startswith("Descrição ")),
    )


def leilo(abrir, cidade):
    base = (
        leiloes.LEILO
        + "leilao/maranhao/"
        + cidade.lower().replace(" ", "-")
        + "/pesados/"
    )
    p = abrir(base)
    cards = p.select('a[href^="/lote/"]')
    conferir(cards or "nao temos leiloes disponiveis" in normalizar(texto(p)))
    for card in cards:
        if not modelo(texto(card.h2)):
            yield None
            continue
        url = seguro(base, card["href"], r"/lote/" + leiloes.UUID + "/")
        r = lote(url, abrir(url))
        yield r if r and r["municipio"] == cidade else None


def cruzar(r, quedas):
    pares = [
        q
        for q in quedas
        if (q["municipio"], q["modelo"], str(q["fabricacao"]))
        == (r["municipio"], r["modelo"], r["fabricacao_ou_ano"])
    ]
    versao = set(r["versao"].split())
    compat = [
        q["registro"]
        for q in pares
        if versao.issubset(normalizar(q["registro"]).split())
    ]
    data = r["evento"][:7]
    periodo = (
        "nao_datado"
        if not data
        else "na_janela"
        if INICIO < data <= FIM
        else "fora_da_janela"
    )
    if r["origem"] == "outro vendedor":
        sinal = "outro_vendedor"
    elif r["origem"]:
        sinal = "revisar_mencao"
    elif not compat:
        sinal = "sem_par"
    elif periodo == "fora_da_janela":
        sinal = "fora_da_janela"
    else:
        sinal = (
            "conferir_ano"
            if r["tipo_ano"] != "fabricacao"
            else "coincidencia_municipal"
        )
    return dict(
        r, periodo=periodo, sinal=sinal, registros_compativeis=" | ".join(compat)
    )


def coletar(ler=ler_ficha, *, frios=None):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    fontes = {"olx": olx(abrir), "eu_ma": eu(abrir)}
    for c in CIDADES:
        fontes["pop_" + c] = pop(abrir, c)
        fontes["leilo_" + c] = leilo(abrir, c)
    status = {}
    ofertas = []
    for nome, itens in fontes.items():
        n = 0
        try:
            for item in itens:
                n += 1
                if item:
                    frio = item.pop("_frio", None)
                    if frio and frios is not None:
                        frios.append(frio)
                    ofertas.append(item)
            erro = ""
        except HTTPError as exc:
            erro = f"HTTP {exc.code}"
        except (OSError, ValueError, HTTPException) as exc:
            erro = type(exc).__name__
        status[nome] = {"cartoes": n, "erro": erro}
    return ofertas, status


def historico(pasta, novas, dia, quedas):
    destino = pasta / "ofertas.csv"
    indice = {}
    if destino.exists():
        with destino.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                indice[tuple(r[k] for k in CAMPOS)] = r
    for r in novas:
        chave = tuple(r[k] for k in CAMPOS)
        item = indice.setdefault(chave, dict(r, primeira_observacao=dia))
        item["ultima_observacao"] = max(item.get("ultima_observacao", dia), dia)
    saida = [cruzar(r, quedas) for r in indice.values()]
    if saida:
        rntrc.salvar_csv(destino, saida)
    return saida


def monitorar(dia):
    quedas = atualizar()
    frios = []
    novas, status = coletar(frios=frios)
    rntrc.salvar_csv(
        PASTA / "fontes.csv", [dict(dia=dia, fonte=f, **s) for f, s in status.items()]
    )
    with (rntrc.DADOS / "referencias_friobom.csv").open(encoding="utf-8") as f:
        referencias = list(csv.DictReader(f))
    linhas = historico(PASTA, novas, dia, quedas)
    auditoria = [cruzar(r, quedas) for r in referencias]
    rntrc.salvar_csv(PASTA / "referencias.csv", auditoria)
    return {
        "refrigerados": refrigerados.monitorar(dia, frios),
        "quedas": len(quedas),
        "cartoes": sum(x["cartoes"] for x in status.values()),
        "falhas": [f for f, s in status.items() if s["erro"]],
        "historico": dict(Counter(r["sinal"] for r in linhas)),
        "referencias": dict(Counter(r["sinal"] for r in auditoria)),
    }


if __name__ == "__main__":
    print(monitorar(datetime.now(FUSO).date().isoformat()))
