"""Desmobilizações de empresas com atuação documentada em Carajás ou no S11D.

O vínculo da empresa orienta a pesquisa. A procedência de cada bem depende
da ficha. Os leilões de terceiros exigem a identificação do comitente.
"""

import csv
import io
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import carajas as c
from . import para
from .fontes_axor import texto, valor

FONTES = {
    "uem": ("U&M Mineração e Construção", "Desmobilização"),
    "rxmaq": ("RXMAQ", "Marketplace"),
    "mills": ("Mills Seminovos", "Desmobilização"),
    "locar": ("Locar", "Desmobilização"),
    "todosleiloes": ("Todos Leilões", "Leilão"),
}
PREFIXO = "carajas/terceirizadas/"
SOLD = "https://todosleiloes.com.br/veiculos/leiloeiro/sold"
CONSULTAS = {
    ("uem", PREFIXO + "uem"): "https://www.uem.com.br/semi-novos-uem/",
    ("mfrural", PREFIXO + "vix"): "https://www.mfrural.com.br/vixseminovos",
    ("rxmaq", PREFIXO + "vix"): "https://rxmaq.com/stores/cmrf4c9tr000ctk0ekxmt7x53",
    (
        "mills",
        PREFIXO + "mills",
    ): "https://seminovos.mills.com.br/collections/caminhoes",
    ("locar", PREFIXO + "locar"): "https://www.locar.com.br/equipamentos-a-venda/",
    ("todosleiloes", PREFIXO + "sold"): SOLD,
}
# Não tentar reconhecer o anunciante por uma menção livre no título do lote.
COMITENTES = {
    "rentaf equipamentos e transportes — makro": "makro",
    "makro engenharia": "makro",
    "u&m mineração e construção": "uem",
    "vix logística": "vix",
    "locar guindastes e transportes intermodais": "locar",
    "mills locação, serviços e logística": "mills",
    "transpes transportes pesados": "transpes",
}
PRACAS = {f"{nome} - PA": nome for nome in c.CIDADES.values()}
ESCOPO = {
    "uem": "U&M / estoque nacional",
    "mfrural": "VIX / MF Rural",
    "rxmaq": "VIX / RXMAQ",
    "mills": "Mills / caminhões",
    "locar": "Locar / página ilustrativa",
    "todosleiloes": "SOLD / vários comitentes",
}


def relatorio(db, dia=None, marcador="?"):
    """Uma linha por tentativa. Falhas e avisos de catálogo não medem estoque."""
    condicao = f"AND b.dia={marcador}" if dia else ""
    registros = db.execute(
        f"""SELECT b.dia,b.fonte,b.busca,b.registrado_em,b.erro,b.cartoes,b.novas,
                   count(t.codigo),count(*) FILTER (WHERE t.motivo='lote')
            FROM buscas_regionais b
            LEFT JOIN triagem_carajas t USING (dia,fonte,busca,registrado_em)
            WHERE b.busca LIKE {marcador} {condicao}
            GROUP BY b.dia,b.fonte,b.busca,b.registrado_em,b.erro,b.cartoes,b.novas
            ORDER BY b.dia,b.fonte,b.busca,b.registrado_em""",
        (PREFIXO + "%", dia) if dia else (PREFIXO + "%",),
    )
    saida = io.StringIO()
    writer = csv.writer(saida, lineterminator="\n")
    writer.writerow(
        (
            "dia",
            "canal",
            "busca",
            "registrado_em",
            "situacao",
            "registros_examinados",
            "publicacoes_na_triagem",
            "lotes_locais",
            "novos_anuncios",
            "url",
        )
    )
    for data, fonte, busca, instante, erro, n, novas, triadas, lotes in registros:
        aviso = fonte == "locar"
        status = erro or ("sem_fichas_individuais" if aviso else "concluida")
        contagens = (None,) * 4 if aviso or erro else (n, triadas, lotes, novas)
        writer.writerow(
            (
                data,
                ESCOPO.get(fonte, fonte),
                busca,
                instante,
                status,
                *contagens,
                CONSULTAS.get((fonte, busca)),
            )
        )
    return saida.getvalue()


