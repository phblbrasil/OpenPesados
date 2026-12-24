"""Triagem de três versões VW. Conservar evidências de oferta sem atribuir propriedade."""

import csv
import io
import re
from collections import Counter
from datetime import date
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

from . import friobom, monaco, ofertas_uf, rntrc
from .descricoes import ler_ficha
from .fontes_axor import texto
from .redes import conferir
from .saidas_friobom import CIDADES, PASTA
from .uso import normalizar

ALVOS = ("24.260", "17.190", "24.280")
BUSCA = "https://www.buscaacelerada.com.br/caminhao/vw-"
VANLEX = "https://www.vanlexcaminhoes.com.br/15/Estoque.aspx"
ML = "https://caminhao.mercadolivre.com.br/MLB-6071134718-vw-24280-2021-bau-refrigerado-frigorifico-6x2-n-atego-24260-_JM"
VERSAO = re.compile(r"\b(24 ?260|17 ?190|24 ?280)\b")
PAR = re.compile(r"(?<!\d)((?:20)?2[0-9])\s*/\s*((?:20)?2[0-9])(?!\d)")
FRIO = re.compile(
    r"\b(?:bau ?(?:refrigerad[oa]|frigorifico|frio)|(?:refrigerad[oa]|frigorifico) bau|camara fria)\b"
)
EQUIP = re.compile(
    r"\b(?:ther?mo ?king|termo ?king|carrier|frigoking|refrigerad[oa]|frigorifico|isotermic[oa])\b"
)
CAMPOS = (
    "fonte",
    "url",
    "modelo",
    "uf",
    "municipio",
    "ano_anuncio",
    "ano_evidencia",
    "carroceria",
    "mencao",
    "prioridade",
    "km",
    "preco_brl",
)
ERROS = (OSError, ValueError, HTTPException, KeyError, TypeError, AttributeError)


def versao(titulo):
    s = normalizar(titulo)
    if not re.search(r"\b(?:vw|volks|volkswagen|constellation)\b", s) or re.search(
        r"\b(?:onibus|sucata|pecas|eod)\b", s
    ):
        return ""
    codigos = {x.replace(" ", "") for x in VERSAO.findall(s)}
    return next((m for m in ALVOS if {m.replace(".", "")} == codigos), "")


def ano_evidencia(titulo, descricao, ano, fabricacao=False):
    # Evitar usar o ano do equipamento, do baú ou de outro item do estoque.
    pares = set()
    for trecho in (titulo, descricao.splitlines()[0] if descricao else ""):
        for p in PAR.finditer(trecho):
            antes = normalizar(trecho[: p.start()])
            if re.search(
                r"\b(?:motor|equipamento|bau|carroceria|implemento) (?:ano )?$",
                antes + " ",
            ):
                continue
            if trecho != titulo and not VERSAO.search(antes):
                continue
            a, b = (2000 + int(n) % 100 for n in p.groups())
            if b in (a, a + 1):
                pares.add(a)
    for trecho in (titulo, descricao):
        if re.search(
            r"\b(?:caminhao|veiculo) (?:com )?(?:ano de )?fabricacao (?:em )?2021\b|\b(?:caminhao|veiculo) fabricado em 2021\b",
            normalizar(trecho),
        ):
            pares.add(2021)
    if fabricacao:
        pares.add(int(ano))
    if len(pares) > 1:
        return "conflito"
    if pares:
        return "fabricacao_declarada" if pares == {2021} else "outro_ano"
    return "ano_informado" if ano == "2021" else "indeterminado"


def pista(
    fonte, url, titulo, ano, cidade, uf, descricao="", *, fabricacao=False, vendedor=""
):
    m = versao(titulo)
    if not m or ano not in ("2021", "2022"):
        return
    s = normalizar(titulo + " " + descricao)
    if re.search(
        r"\b(?:sem (?:bau|refrigeracao)|nao refrigerado|bau seco|somente chassi|no chassi|bau vendido separadamente)\b",
        s,
    ):
        return
    if FRIO.search(s):
        carroceria = "bau_refrigerado"
    elif EQUIP.search(s):
        carroceria = "conferir_refrigeracao"
    else:
        return
    ano_tipo = ano_evidencia(titulo, descricao, ano, fabricacao)
    if ano_tipo == "indeterminado":
        return
    empresa = normalizar(vendedor + " " + s)
    citada = friobom.EMPRESAS.get(friobom.identidade(empresa), "")
    if re.search(r"\b(?:grupo monaco|monaco diesel|monaco seminovos)\b", empresa):
        citada = (citada + " / " if citada else "") + "Mônaco"
    municipio = normalizar(cidade).upper()
    if ano_tipo == "outro_ano":
        prioridade = "excluir_ano"
    elif ano_tipo == "conflito":
        prioridade = "revisar_ano"
    elif citada:
        prioridade = "revisar_mencao"
    elif uf == "MA" and municipio in CIDADES:
        prioridade = "revisar_municipio"
    elif uf == "MA":
        prioridade = "revisar_estado"
    else:
        prioridade = "referencia_nacional"
    return dict(
        zip(
            CAMPOS,
            (
                fonte,
                url,
                m,
                uf,
                municipio,
                ano,
                ano_tipo,
                carroceria,
                citada,
                prioridade,
                "",
                "",
            ),
            strict=True,
        )
    )


