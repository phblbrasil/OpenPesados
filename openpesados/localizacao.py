"""Confere a UF publicada no anúncio sem transferir o endereço da revenda ao veículo."""

import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from time import monotonic
from unicodedata import normalize
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from .amostragem import linhas_dia
from .anuncios import FONTES
from .estoques import sessao
from .fontes_axor import FONTES as AXOR
from .geografia import REGIOES, SIGLAS
from .historico import FUSO
from .maquinas import BASE, dados
from .normalizacao import modelo_estoque, tracao

TABELAS = {
    "verificacoes_uf": (
        "dia",
        "fonte",
        "codigo",
        "verificado_em",
        "uf_confirmada",
        "uf_comercial",
        "criterio_uf",
        "evidencia_url",
    )
}


def inserir(tabela, marcador):
    colunas = TABELAS[tabela]
    return f"INSERT INTO {tabela} ({','.join(colunas)}) VALUES ({','.join([marcador] * len(colunas))})"


def gravar(db, lote, marcador="?"):
    with closing(db.cursor()) as cur:
        cur.executemany(
            inserir("verificacoes_uf", marcador) + " ON CONFLICT DO NOTHING", lote
        )


def pendentes(db, dia, marcador="?"):
    itens = [
        r for r in linhas_dia(db, dia, marcador) if not r["uf"] and not r["criterio_uf"]
    ]
    anteriores = db.execute(
        f"""SELECT fonte,codigo,evidencia_url FROM verificacoes_uf
        WHERE dia<{marcador} AND criterio_uf='mesma_ficha' ORDER BY dia""",
        (dia,),
    )
    return itens, {(f, c): url for f, c, url in anteriores}


def sigla(texto):
    s = (
        normalize("NFKD", texto or "")
        .encode("ascii", "ignore")
        .decode()
        .upper()
        .strip()
    )
    return s if s in REGIOES else SIGLAS.get(s, "")


def comercial(ficha):
    ufs = set()
    for script in ficha.select('script[type="application/ld+json"]'):
        try:
            obj = json.loads(script.get_text())
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        tipos = obj.get("@type", [])
        if tipos == "AutoDealer" or isinstance(tipos, list) and "AutoDealer" in tipos:
            uf = sigla((obj.get("address") or {}).get("addressRegion"))
            if uf in REGIOES:
                ufs.add(uf)
    return ufs.pop() if len(ufs) == 1 else ""


def unidade_caminho(r, ficha):
    props = dados(ficha)
    veiculo = props["dynamicPageContent"]
    ids = veiculo.get("unit") or []
    if (
        len(ids) != 1
        or veiculo["slug"] != urlsplit(r["url"]).path.split("/")[-1]
        or r["modelo"] != "DAF/" + veiculo["model"]
        or veiculo["km"] != r["km"]
        or r["ano_informado"]
        not in (veiculo["model-year"], veiculo["fabrication-year"])
    ):
        return ""
    return next(
        (sigla(u["state"]) for u in props["metadata"]["units"] if u["id"] == ids[0]), ""
    )


def ficha_compartilhada(r, ficha, url, ler):
    partes = urlsplit(url)
    caminho = partes.path.strip("/").split("/")
    if (
        not url.startswith(BASE + "veiculo/")
        or partes.query
        or partes.fragment
        or len(caminho) < 8
        or any(z in (".", "..", "") for z in caminho)
        or caminho[-1] != r["codigo"]
        or caminho[2].upper() not in REGIOES
    ):
        return ""
    portal = BeautifulSoup(ler(url), "html.parser")
    a = dados(portal)["veiculo"]
    uf = a["siglaEstado"]
    # A imagem é conferida pelo endereço já publicado na ficha, sem baixar o arquivo.
    if not (
        str(a["id"]) == r["codigo"]
        and a["indPublicado"]
        and a["indAtivo"]
        and a["indComercializar"] == "V"
        and urljoin(BASE, a["urlVeiculoPortal"]) == url
        and uf == caminho[2].upper()
        and modelo_estoque(a["modelo"]["dscModelo"]) == r["modelo"]
        and int(a["anoModelo"]) == r["ano_informado"]
        and tracao(a["tracao"] or "") == r["tracao"]
        and int(a["nroKilometragem"] or 0) == (r["km"] or 0)
        and (a["vlrPreco"] or 0) == (r["valor_exibido_brl"] or 0)
        and a["urlFotoPrincipal"]
        and ficha.find("meta", property="og:image", content=a["urlFotoPrincipal"])
    ):
        return ""
    return uf


