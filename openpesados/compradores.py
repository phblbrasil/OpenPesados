"""Observações de canais de compradores. Não alimentam a amostra de preços."""

import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPException
from itertools import groupby
from time import monotonic
from typing import NamedTuple
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from . import (
    axor2545,
    compras_vw30,
    empresas,
    friobom,
    lotes,
    maquinas,
    redes,
    regional,
    setores,
)
from .descricoes import conferir, ler_ficha
from .uso import normalizar


class Canal(NamedTuple):
    empresa: str
    url: str
    institucional: bool = False


CANAIS = {
    "4k": Canal("Grupo Kothe", "https://4kcaminhoes.com.br/"),
    "klog": Canal("Grupo Kothe", setores.FONTES["klog"].url),
    "botuvera_fichas": Canal("Transportes Botuverá", redes.BOTUVERA),
    "maquinas": Canal("Transportes Botuverá", redes.BOTUVERA),
    "botuvera": Canal("Transportes Botuverá", empresas.FONTES["botuvera"].url, True),
    "gts": Canal("GTS Transportes", "https://www.gtstransportes.com.br/", True),
}
MAPAS = {
    "4k_fichas": ("4k", "carros-sitemap.xml"),
    "klog_fichas": ("klog", "carros-sitemap.xml"),
    "botuvera_direto": ("botuvera", "/wp-sitemap-posts-classificados-1.xml"),
    "gts_publicacoes": ("gts", "blog-posts-sitemap.xml"),
}
for nome, (pai, caminho) in MAPAS.items():
    CANAIS[nome] = Canal(
        CANAIS[pai].empresa, urljoin(CANAIS[pai].url, caminho), pai == "gts"
    )
AXOR = frozenset(CANAIS)
HUNGARO = maquinas.BASE + "maringa/pr/loja/seminovos-hungaro/veiculo/17325"
FICHA_HUNGARO = "https://www.maquinasdeconstrucao.com.br/veiculo/maringa/pr/carreta/semi-reboque/graneleiro/202018/randon/4-eixos/seminovos-hungaro/1370977"
CANAIS["hungaro"] = Canal("Hungaro Transportes", HUNGARO)
PORTAL = ("maquinas", "botuvera_fichas", "hungaro")
CANAIS["joanini"] = Canal("Joanini Transportes", "https://joaniniseminovos.com.br/")
CANAIS.update(
    {k: Canal(nome, url, True) for k, (nome, url, _) in lotes.INSTITUCIONAIS.items()}
)
CANAIS.update(
    {
        k: Canal(lotes.NACIONAL, url, True)
        for k, (url, _, _) in lotes.PUBLICACOES.items()
    }
)
CANAIS.update(
    {k: Canal(nome, url, True) for k, (nome, url) in compras_vw30.CANAIS.items()}
)
PAGINA = "?jsf=jet-engine:filtro-carros&pagenum="
PREFIXO = "compradores/"


class Item(NamedTuple):
    codigo: str
    modelo: str
    sinal: str
    ano: int | None
    km: int | None
    centavos: int | None
    url: str


def identificar(titulo):
    if axor2545.confirmar(titulo):
        return axor2545.MODELO, "axor_2545_s_6x2"
    if axor2545.candidato(titulo):
        return "2545 a conferir", "revisar_2545"
    # Guardar apenas rótulos controlados, nunca o título livre.
    modelo = setores.modelo(titulo)
    if not modelo:
        s = normalizar(titulo)
        if re.match(r"scania (?:(?:ntg|highline) )?rh? ?450\b", s):
            modelo = "SCANIA/R 450"
        elif re.match(r"(bau|carreta|frigorifica)\b", s):
            modelo = "Implemento"
    return modelo or "Outro", "outro"


