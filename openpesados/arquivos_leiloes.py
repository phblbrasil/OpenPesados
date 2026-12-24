"""Pesquisa dos catálogos encerrados, separada do acompanhamento ao vivo."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import historico_leiloes as h
from . import leiloes as l
from .chromium import DRIVER, navegador
from .descricoes import ler_ficha, verificar_acesso
from .historico import FUSO
from .postgres import transacao
from .uso import normalizar

# Eventos públicos que deixaram de aparecer na vitrine de encerrados.
FIXOS = {
    "gutemberg": ("166", "211", "215", "223", "225", "234", "245", "252", "254"),
    "lance_justo": ("81/leilao-02-pf",),
}
FONTES = (*l.BASES, "lance_justo")
DATA = r"\b\d\d/\d\d/\d{4}\b"
ROTA = r"([0-9]+)/[a-zA-Z0-9_-]+"
PRIORIDADE = re.compile(
    r"caminh|frota|pesad|transport|carreta|trator|cavalo|scania|volvo|atego|axor|daf xf|miner|locadora|logistica"
)


def data(s):
    return datetime.strptime(re.search(DATA, s)[0], "%d/%m/%Y").date()


def periodo(dia, hoje):
    return dia and date(2025, 1, 1) <= dia <= min(hoje, date(2026, 12, 31))


def pagina(fonte, n, abrir, hoje):
    base = l.BASES[fonte]
    url = base + "leiloes/encerrados"
    s = abrir(url + (f"?page={n}" if n > 1 else ""))
    cards = s.select(".box-leilao .card-body")
    if not cards:
        raise ValueError("Agenda vazia")
    eventos = {}
    for card in cards:
        a = card.select_one('a[href*="/leilao/"]')
        # Alguns cards são anúncios de terceiros, ou cancelados sem data.
        if (
            not a
            or not re.search(DATA, l.texto(card))
            or not urljoin(base, a["href"]).startswith(base)
        ):
            continue
        m = re.fullmatch(
            re.escape(base) + r"leilao/(\d+)/lotes", urljoin(base, a["href"])
        )
        if not m:
            raise ValueError("Evento fora do catálogo")
        if periodo(data(l.texto(card)), hoje):
            titulo = normalizar(l.texto(card))
            prioridade = (
                0
                if PRIORIDADE.search(titulo)
                else (1 if re.search("veicul|agro|prefeitura|municip", titulo) else 2)
            )
            eventos[m[1]] = prioridade
    return eventos, bool(s.find("a", href=url + f"?page={n + 1}"))


def agenda(fonte, abrir, hoje):
    eventos = dict.fromkeys(FIXOS.get(fonte, ()), 0)
    if fonte == "lance_justo":
        s = abrir(l.JUSTO + "encerrados")
        links = s.select('.v2-seo-snapshot a[href^="/leilao/"]')
        if not links:
            raise ValueError("Agenda Lance Justo ausente")
        for a in links:
            rota = a["href"].removeprefix("/leilao/")
            if not re.fullmatch(ROTA, rota):
                raise ValueError("Evento inválido")
            eventos[rota] = 0
        return eventos
    if fonte == "gutemberg":  # a vitrine corrente já é lida pela rotina de lances
        return eventos
    for n in range(1, 31):
        itens, proxima = pagina(fonte, n, abrir, hoje)
        eventos.update(itens)
        if not proxima or not itens:
            return eventos
    raise ValueError("Limite de páginas da agenda")


def renderizar(url):
    verificar_acesso(url)
    with navegador(empacotado=DRIVER.is_file()) as browser:
        from playwright.sync_api import Error

        try:
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            # O HTML inicial contém um resumo antes de montar a ficha.
            page.wait_for_function(
                r"""() => /Leilão \d+\s+Lote \d+\b/.test(document.body.innerText)
                    && /Total de lances|\bRETIRADO\b/.test(
                        document.body.innerText.split("Outros lotes deste leilão")[0])""",
                timeout=15000,
            )
            if page.url.rstrip("/").split("/")[:5] != url.split("/")[:5]:
                raise ValueError("Redirecionamento do lote")
            return page.locator("body").inner_text(timeout=5000)
        except Error as exc:
            raise ValueError("Ficha dinâmica indisponível") from exc


def campos(s):
    return {
        l.texto(x): l.texto(x.find_next_sibling("dd"))
        for x in s.select(".v2-seo-snapshot dl dt")
    }


def detalhe_justo(lote, rota, dia, s, visivel):
    link = s.select_one('link[rel="canonical"]')
    retorno = s.select_one('.v2-seo-snapshot a[href^="/leilao/"]')
    if (
        not link["href"].startswith(lote.url + "/")
        or retorno["href"] != "/leilao/" + rota
    ):
        raise ValueError("Lote ou evento divergente")
    titulo = l.texto(s.select_one(".v2-seo-snapshot h1")).removeprefix(
        "Lance Justo Leilões - "
    )
    info = campos(s)
    # A página também traz cards com os valores dos lotes vizinhos.
    t = visivel.split("Outros lotes deste leilão")[0].replace("\xa0", " ")
    cab = re.search(r"Leilão (\d+)\s+Lote (\d+)\b", t)
    if not cab or cab[1] != lote.evento or titulo not in t:
        raise ValueError("Identidade da ficha divergente")
    r = l.Leitura(cab[1], cab[2], l.situacao(info["Status"]), dia)
    if re.search(r"\bRETIRADO\b", t) and r.situacao != "suspenso":
        raise ValueError("Retirada divergente entre ficha e resumo")
    if total := re.search(r"Total de lances\s+(\d+) lances?\b", t):
        r.total_lances = int(total[1])
    valor = re.fullmatch(r"R\$ (\d+)\.(\d{2})", info.get("Lance atual", ""))
    if valor:
        r.atual = int(valor[1] + valor[2]) or None
    taxa = re.search(
        r"Comissão do leiloeiro\s+(\d+(?:,\d+)?%) sobre o valor de arrematação", t
    )
    if taxa:
        l.taxa(r, "Comissão " + taxa[1])
    etapa = re.search(
        r"ÚNICO LEILÃO\s+[^\n]+\s+Valor inicial:\s*(" + l.DINHEIRO + r")\s+ENCERRADO", t
    )
    if etapa and data(etapa[0]) == dia:
        r.inicial = l.reais(etapa[1])
        final = re.search(
            r"\nVENDIDO\s+MAIOR LANCE \(1º LEILÃO\)\s+(?:por [^\n]+\n)?("
            + l.DINHEIRO
            + r")\s",
            t,
        )
        if (
            final
            and r.situacao == "vendido"
            and r.total_lances != 0
            and l.reais(final[1]) == r.atual
        ):
            r.arrematacao = r.atual
    bloco = s.select_one(".v2-seo-snapshot h2")
    descricao = (
        bloco.find_next_sibling() if bloco and l.texto(bloco) == "Descrição" else None
    )
    r.configuracao = l.config.extrair(
        titulo + " " + (l.texto(descricao) if descricao else ""), dia
    )
    return l.conferir(r, lote, titulo)


def justo(rota, abrir, render, hoje):
    evento = re.fullmatch(ROTA, rota)[1]
    s = abrir(l.JUSTO + "leilao/" + rota)
    info = campos(s)
    dia = data(info["Data"])
    if not periodo(dia, hoje) or info["Status"] != "encerrado":
        return []
    links = s.select('.v2-seo-snapshot a[href^="/lote/"]')
    if len(links) != int(info["Lotes"]):
        raise ValueError("Evento incompleto")
    leituras = []
    for a in links:
        if nome := l.identificar(l.texto(a)):
            codigo = re.fullmatch("/lote/" + ROTA, a["href"])[1]
            lote = l.Lote("lance_justo", codigo, nome, evento)
            r = detalhe_justo(lote, rota, dia, abrir(lote.url), render(lote.url))
            if descricao := s.select_one(".v2-seo-snapshot p"):
                r.prova = l.classificar(l.texto(descricao), "descrição do evento")
            leituras.append((lote, r))
    return leituras


def evento(fonte, rota, abrir, hoje, render=renderizar):
    if fonte == "lance_justo":
        return justo(rota, abrir, render, hoje)
    leituras = []
    for lote in l.catalogo_evento(fonte, rota, abrir):
        r = l.gutemberg(lote, abrir(lote.url))
        if not r.data_evento:
            raise ValueError("Data ausente")
        if periodo(r.data_evento, hoje):
            leituras.append((lote, r))
    return leituras


def registrar(db, fonte, agenda):
    with db.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO leilao_arquivos(fonte,rota,prioridade) VALUES (%s,%s,%s)
            ON CONFLICT DO NOTHING""",
            [(fonte, k, v) for k, v in agenda.items()],
        )


