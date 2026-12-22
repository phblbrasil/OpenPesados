"""Mapa de compras públicas divulgadas e triagem diária de fontes nacionais."""

import csv
import hashlib
import io
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import aplicacoes
from .descricoes import conferir
from .fontes_axor import texto
from .uso import normalizar

CADASTRO = Path(__file__).resolve().parents[1] / "dados" / "compras_frotas.csv"
INSTITUCIONAIS = {
    "nutrymax": (
        "Nutrymax Alimentos",
        "https://www.nutrymaxalimentos.com/",
        "nutrymax alimentos",
    ),
    "constroeste": ("Constroeste", "https://constroeste.com.br/", "constroeste"),
    "buzin": (
        "Buzin Transportes",
        "https://buzintransportes.com.br/",
        "buzin transportes",
    ),
    "dhl": (
        "DHL Supply Chain",
        "https://www.dhl.com/br-pt/home/imprensa.html",
        "dhl brasil",
    ),
    "braspress": ("Braspress", "https://www.braspress.com/noticias/", "braspress"),
    "potencial": (
        "Grupo Potencial",
        "https://www.potencial.net.br/nossos-negocios/bwt-transporte/",
        "grupo potencial",
    ),
    "colares": (
        "Colares Linhares",
        "https://www.clinhares.com.br/",
        "colares linhares",
    ),
    "multilixo": (
        "Grupo Multilixo",
        "https://www.grupomultilixo.com.br/midia",
        "multilixo",
    ),
    "cbmsc": (
        "Corpo de Bombeiros Militar de Santa Catarina",
        "https://www.cbm.sc.gov.br/index.php/area-noticias-geral",
        "cbmsc",
    ),
    "midr": (
        "MIDR",
        "https://www.gov.br/mdr/pt-br/acesso-a-informacao/licitacoes-e-contratos",
        "desenvolvimento regional",
    ),
    "tbforte": (
        "TBForte",
        "https://www.tecban.com.br/solucoes/transporte-numerario",
        "tbforte",
    ),
    "ecoosasco": (
        "EcoOsasco / Marquise Ambiental",
        "https://www.marquiseambiental.com.br/noticias_/",
        "marquise ambiental",
    ),
    "reiter": (
        "Reiter Log",
        "https://www.reiterlog.com/portaln/reiter-log/",
        "reiter log",
    ),
    "ajs": ("AJS Transportes", "https://ajstur.com.br/", "ajs transportes"),
    "letsara": ("Letsara", "https://letsara.com/seminovos/", "letsara"),
    "cincatarina": ("CINCATARINA", "https://www.cincatarina.sc.gov.br/", "cincatarina"),
}
PUBLICACOES = {
    "je_leiloes": ("https://www.jeleiloes.com.br/", ".leilao-item-ajax", "je leiloes"),
    "mega_leiloes": (
        "https://www.megaleiloes.com.br/veiculos/caminhoes",
        ".cards .card",
        "leilao de caminhoes",
    ),
    "transporta_brasil": (
        "https://www.transportabrasil.com.br/feed/",
        "item",
        "transporta brasil",
    ),
    "blog_caminhoneiro": (
        "https://blogdocaminhoneiro.com/feed/",
        "item",
        "blog do caminhoneiro",
    ),
    "caminhoes_carretas": (
        "https://feeds.feedburner.com/CaminhoesCarretas",
        "entry",
        "caminhoes e carretas",
    ),
}
NACIONAL = "Busca nacional"

