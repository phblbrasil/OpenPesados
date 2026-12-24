"""Leitores de resultados públicos e de catálogos sem confirmação de venda."""

import re
from datetime import datetime
from io import BytesIO

from . import leiloes as l
from .arquivos_leiloes import periodo
from .fontes import abrir, verificar_acesso
from .historico import FUSO
from .uso import normalizar

MEGA = "https://www.megaleiloes.com.br/leiloes-realizados"
SODRE = "https://www.sodresantoro.com.br/leilao"
FREITAS = "https://www.freitasleiloeiro.com.br/"
CATALOGOS = (
    "7378",
    "7400",
    "7410",
    "7579",
    "7598",
    "7627",
    "7698",
    "7713",
    "7723",
    "7761",
    "7791",
    "7797",
    "7806",
    "7828",
    "7842",
    "7855",
    "7870",
    "8204",
    "8211",
    "8230",
    "8238",
)
LINHA = re.compile(r"(?m)^ *(\d+[A-Z]?) +([^\n]{3,56}?) +\d\d/\d\d\b")


def pdf(evento):
    if not re.fullmatch("[0-9]+", evento):
        raise ValueError("Evento inválido")
    return f"https://cdn3.freitasleiloeiro.com.br/leiloes/{evento}/catalogo/catalogo_{evento}.pdf"


def paginas(evento):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    url = pdf(evento)
    verificar_acesso(url)
    with abrir(url) as r:
        limite = 45 * 1024 * 1024
        dados = r.read(limite)
        if r.url != url or not dados.startswith(b"%PDF") or len(dados) >= limite:
            raise ValueError("Catálogo fora do formato ou limite")
    try:
        doc = PdfReader(BytesIO(dados))
        if not 1 <= len(doc.pages) <= 300:
            raise ValueError("Número de páginas inválido")
        for page in doc.pages:
            yield page.extract_text()
    except PdfReadError as exc:
        raise ValueError("PDF inválido") from exc


def freitas(evento, textos, hoje):
    textos = iter(textos)
    capa = next(textos, "")
    # A data de visitação não é a do pregão.
    data = re.search(r"(?m)^ *(\d\d\.\d\d\.\d\d)\s+às\s+\d", capa)
    if not data or "leilao de veiculos" not in normalizar(capa):
        raise ValueError("Capa sem data de leilão")
    dia = datetime.strptime(data[1], "%d.%m.%y").date()
    if not periodo(dia, hoje):
        return []
    lidos = 0
    saida = {}
    for n, txt in enumerate(textos, 2):
        linhas = list(LINHA.finditer(txt))
        lidos += len(linhas)
        for i, m in enumerate(linhas):
            modelo = l.identificar(m[2])
            if not modelo:
                continue
            codigo = m[1]
            if codigo in saida:
                raise ValueError("Lote duplicado no catálogo")
            fim = linhas[i + 1].start() if i + 1 < len(linhas) else len(txt)
            # Limitar ao começo da descrição do próprio lote, sem condições gerais.
            bloco = txt[m.start() : fim][:470]
            lote = l.Lote("freitas", codigo, modelo, evento)
            r = l.Leitura(
                evento, codigo, "catalogado", dia, documento=pdf(evento) + f"#page={n}"
            )
            r.configuracao = l.config.extrair(m[0], dia, abreviado=True)
            r.prova = l.classificar(bloco, "descrição do lote")
            saida[codigo] = (lote, r)
    if not lidos:
        raise ValueError("Catálogo sem linhas de veículos")
    return list(saida.values())


def sodre_url(evento):
    if not re.fullmatch("[0-9]+", evento):
        raise ValueError("Evento inválido")
    return f"{SODRE}/{evento}/lotes-encerrados"


def sodre(evento, cabecalho, linhas, hoje):
    m = re.search(r"Leilão (\d+)\s+Data\s+(\d\d/\d\d/\d\d) ", cabecalho)
    total = re.search(r"(\d+) lotes? encontrados?", cabecalho, re.IGNORECASE)
    if (
        not m
        or m[1] != evento
        or not total
        or not linhas
        or len(linhas) != int(total[1])
    ):
        raise ValueError("Leilão divergente ou incompleto")
    dia = datetime.strptime(m[2], "%d/%m/%y").date()
    if not periodo(dia, hoje):
        return []
    vistos = set()
    saida = []
    for status, num, titulo, valor in linhas:
        if not re.fullmatch("[0-9]+[A-Z]?", num) or num in vistos:
            raise ValueError("Identificação de lote inválida")
        vistos.add(num)
        titulo = re.sub(r"(ATEGO (?:1719|3033|2429))(CE|CL)\b", r"\1 \2", titulo)
        nome = l.identificar(titulo)
        if not nome:
            continue
        r = l.Leitura(evento, num, l.situacao(status), dia, documento=sodre_url(evento))
        r.configuracao = l.config.extrair(titulo, dia, abreviado=True)
        r.prova = l.classificar(titulo, "descrição do lote")
        if valor not in ("", "-"):
            if re.fullmatch(r"R\$\s*(?:\d{1,3}(?:\.\d{3})+|\d+)", valor):
                valor += ",00"
            r.atual = l.reais(valor) or None
        # Tabela oficial de resultados, com situação e lance na mesma linha.
        if r.situacao == "vendido":
            r.arrematacao = r.atual
        saida.append((l.Lote("sodre", num, nome, evento), r))
    return saida