def concluir(db, fonte, rota, leituras, agora, erro=None):
    prazo = timedelta(days=1 if fonte == "mega" and int(rota) <= 4 else 30)
    for lote, r in leituras:
        h.armazenar(db, lote, r, agora)
        if fonte != "gutemberg":
            # As novas fontes revisam o evento inteiro pela fila de arquivos.
            db.execute(
                """UPDATE leilao_lotes SET rever_em=NULL
              WHERE (fonte,evento,codigo)=(%s,%s,%s)""",
                (fonte, r.evento, lote.codigo),
            )
        if (agora.date() - r.data_evento).days <= 14:
            prazo = timedelta(days=1)
    if erro:
        prazo = timedelta(hours=12)
    db.execute(
        """UPDATE leilao_arquivos SET consultado_em=%s,rever_em=%s,
      fichas=coalesce(%s,fichas),vendas_com_preco=coalesce(%s,vendas_com_preco),erro=%s
      WHERE fonte=%s AND rota=%s""",
        (
            agora,
            agora + prazo,
            None if erro else len(leituras),
            None if erro else sum(r.arrematacao is not None for _, r in leituras),
            erro,
            fonte,
            rota,
        ),
    )


def bloqueado(exc):
    return (
        isinstance(exc, PermissionError)
        or isinstance(exc, HTTPError)
        and exc.code in (401, 403, 429)
    )