# Nomes completos e variações comerciais. Uma menção só abre revisão.
ALIAS = {
    "Nutrymax Alimentos": ("nutrymax", "nutry max alimentos"),
    "Grupo Kothe": (
        "kothe transportes",
        "kothe transporte",
        "k log caminhoes",
        "4k caminhoes",
    ),
    "Transportes Botuverá": ("seminovos botuvera", "grupo botuvera"),
    "GTS Transportes": ("gts transportes e locacao",),
    "Grupo Potencial": ("bwt transporte",),
    "DHL Supply Chain": ("dhl supply chain brasil",),
    "AJS Transportes": ("ajs tur turismo",),
    "Hungaro Transportes": ("seminovos hungaro", "hu transporte rodoviario"),
    "Reiter Log": ("reiterlog",),
    "EcoOsasco / Marquise Ambiental": ("ecoosasco", "marquise ambiental"),
    "Corpo de Bombeiros Militar de Santa Catarina": (
        "cbmsc",
        "corpo de bombeiros de santa catarina",
    ),
    "MIDR": ("ministerio da integracao e do desenvolvimento regional",),
    "TBForte": ("tb forte",),
}
ALIENACAO = re.compile(
    r"\b(?:desmobiliza\w*|desfazimento|leilao|leiloes|leiloa\w*|"
    r"(?:venda|alienacao|renovacao|liquidacao) (?:de |da |dos |de seus )?(?:sua )?"
    r"(?:frota|caminhoes|veiculos|bens|ativos)|(?:veiculos|caminhoes) (?:a venda|usados|seminovos))\b"
)
COMPRA = re.compile(
    r"\b(?:compra|comprou|adquire|adquiriu|aquisicao|encomenda|encomendou|entregou|recebeu|recebe|entrega|vende|vendeu|renova|amplia)\b"
)
VEICULO = re.compile(
    r"\b(?:caminh(?:ao|oes)|cavalo[s]? mecanico[s]?|semirreboques?|carretas?|frota|veiculos? pesados?)\b"
)


@lru_cache(maxsize=1)
def registros():
    with CADASTRO.open(encoding="utf-8") as arq:
        return tuple(csv.DictReader(arq))


def mapa():
    """Uma linha por modelo, sem replicar o volume de contratos mistos."""
    saida = io.StringIO()
    w = csv.writer(saida, lineterminator="\n")
    w.writerow(
        (
            "modelo",
            "unidades_2025",
            "unidades_2026",
            "total_mapeado",
            "compradores",
            "outros_vinculos",
            "situacao",
        )
    )
    for modelo in aplicacoes.modelos():
        linhas = [r for r in registros() if r["modelo"] == modelo]
        compras = [r for r in linhas if r["tipo"] in ("empresa", "publico")]
        totais = [
            sum(int(r["unidades"]) for r in compras if r["ano_referencia"] == ano)
            for ano in ("2025", "2026")
        ]
        nomes = sorted({r["organizacao"] for r in compras})
        outros = [
            f"{r['organizacao']} ({r['tipo']})" for r in linhas if r not in compras
        ]
        w.writerow(
            (
                modelo,
                *[n or None for n in totais],
                sum(totais) or None,
                " | ".join(nomes),
                " | ".join(outros),
                "lote quantificado" if compras else "sem lote quantificado",
            )
        )
    return saida.getvalue()


@lru_cache(maxsize=1)
def padroes():
    """Grafias de imprensa. Jamais inferir a potência a partir da família."""
    expressoes = {}
    for modelo in aplicacoes.modelos():
        marca, nome = modelo.split("/")
        versao = normalizar(nome)
        if marca == "VW TRUCK E BUS":
            codigo = re.search(r"(\d{1,2}) (\d{3})", versao)
            familia = (
                "meteor"
                if "meteor" in versao
                else "delivery"
                if codigo[1] in ("9", "11")
                else "constellation"
            )
            padrao = rf"(?:{familia}|(?:vw|volkswagen)(?: {familia})?) {codigo[1]} ?{codigo[2]}"
        elif marca == "SCANIA":
            codigo = re.search(r"\d+", versao)[0]
            padrao = rf"(?:r ?{codigo}|{codigo} r)"
        else:
            padrao = versao.replace(" ", " ?").replace("s", " ?s?")
            if versao.startswith("axor"):
                padrao = padrao.replace("2545", "25 ?45").replace("3344", "33 ?44")
        expressoes[modelo] = re.compile(rf"\b{padrao}\b")
    return expressoes