def canonica(pagina, url):
    link = pagina.select_one('link[rel="canonical"][href]')
    if not link or link["href"] != url:
        raise ValueError("Página divergente do endereço consultado")


def campo(padrao, conteudo):
    valores = set(re.findall(padrao, conteudo, re.IGNORECASE))
    return valores.pop() if len(valores) == 1 else ""


def venda_conferida(link, codigo, nome, ano, km, preco, cartao, cidade, observacoes=""):
    if not cidade or para.INATIVO.search(cartao):
        return None
    return c.venda(
        link,
        codigo,
        nome,
        ano,
        km,
        preco if preco == valor(cartao) else None,
        f"Veículo em {cidade}/PA, {observacoes}",
    )


def uem(url, pagina, abrir):
    canonica(pagina, url)
    cards = pagina.select(".elementor-loop-container .e-loop-item.seminovo")
    if not pagina.find("h3", string=re.compile("Seminovos U&M")) or not cards:
        raise ValueError("Estoque da U&M ausente")
    novos = []
    for card in cards:
        titulo = texto(card.h2)
        # Em alguns resumos só aparece '3344S'. Verificar família e tração
        # na ficha, sem deduzir uma ou outra pelo código de versão.
        if not c.alvo(titulo) and not re.search(
            r"\b3344\s*S\b", c.normalizar(titulo), re.IGNORECASE
        ):
            continue
        link = c.endereco(
            url, card.h2.find("a", href=True)["href"], r"/seminovo/[\w-]+/"
        )
        ficha = abrir(link)
        canonica(ficha, link)
        nome = texto(ficha.h2)
        if not nome.startswith(titulo) or not c.alvo(nome):
            continue
        local = (
            {texto(h) for h in ficha.select("h2")}
            & {texto(h) for h in card.select("h2")}
            & PRACAS.keys()
        )
        s = texto(ficha).partition("Português")[0]
        if len(local) != 1 or "Status: OPERACIONAL" not in s:
            continue
        ano = campo(r"Ano/Year/Año:\s*(\d{4})\b", s)
        if not ano or "Ano: " + ano not in texto(card):
            continue
        # Horas/Hours/Horas é horímetro. Apenas o odômetro fornece km.
        km = campo(r"\b(?:Quilometragem|Km):\s*([\d.]+)\b", s)
        r = venda_conferida(
            link,
            link.split("/")[-2],
            nome,
            ano,
            km,
            valor(s),
            texto(card),
            PRACAS[local.pop()],
            s,
        )
        if r:
            novos.append(r)
    return len(cards), novos


def vix_mfrural(url, pagina, abrir):
    canonica(pagina, url)
    cards = pagina.select(
        '.categorias__produtos__section li.products__container-item a[href*="/detalhe/"]'
    )
    if texto(pagina.h1) != "VIX Seminovos" or not cards:
        raise ValueError("Loja oficial VIX no MF Rural divergente")
    novos = []
    for card in cards:
        cidade = PRACAS.get(texto(card.select_one(".products__container-link span")))
        if cidade and (r := c.ficha_mfrural(url, cidade, card, abrir, loja=url)):
            novos.append(r)
    return len(cards), novos


