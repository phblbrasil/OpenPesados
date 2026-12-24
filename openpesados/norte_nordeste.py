"""Rodada complementar nos catálogos renderizados e nas concessionárias do Norte e Nordeste."""

import argparse
import json
import re
from contextlib import closing
from datetime import datetime
from urllib.parse import urlencode, urljoin
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from . import carajas, historico, localizacao, para, regional, terceirizadas
from .amostragem import base_frota, linhas_dia
from .estoques import sessao
from .fontes import verificar_acesso
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .normalizacao import tracao
from .portais_regionais import identificar
from .ranking import segmentos_mercado
from .vitrines import CAVALO, INDEFINIDO, RIGIDO

QT = "https://querotruck.com.br/"
CARAJAS = carajas.CONSULTAS | terceirizadas.CONSULTAS
SCV = "https://www.socaminhoesvirtual.com.br/"
TRACBEL = "https://seminovos.tracbel.com.br/arrematar/veiculos"
AVANTHY = "https://www.avanthycaminhoes.com.br/semi-novos"
ESTADOS = {uf for uf, reg in REGIOES.items() if reg in ("Norte", "Nordeste")}
TERMOS = (
    "FH-540",
    "FH-460",
    "FH-500",
    "XF 530",
    "11-180",
    "17-210",
    "26-260",
    "25-420",
    "29-520",
    "26-320",
    "Atego 1719",
    "Atego 2429",
    "3344",
    "XF 480",
    "R 460",
    "R 560",
    "VM 290",
    "VM 360",
    "1117",
    "9-180",
    "18-260",
    "3033",
    "Axor",
    "R 420",
    "R 450",
    "R 540",
    "31-320",
    "30-320",
    "Accelo 817",
)
ALVO = re.compile(
    r"FH|VM|XF|11[-.]?180|17[-.]?210|26[-.]?(260|320)|25[-.]?420|29[-.]?520|9[-.]?180|18[-.]?260|ATEGO|ACCELO|AXOR|R[ -]?(420|450|460|540|560)|3[01][-.]?320|817|METEOR|3344|2545|1719|3033|2429|1117",
    re.IGNORECASE,
)


def item(
    url, codigo, modelo, uf, nome, ano, km, preco, tipo=INDEFINIDO, tipo_ano="informado"
):
    return {
        "url": url,
        "codigo": codigo,
        "modelo": modelo,
        "uf": uf,
        "ano_informado": int(ano),
        "tipo_ano": tipo_ano,
        "tracao": tracao(nome, piloto=False),
        "carroceria": "",
        "tipo_veiculo": tipo,
        "km": int(str(km).replace(".", "")) or None,
        "exibido_centavos": preco,
    }


def modelo_qt(titulo, descricao):
    marca = re.sub(r"(?<=\d)-(?=\d{3}\b)", ".", titulo.upper())
    marca = re.sub(r"\b(FTT|FTS)(?=\d)", r"\1 ", marca)
    if m := identificar(marca):
        return m
    # No QueroTruck, a versão de muitos Mercedes consta apenas no texto da ficha.
    if marca.startswith("MERCEDES-BENZ"):
        familias = re.findall(r"\b(ATEGO|ACCELO|AXOR)\b", marca)
        numeros = set(
            re.findall(
                r"\b(?:ATEGO|ACCELO|AXOR)[ -]*(\d{4}|817(?: ?S\b)?)", descricao.upper()
            )
        )
        if len(familias) == 1 and len(numeros) == 1:
            return identificar(marca + " " + numeros.pop())
    return None


