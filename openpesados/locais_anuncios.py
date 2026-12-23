"""Localizar apenas com evidência da própria oferta e UF consistente."""

import hashlib
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.client import HTTPException
from time import monotonic
from unicodedata import normalize
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from .descricoes import ler_ficha, validar_url
from .frotistas import UNIDAS, VAMOS
from .geografia import ESTADOS
from .marketplaces import produto_trucadao
from .portais_regionais import dados
from .serie_renavam import geografia

FALHAS = (OSError, HTTPException, AttributeError, LookupError, ValueError, TypeError)
CAMPOS = ("fonte", "codigo", "modelo", "url", "uf")
FONTES = (
    "vamos",
    "napista",
    "trucadao",
    "unidas",
    "selectrucks",
    "mfrural",
    "vendatruck",
)


def limpo(s):
    return re.sub(
        "[^A-Z0-9]", "", normalize("NFKD", s.upper()).encode("ascii", "ignore").decode()
    )


@lru_cache(maxsize=1)
def indice():
    codigos = {}
    for (uf, bruto), (codigo, nome) in geografia().items():
        for rotulo in (nome, bruto):
            chave = uf, limpo(rotulo)
            if codigos.setdefault(chave, codigo) != codigo:
                codigos[chave] = None
    return codigos


def ibge(uf, cidade):
    return indice().get((uf, limpo(cidade)))


def via_url(url, uf, codigo):
    u = urlsplit(url)
    if u.hostname == "www.socaminhoesvirtual.com.br":
        p = u.path.strip("/").split("/")
        if len(p) > 4 and p[0] == "caminhao" and p[2].upper() == uf and p[-1] == codigo:
            return ibge(uf, p[1])
    if u.hostname == "voraxmaquinas.emestoque.com.br":
        m = re.fullmatch(
            r"/anuncio/(\d+)-.*-(?:19|20)\d{2}-([a-z-]+)-([a-z]{2})", u.path
        )
        if m and m[3].upper() == uf and m[1] == codigo:
            return ibge(uf, m[2])
    if u.hostname not in {
        "www.maquinasdeconstrucao.com.br",
        "www.caminhoesecarretas.com.br",
    }:
        return None
    p = unquote(u.path).strip("/").split("/")
    if len(p) > 4 and p[0] == "veiculo" and p[2].upper() == uf and p[-1] == codigo:
        return ibge(uf, p[1])


def chave(r):
    return tuple(r[k] for k in CAMPOS)


def por_ficha(r):
    f, codigo, _, url, uf = chave(r)
    if not validar_url(r):
        return None
    if f in ("selectrucks", "mfrural", "vendatruck"):
        p = BeautifulSoup(ler_ficha(url), "html.parser")
        if f == "selectrucks":
            m = re.search(
                r" Seminovo em (.+), " + uf + r" \| SelecTrucks$",
                p.title.get_text(strip=True),
            )
            if m:
                return ibge(uf, m[1])
        elif f == "mfrural":
            local = p.select_one(".tipo-cidade")
            if local:
                for t in local.stripped_strings:
                    if t.endswith("/" + uf):
                        return ibge(uf, t[:-3])
        else:
            local = p.select_one(".bb-loc")
            if local and local.get_text(strip=True).endswith(" - " + uf):
                return ibge(uf, local.get_text(strip=True)[:-5])
    if f == "napista" and url == "https://napista.com.br/anuncios/" + codigo:
        a = dados(BeautifulSoup(ler_ficha(url), "html.parser"))["offer"]["offer"]
        if (
            a["id"] == codigo
            and a["status"] == "PUBLISHED"
            and a["location"]["uf"] == uf
        ):
            return ibge(uf, a["location"]["city"])
    if (
        f == "trucadao"
        and url.startswith("https://www.trucadao.com.br/")
        and url.endswith("/" + codigo)
    ):
        p = produto_trucadao(BeautifulSoup(ler_ficha(url), "html.parser"), url, codigo)
        local = [
            t["value"] for t in p["additionalProperty"] if t["name"] == "Localização"
        ]
        if (
            len(local) == 1
            and p["offers"].get("availability") == "https://schema.org/InStock"
        ):
            return cidade_trucadao(uf, local[0])


def cidade_trucadao(uf, local):
    nome, sep, estado = local.rpartition(",")
    if sep and limpo(estado) == limpo(ESTADOS[uf]):
        return ibge(uf, nome)


def cidade_vamos(uf, local):
    if local.endswith(f" ({uf})"):
        return ibge(uf, local[:-5])