def kothe(base, abrir):
    perfil = normalizar(setores.texto(abrir(base + "vender/")))
    ref = empresas.FONTES["klog"]
    conferir(ref.trecho in perfil and ref.frota in perfil)
    itens = {}
    url = base
    for numero in range(1, 11):
        pagina = abrir(url)
        blocos = pagina.select(".jet-listing-grid__item")
        conferir(bool(blocos))
        for bloco in blocos:
            codigo = bloco["data-post-id"]
            conferir(codigo.isdecimal() and codigo not in itens)
            links = {a["href"] for a in bloco.select('a[href*="/carros/"]')}
            conferir(len(links) == 1)
            ficha = links.pop()
            conferir(
                ficha.startswith(base + "carros/")
                and re.fullmatch(setores.ROTAS["klog"][1], urlsplit(ficha).path)
            )
            campos = [
                setores.texto(x)
                for x in bloco.select(".jet-listing-dynamic-field__content")
            ]
            conferir(len(campos) >= 4 and campos[0])
            modelo, sinal = identificar(campos[0])
            ano = setores.ano(campos[2])[0] if campos[2] else None
            # Alguns slugs incluem placas. Conservar apenas a página da vitrine.
            itens[codigo] = Item(
                codigo,
                modelo,
                sinal,
                ano,
                setores.odometro(campos[3]),
                setores.preco(campos[1]),
                url,
            )
        proximas = {
            a["href"]
            for a in pagina.select(
                "a[rel=next], a.next.page-numbers, .pagination a.next"
            )
        }
        if not proximas:
            return itens
        url = base + PAGINA + str(numero + 1)
        conferir(proximas == {url})
    raise ValueError("Catálogo incompleto")


CAMINHO = maquinas.BASE + "veiculo/rondonopolis/mt/caminhao/"
LOJA = "/seminovos-botuvera/"
# Fichas públicas indexadas fora da vitrine. Novas URLs vêm da coleta de mercado.
FICHAS = (
    "volvo/volvo-vm-270/202022/truck-6x2/tanque-aco/seminovos-botuvera/1374625",
    "volvo/volvo-fh-540/202020/cavalo-6x4/cavalo-mecanico/seminovos-botuvera/1282321",
    "mercedes-benz/mb-2544/202021/cavalo-6x2/cavalo-mecanico/seminovos-botuvera/1293604",
)


def endereco(url):
    return url.startswith(CAMINHO) and re.fullmatch(
        r"[a-z0-9-]+/[a-z0-9-]+/\d{4,6}/(?:[\w,-]+/){1,4}seminovos-botuvera/\d+",
        url[len(CAMINHO) :],
    )


def incluir(itens, v, url):
    if not (v["indAtivo"] and v["indPublicado"] and v["indComercializar"] == "V"):
        return
    codigo = str(v["id"])
    conferir(endereco(url) and url.endswith(LOJA + codigo) and codigo not in itens)
    nome = v["modelo"]["dscModelo"]
    marca = v["modelo"]["marca"]["dscMarca"]
    if not normalizar(nome).startswith(normalizar(marca) + " "):
        nome = marca + " " + nome
    modelo, sinal = identificar(nome + " " + (v["tracao"] or ""))
    if modelo == "Outro":
        modelo = {"VOLVO VM 270": "VOLVO/VM 270", "MB 2544": "M.BENZ/2544"}.get(
            v["modelo"]["dscModelo"], modelo
        )
    valor = v["vlrPreco"]
    itens[codigo] = Item(
        codigo,
        modelo,
        sinal,
        v["anoModelo"],
        setores.odometro(str(v["nroKilometragem"])),
        round(valor * 100) if valor else None,
        url,
    )


def botuvera(pagina):
    itens = {}
    for _, url, v in redes.botuvera(pagina):
        incluir(itens, v, url)
    return itens


def fichas_botuvera(abrir, urls):
    itens = {}
    for url in sorted({CAMINHO + sufixo for sufixo in FICHAS} | set(urls)):
        conferir(endereco(url))
        try:
            v = maquinas.dados(abrir(url))["veiculo"]
        except HTTPError as e:
            if e.code in (404, 410):
                continue
            raise
        atual = urljoin(maquinas.BASE, v["urlVeiculoPortal"])
        conferir(endereco(atual) and atual.endswith(LOJA + str(v["id"])))
        conferir(
            str(v["idRevenda"]) == "9752"
            and v["nomeRevenda"] == "Seminovos Botuverá"
            and v["urlRevenda"].strip("/") == redes.LOJA + "/veiculo/9752"
            and atual in (url, url.replace("/daf-xf-ftt-530/", "/daf-xf-530-ftt/"))
            and v["modelo"]["marca"]["tipo"]["dscTipoVeiculo"] == "CAMINHAO"
        )
        if str(v["id"]) not in itens:
            incluir(itens, v, atual)
    return itens