def conferir_qt(url, cartao, ficha, *, nacional=False):
    codigo = url.rsplit("-", 1)[-1]
    titulo = texto(ficha.h1)
    corpo = texto(ficha)
    ano = re.search(r"Características Ano (\d{4}) Quilometragem ([\d.]+) km", corpo)
    local = re.search(r"Endereço ([\w .'-]+)/([A-Z]{2})\b", corpo)
    if (
        not ano
        or not local
        or local[2] not in (REGIOES if nacional else ESTADOS)
        or not cartao.endswith(f"{local[1]} - {local[2]}")
        or f"Código : {codigo}" not in corpo
        or codigo not in cartao
        or not titulo.endswith("• " + ano[1])
        or titulo.split(" • ")[0] not in cartao
        or ano[2] + " km" not in cartao
        or ("Usado" not in corpo and not (nacional and "Seminovo" in corpo))
    ):
        return None
    descricao = corpo.partition("Descrição do vendedor ")[2].split(
        "Características Ano"
    )[0]
    modelo = modelo_qt(titulo, descricao)
    if not modelo:
        return None
    preco = valor(cartao)
    if preco:
        produtos = [
            o
            for s in ficha.select('script[type="application/ld+json"]')
            if isinstance((o := json.loads(s.get_text())), dict)
            and o.get("@type") == "Product"
        ]
        if len(produtos) != 1:
            return None
        prod = produtos[0]
        oferta = prod["offers"]
        if (
            (
                nacional
                and oferta.get("itemCondition") != "https://schema.org/UsedCondition"
            )
            or prod["url"] != url
            or str(prod["sku"]) != codigo
            or prod["name"] != titulo.split(" • ")[0]
            or oferta["availability"] != "https://schema.org/InStock"
            or oferta["priceCurrency"] != "BRL"
            or oferta["price"] * 100 != preco
        ):
            return None
    elif "sob consulta" not in cartao.lower() or "sob consulta" not in corpo.lower():
        return None
    tipo = (
        CAVALO
        if "Início CAVALO MECÂNICO" in corpo
        else RIGIDO
        if "Início TOCO" in corpo
        else INDEFINIDO
    )
    r = item(url, codigo, modelo, local[2], titulo, ano[1], ano[2], preco, tipo)
    if nacional:
        r["cidade"] = local[1]
    return r


def querotruck(pagina, ler, vistos, uf=""):
    cards = {n["href"]: texto(n) for n in pagina.select('a[href^="/anuncio/"]')}
    if not cards and "Nenhum resultado encontrado" not in texto(pagina):
        raise ValueError("Catálogo indisponível")
    novos = []
    for href, s in cards.items():
        if not re.fullmatch(r"/anuncio/[a-z0-9-]+-\d{8}", href):
            continue
        if uf and not s.endswith(" - " + uf):
            raise ValueError("Filtro de UF divergente")
        if s[-2:] not in ESTADOS or not ALVO.search(s) or href in vistos:
            continue
        url = urljoin(QT, href)
        ficha = ler(url)
        r = conferir_qt(url, s, ficha)
        vistos.add(href)
        if r:
            novos.append(r)
    return len(cards), novos


def scv(xml, ler):
    links = {
        n.text
        for n in ElementTree.fromstring(xml).iterfind(".//{*}loc")
        if n.text and n.text.startswith(SCV + "caminhao/")
    }
    if not links:
        raise ValueError("Mapa sem ofertas")
    novos = []
    total = 0
    for url in sorted(links):
        caminho = url.removeprefix(SCV).split("/")
        if len(caminho) not in (9, 10, 11) or caminho[2].upper() not in ESTADOS:
            continue
        total += 1
        if not any(
            t.lower().replace(" ", "-") in caminho[4] or t.split()[-1] in caminho[4]
            for t in TERMOS
        ) or not re.fullmatch(r"[a-z0-9/-]+", url.removeprefix(SCV)):
            continue
        ficha = ler(url)
        nome = texto(ficha.h1)
        modelo = identificar(re.sub(r"(?<=\d)-(?=\d{3}\b)", ".", nome))
        s = texto(ficha)
        info = re.search(
            r"Salvar (\d{4})(?:/(\d{4}))? · ([\d.]+) km · ([\w .'-]+)/([A-Z]{2})", s
        )
        venda = re.search(r"Tração: [468]x[246] (R\$ [\d.]+) Fale com a revenda", s)
        if (
            not modelo
            or not info
            or not venda
            or info[5] != caminho[2].upper()
            or f"{info[4]}/{info[5]}" not in texto(ficha.title)
            or valor(texto(ficha.title)) != valor(venda[1])
            or caminho[5] != info[1]
            or re.search(
                r"veículo vendido|anúncio (?:encerrado|expirado)", s, re.IGNORECASE
            )
        ):
            continue
        novos.append(
            item(
                url,
                caminho[-1],
                modelo,
                info[5],
                nome,
                info[2] or info[1],
                info[3],
                valor(venda[1]),
                RIGIDO if "Delivery" in nome else INDEFINIDO,
            )
        )
    return total, novos