def vamos(pendentes, limite):
    interesse = {(x["codigo"], x["url"]): x for x in pendentes}
    for i in range(1, 65):
        if not interesse or monotonic() >= limite:
            return
        u = VAMOS + (f"/pagina/{i}" if i > 1 else "")
        pagina = BeautifulSoup(ler_ficha(u), "html.parser")
        itens = pagina.select("article.est-card")
        if not itens:
            raise ValueError("Vitrine Vamos sem cartões")
        for a in itens:
            link = a.select_one("a.est-cta[href]")
            local = a.select_one(".est-loc")
            if link and local:
                r = interesse.pop(
                    (a.get("data-id"), "https://vamos.com.br" + link["href"]), None
                )
                if r:
                    yield chave(r), cidade_vamos(r["uf"], local.get_text(strip=True))
        if not pagina.select_one(f'a[href="/seminovos-vamos/pagina/{i + 1}"]'):
            return


def unidas(pendentes, limite):
    interesse = {(x["codigo"], x["url"]): x for x in pendentes}
    u = UNIDAS
    for i in range(1, 65):
        if not interesse or monotonic() >= limite:
            return
        pagina = BeautifulSoup(ler_ficha(u), "html.parser")
        itens = pagina.select("a.div-card-caminhao[href]")
        if not itens:
            raise ValueError("Sem cartões da Unidas")
        for a in itens:
            url = "https://seminovospesados.unidas.com.br" + a["href"]
            codigo = hashlib.sha256(a["href"].encode()).hexdigest()
            r = interesse.pop((codigo, url), None)
            local = a.select_one(".div-attribute")
            if r and local:
                campos = list(local.stripped_strings)
                if len(campos) == 2 and campos[1] == r["uf"]:
                    yield chave(r), ibge(r["uf"], campos[0])
        prox = pagina.select_one(".w-pagination-wrapper a.w-pagination-next[href]")
        if not prox or not re.fullmatch(
            r"\?[0-9a-f]+_page=" + str(i + 1), prox["href"]
        ):
            return
        u = UNIDAS + prox["href"]


def pesquisar(fonte, amostra, cache, limite):
    lista = [
        r
        for r in amostra
        if r["fonte"] == fonte and r["uf"] in ESTADOS and chave(r) not in cache
    ]
    novas = {}
    erros = Counter()
    if fonte in ("vamos", "unidas"):
        listar = vamos if fonte == "vamos" else unidas
        try:
            for k, c in listar(lista, limite):
                if c:
                    novas[k] = c
        except FALHAS as exc:
            erros[type(exc).__name__] += 1
    else:
        for r in lista[:60]:
            if monotonic() >= limite or sum(erros.values()) >= 5:
                break
            try:
                if c := por_ficha(r):
                    novas[chave(r)] = c
            except FALHAS as exc:
                erros[type(exc).__name__] += 1
                if isinstance(exc, PermissionError) or getattr(exc, "code", None) in (
                    403,
                    429,
                ):
                    break
    if erros:
        print(fonte, dict(erros))
    return novas, sum(erros.values())


def complementar(dia, amostra, cache):
    limite = monotonic() + 155
    with ThreadPoolExecutor(max_workers=len(FONTES)) as executor:
        tarefas = [
            executor.submit(pesquisar, f, amostra, cache, limite) for f in FONTES
        ]
    erros = 0
    for tarefa in tarefas:
        novas, n = tarefa.result()
        erros += n
        gravar(dia, novas)
    return erros


def gravar(dia, novas):
    from .postgres import transacao

    if novas:
        with transacao() as db, db.cursor() as cur:
            cur.executemany(
                """INSERT INTO locais_anuncios
                (fonte,codigo,modelo,url,uf,dia,codigo_ibge)
                VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                [(*k, dia, c) for k, c in novas.items()],
            )


def anteriores(db, dia):
    return {
        tuple(r[:5]): r[5]
        for r in db.execute(
            """
        SELECT fonte,codigo,modelo,url,uf,codigo_ibge FROM locais_anuncios
        WHERE dia BETWEEN %s::date-6 AND %s::date ORDER BY dia""",
            (dia, dia),
        )
    }


def localizar(db, dia, amostra):
    cache = anteriores(db, dia)
    links = {
        (f, c): u
        for f, c, u in db.execute(
            """SELECT fonte,codigo,evidencia_url FROM verificacoes_uf
               WHERE dia=%s AND criterio_uf='mesma_ficha'""",
            (dia,),
        )
    }
    for r in amostra:
        f, c, _, url, uf = chave(r)
        direto = via_url(url, uf, c)
        # ficha_reche valida o endereço da unidade ligada ao anúncio contra o JSON-LD da loja.
        if (
            f == "reche_am"
            and uf == "AM"
            and url == "https://recheseminovos.com.br/estoque/" + c
        ):
            direto = ibge(uf, "Manaus")
        replica = via_url(links.get((f, c), ""), uf, c)
        candidatos = {v for v in [direto, replica, cache.get(chave(r))] if v}
        r["codigo_ibge"] = candidatos.pop() if len(candidatos) == 1 else ""
        r["metodo"] = (
            (
                "loja_verificada"
                if f == "reche_am" and direto
                else "url"
                if direto
                else "mesma_ficha"
                if replica
                else "portal"
            )
            if r["codigo_ibge"]
            else ""
        )
    return amostra