def valores(r, card, km):
    if r:
        preco = re.search(r"R\$ ([\d.]+)", texto(card))
        if km:
            r["km"] = km.replace(".", "")
        if preco:
            r["preco_brl"] = preco[1].replace(".", "")
    return r


def duplicatas(ofertas):
    """Sinal de revisão entre canais. Nunca unificar veículos por quilometragem."""

    def chave(r):
        return tuple(r[k] for k in ("modelo", "uf", "municipio", "km", "preco_brl"))

    excluidos = {chave(r) for r in ofertas if r["prioridade"] == "excluir_ano"}
    for r in ofertas:
        if (
            r["ano_evidencia"] == "ano_informado"
            and r["km"].isdigit()
            and int(r["km"]) > 0
            and r["preco_brl"]
            and chave(r) in excluidos
        ):
            r["prioridade"] = "revisar_possivel_duplicata"


def olx(abrir, consulta):
    p = abrir(ofertas_uf.OLX + consulta)
    links = p.select('section.olx-adcard a[href*="/caminhoes/"]:has(h2)')
    conferir(links or "nenhum resultado" in normalizar(texto(p)))
    for a in links:
        card = a.find_parent("section")
        t = texto(a.h2)
        ano = card.select_one('[aria-label^="Ano "]')
        if not ano or not versao(t):
            yield None
            continue
        url = a["href"]
        ofertas_uf.codigo("olx", url)
        cidade = texto(card.select_one(".olx-adcard__location")).split(",")[0]
        r = pista("olx", url, t, texto(ano), cidade, urlsplit(url).hostname[:2].upper())
        km = re.search(r"\b([\d.]+) km\b", texto(card))
        yield valores(r, card, km[1] if km else "")


def busca(abrir, m):
    url = BUSCA + m.replace(".", "_")
    p = abrir(url)
    cards = p.select('a[href^="/anuncio/caminhao/"]')
    conferir(cards)
    for a in cards:
        conferir(re.fullmatch(r"/anuncio/caminhao/[a-z0-9_-]+-\d+", a["href"]))
        c, uf = texto(a.select_one(".location")).rsplit("/", 1)
        yield pista(
            "busca_acelerada",
            urljoin(url, a["href"]),
            texto(a.h2),
            texto(a.select_one(".date")),
            c,
            uf,
        )


def vanlex(abrir):
    cards = abrir(VANLEX).select('a[href^="DetalhesVeiculo"]')
    conferir(cards)
    for a in cards:
        codigo = re.fullmatch(r"DetalhesVeiculo\.aspx\?&?veiculo=(\d+)", a["href"])
        conferir(codigo)
        par = PAR.search(texto(a))
        if not par or not versao(texto(a)):
            yield None
            continue
        url = urljoin(VANLEX, "DetalhesVeiculo.aspx?veiculo=" + codigo[1])
        r = pista("vanlex", url, texto(a), par[2], "São Bernardo do Campo", "SP")
        km = next((texto(t) for t in a.select("strong") if texto(t).isdigit()), "")
        yield valores(r, a, km)


MAQUINALISTA = "https://www.maquinalista.com/caminhoes/volkswagen/"


def paginas(total, dia):
    # A primeira página é diária. Percorrer também até três páginas antigas por dia.
    yield 1
    if total > 1:
        inicio = 3 * (date.fromisoformat(dia) - date(2026, 12, 24)).days
        for n in range(min(3, total - 1)):
            yield 2 + (inicio + n) % (total - 1)


