"""Triagem pública de frotistas do VW 30.320. Nenhum sinal comprova uma compra."""

import re
from urllib.parse import urlsplit

from . import friobom, lotes, redes, vw30
from .fontes_axor import texto, valor
from .geografia import ESTADOS
from .redes import conferir
from .uso import normalizar

UFS = ("BA", "PE", "MT", "MA")
PATIOS = {
    "vamos_recife": "recife-pe",
    "vamos_cuiaba": "cuiaba-mt",
    "vamos_primavera": "primavera-do-leste-mt",
}
LEILOES = {
    f"{nome}_{uf.lower()}": (uf, raiz + uf.lower())
    for nome, raiz in (
        ("eu", "https://euleilao.com.br/leiloes/caminhoes/"),
        ("hbx", "https://hbxleiloes.com.br/leiloes-de-caminhoes/"),
    )
    for uf in UFS
}
SETORIAIS = {
    "tmc_friato": (
        "TMC Distribuidora de Alimentos",
        "https://friato.com.br/onde-comprar/ba/mata-de-sao-joao",
    ),
    "aeb_recife": ("A&B Alimentos e Bebidas", "https://aebalimentosebebidas.com.br/"),
    "deolog_pe": ("Deolog Transportes", "https://deologtransportes.com.br/"),
    "rodar_frota": ("Rodar Rodoviário Arfrio", "https://www.rodarlog.com.br/frota"),
    "petronac_pe": ("Petronac Combustíveis", "https://petronac.com.br/"),
    "medeiros_ma": (
        "Medeiros Distribuidora",
        "https://www.medeirosdistribuidora.com.br/",
    ),
}
CANAIS = {
    **{k: (lotes.NACIONAL, url) for k, url in friobom.CANAIS.items()},
    **{k: (lotes.NACIONAL, u) for k, (_, u) in LEILOES.items()},
    **{
        k: ("Vamos Seminovos", vw30.CONSULTAS["vamos"][vw30.PREFIXO + c])
        for k, c in PATIOS.items()
    },
    **SETORIAIS,
    "rio_branco_blog": ("Grupo Rio Branco", "https://gruporiobranco.com/blog/"),
    "rio_branco_frota": (
        "Grupo Rio Branco",
        "https://gruporiobranco.com/logistica-confiavel/",
    ),
    "transoeste_mt": ("Transoeste Logística", "https://transoeste.com.br/"),
    "friobom_ma": ("Friobom Distribuidora", "https://friobomdistribuidora.com.br/"),
    "monaco_rede": ("Grupo Mônaco", "https://www.monacodiesel.com.br/"),
    "masterboi_mapa": ("Masterboi", "https://www.masterboi.com.br/sitemap.xml"),
    "lm_salvador": ("LM Seminovos", "https://lmmobilidade.com.br/lmseminovos/veiculos"),
}
VENDA = re.compile(
    r"\b(?:semi ?novos?|usados?|desmobiliza\w*|leilo\w*|leilao|desfazimento|alienacao|venda direta|venda de (?:ativos|caminhoes|veiculos))\b"
)
SINAL = "possivel_desmobilizacao"
REVISAR = "Revisar página"


def cartoes(fonte, abrir):
    uf, base = LEILOES[fonte]
    hbx = fonte.startswith("hbx_")
    anterior = None
    for pagina in range(1, 9):
        p = abrir(base if pagina == 1 else base + "?pagina=" + str(pagina))
        conferir(texto(p.h1).endswith(" " + ESTADOS[uf]))
        if not hbx:
            m = re.search(r"EU Leilão reúne (\d+) lotes? de caminh(?:ão|ões)", texto(p))
            cards = p.select('a[href^="/lote/"]')
            conferir(m and len(cards) == min(int(m[1]), 24))
            for a in cards:
                conferir(" / " + uf in texto(a))
                yield a
            return
        m = re.search(r"(\d+) lotes? abertos? agora", texto(p))
        conferir(m and anterior in (None, int(m[1])))
        anterior = int(m[1])
        cards = p.select('a.lei-seo-lote[href^="/edital/"]')
        conferir(len(cards) == min(30, anterior - 30 * (pagina - 1)))
        yield from cards
        if anterior <= pagina * 30:
            return
        conferir(p.find("a", href=urlsplit(base).path + "?pagina=" + str(pagina + 1)))
    raise ValueError("Paginação do HBX incompleta")


def leiloes(fonte, abrir):
    """Verificar a empresa e a versão no mesmo cartão. Nunca guardar placa ou título."""
    nomes = {r["organizacao"] for r in lotes.regionais() if r["modelo"] == redes.VW_30}
    for a in cartoes(fonte, abrir):
        s = normalizar(texto(a))
        ident = lotes.chave(a["href"] + " " + s.split(" lance minimo ")[0])
        orgs = [
            n
            for n in nomes
            if n != friobom.EMPRESAS["d"] and lotes.empresas()[n].search(s)
        ]
        if friobom.identidade(s) and orgs:
            # Mais de uma organização no lote. Não selecionar um único vendedor.
            orgs.append(friobom.EMPRESAS["d"])
        if friobom.identidade(s) and not orgs:
            item = friobom.sinal(s, ident, lotes.padroes(), leilao=True)
            if item:
                yield *item, None
            continue
        vw = lotes.vw30320(s)
        if not vw and not orgs:
            continue
        empresa = lotes.chave(orgs[0]) if len(orgs) == 1 else "sem"
        # O HBX repete a URL do edital em vários lotes.
        codigo = empresa + "-" + ident
        yield codigo, redes.VW_30 if vw else REVISAR, SINAL, None