VENDA = re.compile(
    r"\b(?:desmobiliza\w*|(?:venda|leilao) (?:de |da )?(?:frota|veiculos|caminhoes|ativos)|"
    r"renovacao (?:da |de )frota|estoque de seminovos)\b"
)


def institucional(fonte, abrir):
    base = CANAIS[fonte].url
    paginas = (
        {"inicio": base, "blog": base + "blog"} if fonte == "gts" else {"inicio": base}
    )
    itens = {}
    for codigo, url in paginas.items():
        p = abrir(url)
        texto = normalizar(setores.texto(p))
        if fonte == "gts":
            conferir(
                "gts transportes" in texto
                and ("betim" if codigo == "inicio" else "blog") in texto
            )
        else:
            conferir(empresas.FONTES["botuvera"].trecho in texto)
        # Não seguir destinos descobertos nem atribuir anúncios de homônimas.
        sinal = VENDA.search(texto)
        for a in p.select("a[href]"):
            destino = urljoin(url, a["href"])
            if destino.rstrip("/") == base.rstrip("/") or destino.startswith(
                base + "#"
            ):
                continue
            rotulo = normalizar(setores.texto(a) + " " + urlsplit(destino).path)
            if VENDA.search(rotulo) or (
                fonte == "gts" and re.search(r"\b(?:semi ?novos|usados)\b", rotulo)
            ):
                sinal = True
        if sinal:
            itens[codigo] = Item(
                codigo,
                "Revisar página",
                "possivel_desmobilizacao",
                None,
                None,
                None,
                url,
            )
    return itens


def joanini(p, url):
    conferir("procedentes da propria frota joanini" in normalizar(setores.texto(p)))
    blocos = p.select("#gal .cc")
    conferir(bool(blocos))
    itens = {}
    for bloco in blocos:
        estado = normalizar(setores.texto(bloco.select_one(".cb")))
        if setores.INDISPONIVEL.search(estado):
            continue
        conferir(estado == "disponivel")
        nome = normalizar(setores.texto(bloco.select_one(".cnome")))
        spec = normalizar(setores.texto(bloco.select_one(".csp")))
        # A vitrine não oferece ID público. A imagem identifica o cartão,
        # não o chassi. Não gravar o arquivo nem o endereço da imagem.
        imagem = urlsplit(bloco.select_one("img.main-img")["src"])
        conferir(imagem.netloc == urlsplit(url).netloc and imagem.path)
        codigo = lotes.chave(imagem.path)
        conferir(codigo not in itens and nome)
        modelo, sinal = identificar(nome)
        if modelo == "Outro":
            if nome.startswith("carretas "):
                modelo = "Grupo de implementos"
            elif nome in (
                "mercedes benz 2544 6x2",
                "scania g 410 6x2",
                "mercedes benz axor 2041 4x2",
            ):
                modelo = nome.upper()
        ano = re.search(r"\bano (20\d\d)\b", spec)
        km = re.search(r"\bkm (\d{1,3} \d{3}|\d{1,7})\b", spec)
        itens[codigo] = Item(
            codigo,
            modelo,
            sinal,
            int(ano[1]) if ano else None,
            int(km[1].replace(" ", "")) if km else None,
            None,
            url,
        )
    return itens