def avaliar(r, referencia, ler):
    fonte = r["fonte"]
    if fonte not in FONTES and fonte not in AXOR:
        return "", "", "sem_indicacao", r["url"]
    origem = FONTES[fonte].url if fonte in FONTES else AXOR[fonte][2]
    partes = urlsplit(r["url"])
    if partes.scheme != "https" or partes.netloc != urlsplit(origem).netloc:
        raise ValueError("Revenda inesperada")
    ficha = BeautifulSoup(ler(r["url"]), "html.parser")
    uf_loja = comercial(ficha)
    if fonte == "uberlandia" and any(
        re.search(
            r"\bUberlândia\s*/\s*MG\b", " ".join(n.stripped_strings), re.IGNORECASE
        )
        for n in ficha.select("address")
    ):
        uf_loja = "MG"
    if fonte == "caminho" and (unidade := unidade_caminho(r, ficha)):
        return "", unidade, "unidade", r["url"]
    if partes.path.lower().endswith("/detalhesveiculo.aspx"):
        titulo = " ".join(ficha.h1.stripped_strings) if ficha.h1 else ""
        if (
            parse_qs(partes.query).get("veiculo") != [r["codigo"]]
            or not titulo.endswith("/" + str(r["ano_informado"]))
            or modelo_estoque(titulo.rsplit(" ", 1)[0]) != r["modelo"]
        ):
            return "", "", "conflito", r["url"]
        bloco = ficha.select_one("#body_divDetalhes")
        texto = " ".join(bloco.stripped_strings) if bloco else ""
        indicadas = {
            u
            for u in re.findall(
                r"\bLOCAL\s*:\s*[A-ZÀ-Ü .]{2,42}?\s*[-/]\s*([A-Z]{2})\b", texto.upper()
            )
            if u in REGIOES
        }
        confirmada = (
            ficha_compartilhada(r, ficha, referencia, ler) if referencia else ""
        )
        if len(indicadas) > 1 or (
            indicadas and confirmada and confirmada not in indicadas
        ):
            return "", uf_loja, "conflito", r["url"]
        if confirmada:
            return confirmada, uf_loja, "mesma_ficha", referencia
        if indicadas:
            return indicadas.pop(), uf_loja, "local_explicito", r["url"]
    return "", uf_loja, "revenda" if uf_loja else "sem_indicacao", r["url"]


def verificar(itens, referencias, registrar, *, janela=None, leitor=sessao):
    """O cron reabre os dois lados de cada vínculo. Nunca copia uma UF de outro dia."""
    inicio = monotonic()
    lotes = defaultdict(list)
    for r in itens:
        lote = (
            "portal"
            if (r["fonte"], r["codigo"]) in referencias
            else urlsplit(r["url"]).netloc
        )
        lotes[lote].append(r)

    def verificar_lote(par):
        chave, ofertas = par
        ler = leitor()
        linhas = []
        erro = False
        for r in ofertas:
            if janela and monotonic() - inicio >= janela:
                return chave, "pendente", linhas
            try:
                resultado = avaliar(r, referencias.get((r["fonte"], r["codigo"])), ler)
            except Exception as e:  # noqa: BLE001 — falhas de rede não contam como ausência de UF
                erro = True
                if isinstance(e, PermissionError) or getattr(e, "code", 0) in (
                    403,
                    429,
                ):
                    break
                continue
            linhas.append(
                (
                    r["dia"],
                    r["fonte"],
                    r["codigo"],
                    datetime.now(FUSO).isoformat(),
                    *resultado,
                )
            )
        return chave, "erro" if erro else len(linhas), linhas

    resultado = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for chave, status, linhas in pool.map(verificar_lote, lotes.items()):
            if linhas:
                registrar(linhas)
            resultado[chave] = status
    return resultado


def descobrir(itens, ler):
    """Usar os filtros públicos de modelo, UF e cidade para procurar o mesmo código."""
    from .buscas_regionais import rotas

    alvos = {
        r["codigo"]: r for r in itens if "/detalhesveiculo.aspx" in r["url"].lower()
    }
    modelos = {r["modelo"] for r in alvos.values()}
    referencias = {}

    def conferir(url):
        pagina = BeautifulSoup(ler(url), "html.parser")
        vitrine = dados(pagina)
        links = {urljoin(BASE, a["href"]) for a in pagina.select("a[href]")}
        for veiculo in vitrine.get("veiculos", []):
            codigo = str(veiculo["id"])
            ref = urljoin(BASE, veiculo["urlVeiculoPortal"])
            if codigo in alvos and ref in links:
                referencias[alvos[codigo]["fonte"], codigo] = ref
        return pagina, vitrine

    def cidade(s):
        return re.sub(
            "[^a-z0-9]",
            "",
            normalize("NFKD", s).encode("ascii", "ignore").decode().lower(),
        )

    filtros = []
    for b in rotas():
        if b["fonte"] != "maquinas" or b["modelo"] not in modelos:
            continue
        pagina, vitrine = conferir(b["url"])
        if len(vitrine["filtro"]) <= 20:
            continue
        for a in pagina.select('a[href^="venda-em-"]'):
            m = re.fullmatch(
                r"venda-em-([\w%-]+)-"
                + b["uf"].lower()
                + r"/caminhao/[\w/%.-]+/modelo/"
                + re.escape(b["busca"]),
                a["href"],
            )
            if m:
                filtros.append(
                    (
                        b["modelo"],
                        cidade(unquote(m[1])),
                        BASE + quote(a["href"], safe="/%"),
                        vitrine["filtro"],
                    )
                )
    # Preço e tração só recortam a busca. A UF depende do confronto das duas fichas.
    pares = {
        (r["modelo"], r["tracao"], r["valor_exibido_brl"] or 0)
        for r in alvos.values()
        if (r["fonte"], r["codigo"]) not in referencias
    }
    for modelo, local, url, opcoes in filtros:
        if any(
            cidade(o["Cidade"]) == local
            and (modelo, tracao(o["Tracao"] or ""), o["Preco"] or 0) in pares
            for o in map(json.loads, opcoes)
        ):
            conferir(url)
    return referencias


def main():
    """Rodada manual antes da verificação diária, com descoberta de novos vínculos."""
    import argparse
    import os

    from . import historico

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, transacao

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        with transacao() as db:
            itens, referencias = pendentes(db, dia, "%s")
    else:
        with closing(historico.conectar()) as db:
            itens, referencias = pendentes(db, dia)

    def registrar(lote):
        if args.supabase:
            with transacao() as banco:
                gravar(banco, lote, "%s")
        else:
            with closing(historico.conectar()) as banco, banco:
                gravar(banco, lote)

    if itens:
        referencias.update(descobrir(itens, sessao()))
    resultado = verificar(itens, referencias, registrar)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
