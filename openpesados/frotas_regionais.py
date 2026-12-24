"""Prospecção de frotas e leilões. Nenhuma pista alimenta a série de preços."""

import csv
import io
import re
from collections import Counter
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545
from .fontes_axor import texto
from .geografia import REGIOES
from .locais_anuncios import ibge
from .revendas_regionais import identificar
from .setores import AGRO, COMB, INDISPONIVEL, MINA
from .uso import normalizar

FOCO = (axor2545.MODELO, "SCANIA/R560")
GUT = "https://gutembergaraujoleiloes.com.br/"
LEILO = "https://leilo.com.br/"
REGIONAIS = ("para/belem", "pernambuco/recife")
BAGGETO = "https://www.transportesbaggeto.com.br/seminovosfiles/caminhoes.csv"
CANAIS = {
    "baggeto": (
        "Frota",
        "",
        "",
        "https://www.transportesbaggeto.com.br/seminovos.html",
    ),
    "fribon": ("Frota", "", "", "https://fribontransportes.com.br/seminovos/"),
    "veronese": (
        "Frota",
        "",
        "",
        "https://www.veroneseseminovos.com.br/15/Estoque.aspx",
    ),
    "pra_frente": ("Frota", "", "", "https://prafrentebrasil.com.br/seminovos/"),
    "brambila": ("Frota", "", "", "https://www.brambilatransportes.com.br/seminovos"),
    "sudoeste": ("Frota", "", "", "https://transportadorasudoeste.com/"),
    "ph_intralog": ("Frota", "", "", "https://phintralog.com.br/seminovos-pesados/"),
    "rodorental": (
        "Intermediação",
        "",
        "",
        "https://rodorental.com.br/categoria-produto/movimentacao-e-transporte/caminhao/",
    ),
    "gutemberg_frota": ("Leilão", "", "", GUT),
    "leilo_nne": ("Leilão", "", "", LEILO + "leilao/pesados/"),
}

# Segmento da empresa, sem atribuir o histórico de uso ao veículo.
SETORES = {
    "baggeto": AGRO,
    "fribon": COMB,
    "pra_frente": COMB,
    "veronese": COMB,
    "brambila": AGRO,
    "sudoeste": AGRO,
    "ph_intralog": MINA,
    "rodorental": f"{MINA} e {AGRO}",
}
# Link, título do cartão, rota, escopo da ficha, título da ficha.
PRODUTO = r"/produto/(?:[a-z0-9-]|%c2%b3)+/"  # volumes em m³
LOJAS = {
    "fribon": (
        "a.postinho-seminovo",
        "h6",
        r"/seminovos/[a-z0-9-]+/",
        ".seminovos-single",
        "h3.subtitulo",
    ),
    "veronese": (
        "a.card[href*='DetalhesVeiculo']",
        ".card__title",
        r"/15/DetalhesVeiculo\.aspx\?&veiculo=\d+",
        "main.content",
        "h1.vehicle__title",
    ),
    "brambila": (
        "a[href^='seminovo/']",
        ".seminovos_title",
        r"/seminovo/[a-z0-9-]+",
        ".col-lg-8:has(.seminovos_title)",
        ".seminovos_title",
    ),
    "pra_frente": (
        "li.product a.woocommerce-loop-product__link",
        "h2",
        PRODUTO,
        ".product.type-product",
        "h1.product_title",
    ),
    "rodorental": (
        "li.product a.woocommerce-loop-product__link",
        "h3",
        PRODUTO,
        ".summary",
        "h1.product_title",
    ),
}
RENOVACAO = re.compile(r"\b(?:renovacao|desmobilizacao) (?:de|da) frotas?\b")
RISCO = re.compile(
    r"\b(?:sinistr\w*|sucata|seguradora|recuperad[oa]|baixad[oa]|arrematad[oa]|encerrad[oa]|zero km|0 km)\b"
)


def seguro(base, href, rota):
    url = urljoin(base, href)
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or u.netloc != urlsplit(base).netloc
        or u.fragment
        or not re.fullmatch(rota, url.removeprefix("https://" + u.netloc))
    ):
        raise ValueError("Endereço fora do catálogo")
    return url