def hungaro(abrir):
    loja = maquinas.dados(abrir(HUNGARO))
    nome = "Seminovos Hungaro"
    conferir(str(loja["loja"]["id"]) == "17325" and loja["loja"]["nomLogo"] == nome)
    fichas = list(loja["veiculo"])
    try:
        ficha = maquinas.dados(abrir(FICHA_HUNGARO))["veiculo"]
        conferir(urljoin(maquinas.BASE, ficha["urlVeiculoPortal"]) == FICHA_HUNGARO)
        fichas.append(ficha)
    except HTTPError as e:
        if e.code not in (404, 410):
            raise
    itens = {}
    for v in fichas:
        conferir(
            str(v["idRevenda"]) == "17325"
            and v["nomeRevenda"] == nome
            and urljoin(maquinas.BASE, v["urlRevenda"]) == HUNGARO
        )
        if not (v["indAtivo"] and v["indPublicado"] and v["indComercializar"] == "V"):
            continue
        codigo = str(v["id"])
        conferir(
            codigo.isdecimal()
            and v["urlVeiculoPortal"].endswith("/seminovos-hungaro/" + codigo)
        )
        modelo = v["modelo"]
        tipo = modelo["marca"]["tipo"]["dscTipoVeiculo"]
        if tipo == "CAMINHAO":
            rotulo, sinal = identificar(modelo["dscModelo"] + " " + (v["tracao"] or ""))
        elif tipo == "CARRETA":
            rotulo, sinal = "Implemento", "outro"
        else:
            continue
        registro = Item(
            codigo,
            rotulo,
            sinal,
            v["anoModelo"],
            setores.odometro(str(v["nroKilometragem"])) if tipo == "CAMINHAO" else None,
            round(v["vlrPreco"] * 100) if v["vlrPreco"] else None,
            FICHA_HUNGARO if codigo == FICHA_HUNGARO.split("/")[-1] else HUNGARO,
        )
        conferir(codigo not in itens or itens[codigo] == registro)
        itens[codigo] = registro
    return itens


def vamos_parauapebas(p):
    """Reusar a ficha de estoque e manter a chave da amostra exploratória."""
    from .frotistas import cartao_vamos, texto

    cartoes = p.select(".est-grid article.est-card")
    conferir(cartoes and "vamos seminovos" in normalizar(p.get_text(" ", strip=True)))
    itens = {}
    for cartao in cartoes:
        if normalizar(texto(cartao, ".est-loc")) != "parauapebas pa":
            continue
        if not re.search(r"\baxor ?33 ?44 ?s\b", normalizar(texto(cartao, ".est-ver"))):
            continue
        r = cartao_vamos(cartao)
        if r["tracao"] != "6x4" or r["categoria"] != "Cavalo mecânico":
            continue
        conferir(r["uf"] == "PA" and "mercedes" in normalizar(r["marca"]))
        codigo = r["codigo"]
        itens[codigo] = Item(
            codigo,
            "M.BENZ/AXOR 3344S",
            "possivel_desmobilizacao",
            r["ano_modelo"],
            r["leitura"] if r["unidade"] == "km" else None,
            r["exibido_centavos"] if r["status"] == "vitrine" else None,
            r["url"],
        )
    return itens


