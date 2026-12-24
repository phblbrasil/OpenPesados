"""Consultas públicas. O navegador usa apenas as tabelas e links visíveis."""

import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from time import monotonic, sleep
from urllib.error import HTTPError

from . import arquivos_leiloes as a
from . import pregoes as p
from .chromium import DRIVER, navegador
from .descricoes import ler_ficha, verificar_acesso
from .historico import FUSO
from .postgres import transacao

# Enquanto a fonte não expuser os dados, medir acesso separadamente da coleta.
ACESSO = {
    "superbid": "https://www.superbid.net/",
    "copart": "https://www.copart.com.br/lot/1202441",
    "viatrucks": "https://lp.viatrucks.com.br/seminovos",
}


@contextmanager
def pagina(url):
    verificar_acesso(url)
    with navegador(empacotado=url.startswith(p.FREITAS) and DRIVER.is_file()) as b:
        from playwright.sync_api import Error

        try:
            page = b.new_page()
            res = page.goto(url, wait_until="domcontentloaded", timeout=24000)
            if not res or res.status != 200 or page.url != url:
                raise ValueError("Página indisponível")
            page.set_default_timeout(12000)
            yield page
        except Error as exc:
            raise ValueError("Tabela indisponível") from exc


def agenda_sodre():
    with pagina(p.SODRE + "?auctions=encerrados") as page:
        links = page.locator('a[href$="/lotes-encerrados"]')
        links.first.wait_for()
        return {
            m[1]: 0
            for texto, url in links.evaluate_all(
                "els=>els.map(e=>[e.innerText,e.href])"
            )
            if "CAMINH" in texto.upper()
            and re.search(r"\d\d/\d\d/2[56] ", texto)
            and (
                m := re.fullmatch(re.escape(p.SODRE) + r"/(\d+)/lotes-encerrados", url)
            )
        }


def ler_sodre(evento, hoje, limite):
    with pagina(p.sodre_url(evento)) as page:
        page.wait_for_function(
            r"() => /[1-9]\d* lotes? encontrados?/i.test(document.body.innerText)"
        )
        page.locator("table tbody tr td:nth-child(4)").first.wait_for()
        intro = page.locator("body").inner_text().split("Situação")[0]
        n = int(re.search(r"(\d+) lotes? encontrados?", intro, re.IGNORECASE)[1])
        if n > 1500:
            raise ValueError("Limite de lotes")
        rows = page.locator("table tbody tr")
        while (i := rows.count()) < n:
            if monotonic() >= limite:
                raise TimeoutError
            rows.last.scroll_into_view_if_needed()
            sleep(1.1)
            rows.nth(i).wait_for(state="attached")
        # A quinta coluna identifica o participante e não entra na extração.
        itens = rows.evaluate_all(
            "els=>els.map(e=>[...e.cells].slice(0,4).map(x=>x.innerText))"
        )
        return p.sodre(evento, intro, itens, hoje)


def agenda_freitas():
    itens = dict.fromkeys(p.CATALOGOS, 0)
    with pagina(p.FREITAS) as page:
        links = page.locator('a[href*="Lotes?leilaoId="]')
        links.first.wait_for()
        for texto, url in links.evaluate_all(
            "els=>els.map(e=>[e.parentElement.innerText,e.href])"
        ):
            m = re.fullmatch(
                re.escape(p.FREITAS) + r"Leiloes/Lotes\?leilaoId=(\d+)", url
            )
            if m and re.search("caminh", texto, re.IGNORECASE):
                itens[m[1]] = 1
    return itens


def descobrir(fonte, abrir, hoje):
    if fonte == "sodre":
        return agenda_sodre()
    if fonte == "freitas":
        return agenda_freitas()
    # O arquivo da Mega intercala imóveis e veículos em páginas de 48 itens.
    s = abrir(p.MEGA)
    total = int(re.search(r"Página 1 de (\d+)", p.l.texto(s))[1])
    return {str(n): int(n > 4) for n in range(1, min(120, total) + 1)}


def ler_evento(fonte, rota, abrir, hoje, limite):
    if fonte == "sodre":
        return ler_sodre(rota, hoje, limite)
    if fonte == "mega":
        return p.mega_pagina(int(rota), abrir, hoje)
    if rota not in p.CATALOGOS:
        if not rota.isdecimal():
            raise ValueError("Evento inválido")
        with pagina(p.FREITAS + "Leiloes/Lotes?leilaoId=" + rota) as page:
            page.locator('a[href="' + p.pdf(rota) + '"]').first.wait_for()
    return p.freitas(rota, p.paginas(rota), hoje)


def monitorar(fonte, agora, ler=ler_ficha):
    chave = "acesso_" + fonte
    janela = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    with transacao() as db:
        if not db.execute(
            """INSERT INTO leilao_coletas(janela,fonte) VALUES (%s,%s)
              ON CONFLICT DO NOTHING RETURNING 1""",
            (janela, chave),
        ).fetchone():
            return "verificado"
    try:
        html = ler(ACESSO[fonte])
        estado = "revisar_acesso"
        if len(html) < 300 or re.search(
            r"incapsula|access denied|captcha|request unsuccessful", html, re.IGNORECASE
        ):
            estado = "bloqueado"
    except HTTPError as exc:
        estado = "HTTP_" + str(exc.code)
    except a.h.FALHAS as exc:
        estado = type(exc).__name__
    with transacao() as db:
        db.execute(
            """UPDATE leilao_coletas SET erro=%s,concluida_em=clock_timestamp()
                   WHERE janela=%s AND fonte=%s""",
            (estado, janela, chave),
        )
    return estado


def nuvem(_dia=None):
    agora = datetime.now(FUSO)
    limite = monotonic() + 190
    fontes = ["mega", "freitas"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        tarefas = {
            f: pool.submit(
                a.coletar,
                f,
                agora,
                limite,
                descoberta=descobrir,
                leitor=ler_evento,
                tamanho=2 if f == "mega" else 1,
            )
            for f in fontes
        }
        tarefas.update({f: pool.submit(monitorar, f, agora) for f in ACESSO})
        return {f: t.result() for f, t in tarefas.items()}


def local():
    """Rotina da Sodré no Chromium da estação de coleta."""
    from dotenv import load_dotenv

    load_dotenv(".env.local")
    return a.coletar(
        "sodre",
        datetime.now(FUSO),
        monotonic() + 520,
        descoberta=descobrir,
        leitor=ler_evento,
        tamanho=3,
    )


if __name__ == "__main__":
    resultado = local()
    print(resultado)
    if resultado == "erro":
        raise SystemExit(1)