def compativel(modelo, titulo, corpo):
    if identificar(titulo) != modelo:
        return False
    s = normalizar(corpo.replace("×", "x"))
    tracoes = set(re.findall(r"\b[ab]?([468])\s*x\s*([246])\b", s))
    return (
        not RISCO.search(s)
        and len(tracoes) <= 1
        and (modelo != axor2545.MODELO or not tracoes or tracoes == {("6", "2")})
    )


def vitrine(fonte, abrir):
    base = CANAIS[fonte][3]
    seletor, titulo, rota, _, _ = LOJAS[fonte]
    vistos = set()
    total = None
    for pagina in range(1, 13):
        s = abrir(base if pagina == 1 else base + f"page/{pagina}/")
        links = s.select(seletor)
        if not links:
            raise ValueError("Vitrine sem cartões")
        if fonte in ("rodorental", "veronese"):
            m = re.search(r"Exibindo (\d+)\s*[-–]\s*(\d+) de (\d+)", texto(s))
            if (
                not m
                or int(m[1]) != len(vistos) + 1
                or int(m[2]) != len(vistos) + len(links)
                or total not in (None, int(m[3]))
            ):
                raise ValueError("Faixa da vitrine divergente")
            total = int(m[3])
        for a in links:
            url = seguro(base, a["href"], rota)
            if url in vistos:
                raise ValueError("Ficha duplicada")
            vistos.add(url)
            nome = texto(a.select_one(titulo))
            if fonte == "veronese":
                nome = texto(a.select_one(".card__features")) + " " + nome
            yield url, nome, texto(a)
        if fonte != "rodorental" or len(vistos) == total:
            if (
                total is not None
                and len(vistos) != total
                or s.select_one('a[rel="next"],a.next.page-numbers')
            ):
                raise ValueError("Vitrine incompleta")
            return
    raise ValueError("Limite de páginas da vitrine")


def fora_da_regiao(titulo, corpo):
    # Não usar o endereço do vendedor ou o estado de emplacamento.
    locais = [
        titulo,
        *re.findall(
            r"\b(?:localização|pátio|retirada)\s*:\s*([^,.;\d]{1,65})",
            corpo,
            re.IGNORECASE,
        ),
    ]
    return any(
        REGIOES[uf] not in ("Norte", "Nordeste")
        for local in locais
        for uf in re.findall(r"(?:/|\s-\s*|\()([A-Z]{2})\b", local)
        if uf in REGIOES
    )


def baggeto(alvos, ler, res):
    """A página usa este CSV para montar a vitrine e abrir a ficha pelo id."""
    dados = ler(BAGGETO).removeprefix("\ufeff")
    res.paginas.append(BAGGETO)
    tabela = csv.DictReader(io.StringIO(dados), strict=True)
    campos = {"id", "marca", "modelo", "tracao", "status"}
    if not campos.issubset(tabela.fieldnames or []):
        raise ValueError("Cabeçalho da Baggeto alterado")
    vistos = set()
    for linha in tabela:
        codigo = linha["id"]
        if not re.fullmatch(r"[a-z0-9-]+", codigo or "") or codigo in vistos:
            raise ValueError("Identificação da Baggeto inválida")
        vistos.add(codigo)
        res.cartoes += 1
        nome = linha["marca"] + " " + linha["modelo"]
        modelo = identificar(nome)
        if (
            modelo in alvos
            and normalizar(linha["status"]) == "venda"
            and compativel(modelo, nome, nome + " " + linha["tracao"])
            and not fora_da_regiao(nome, nome)
        ):
            link = CANAIS["baggeto"][3] + "?veiculo=" + codigo
            res.pistas.append(
                [
                    modelo,
                    link,
                    AGRO + " · confirmar tração e município no Norte ou Nordeste",
                ]
            )
    if not vistos:
        raise ValueError("CSV de caminhões sem linhas")