def mapa_direto(fonte, abrir):
    """Conferir fichas fora das vitrines e os artigos da GTS. Nunca salvar slugs de placas."""
    canal = CANAIS[fonte]
    base = canal.url
    if fonte == "botuvera_direto":
        conferir(
            empresas.FONTES["botuvera"].trecho
            in normalizar(setores.texto(abrir(CANAIS["botuvera"].url)))
        )
        prefixo = "https://botuvera.com/classificados/"
    elif fonte == "gts_publicacoes":
        prefixo = CANAIS["gts"].url + "post/"
    else:
        perfil = normalizar(setores.texto(abrir(urljoin(base, "vender/"))))
        ref = empresas.FONTES["klog"]
        conferir(ref.trecho in perfil and ref.frota in perfil)
        prefixo = urljoin(base, "carros/")
    mapa = abrir(base)
    links = {setores.texto(x) for x in mapa.select("urlset > url > loc")} - {prefixo}
    conferir(1 <= len(links) <= 90)
    itens = {}
    for link in sorted(links):
        conferir(
            link.startswith(prefixo)
            and re.fullmatch(
                r"(?:[\w-]|%[89A-Fa-f][0-9A-Fa-f])+/?", link[len(prefixo) :]
            )
        )
        url = quote(unquote(link), safe=":/")
        pagina = abrir(url)
        if fonte == "gts_publicacoes":
            artigo = pagina.select_one("main article")
            conferir(artigo and artigo.select_one("h1"))
            corpo = normalizar(setores.texto(artigo))
            if VENDA.search(corpo):
                codigo = urlsplit(url).path.rstrip("/").split("/")[-1]
                itens[codigo] = Item(
                    codigo,
                    "Revisar página",
                    "possivel_desmobilizacao",
                    None,
                    None,
                    None,
                    url,
                )
            continue
        conferir(
            {unquote(a["href"]) for a in pagina.select('link[rel="canonical"][href]')}
            == {unquote(url)}
        )
        (codigo,) = (
            m[1]
            for classe in pagina.body["class"]
            if (m := re.fullmatch("postid-([0-9]+)", classe))
        )
        conferir(codigo not in itens)
        campos = [
            setores.texto(x)
            for x in pagina.select(
                '[data-elementor-type="single-post"] .jet-listing-dynamic-field__content'
            )
            if not x.find_parent(class_="jet-listing-grid__item")
        ]
        if fonte == "botuvera_direto":
            titulo = setores.texto(pagina.h1)
            desc = (
                setores.texto(pagina.select_one('[data-elementor-type="single-post"]'))
                .partition("Descrição")[2]
                .partition("Caracteristicas")[0]
            )
        else:
            conferir(
                campos[1]
                and campos[2].startswith("KM:")
                and campos[3].startswith("Ano:")
            )
            titulo = campos[1]
            desc = " ".join(
                c for c in campos if c.startswith(("Modelo:", "Descrição:"))
            )
        if setores.INDISPONIVEL.search(normalizar(titulo + " " + desc)):
            continue
        modelo, sinal = identificar(titulo)
        if axor2545.candidato(titulo) or axor2545.candidato(desc):
            completo = titulo + " " + desc
            if axor2545.confirmar(completo):
                modelo, sinal = axor2545.MODELO, "axor_2545_s_6x2"
            else:
                modelo, sinal = "2545 a conferir", "revisar_2545"
        (ano,) = (
            setores.ano(x.partition(":")[2])[0] if x.partition(":")[2].strip() else None
            for x in campos
            if x.startswith(("Ano:", "Ano/Modelo:"))
        )
        km = next(
            (
                setores.odometro(x.partition(":")[2])
                for x in campos
                if x.lower().startswith("km:")
            ),
            None,
        )
        preco = next((setores.preco(x) for x in campos if x.startswith("R$")), None)
        itens[codigo] = Item(codigo, modelo, sinal, ano, km, preco, base)
    return itens


def pesquisar(fonte, ler=ler_ficha, limite=float("inf"), urls=()):
    def consultar(url):
        if monotonic() >= limite:
            raise TimeoutError
        return ler(url)

    def abrir(url):
        html = consultar(url)
        if fonte in lotes.PUBLICACOES or fonte in MAPAS or fonte == "masterboi_mapa":
            html = re.sub(r"^\s*<\?xml[^>]*>", "", html)
        return BeautifulSoup(html, "html.parser")

    canal = CANAIS[fonte]
    if fonte in friobom.CANAIS:
        return {
            codigo: Item(codigo, rotulo, sinal, None, None, None, pagina)
            for codigo, rotulo, sinal, pagina in friobom.noticias(
                fonte, abrir(canal.url), lotes.padroes(), lotes.chave
            )
        }
    if fonte in compras_vw30.PATIOS:
        from .vw30 import vamos

        _, ofertas = vamos(canal.url, consultar)
        return {
            r["codigo"]: Item(
                r["codigo"],
                r["modelo"],
                "possivel_desmobilizacao",
                r["ano_informado"],
                r["km"],
                r["exibido_centavos"],
                r["url"],
            )
            for r in ofertas
        }
    if fonte in compras_vw30.CANAIS:
        return {
            codigo: Item(codigo, rotulo, sinal, None, None, centavos, canal.url)
            for codigo, rotulo, sinal, centavos in compras_vw30.sinais(fonte, abrir)
        }
    if fonte in MAPAS:
        return mapa_direto(fonte, abrir)
    if fonte == "hungaro":
        return hungaro(abrir)
    if fonte == "joanini":
        return joanini(abrir(canal.url), canal.url)
    if fonte == "vamos_parauapebas":
        return vamos_parauapebas(abrir(canal.url))
    if fonte in lotes.PUBLICACOES:
        return {
            codigo: Item(codigo, rotulo, sinal, None, None, None, pagina)
            for codigo, rotulo, sinal, pagina in lotes.publicacoes(
                fonte, abrir(canal.url)
            )
        }
    if fonte in lotes.INSTITUCIONAIS:
        return {
            codigo: Item(codigo, rotulo, sinal, None, None, None, canal.url)
            for codigo, rotulo, sinal in lotes.pagina_empresa(fonte, abrir(canal.url))
        }
    if canal.institucional:
        return institucional(fonte, abrir)
    if fonte == "botuvera_fichas":
        return fichas_botuvera(abrir, urls)
    if fonte == "maquinas":
        return botuvera(abrir(canal.url))
    return kothe(canal.url, abrir)