@lru_cache(maxsize=1)
def empresas():
    nomes = sorted({r["organizacao"] for r in registros()})
    return {
        nome: re.compile(
            r"\b(?:"
            + "|".join(map(re.escape, (normalizar(nome), *ALIAS.get(nome, ()))))
            + r")\b"
        )
        for nome in nomes
    }


def chave(s):
    return hashlib.blake2s(s.encode(), digest_size=10).hexdigest()


def pagina_empresa(fonte, p):
    _, base, identidade = INSTITUCIONAIS[fonte]
    s = normalizar(texto(p))
    conferir(identidade in s and len(s) > 200 and p.select_one("a[href]"))
    # O destino é apenas um indício. Não seguir URLs externas descobertas.
    for a in p.select("a[href]"):
        rota = urlsplit(a["href"]).path
        if rota.rstrip("/") == urlsplit(base).path.rstrip("/") or a["href"].startswith(
            "#"
        ):
            continue
        titulo = normalizar(texto(a) + " " + rota)
        if ALIENACAO.search(titulo) or re.search(
            r"\b(?:semi ?novos|caminhoes usados)\b", titulo
        ):
            yield chave(titulo), "Revisar página", "possivel_desmobilizacao"
    for m in ALIENACAO.finditer(s):
        if fonte == "letsara" and m[0] == "veiculos seminovos":
            # Texto permanente da página de contato, sem inventário.
            continue
        yield (
            chave(s[max(0, m.start() - 30) : m.end() + 55]),
            "Revisar página",
            "possivel_desmobilizacao",
        )


def artigo(fonte, bloco):
    base = PUBLICACOES[fonte][0]
    link = bloco.select_one("link[rel=alternate],link:not([rel])")
    if link:
        destino = urlsplit(link.get("href") or str(link.next_sibling).strip())
        host = (
            "www.caminhoes-e-carretas.com"
            if fonte == "caminhoes_carretas"
            else urlsplit(base).netloc
        )
        if destino.netloc == host and re.fullmatch(
            r"/20\d\d/\d\d/[a-z0-9-]+(?:/|\.html)", destino.path
        ):
            return "https://" + host + destino.path
    return base


def publicacoes(fonte, p):
    """Analisar por notícia ou lote, sem juntar trechos de vendedores diferentes."""
    _, seletor, identidade = PUBLICACOES[fonte]
    blocos = p.select(seletor)
    conferir(blocos and identidade in normalizar(texto(p)))
    leilao = seletor not in ("entry", "item")
    for bloco in blocos:
        pagina = PUBLICACOES[fonte][0] if leilao else artigo(fonte, bloco)
        if leilao:
            s = normalizar(texto(bloco))
            identificador = chave(s)
        else:
            titulo = bloco.select_one("title")
            conferir(titulo is not None)
            corpo = bloco.select_one("description, content, content\\:encoded")
            resumo = (
                texto(BeautifulSoup(corpo.get_text(), "html.parser")) if corpo else ""
            )
            tags = " ".join(t.get("term", texto(t)) for t in bloco.select("category"))
            s = normalizar(texto(titulo) + " " + resumo + " " + tags)
            identificador = chave(texto(titulo))
        modelos = [m for m, ex in padroes().items() if ex.search(s)]
        if not modelos and not VEICULO.search(s):
            continue
        if leilao or ALIENACAO.search(s):
            for empresa, ex in empresas().items():
                if ex.search(s):
                    yield (
                        chave(empresa) + "-" + identificador,
                        empresa,
                        "possivel_desmobilizacao",
                        pagina,
                    )
        if not leilao and COMPRA.search(s):
            for modelo in modelos:
                yield (
                    "p-" + identificador + "-" + chave(modelo),
                    modelo,
                    "outro",
                    pagina,
                )