def tracbel(pagina, ler):
    cards = {
        n["href"]: texto(n.parent)
        for n in pagina.select('a[href^="/arrematar/veiculos/"]')
        if "FH-540" in texto(n)
    }
    if not cards:
        raise ValueError("Sem vitrine do FH 540")
    novos = []
    for href, s in cards.items():
        if not re.fullmatch(r"/arrematar/veiculos/[a-z0-9-]+/[a-z0-9]+", href):
            continue
        url = urljoin(TRACBEL, href)
        ficha = ler(url)
        corpo = texto(ficha)
        codigo = href.split("/")[-1]
        dados = re.search(
            r"VOLVO FH-540 GLOBETROTTER 6[xX]4 .*? (\d{4})/(\d{4}) share", corpo
        )
        local = re.search(r"location_on [\w .-]+ / ([A-Z]{2})\b", corpo)
        km = re.search(r"\bKM ([\d.]+) ", corpo)
        preco = re.search(r"ID " + codigo + r" (R\$ [\d.]+) ENVIAR MENSAGEM", corpo)
        if not (
            dados
            and km
            and local
            and preco
            and local[1] in ESTADOS
            and "SHOWROOM" in corpo
            and km[1] + " km" in s
            and dados[1] + "/" + dados[2] in s
            and s.endswith("/ " + local[1])
            and valor(preco[1]) == valor(s)
        ):
            continue
        novos.append(
            item(
                url,
                codigo,
                "VOLVO/FH 540",
                local[1],
                "6x4",
                dados[2],
                km[1],
                valor(preco[1]),
                tipo_ano="modelo",
            )
        )
    return len(cards), novos


def avanthy(pagina, ler):
    links = {
        a["href"]: texto(a.find_parent("article"))
        for a in pagina.select("article a[href]")
    }
    if not links:
        raise ValueError("Vitrine indisponível")
    novos = []
    for url, card in links.items():
        if not re.fullmatch(re.escape(AVANTHY) + r"/[a-z0-9-]+", url):
            continue
        ficha = ler(url)
        nome = texto(ficha.h1)
        modelo = identificar(re.sub(r"FH(?=\d)", "FH ", nome))
        if not modelo:
            continue
        corpo = texto(ficha)
        sobre = corpo.partition("Sobre o veículo: ")[2].partition(" Brasil")[0]
        ano = re.search(
            r"\b(?:20)?(\d{2})/(\d{2})(?:,| )\s*([\d.]+)\s*kms?\b", sobre, re.IGNORECASE
        )
        if (
            not ano
            or nome not in card
            or not valor(card)
            or valor(card) != valor(corpo)
            or "Benevides, PA" not in corpo
            or "Marabá, Pa." not in corpo
            or int(ano[2]) - int(ano[1]) not in (0, 1)
        ):
            continue
        # As duas lojas estão no Pará. A ficha não declara onde está o veículo.
        novos.append(
            item(
                url,
                url.split("/")[-1],
                modelo,
                "NI",
                re.sub(r"(\dx\d)T\b", r"\1", sobre, flags=re.IGNORECASE),
                "20" + ano[2],
                ano[3],
                valor(card),
            )
        )
    return len(links), novos


