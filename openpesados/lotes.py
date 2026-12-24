"""Mapa de compras públicas divulgadas e triagem diária de fontes nacionais."""

import csv
import hashlib
import io
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from . import aplicacoes, friobom, redes
from .descricoes import conferir
from .fontes_axor import texto
from .uso import normalizar

CADASTRO = Path(__file__).resolve().parents[1] / "dados" / "compras_frotas.csv"
REGIONAL = CADASTRO.with_name("monitor_regional.csv")
PRIORIDADES = CADASTRO.with_name("prioridades_regionais.csv")
FROTA_POLOS = CADASTRO.with_name("frota_polos.csv")
CANAIS_POLOS = CADASTRO.with_name("canais_polos.csv")
SELETORES_POLOS = {
    "reche_polos": 'a[href*="/estoque/"]',
    "caetite": "article",
    "comber": "body",
    "transpanorama": ".js-item-product",
    "vale_noticias": 'a[href*="/pt/w/"]',
    "gc_biomassa": "#seminovos h4",
}
INSTITUCIONAIS = {
    "reche_polos": (
        "Reche Gestão de Frotas",
        "https://recheseminovos.com.br/estoque?categoria=caminhao",
        "seminovos em manaus",
    ),
    "caetite": (
        "Município de Caetité",
        "https://caetite.ba.gov.br/",
        "prefeitura de caetite",
    ),
    "comber": (
        "Comber Seminovos",
        "https://comber.com.br/seminovos/",
        "comber seminovos",
    ),
    "transpanorama": (
        "Transpanorama",
        "https://www.transpanoramaseminovos.com.br/caminhoes/",
        "transpanorama seminovos",
    ),
    "vale_noticias": (
        "Vale S.A.",
        "https://www.vale.com/pt/a-vale-agora",
        "a vale agora",
    ),
    "vamos_parauapebas": (
        "Vamos Seminovos",
        "https://vamos.com.br/caminhoes-usados/parauapebas-pa",
        "vamos seminovos",
    ),
    "gc_biomassa": (
        "GC Transportes",
        "https://www.gcbiomassa.com.br/",
        "gc transportes",
    ),
    "xinguara": (
        "Município de Xinguara",
        "https://xinguara.pa.gov.br/",
        "prefeitura municipal de xinguara",
    ),
    "capim_grosso": (
        "Município de Capim Grosso",
        "https://capimgrosso.ba.gov.br/noticias/",
        "prefeitura municipal de capim grosso",
    ),
    "costa_rica": (
        "Município de Costa Rica",
        "https://www.costarica.ms.gov.br/portal/editais/1",
        "prefeitura de costa rica",
    ),
    "inova_locacoes": (
        "Inova Locações",
        "https://inovatintas.com.br/",
        "inova locacoes",
    ),
    "amaggi": ("AMAGGI", "https://www.amaggi.com.br/leiloes/", "leiloes amaggi"),
    "rodojunior": (
        "Rodojunior Transportes",
        "https://www.rodojunior.com.br/seminovos/",
        "rodojunior transportes",
    ),
    "jose_alves": (
        "Grupo José Alves",
        "https://www.grupojosealves.com/",
        "grupo jose alves",
    ),
    "cerradinho": (
        "Usina Cerradinho",
        "https://www.cerradinhobio.com.br/",
        "cerradinho",
    ),
    "aracati": (
        "Município do Aracati",
        "https://aracati.ce.gov.br/licitacao.php",
        "prefeitura do aracati",
    ),
    "enops": ("Enops Engenharia", "https://enops.com.br/", "enops engenharia"),
    "estre": ("Estre Ambiental", "https://www.estre.com.br/", "sobre a estre"),
    "goinfra": ("GOINFRA", "https://goias.gov.br/goinfra/", "goinfra"),
    "bom_transportes": (
        "BOM Transportes e Logística",
        "https://bomtransportes.com.br/",
        "bom transportes e logistica",
    ),
    "gees": ("GEES S/A", "https://geessa.com/", "gees s a"),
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
    "gutemberg": (
        "https://www.gutembergaraujoleiloes.com.br/lotes/veiculo",
        ".lote",
        "gutemberg araujo leiloes",
    ),
    "judiciais_caminhoes": (
        "https://www.leiloesjudiciais.com.br/veiculos/caminhoes",
        "a.card-lote-leilao",
        "leilao de caminhoes",
    ),
    "casa_ms": (
        "https://www.casadeleiloes.com.br/",
        ".box-leilao-home",
        "casa de leiloes",
    ),
    "lance_leiloes": (
        "https://www.lanceleiloes.com.br/lotes/veiculo",
        ".lote",
        "lance leiloes",
    ),
    "rodomano": (
        "https://www.rodomano.com.br/15/Satisfacao.aspx",
        ".box-destaque",
        "satisfacao rodomano",
    ),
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
    "Medeiros Distribuidora": ("distribuidora medeiros", "medeiros frios e congelados"),
    "G Lacerda & Cia Ltda": ("g lacerda e cia ltda",),
    "Rodar Rodoviário Arfrio": ("rodar arfrio", "rodoviario arfrio"),
    "A&B Alimentos e Bebidas": ("a e b alimentos e bebidas",),
    "Petronac Combustíveis": ("petronac", "tdc distribuidora de combustiveis"),
    "Grupo Rio Branco": ("rio branco energias",),
    "Transbahia Transportes": ("transbahia",),
    "Friobom Distribuidora": ("friobom", "friobom transportes"),
    "Grupo Mônaco": ("monaco locacoes", "monaco diesel", "monaco caminhoes"),
    "Transoeste Logística": ("transoeste",),
    "LM Seminovos": ("lm mobilidade", "lm frotas"),
    "Município de Xinguara": (
        "prefeitura de xinguara",
        "prefeitura municipal de xinguara",
    ),
    "Município de Capim Grosso": (
        "prefeitura de capim grosso",
        "prefeitura municipal de capim grosso",
    ),
    "Município de Costa Rica": ("prefeitura de costa rica",),
    "Município do Aracati": ("prefeitura do aracati", "municipio de aracati"),
    "Rodojunior Transportes": ("rodojunior", "rodo junior transportes"),
    "GEES S/A": ("risa s a", "risa sa", "gees sa", "gees agro"),
    "Grupo José Alves": ("refrescos bandeirantes",),
    "Usina Cerradinho": ("cerradinhobio", "cerradinho bio", "cerradinho hibrido"),
    "Usina Vale do Verdão": ("vale do verdao s a", "agromen vale do verdao", "agromen"),
    "Vale S.A.": ("vale sa", "mineradora vale", "vale base metals"),
    "Reche Gestão de Frotas": ("reche frotas", "reche seminovos"),
    "Top Transportes": ("top transportes eireli",),
    "Município de Caetité": (
        "prefeitura de caetite",
        "prefeitura municipal de caetite",
    ),
    "Comber Seminovos": ("grupo comber", "comber transportes"),
    "Vamos Seminovos": ("grupo vamos", "vamos locacao"),
    "Enops Engenharia": ("enops",),
    "GOINFRA": ("agencia goiana de infraestrutura e transportes",),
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


@lru_cache(maxsize=1)
def regionais():
    with REGIONAL.open(encoding="utf-8") as arq:
        return tuple(csv.DictReader(arq))


@lru_cache(maxsize=1)
def polos():
    with CANAIS_POLOS.open(encoding="utf-8") as arq:
        return tuple(csv.DictReader(arq))


@lru_cache(maxsize=1)
def alvos():
    return frozenset(r["modelo"] for r in regionais())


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
            if modelo == redes.VW_30:
                padrao = rf"(?:{padrao}|vw truck (?:e )?bus 30 ?320)"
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
    nomes = sorted({r["organizacao"] for r in registros() + regionais() + polos()})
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


def avisos(fonte, p, s):
    """Ignorar menus permanentes, mensagens de estoque vazio e prazos vencidos."""
    if fonte == "amaggi":
        hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
        for a in p.select("a[href]"):
            titulo = normalizar(texto(a))
            if not re.match(r"(?:leilao|balcao) de vendas\b", titulo):
                continue
            prazo = re.search(r"\bate (\d{2} \d{2} \d{4})\b", titulo)
            if prazo and datetime.strptime(prazo[1], "%d %m %Y").date() < hoje:
                continue
            yield titulo + " " + urlsplit(a["href"]).path
    elif fonte == "rodojunior":
        conferir("direto da nossa frota" in s)
        if "nenhum veiculo a venda" not in s:
            for modelo, padrao in padroes().items():
                if padrao.search(s):
                    yield modelo
    else:
        seletor = ".ed_edital" if fonte == "costa_rica" else ".card__article"
        editais = p.select(seletor)
        conferir(editais)
        for edital in editais:
            resumo = normalizar(texto(edital))
            if ALIENACAO.search(resumo) and re.search(
                r"\b(?:inserviveis|veiculos?|frota|caminhoes|caminhao|maquinas)\b",
                resumo,
            ):
                yield resumo


def sinais_polos(fonte, p):
    """Uma ficha por vez. Conservar só chave, rótulo e página de consulta."""
    blocos = p.select(SELETORES_POLOS[fonte])
    conferir(blocos)
    alvo = next(r["modelo_procurado"] for r in polos() if r["canal_direto"] == fonte)
    for bloco in blocos:
        s = normalizar(texto(bloco))
        if fonte in {"caetite", "vale_noticias"}:
            if ALIENACAO.search(s) and (VEICULO.search(s) or "maquinas" in s):
                yield chave(s), "Revisar publicação", "possivel_desmobilizacao"
            continue
        if fonte == "transpanorama":
            indisponivel = bloco.select_one(".js-stock-label")
            if (
                indisponivel
                and "display:none" not in indisponivel.get("style", "").replace(" ", "")
                and "hidden" not in indisponivel.get("class", ())
            ) and "esgotado" in normalizar(texto(indisponivel)):
                continue
            s = normalizar(texto(bloco.select_one(".js-item-name")))
        if re.search(r"\b(vendido|indisponivel|reservado)\b", s):
            continue
        if not padroes()[alvo].search(s):
            continue
        if alvo.endswith("3344S") and not re.search(r"\baxor ?33 ?44 ?s\b", s):
            continue
        # Uma mudança no preço ou na quilometragem não cria uma nova unidade.
        link = bloco if bloco.name == "a" else bloco.select_one("a[href]")
        identificador = urlsplit(link["href"]).path if link and fonte != "comber" else s
        yield chave(identificador), alvo, "possivel_desmobilizacao"


def pagina_empresa(fonte, p):
    _, base, identidade = INSTITUCIONAIS[fonte]
    s = normalizar(texto(p))
    conferir(identidade in s and len(s) > 200 and p.select_one("a[href]"))
    if fonte in SELETORES_POLOS:
        yield from sinais_polos(fonte, p)
        return
    if fonte in {"amaggi", "rodojunior", "costa_rica", "aracati"}:
        for aviso in avisos(fonte, p, s):
            rotulo = aviso if aviso in padroes() else "Revisar página"
            yield chave(aviso), rotulo, "possivel_desmobilizacao"
        return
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


def vw30320(s):
    return padroes()[redes.VW_30].search(s) and not re.search(
        r"\b(?:(?:26|31) ?320|30 ?280|30 ?330)\b", s
    )


def publicacoes(fonte, p):
    """Analisar por notícia ou lote, sem juntar trechos de vendedores diferentes."""
    _, seletor, identidade = PUBLICACOES[fonte]
    blocos = p.select(seletor)
    conferir(blocos and identidade in normalizar(texto(p)))
    feed = seletor in ("entry", "item")
    leilao = not feed and fonte != "rodomano"
    for bloco in blocos:
        pagina = artigo(fonte, bloco) if feed else PUBLICACOES[fonte][0]
        if not feed:
            s = normalizar(texto(bloco))
            identificador = chave(s)
            if fonte in {"judiciais_caminhoes", "gutemberg", "casa_ms"}:
                link = bloco if bloco.name == "a" else bloco.select_one("a[href]")
                if not link and fonte == "casa_ms":
                    link = bloco.find_parent("a", href=True)
                if link:
                    identificador = chave(urlsplit(link["href"]).path)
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
        nomes = [
            nome
            for nome, ex in empresas().items()
            if nome != friobom.EMPRESAS["d"] and ex.search(s)
        ]
        # Não vincular o modelo da manchete a empresas em chamadas relacionadas.
        trecho = normalizar(texto(titulo)) if feed else s
        if friobom.identidade(trecho) and (
            not nomes or (feed and nomes == ["Grupo Mônaco"])
        ):
            item = friobom.sinal(trecho, identificador, padroes(), leilao=leilao)
            if item:
                yield *item, pagina
                continue
        if friobom.identidade(trecho) and nomes:
            # Preservar a versão sem atribuição se houver duas empresas no lote.
            nomes = []
        if fonte == "rodomano":
            # Só identificar pessoas jurídicas já cadastradas. Nunca copiar depoimentos.
            if len(nomes) == 1:
                for modelo in modelos:
                    yield (
                        "e-"
                        + chave(nomes[0])
                        + "-"
                        + identificador
                        + "-"
                        + chave(modelo),
                        modelo,
                        "outro",
                        pagina,
                    )
            continue
        # Um único nome e uma única versão. Em feeds, exigir ambos no título
        # para não atribuir ao comprador outra notícia sugerida no resumo.
        associar = (
            modelos == [redes.VW_30]
            and len(nomes) == 1
            and vw30320(s)
            and any(
                r["organizacao"] == nomes[0] and r["modelo"] == redes.VW_30
                for r in regionais()
            )
        )
        manchete = normalizar(texto(titulo)) if feed else s
        if associar and feed:
            associar = vw30320(manchete) and empresas()[nomes[0]].search(manchete)
        if leilao or ALIENACAO.search(s):
            if associar and (leilao or ALIENACAO.search(manchete)):
                yield (
                    "v-" + chave(nomes[0]) + "-" + identificador,
                    redes.VW_30,
                    "outro",
                    pagina,
                )
                continue
            for empresa in nomes:
                yield (
                    chave(empresa) + "-" + identificador,
                    empresa,
                    "possivel_desmobilizacao",
                    pagina,
                )
            if leilao and not nomes:
                for modelo in modelos:
                    if modelo in alvos():
                        yield (
                            "l-" + identificador + "-" + chave(modelo),
                            modelo,
                            "outro",
                            pagina,
                        )
        if not leilao and COMPRA.search(s):
            if associar and COMPRA.search(manchete):
                yield (
                    "n-" + chave(nomes[0]) + "-" + identificador,
                    redes.VW_30,
                    "outro",
                    pagina,
                )
                continue
            for modelo in modelos:
                yield (
                    "p-" + identificador + "-" + chave(modelo),
                    modelo,
                    "outro",
                    pagina,
                )