def vix_rxmaq(url, pagina, abrir):
    cards = pagina.select('a[href^="/listings/"]:has(h3)')
    if texto(pagina.h1).casefold() != "vix seminovos" or not cards:
        raise ValueError("Loja VIX no RXMAQ divergente")
    novos = []
    for card in cards:
        nome = texto(card.h3)
        if not (modelo := c.alvo(nome)) or para.INATIVO.search(texto(card)):
            continue
        locais = {
            texto(a)
            for a in card.select("span")
            if re.fullmatch(r".+\s*,\s*PA", texto(a))
        }
        if len(locais) != 1:
            continue
        local = locais.pop()
        cidade = c.municipio(local.split(",")[0].strip())
        if not cidade:
            continue
        link = c.endereco(url, card["href"], r"/listings/[a-z0-9]+")
        ficha = abrir(link)
        s = texto(ficha)
        if (
            texto(ficha.h1) != nome
            or not ficha.find("a", href=urlsplit(url).path)
            or "VIX LOGÍSTICA S/A" not in s
            or local not in s.partition("Fale com o anunciante")[0]
        ):
            continue
        dados = s.partition("Descrição")[2].partition("Análise de crédito")[0]
        if para.INATIVO.search(dados):
            continue
        # O município no cabeçalho do RXMAQ fica junto ao nome do vendedor.
        # Exigir também o local do bem na descrição para aceitar a oferta.
        locais = {(c.municipio(m), uf.upper()) for m, uf in c.LOCAL.findall(dados)}
        if not locais:
            novos.append(
                c.triagem(
                    link, link.split("/")[-1], modelo, "", "verificar_local", nome
                )
            )
            continue
        if locais != {(cidade, "PA")}:
            continue
        ano = campo(r"\bAno:\s*(\d{4}(?:/\d{4})?)\b", dados)
        km = campo(r"\bContador:\s*([\d.]+)\s*km\b", dados)
        preco = valor(dados) if "Status: Operacional" in dados else None
        r = venda_conferida(
            link, link.split("/")[-1], nome, ano, km, preco, texto(card), cidade, dados
        )
        if r:
            novos.append(r)
    return len(cards), novos


def mills(url, pagina, abrir):
    canonica(pagina, url)
    if texto(pagina.h1) != "Caminhões":
        raise ValueError("Categoria da Mills divergente")
    total = c.quantidade(texto(pagina.main), r"Filtros ([0-9]+) ite(?:m|ns)")
    cards = pagina.select("main product-card")
    c.conferir(total, cards)
    novos = []
    for card in cards:
        nome = texto(card.h3)
        if not c.alvo(nome):
            continue
        href = card.select_one("a.product-card__link")["href"]
        link = c.endereco(url, re.sub(r"\?variant=\d+$", "", href), r"/products/[\w-]+")
        ficha = abrir(link)
        canonica(ficha, link)
        s = texto(ficha.main).partition("Fale com um vendedor")[0]
        local = campo(r"\bLocal:\s*([^/:]+?)\s*/\s*PA\b", s)
        ano = campo(r"\bAno:\s*(\d{4})\b", s)
        if (
            not ano
            or texto(ficha.h1) != nome
            or f"Local: {local} / PA" not in texto(card)
            or f"Ano: {ano}" not in texto(card)
        ):
            continue
        km = campo(r"\bKm:\s*([\d.]+)\b", s)
        r = venda_conferida(
            link,
            link.split("/")[-1],
            nome,
            ano,
            km,
            valor(s),
            texto(card),
            c.municipio(local),
            s,
        )
        if r:
            novos.append(r)
    return total, novos


def locar(pagina):
    # Hoje a Locar só exibe exemplos. Uma mudança requer rever o formato
    # antes de usar qualquer material como anúncio individual.
    s = texto(pagina.main).partition("Verifique a disponibilidade")[0]
    if (
        "Equipamentos a Venda" not in s
        or "Cavalo Mecânico" not in s
        or "modelos similares" not in s
        or "Fotos meramente ilustrativas" not in s
        or re.search(r"\b(?:3344|XF\s*530|29[. ]?520)|R\$", s, re.IGNORECASE)
    ):
        raise ValueError("Revisar a vitrine ilustrativa da Locar")
    return 0, []


def comitente(nome):
    chave = re.sub(r"\s+(?:s[./]?a\.?|ltda\.?)$", "", nome.casefold())
    return COMITENTES.get(chave)