def coletar(
    fonte,
    agora,
    limite,
    ler=ler_ficha,
    render=renderizar,
    *,
    descoberta=agenda,
    leitor=None,
    tamanho=6,
):
    def abrir(url):
        if monotonic() >= limite:
            raise TimeoutError
        return BeautifulSoup(ler(url), "html.parser")

    chave = "arquivo_" + fonte
    janela = agora.replace(minute=0, second=0, microsecond=0)
    with transacao() as db:
        if not db.execute(
            """INSERT INTO leilao_coletas(janela,fonte) VALUES (%s,%s)
            ON CONFLICT DO NOTHING RETURNING 1""",
            (janela, chave),
        ).fetchone():
            return {"repetida": True}
        descobrir = not db.execute(
            """SELECT 1 FROM leilao_coletas WHERE fonte=%s AND catalogo
          AND janela>=%s""",
            (chave, janela.replace(hour=0)),
        ).fetchone()

    erro = None
    catalogo = False
    parar = False
    if descobrir:
        try:
            itens = descoberta(fonte, abrir, agora.date())
            with transacao() as db:
                registrar(db, fonte, itens)
            catalogo = True
        except h.FALHAS as exc:
            erro = type(exc).__name__
            parar = bloqueado(exc)
    with transacao() as db:
        fila = db.execute(
            """SELECT rota FROM leilao_arquivos WHERE fonte=%s AND rever_em<=now()
            ORDER BY prioridade,rever_em,rota LIMIT %s""",
            (fonte, tamanho),
        ).fetchall()
    fichas = falhas = 0
    for (rota,) in fila:
        if parar or monotonic() >= limite:
            break
        try:
            leituras = (
                leitor(fonte, rota, abrir, agora.date(), limite)
                if leitor
                else evento(fonte, rota, abrir, agora.date(), render)
            )
            with transacao() as db:
                concluir(db, fonte, rota, leituras, datetime.now(FUSO))
            fichas += len(leituras)
        except (*h.FALHAS, h.DataError, h.IntegrityError) as exc:
            erro = type(exc).__name__
            falhas += 1
            parar = bloqueado(exc)
            with transacao() as db:
                concluir(db, fonte, rota, [], datetime.now(FUSO), erro)
    with transacao() as db:
        db.execute(
            """UPDATE leilao_coletas SET catalogo=%s,fichas=%s,falhas=%s,
           erro=%s,concluida_em=clock_timestamp() WHERE janela=%s AND fonte=%s""",
            (catalogo, fichas, falhas, erro, janela, chave),
        )
    return "erro" if erro else {"fichas": fichas}


def nuvem(_dia=None):
    agora = datetime.now(FUSO)
    limite = monotonic() + 195
    with ThreadPoolExecutor(max_workers=3) as pool:
        tarefas = {f: pool.submit(coletar, f, agora, limite) for f in FONTES}
        return {f: t.result() for f, t in tarefas.items()}