def pendentes(feitas):
    pular = {
        f for f, b, e in feitas if e == "AcessoRestrito" or (b == PREFIXO + f and not e)
    }
    if any(f in PORTAL and e == "AcessoRestrito" for f, _, e in feitas):
        pular.update(PORTAL)
    for filho, (pai, _) in MAPAS.items():
        if any(f in (filho, pai) and e == "AcessoRestrito" for f, _, e in feitas):
            pular.update((filho, pai))
    restritos = {
        urlsplit(CANAIS[f].url).hostname
        for f, _, e in feitas
        if e == "AcessoRestrito" and f in CANAIS
    }
    return [
        f
        for f in CANAIS
        if f not in pular and urlsplit(CANAIS[f].url).hostname not in restritos
    ]


def priorizar(db):
    # O monitor roda antes do painel do dia. Ler a edição mais recente, mesmo
    # quando ainda não há anúncios ou a competência acabou de mudar.
    from . import iprf, lacunas, renovacao

    mes, modelos, matriz, detalhe = db.execute(
        "SELECT mes,modelos,matriz,detalhe FROM renavam_edicoes ORDER BY mes DESC LIMIT 1"
    ).fetchone()
    totais = lacunas.matriz(mes, matriz, modelos)
    perfis = renovacao.perfis(mes, modelos, detalhe, totais)
    refs = lacunas.referencias(modelos)
    estoques = {
        (c, modelos[i - 1]): perfil[2:] for (c, i), perfil in perfis.items() if i
    }
    notas = {
        (r.codigo, modelos[r.i - 1]): r.pontos
        for r in iprf.carregar(db, mes).values()
        if r.i and r.pontos is not None
    }
    ordem = []
    for fonte, _, _, _ in renovacao.canais(refs, estoques, CANAIS, notas):
        if fonte:
            ordem.append(fonte)
        else:
            # Sem canal próprio, procurar menções nominais nos leilões e na imprensa.
            ordem.extend(f for f in lotes.PUBLICACOES if f != "rodomano")
    return list(dict.fromkeys(ordem))