def maquinas(abrir, dia, *, todo=False, visuais=None):
    primeira = abrir(MAQUINALISTA)
    ultima = next(
        (
            t
            for t in primeira.select('a[href*="?page="]')
            if "ultima pagina" in normalizar(texto(t))
        ),
        None,
    )
    total = int(ultima["href"].split("?page=")[1]) if ultima else 1
    conferir(1 <= total <= 200)
    vistos = set()
    for n in range(1, total + 1) if todo else paginas(total, dia):
        p = primeira if n == 1 else abrir(MAQUINALISTA + "?page=" + str(n))
        cards = p.select('a[href^="/anuncio/"]:has(h2)')
        conferir(cards)
        for a in cards:
            ano = re.search(r"• (202[12])$", texto(a.p))
            titulo = texto(a.h2)
            if not ano or not versao(titulo):
                yield None
                continue
            rota = urlsplit(a["href"]).path
            conferir(re.fullmatch(r"/anuncio/[a-z0-9㎥-]+-\d+/", rota))
            url = urljoin(MAQUINALISTA, rota)
            if url in vistos:
                continue
            vistos.add(url)
            cidade, uf = texto(a.span).rsplit(" - ", 1)
            ficha = abrir(quote(url, safe=":/"))
            conferir(
                ficha.select_one("link[rel=canonical][href]")["href"]
                in (url, quote(url, safe=":/"))
                and versao(texto(ficha.h1)) == versao(titulo)
            )
            desc = {
                texto(t)
                for t in ficha.select("div.col-md-9")
                if texto(t).startswith("DESCRIÇÃO")
            }
            conferir(len(desc) == 1)
            descricao = desc.pop()
            evidencia = ano_evidencia(titulo, descricao, ano[1])
            if visuais is not None and evidencia in (
                "fabricacao_declarada",
                "ano_informado",
            ):
                # Inclui ofertas sem indicação textual de baú. A rotina de visão valida o endereço da foto.
                capa = ficha.select_one('img[src*="machinery-images"]')
                visuais.append(
                    {
                        "dia": dia,
                        "fonte": "maquinalista",
                        "url": url,
                        "modelo": versao(titulo),
                        "ano_evidencia": evidencia,
                        "foto": urljoin(url, capa["src"]) if capa else "",
                    }
                )
            yield pista("maquinalista", url, titulo, ano[1], cidade, uf, descricao)


def mercadolivre(abrir):
    _, obj, _, desc = ofertas_uf.anuncio("mercadolivre", ML, abrir(ML))
    # O sufixo comparativo do título cita outro código. O início da descrição identifica o veículo.
    nome = obj["name"].split(" Ñ ")[0]
    conferir(versao(nome) and versao(nome) == versao(desc[:40]))
    par = PAR.search(desc[:40])
    conferir(par)
    yield pista("mercadolivre", ML, nome, par[2], "", "", desc)


def gravar(arquivo, colunas, linhas):
    buf = io.StringIO()
    w = csv.DictWriter(buf, colunas, lineterminator="\n")
    w.writeheader()
    w.writerows(linhas)
    rntrc.gravar(arquivo, buf.getvalue())


def historico(arquivo, campos, novas, dia):
    indice = {}
    if arquivo.exists():
        with arquivo.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                indice[tuple(r[k] for k in campos)] = r
    for r in novas:
        item = indice.setdefault(
            tuple(r[k] for k in campos), dict(r, primeira_observacao=dia)
        )
        item["ultima_observacao"] = max(dia, item.get("ultima_observacao", dia))
    gravar(
        arquivo, (*campos, "primeira_observacao", "ultima_observacao"), indice.values()
    )


def monitorar(dia, locais=(), ler=ler_ficha, pasta=PASTA):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    visuais = []
    fontes = {f"olx_{q}": olx(abrir, q) for m in ALVOS for q in (m.replace(".", ""), m)}
    fontes.update({f"busca_{m}": busca(abrir, m) for m in ALVOS})
    fontes.update(
        vanlex=vanlex(abrir),
        mercadolivre=mercadolivre(abrir),
        maquinalista=maquinas(abrir, dia, visuais=visuais),
    )
    fontes.update(monaco.fontes(ler, abrir))
    status = []
    ofertas = {r["url"]: r for r in locais}
    rede = {}
    for f, itens in fontes.items():
        n = 0
        try:
            for r in itens:
                n += 1
                if f.startswith("monaco_"):
                    url, sinal = r
                    if sinal:
                        rede[url, sinal] = {"url": url, "sinal": sinal}
                elif r:
                    ofertas[r["url"]] = r
            erro = ""
        except ERROS as exc:
            erro = (
                f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__
            )
        status.append({"dia": dia, "fonte": f, "itens": n, "erro": erro})
    gravar(
        pasta / "fila_visual.csv",
        ("dia", "fonte", "url", "modelo", "ano_evidencia", "foto"),
        visuais,
    )
    duplicatas(ofertas.values())
    historico(pasta / "refrigerados.csv", CAMPOS, ofertas.values(), dia)
    historico(pasta / "monaco.csv", ("url", "sinal"), rede.values(), dia)
    rntrc.salvar_csv(pasta / "fontes_refrigerados.csv", status)
    return {
        "ofertas": dict(Counter(r["prioridade"] for r in ofertas.values())),
        "monaco": dict(Counter(r["sinal"] for r in rede.values())),
        "falhas": [r["fonte"] for r in status if r["erro"]],
    }