def modelo_mega(s):
    titulo = l.texto(s.select_one("h1"))
    descricao = l.texto(s.select_one(".tab-pane.active .content"))
    # A descrição às vezes é a única identificação publicada do modelo.
    m = re.match(
        r"(?:um )?caminhao marca (volkswagen|volvo|mercedes benz|scania|daf) modelo (.{3,44}?) ano \d{4}\b",
        normalizar(descricao),
    )
    a = l.identificar(titulo)
    b = l.identificar(m[1] + " " + m[2]) if m else None
    if a and b and a != b:
        raise ValueError("Modelos divergentes")
    return a or b


def mega_lote(url, codigo, vendido, abrir_html, hoje):
    if not re.fullmatch(r"[JX]\d+", codigo) or not re.fullmatch(
        re.escape(MEGA) + r"/veiculos/caminhoes/[a-z0-9/-]+-" + codigo.lower(), url
    ):
        raise ValueError("Link de caminhão inválido")
    s = abrir_html(url)
    ids = [l.texto(x) for x in s.select(".auction-id .value")]
    if len(ids) not in (2, 3) or ids[1] != codigo or not re.fullmatch(r"ML\d+", ids[0]):
        raise ValueError("Identidade do lote divergente")
    nome = modelo_mega(s)
    if not nome:
        return []
    if l.texto(s.select_one(".price .header")) != "Leilão encerrado":
        raise ValueError("Resultado indisponível")
    total = int(l.texto(s.select_one(".bids-count .value")).replace(".", ""))
    if not total:
        return []
    r = l.Leitura(
        ids[0],
        codigo,
        "vendido" if vendido else "encerrado",
        total_lances=total,
        documento=url,
    )
    if l.texto(s.select_one(".batch-type")) == "Judicial":
        r.prova = l.classificar("leilão judicial", "modalidade")
    r.atual = l.reais(l.texto(s.select_one(".price .value")))
    pagina = 1
    while True:
        if [l.texto(x) for x in s.select(".auction-id .value")] != ids:
            raise ValueError("Mudança de lote na paginação")
        tabela = next(
            (
                t
                for t in s.select("table")
                if [l.texto(x) for x in t.select("th")][3:6]
                == ["Criado em", "Valor do Lance", "Comissão"]
            ),
            None,
        )
        if not tabela:
            raise ValueError("Lances indisponíveis")
        for tr in tabela.select("tbody tr"):
            quando, valor, comissao = map(l.texto, tr.select("td")[3:6])
            instante = datetime.strptime(quando, "%d/%m/%Y às %H:%M").replace(
                tzinfo=FUSO
            )
            lance = l.reais(valor)
            if not r.lances:
                r.data_evento = instante.date()
                if vendido and lance == r.atual:
                    r.arrematacao = lance
                    r.comissao_fixa = l.reais(comissao)
            r.lances.add((instante, lance))
        if len(r.lances) == total:
            break
        pagina += 1
        proxima = url + f"?pagina-lances={pagina}"
        if pagina > 30 or not s.find("a", href=proxima):
            raise ValueError("Histórico incompleto")
        s = abrir_html(proxima)
    if not periodo(r.data_evento, hoje):
        return []
    if max(r.lances)[1] != r.atual or max(r.lances)[0].date() != r.data_evento:
        raise ValueError("Último lance divergente")
    r.configuracao = l.config.extrair(
        l.texto(s.select_one("h1"))
        + " "
        + l.texto(s.select_one(".tab-pane.active .content")),
        r.data_evento,
    )
    return [(l.Lote("mega", codigo, nome, ids[0]), r)]


def mega_pagina(n, abrir_html, hoje):
    s = abrir_html(MEGA + (f"?pagina={n}" if n > 1 else ""))
    if not re.search(rf"Página {n} de \d+", l.texto(s)) or not s.select(".card"):
        raise ValueError("Página de encerrados inválida")
    cards = s.select(".card")
    for card in list(cards):
        link = card.select_one("a.card-title[href]")
        if not link:
            continue
        url = link["href"].split("?")[0]
        if re.fullmatch(re.escape(MEGA) + r"/ML\d+", url) and re.search(
            r"caminh(?:ao|oes)\b|cavalo mec|scania|atego |volvo (?:fh|vm)|axor |daf xf|frota|pesados",
            l.normalizar(l.texto(link)),
        ):
            cards.extend(abrir_html(url).select(".card"))
    resultados = []
    for card in cards:
        link = card.select_one("a.card-title[href]")
        if not link:
            continue
        url = link["href"].split("?")[0]
        if not url.startswith(MEGA + "/veiculos/caminhoes/"):
            continue
        if re.search(r"\bscania [bp] ?[0-9]{3}\b", l.normalizar(l.texto(link))):
            continue
        vendido = card.select_one(".message-sold")
        codigo = l.texto(card.select_one(".card-number"))
        resultados.extend(
            mega_lote(
                url,
                codigo,
                bool(vendido and l.texto(vendido) == "ARREMATADO"),
                abrir_html,
                hoje,
            )
        )
    return resultados