def plano(cartoes):
    from .pracas import UFS

    # O dicionário é atualizado à medida que as páginas terminam, inclusive na retomada.
    yield "avanthy", "seminovos"
    yield "tracbel", "FH 540"
    yield "scvirtual", "Norte e Nordeste"
    yield from para.CONSULTAS
    yield from CARAJAS
    for uf in UFS:
        for fonte in ("tiaomaquinas", "popagro", "napista"):
            yield fonte, "catalogo/" + uf
    for uf in (*UFS, *sorted(ESTADOS - set(UFS))):
        primeira = "uf/" + uf + "/1"
        yield "querotruck", primeira
        if cartoes.get(("querotruck", primeira), 0) >= 24:
            yield "querotruck", "uf/" + uf + "/2"
    for termo in TERMOS:
        yield "querotruck", "modelo/" + termo


def pesquisar(fonte, busca, ler, render, vistos):
    from .pracas import estadual

    if (fonte, busca) in terceirizadas.CONSULTAS:
        return terceirizadas.pesquisar(fonte, busca, ler)
    if (fonte, busca) in carajas.CONSULTAS:
        return carajas.pesquisar(fonte, busca, ler, render)
    if (fonte, busca) in para.CONSULTAS:
        return para.pesquisar(fonte, busca, ler, render, vistos)

    if fonte == "avanthy":

        def estatico(url):
            return BeautifulSoup(ler(url), "html.parser")

        return avanthy(estatico(AVANTHY), estatico)
    if fonte == "tracbel":
        return tracbel(render(TRACBEL), render)
    if fonte == "scvirtual":
        return scv(ler(SCV + "sitemap.xml"), render)
    if fonte == "querotruck":
        tipo, termo = busca.split("/", 1)
        if tipo == "modelo":
            url = QT + "anuncios?" + urlencode({"page": 1, "titleContains": termo})
            return querotruck(render(url), render, vistos)
        uf, pagina = termo.split("/")
        url = QT + f"anuncios?page={pagina}&adKindCode=truck&state={uf}"
        return querotruck(render(url), render, vistos, uf)
    return estadual(fonte, busca.split("/")[1], ler)


def coletar(
    historico_buscas,
    gravar,
    *,
    empacotado=False,
    janela=None,
    consulta=pesquisar,
    somente_carajas=False,
):
    from contextlib import ExitStack
    from time import monotonic

    from .chromium import navegador
    from .top20 import FimDaJanela

    fim = monotonic() + janela if janela else None
    cartoes = {(f, b): n for f, b, n, e in historico_buscas if e is None}
    suspensas = {f for f, _, _, e in historico_buscas if e == "AcessoRestrito"}
    baixar = sessao()
    resultado = {}
    vistos = set()
    aba = None

    def conferir_tempo():
        if fim and monotonic() >= fim:
            raise FimDaJanela

    def ler(url):
        conferir_tempo()
        return baixar(url)

    with ExitStack() as stack:

        def render(url):
            nonlocal aba
            conferir_tempo()
            if aba is None:
                browser = stack.enter_context(navegador(empacotado=empacotado))
                aba = browser.new_page()
            return renderizar(aba, url)

        roteiro = CARAJAS if somente_carajas else plano(cartoes)
        for fonte, busca in roteiro:
            if (fonte, busca) in cartoes or fonte in suspensas:
                continue
            chave = fonte + "/" + busca
            # Uma leitura integral da SOLD envolve dezenas de páginas. Se a
            # janela já está curta, avançar nos demais filtros sem reiniciá-la.
            if (
                fonte == "todosleiloes"
                and fim
                and resultado
                and fim - monotonic() < 120
            ):
                resultado[chave] = "pendente"
                continue
            # Se uma ficha falhar, ainda precisamos rever o lote inteiro em outra janela.
            lote = vistos.copy()
            try:
                conferir_tempo()
                n, itens = consulta(fonte, busca, ler, render, lote)
            except FimDaJanela:
                resultado[chave] = "pendente"
                break
            except Exception as exc:  # noqa: BLE001 — registrar a tentativa sem expor as respostas
                limitado = isinstance(exc, PermissionError) or getattr(
                    exc, "code", 0
                ) in (403, 429)
                gravar(
                    fonte,
                    busca,
                    0,
                    [],
                    "AcessoRestrito" if limitado else type(exc).__name__,
                )
                resultado[chave] = "restrito" if limitado else "erro"
                if limitado:
                    suspensas.add(fonte)
                continue
            resultado[chave] = gravar(fonte, busca, n, itens, None)
            cartoes[fonte, busca] = n
            vistos = lote
    return resultado