def coletar(feitas, ler=ler_ficha, janela=145, urls=(), prioridades=()):
    limite = monotonic() + janela

    def consultar(f):
        try:
            return f, pesquisar(f, ler, limite, urls), None
        except (HTTPError, PermissionError) as exc:
            restrito = isinstance(exc, PermissionError) or exc.code in (401, 403, 429)
            return f, {}, "AcessoRestrito" if restrito else "HTTPError"
        except (
            OSError,
            HTTPException,
            ValueError,
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            return f, {}, type(exc).__name__

    # Um único trabalhador por domínio compartilhado. Os canais restantes
    # continuam na rodada para não perder sinais em frotas mais novas.
    ordem = {f: i for i, f in enumerate(prioridades)}
    faltam = sorted(pendentes(feitas), key=lambda f: ordem.get(f, len(ordem)))
    dominios = {}
    for f in faltam:
        dominios.setdefault(urlsplit(CANAIS[f].url).hostname, []).append(f)

    def grupo(fontes):
        respostas = []
        for f in fontes:
            if monotonic() >= limite:
                break
            respostas.append(consultar(f))
            if respostas[-1][2] == "AcessoRestrito":
                break
        return respostas

    grupos = dominios.values()
    with ThreadPoolExecutor(5) as pool:
        visitas = [v for itens in pool.map(grupo, grupos) for v in itens]
    return visitas


def salvar(db, dia, visitas, marcador="?"):
    restantes = pendentes(regional.anteriores(db, dia, marcador))
    resultado = {}
    for fonte, itens, erro in visitas:
        if fonte not in restantes:
            continue
        b = {"fonte": fonte, "busca": PREFIXO + fonte}
        chave = regional.registrar(db, dia, b, len(itens), [], erro, marcador)
        # Os cartões da Kothe já têm histórico próprio. As leituras paralelas
        # das fichas acrescentam apenas confirmações ou dúvidas sobre o 2545.
        if fonte in ("4k_fichas", "klog_fichas"):
            itens = {k: v for k, v in itens.items() if v.sinal != "outro"}
        if chave and itens:
            with closing(db.cursor()) as cur:
                cur.executemany(
                    regional.inserir("monitor_frotas", marcador),
                    [(*chave, *item) for item in itens.values()],
                )
        resultado[fonte] = "erro" if erro else len(itens)
    return resultado


def nuvem(dia, *, somente_axor=False, reserva=False):
    from .postgres import transacao

    with transacao() as db:
        feitas = regional.anteriores(db, dia, "%s")
        if somente_axor or reserva:
            canais = (
                AXOR
                if somente_axor
                else AXOR.union(compras_vw30.CANAIS, lotes.PUBLICACOES)
            )
            feitas.extend((f, PREFIXO + f, None) for f in CANAIS if f not in canais)
        urls = []
        if "botuvera_fichas" in pendentes(feitas):
            urls = [
                u
                for (u,) in db.execute(
                    """SELECT DISTINCT url FROM amostra_localizada
                WHERE dia <= %s AND fonte='maquinas' AND url LIKE %s""",
                    (dia, CAMINHO + "%" + LOJA + "%"),
                )
                if endereco(u)
            ]
        if not pendentes(feitas):
            return {}
        try:
            prioridades = [] if somente_axor or reserva else priorizar(db)
        except (ValueError, KeyError, OSError) as exc:
            print("Revisar prioridade por fabricação", type(exc).__name__)
            prioridades = []
    visitas = coletar(feitas, urls=urls, prioridades=prioridades)
    if not visitas:
        return {}
    with transacao() as db:
        db.execute("SELECT pg_advisory_xact_lock(724001)")
        return salvar(db, dia, visitas, "%s")


def mudanca(item, anterior, primeira, conhecido):
    if anterior is None:
        if primeira:
            return "inicial"
        return "reapareceu" if conhecido else "novo"
    if item is None:
        return "deixou_de_aparecer"
    if (item.modelo, item.ano, item.sinal) != (
        anterior.modelo,
        anterior.ano,
        anterior.sinal,
    ):
        return "revisar_identificacao"
    if item.centavos and anterior.centavos and item.centavos != anterior.centavos:
        return "mudou_preco"
    if item.km != anterior.km or item.centavos != anterior.centavos:
        return "mudou_ficha"
    return "permanece"


def relatorio(db, dia=None, marcador="?", *, todos=False):
    """Comparar só leituras completas do mesmo canal, inclusive no filtro de um dia."""
    destino = io.StringIO()
    writer = csv.writer(destino, lineterminator="\n")
    writer.writerow(
        (
            "dia",
            "empresa",
            "canal",
            "leitura_anterior",
            "evento",
            "codigo",
            "modelo",
            "sinal",
            "ano",
            "km",
            "preco_centavos",
            "preco_anterior_centavos",
            "pagina",
            "erro",
        )
    )
    consulta = f"""SELECT b.dia,b.fonte,b.registrado_em,b.erro,
                   m.codigo,m.modelo,m.sinal,m.ano,m.km,m.exibido_centavos,m.url
                   FROM buscas_regionais b LEFT JOIN monitor_frotas m
                   USING(dia,fonte,busca,registrado_em)
                   WHERE b.busca LIKE {marcador}"""
    args = [PREFIXO + "%"]
    if dia:
        consulta += f" AND b.dia <= {marcador}"
        args.append(dia)
    consulta += " ORDER BY b.dia,b.fonte,b.registrado_em,m.codigo"
    anteriores, vistos = {}, {}

    for (data, fonte, _, erro), linhas in groupby(
        db.execute(consulta, args), lambda r: r[:4]
    ):
        if not todos and fonte not in AXOR:
            continue
        canal = CANAIS[fonte]
        data = str(data)
        ultima, antes = anteriores.get(fonte, (None, {}))
        base = data, canal.empresa, fonte, ultima
        exibir = not dia or data == dia
        if erro:
            if exibir:
                writer.writerow(
                    (
                        *base,
                        "falha",
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        canal.url,
                        erro,
                    )
                )
            continue
        atuais = {r[4]: Item(*r[4:]) for r in linhas if r[4] is not None}
        conhecidos = vistos.setdefault(fonte, set())
        if exibir:
            if not atuais:
                evento = (
                    "sem_sinal_na_pagina"
                    if canal.institucional or fonte in ("4k_fichas", "klog_fichas")
                    else "sem_oferta_ativa_na_consulta"
                )
                writer.writerow(
                    (
                        *base,
                        evento,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        None,
                        canal.url,
                        None,
                    )
                )
            for codigo in sorted(atuais.keys() | antes.keys()):
                atual, anterior = atuais.get(codigo), antes.get(codigo)
                evento = mudanca(atual, anterior, ultima is None, codigo in conhecidos)
                item = atual or anterior
                campos = item[:5]
                linha = base
                if codigo.startswith("fr-") and (
                    fonte in lotes.PUBLICACOES or fonte in compras_vw30.CANAIS
                ):
                    _, empresa, acao, _ = codigo.split("-", 3)
                    linha = data, friobom.EMPRESAS[empresa], fonte, ultima
                    campos = codigo, item.modelo, friobom.ROTULOS[acao], None, None
                elif fonte in lotes.PUBLICACOES:
                    if item.sinal == "possivel_desmobilizacao":
                        linha = data, item.modelo, fonte, ultima
                        campos = codigo, None, item.sinal, None, None
                    elif codigo.startswith(("e-", "n-", "v-")):
                        empresa = next(
                            (
                                n
                                for n in lotes.empresas()
                                if lotes.chave(n) == codigo.split("-")[1]
                            ),
                            lotes.NACIONAL,
                        )
                        linha = data, empresa, fonte, ultima
                        rotulo = {
                            "e": "revisar_entrega",
                            "n": "revisar_noticia_de_compra",
                            "v": "revisar_lote_empresa",
                        }[codigo[0]]
                        campos = codigo, item.modelo, rotulo, None, None
                    elif codigo.startswith("l-"):
                        campos = (
                            codigo,
                            item.modelo,
                            "revisar_lote_sem_vinculo",
                            None,
                            None,
                        )
                    else:
                        campos = (
                            codigo,
                            item.modelo,
                            "revisar_noticia_de_compra",
                            None,
                            None,
                        )
                elif fonte in compras_vw30.LEILOES:
                    chave = codigo.partition("-")[0]
                    empresa = next(
                        (n for n in lotes.empresas() if lotes.chave(n) == chave), None
                    )
                    linha = data, empresa or lotes.NACIONAL, fonte, ultima
                    rotulo = (
                        "revisar_lote_empresa"
                        if empresa
                        else "revisar_lote_sem_vinculo"
                    )
                    campos = codigo, item.modelo, rotulo, None, None
                elif fonte in compras_vw30.CANAIS and item.sinal == "outro":
                    campos = (
                        codigo,
                        item.modelo,
                        "revisar_noticia_de_compra",
                        None,
                        None,
                    )
                elif fonte == "hungaro":
                    campos = (
                        codigo,
                        item.modelo,
                        "revisar_vinculo_" + item.sinal,
                        item.ano,
                        item.km,
                    )
                elif todos and item.sinal == "outro" and item.modelo in lotes.padroes():
                    campos = codigo, item.modelo, "modelo_monitorado", item.ano, item.km
                writer.writerow(
                    (
                        *linha,
                        evento,
                        *campos,
                        atual and atual.centavos,
                        anterior and anterior.centavos,
                        item.url,
                        None,
                    )
                )
        anteriores[fonte] = data, atuais
        conhecidos.update(atuais)
    return destino.getvalue()