def transportadora(fonte, alvos, abrir, res, avisos):
    base = CANAIS[fonte][3]
    motivo = (
        SETORES[fonte] + " · confirmar origem, tração e município no Norte ou Nordeste"
    )
    if fonte in ("sudoeste", "ph_intralog"):
        s = abrir(base)
        if fonte == "sudoeste":
            cards = s.select("#seminovos article.seminovo-card")
            if not cards:
                raise ValueError("Seção de seminovos ausente")
            res.cartoes += len(cards)
            nomes = [(texto(a.select_one("h3")), texto(a)) for a in cards]
        else:
            if "venda de seminovos pesados" not in normalizar(texto(s)):
                raise ValueError("Página de seminovos ausente")
            nomes = [
                (texto(a), texto(a))
                for a in s.select(
                    ".et_pb_section h2,.et_pb_section h3,.et_pb_section h4"
                )
            ]
            res.avisos.append("Página institucional sem inventário estruturado")
        vistos = set()
        for nome, corpo in nomes:
            modelo = identificar(nome)
            if (
                modelo in alvos
                and modelo not in vistos
                and compativel(modelo, nome, corpo)
                and not INDISPONIVEL.search(normalizar(corpo))
                and not fora_da_regiao(nome, corpo)
            ):
                vistos.add(modelo)
                res.pistas.append([modelo, base, motivo + " e ficha individual"])
        return

    for url, nome, card in vitrine(fonte, abrir):
        res.cartoes += 1
        modelo = identificar(nome)
        if modelo not in alvos or INDISPONIVEL.search(normalizar(card)):
            continue
        _, _, _, bloco, titulo = LOJAS[fonte]
        ficha = abrir(url).select_one(bloco)
        corpo = texto(ficha)
        nome_ficha = texto(ficha.select_one(titulo))
        if fora_da_regiao(nome + " " + nome_ficha, card + " " + corpo):
            avisos["fichas de outras regiões"] += 1
            continue
        if INDISPONIVEL.search(normalizar(corpo)) or not compativel(
            modelo, nome_ficha, card + " " + corpo
        ):
            avisos["fichas divergentes ou indisponíveis"] += 1
            continue
        res.pistas.append([modelo, url, motivo])


def regional(cidade, uf):
    return REGIOES.get(uf) in ("Norte", "Nordeste") and ibge(uf, cidade)


def local_evento(s):
    campo = s.find("strong", string=re.compile(r"Local do Leilão"))
    if campo:
        local = re.search(r" - ([^,:\d-]+) - ([A-Z]{2})$", texto(campo.parent))
        if local and regional(*local.groups()):
            return local.groups()
    return None


def evento(url, nome, abrir):
    vistos = set()
    total = None
    for pagina in range(1, 13):
        s = abrir(url if pagina == 1 else url + f"?page={pagina}")
        m = re.search(r"\bTotal (\d+) Lotes?\b", texto(s))
        if (
            normalizar(texto(s.select_one("h1"))) != nome
            or not m
            or total not in (None, int(m[1]))
        ):
            raise ValueError("Evento ou quantidade divergente")
        total = int(m[1])
        local = local_evento(s)
        cards = s.select('.card-body:has(a[href*="/item/"])')
        if not cards and total:
            raise ValueError("Página de lotes incompleta")
        for card in cards:
            h = card.select_one("a[href] h5")
            titulo = texto(h)
            link = seguro(
                GUT, h.find_parent("a")["href"], r"/item/\d+/detalhes(?:\?page=\d+)?"
            ).split("?")[0]
            if link in vistos:
                raise ValueError("Lote repetido")
            vistos.add(link)
            yield link, titulo, card, local
        if len(vistos) == total:
            return
        if len(vistos) > total or not s.find("a", href=url + f"?page={pagina + 1}"):
            raise ValueError("Total de lotes divergente")
    raise ValueError("Limite de páginas do evento")