def historico_dia(db, dia, marcador="?"):
    if not db.execute(
        f"SELECT 1 FROM amostra_geral WHERE dia={marcador} LIMIT 1", (dia,)
    ).fetchone():
        raise ValueError("Execute primeiro a coleta diária")
    return list(
        db.execute(
            f"SELECT fonte,busca,cartoes,erro FROM buscas_regionais WHERE dia={marcador}",
            (dia,),
        )
    )


def salvar(db, dia, fonte, busca, n, itens, erro, marcador="?"):
    if erro:
        regional.registrar(
            db, dia, {"fonte": fonte, "busca": busca}, 0, [], erro, marcador
        )
        return 0
    if not itens:
        regional.registrar(
            db, dia, {"fonte": fonte, "busca": busca}, n, [], None, marcador
        )
        return 0
    return importar(db, dia, [(fonte, busca, n, itens)], marcador).get(fonte, 0)


def nuvem(dia, janela=165, *, empacotado=True, somente_carajas=False):
    from .postgres import transacao

    with transacao() as db:
        feitas = historico_dia(db, dia, "%s")

    def gravar(*args):
        with transacao() as db:
            # Serializa a deduplicação contra outra execução sem manter uma conexão durante a busca.
            db.execute("SELECT pg_advisory_xact_lock(724001)")
            return salvar(db, dia, *args, marcador="%s")

    return coletar(
        feitas,
        gravar,
        empacotado=empacotado,
        janela=janela,
        somente_carajas=somente_carajas,
    )


def repetida(fonte, r, ofertas):
    for a in ofertas:
        if a["fonte"] == fonte and a["codigo"] == r["codigo"]:
            return True
        if (r["km"] or 0) < 10000 or not a["km"]:
            continue
        if regional.assinatura(a) == regional.assinatura(r):
            return True
        # A Tracbel também anuncia em Máquinas, às vezes com o odômetro atualizado.
        if (
            fonte == "tracbel"
            and a["fonte"] == "maquinas"
            and abs(a["km"] - r["km"]) <= 30
            and all(a[k] == r[k] for k in ("uf", "modelo", "ano_informado", "tracao"))
        ):
            return True
    return False