def lm(p):
    cards = p.select("a.item-seminovos[href][data-car-id][data-location]")
    conferir(cards and "LM Seminovos" in texto(p.title))
    for a in cards:
        if a["data-location"] != "BA - Salvador":
            continue
        titulo = " ".join(
            texto(a.select_one("." + k)) for k in ("brand", "name", "version")
        )
        if not vw30.alvo(titulo) or not vw30.integral(titulo):
            continue
        conferir(a["data-car-id"].isdigit() and "BA - Salvador" in texto(a))
        yield lotes.chave(a["data-car-id"]), redes.VW_30, SINAL, valor(texto(a))


def institucional(fonte, p):
    if fonte == "masterboi_mapa":
        links = [texto(x) for x in p.select("url loc")]
        raiz = "https://www.masterboi.com.br/"
        conferir(raiz + "institucional" in links)
        for url in links:
            if url.startswith(raiz):
                yield url, normalizar(url[len(raiz) :])
        return
    if fonte == "rio_branco_blog":
        noticias = p.select('h2 a[href^="https://gruporiobranco.com/"]')
        conferir(noticias and "Grupo Rio Branco" in texto(p.title))
        for a in noticias:
            yield a["href"], normalizar(texto(a))
        return
    if fonte == "tmc_friato":
        # A Friato também divulga outros distribuidores. Só ler o cartão local.
        nome = normalizar(CANAIS[fonte][0])
        cartoes = [
            x
            for x in p.select("article.ocx-contact")
            if x.select_one(".ocx-contact__name")
            and normalizar(texto(x.select_one(".ocx-contact__name"))) == nome
            and "atende mata de sao joao" in normalizar(texto(x))
        ]
        conferir(
            len(cartoes) == 1
            and "friato em mata de sao joao" in normalizar(texto(p.title))
        )
        # Identificador fixo para não usar os contatos do representante.
        yield fonte, normalizar(texto(cartoes[0]))
        return
    identidade = {
        "friobom_ma": "friobom",
        "rio_branco_frota": "grupo rio branco",
        "transoeste_mt": "transoeste logistica",
        "monaco_rede": "monaco diesel",
    }.get(fonte, normalizar(CANAIS[fonte][0]))
    # A Deolog não publica <title>. Validar a apresentação e a filial.
    cabecalho = p.title
    if fonte == "deolog_pe":
        cabecalho = p.select_one("p.hero-subtitle")
        conferir("filial recife pe" in normalizar(texto(p)))
    conferir(
        identidade in normalizar(texto(cabecalho))
        and len(texto(p)) > 300
        and p.select_one("a[href]")
    )
    for a in p.select("a[href]"):
        rota = urlsplit(a["href"]).path
        if (
            fonte == "transoeste_mt"
            and a["href"].rstrip("/") == "https://www.instagram.com/transoeste_vendas"
        ):
            # Destino público do botão. Não ler a rede social.
            yield rota, "venda de caminhoes"
        elif not a["href"].startswith(("#", "tel:", "mailto:")):
            yield rota, normalizar(texto(a) + " " + rota)
    for bloco in p.select("article, h2, h3, p"):
        s = normalizar(texto(bloco))
        if lotes.VEICULO.search(s) or lotes.vw30320(s):
            yield s, s


def sinais(fonte, abrir):
    if fonte in LEILOES:
        yield from leiloes(fonte, abrir)
        return
    p = abrir(CANAIS[fonte][1])
    if fonte == "lm_salvador":
        yield from lm(p)
        return
    for ident, s in institucional(fonte, p):
        if fonte == "friobom_ma":
            if item := friobom.sinal(
                s, lotes.chave(ident), lotes.padroes(), proprio=True
            ):
                yield *item, None
            continue
        # Termos como "usados" e "venda direta" também descrevem alimentos e insumos.
        venda = VENDA.search(s) and (
            fonte not in SETORIAIS
            or lotes.VEICULO.search(s)
            or lotes.vw30320(s)
            or re.search(
                r"\b(?:seminovos?|desmobiliza\w*|leilao|leiloes|veiculos?|ativos)\b", s
            )
        )
        if venda or lotes.ALIENACAO.search(s):
            yield (
                lotes.chave(ident),
                redes.VW_30 if lotes.vw30320(s) else REVISAR,
                SINAL,
                None,
            )
        elif lotes.vw30320(s) and lotes.COMPRA.search(s):
            yield lotes.chave(ident), redes.VW_30, "outro", None