def gutemberg(alvos, abrir, res, avisos):
    agenda = abrir(GUT).select(".box-leilao .card-body")
    if not agenda:
        raise ValueError("Agenda não reconhecida")
    eventos = {}
    for card in agenda:
        a = card.select_one("a[href]")
        nome = normalizar(texto(a))
        if RENOVACAO.search(nome) and "em andamento" in normalizar(texto(card)):
            eventos[seguro(GUT, a["href"], r"/leilao/\d+/lotes")] = nome
    res.avisos.append(f"{len(eventos)} eventos de renovação ou desmobilização")
    for url, nome in eventos.items():
        for link, titulo, card, local in evento(url, nome, abrir):
            res.cartoes += 1
            modelo = identificar(titulo)
            if not card.select_one(".label_lote.aberto_lance"):
                avisos["sem abertura para lances"] += 1
                continue
            if modelo not in alvos:
                continue
            s = abrir(link)
            retorno = s.find(
                "a", href=re.compile("^" + re.escape(url) + r"(?:\?page=\d+)?$")
            )
            h = s.select_one("h1:not(.float-lg-left)")
            if (
                not retorno
                or not s.select_one(".label_lote.aberto_lance")
                or nome not in normalizar(texto(s))
                or not compativel(modelo, texto(h), texto(card) + " " + texto(h))
            ):
                avisos["lotes divergentes ou fechados"] += 1
                continue
            if (
                not local
                or local_evento(s) != local
                or fora_da_regiao(titulo, texto(card))
            ):
                avisos["eventos sem local regional confirmado"] += 1
                continue
            cidade, uf = local
            res.pistas.append(
                [
                    modelo,
                    link,
                    f"Renovação de frota · evento em {cidade}/{uf} · confirmar pátio e tração",
                ]
            )


def patio(local):
    m = re.fullmatch(r"(?:.*\()?([^()/]+)/([A-Z]{2})\)?", local)
    return regional(*m.groups()) if m else None


def leilo(alvos, abrir, res, avisos):
    vistos = set()
    for regiao in REGIONAIS:
        s = abrir(LEILO + "leilao/" + regiao + "/pesados/")
        total = texto(s.select_one(".lista-cards__resultados"))
        cards = s.select('a[href^="/lote/"],a[href^="/veiculos/"]')
        if not cards or len(cards) != sum(map(int, re.findall(r"\d+", total))):
            raise ValueError("Catálogo regional Leilo incompleto")
        for card in cards:
            url = seguro(
                LEILO,
                card["href"],
                r"/(?:lote|veiculos)/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/",
            )
            if url in vistos:
                continue
            vistos.add(url)
            res.cartoes += 1
            estoque = "/veiculos/" in url
            if estoque:
                avisos["veículos no pátio, sem leilão"] += 1
            modelo = identificar(texto(card.select_one("h2")))
            if modelo not in alvos:
                continue
            local = texto(
                card.select_one(
                    ".cl__info--local .cl__info-texto,.card-estoque__local-texto"
                )
            )
            s = abrir(url)
            campos = [
                texto(x)
                for x in s.select(
                    '[class*="informacoes-lote-"][class*="__item"],[class*="informacoes-lote-"][class*="__section"]'
                )
            ]
            origem = normalizar(" ".join(campos))
            lugar = next(
                (
                    x.removeprefix("Localização ")
                    for x in campos
                    if x.startswith("Localização ")
                ),
                "",
            )
            if (
                not patio(local)
                or patio(local) != patio(lugar)
                or not compativel(
                    modelo,
                    texto(s.select_one("h1.nome-lote")),
                    texto(card) + " " + origem,
                )
            ):
                avisos["com divergência ou origem excluída"] += 1
                continue
            if (
                estoque
                or not RENOVACAO.search(origem)
                or "dar lance" not in normalizar(texto(card))
                or "dar lance" not in normalizar(texto(s))
            ):
                avisos["candidatos sem leilão de renovação confirmado"] += 1
                continue
            res.pistas.append(
                [
                    modelo,
                    url,
                    f"Renovação de frota · pátio em {local} · conferir edital e tração",
                ]
            )


def monitorar(fonte, alvos, ler, res):
    def abrir(url):
        s = BeautifulSoup(ler(url), "html.parser")
        res.paginas.append(url)
        return s

    modelos = {a["modelo"] for a in alvos} & set(FOCO)
    avisos = Counter()
    if fonte == "baggeto":
        baggeto(modelos, ler, res)
    elif fonte == "gutemberg_frota":
        gutemberg(modelos, abrir, res, avisos)
    elif fonte == "leilo_nne":
        leilo(modelos, abrir, res, avisos)
    else:
        transportadora(fonte, modelos, abrir, res, avisos)
    res.avisos.extend(f"{n} {motivo}" for motivo, n in avisos.items())
    return res