def importar(db, dia, coletas, marcador="?"):
    ofertas = list(linhas_dia(db, dia, marcador))
    if not ofertas:
        raise ValueError("Execute a coleta diária antes da ampliação regional")
    feitas = {(f, b) for f, b, e in regional.anteriores(db, dia, marcador) if not e}
    segmentos = segmentos_mercado()
    catalogo = {m for m, _ in base_frota()}
    resultado = {}
    for fonte, busca, n, itens in coletas:
        if (fonte, busca) in feitas:
            continue
        aceitas = []
        triagem = []
        municipal = (fonte, busca) in CARAJAS
        for r in itens:
            if municipal:
                if (
                    r["modelo"] not in (para.XF, para.METEOR, para.AXOR)
                    or fonte == "locar"
                    or r["modelo"] == para.AXOR
                    and r.get("tracao") != "6x4"
                ):
                    continue
                if fonte in ("ativosvale", "mapadoleilao", "todosleiloes") and r.get(
                    "motivo"
                ) not in ("lote", "verificar_local"):
                    continue
                if r.get("motivo") in ("lote", "verificar_local", "ficha_incompleta"):
                    triagem.append(r)
                    continue
                if (
                    r.get("uf") != "PA"
                    or r.get("municipio") not in carajas.CIDADES.values()
                ):
                    continue
            if (fonte, busca) in para.CONSULTAS and r["uf"] != "PA":
                continue
            if r["modelo"] not in catalogo:
                continue
            duplicada = repetida(fonte, r, ofertas)
            if municipal:
                triagem.append(dict(r, motivo="repetido" if duplicada else "incluido"))
            if duplicada:
                continue
            if r["uf"] not in ESTADOS and not (fonte == "avanthy" and r["uf"] == "NI"):
                continue
            aceitas.append(dict(r, segmento=segmentos.get(r["modelo"], "Pesado")))
            ofertas.append(dict(r, fonte=fonte))
        regional.registrar(
            db,
            dia,
            {"fonte": fonte, "busca": busca},
            n,
            aceitas,
            None,
            marcador,
            triagem=triagem,
        )
        if fonte == "avanthy" and aceitas:
            agora = datetime.now(historico.FUSO).isoformat()
            localizacao.gravar(
                db,
                [
                    (dia, fonte, r["codigo"], agora, "", "PA", "revenda", r["url"])
                    for r in aceitas
                ],
                marcador,
            )
        feitas.add((fonte, busca))
        resultado[fonte] = resultado.get(fonte, 0) + len(aceitas)
    return resultado


def renderizar(aba, url):
    verificar_acesso(url)
    resposta = aba.goto(url, wait_until="domcontentloaded", timeout=30000)
    if resposta and resposta.status in (403, 429):
        raise PermissionError("Acesso restrito")
    if url == carajas.VALE:
        if not resposta or resposta.status != 200 or aba.url != url:
            raise ValueError("Redirecionamento inesperado da Rede de Ativos")
        carajas.carregar_vale(aba)
        return BeautifulSoup(aba.content(), "html.parser")
    if url.startswith((para.SELECT, para.REVEMAR)):
        if not resposta or resposta.status != 200 or aba.url != url:
            raise ValueError("Redirecionamento inesperado do catálogo")
        para.preparar(aba, url)
        return BeautifulSoup(aba.content(), "html.parser")
    if (
        not resposta
        or resposta.status != 200
        or not aba.url.startswith((QT, SCV, TRACBEL))
    ):
        raise ValueError("Não foi possível confirmar a página da fonte")
    if url.startswith(QT + "anuncios?"):
        seletor = 'a[href^="/anuncio/"], :text("Nenhum resultado encontrado")'
    elif url.startswith(QT):
        seletor = ':text("Quilometragem")'
    elif url.startswith(SCV):
        seletor = ':text("Fale com a revenda")'
    elif url == TRACBEL:
        seletor = 'a[href^="/arrematar/veiculos/"]'
    else:
        seletor = ':text("ENVIAR MENSAGEM")'
    aba.locator(seletor).first.wait_for(state="attached", timeout=15000)
    aba.wait_for_timeout(1200)
    return BeautifulSoup(aba.content(), "html.parser")


def main():
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    parser.add_argument(
        "--carajas", action="store_true", help="Somente as consultas de Carajás"
    )
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = nuvem(
            dia, janela=None, empacotado=False, somente_carajas=args.carajas
        )
    else:
        with closing(historico.conectar()) as db:

            def gravar(*dados):
                with db:
                    return salvar(db, dia, *dados)

            resultado = coletar(
                historico_dia(db, dia), gravar, somente_carajas=args.carajas
            )
            historico.exportar(db)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