def lote(link, titulo, abrir):
    modelo = c.alvo_lote(titulo)
    if not modelo:
        return None
    ficha = abrir(link)
    if texto(ficha.h1) != titulo:
        raise ValueError("Título do lote divergente")
    dados = {}
    for dt in ficha.select("dt"):
        chave = texto(dt)
        if chave not in {"Leiloeiro", "Situação", "Comitente", "Localização"}:
            continue
        if chave in dados:
            raise ValueError("Dados de leilão ambíguos")
        dados[chave] = texto(dt.find_next_sibling("dd"))
    if dados.get("Leiloeiro") != "SOLD Leilões" or not dados.get("Situação"):
        raise ValueError("Ficha de leilão incompleta")
    empresa = comitente(dados.get("Comitente", ""))
    if not empresa or dados["Situação"].casefold() not in {
        "aberto",
        "agendado",
        "em andamento",
        "aberto para lances",
    }:
        return None
    codigo = empresa + "-" + link.split("/")[-1]
    local = dados.get("Localização", "")
    if not local:
        return c.triagem(link, codigo, modelo, "", "verificar_local", titulo)
    m = re.fullmatch(r"(.+?) - PA(?: - PA)?(?:/Pará)?", local, re.IGNORECASE)
    if m and (cidade := c.municipio(m[1])):
        return c.triagem(link, codigo, modelo, cidade, "lote", titulo)
    return None


def sold(abrir):
    # O portal pode renderizar o título fora do article. Cruzar os IDs com
    # os links das fichas, inclusive na última página, antes de aceitar o lote.
    titulos = {}
    pagina = 1
    contagem = None
    while True:
        atual = SOLD if pagina == 1 else f"{SOLD}?pagina={pagina}"
        t = abrir(atual)
        m = re.search(
            r"Filtrando por SOLD Leilões × ([\d.]+) lotes? · página (\d+) de (\d+)",
            texto(t),
        )
        if (
            texto(t.h1) != "SOLD Leilões: leilões de veículos"
            or not m
            or int(m[2]) != pagina
        ):
            raise ValueError("Filtro da SOLD divergente")
        total, paginas = int(m[1].replace(".", "")), int(m[3])
        if contagem is None:
            contagem = total, paginas
        if contagem != (total, paginas) or not 1 <= pagina <= paginas <= 80:
            raise ValueError("Paginação da SOLD instável ou fora do limite")
        ids = {a["id"].removeprefix("lote-") for a in t.select('article[id^="lote-"]')}
        cards = {}
        for a in t.select('a.line-clamp-2[href^="/lote/"]'):
            link = c.endereco(SOLD, a["href"].split("?")[0], r"/lote/[a-z0-9]+")
            cards[link] = texto(a)
        if (
            not ids
            or ids != {link.split("/")[-1] for link in cards}
            or titulos.keys() & cards.keys()
        ):
            raise ValueError("Títulos ausentes ou lotes repetidos")
        titulos.update(cards)
        if pagina == paginas:
            break
        pagina += 1
        if not t.find("a", href=f"{urlsplit(SOLD).path}?pagina={pagina}"):
            raise ValueError("Próxima página da SOLD ausente")
    c.conferir(total, titulos)
    return total, [
        r for link, nome in titulos.items() if (r := lote(link, nome, abrir))
    ]


def pesquisar(fonte, busca, ler):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    url = CONSULTAS[fonte, busca]
    if fonte == "todosleiloes":
        return sold(abrir)
    pagina = abrir(url)
    if fonte == "locar":
        return locar(pagina)
    if pagina.select_one('a[rel="next"],a.next,.pagination a[href]'):
        raise ValueError("Revisar paginação do catálogo da terceirizada")
    return {"uem": uem, "rxmaq": vix_rxmaq, "mfrural": vix_mfrural, "mills": mills}[
        fonte
    ](url, pagina, abrir)
