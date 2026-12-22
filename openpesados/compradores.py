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
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import axor2545, empresas, maquinas, redes, regional, setores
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
        conferir(
            str(v["idRevenda"]) == "9752"
            and v["nomeRevenda"] == "Seminovos Botuverá"
            and v["urlRevenda"].strip("/") == redes.LOJA + "/veiculo/9752"
            and urljoin(maquinas.BASE, v["urlVeiculoPortal"]) == url
            and v["modelo"]["marca"]["tipo"]["dscTipoVeiculo"] == "CAMINHAO"
        )
        incluir(itens, v, url)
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


def pesquisar(fonte, ler=ler_ficha, limite=float("inf"), urls=()):
    def abrir(url):
        if monotonic() >= limite:
            raise TimeoutError
        return BeautifulSoup(ler(url), "html.parser")

    canal = CANAIS[fonte]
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
    if any(
        f in ("maquinas", "botuvera_fichas") and e == "AcessoRestrito"
        for f, _, e in feitas
    ):
        pular.update(("maquinas", "botuvera_fichas"))
    return [f for f in CANAIS if f not in pular]


def coletar(feitas, ler=ler_ficha, janela=145, urls=()):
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

    with ThreadPoolExecutor(5) as pool:
        faltam = pendentes(feitas)
        visitas = list(
            pool.map(consultar, [f for f in faltam if f != "botuvera_fichas"])
        )
    # Mesmo domínio de Máquinas. Respeitar intervalo e eventual restrição de acesso.
    if "botuvera_fichas" in faltam and not any(
        f == "maquinas" and e == "AcessoRestrito" for f, _, e in visitas
    ):
        visitas.append(consultar("botuvera_fichas"))
    return visitas


def salvar(db, dia, visitas, marcador="?"):
    restantes = pendentes(regional.anteriores(db, dia, marcador))
    resultado = {}
    for fonte, itens, erro in visitas:
        if fonte not in restantes:
            continue
        b = {"fonte": fonte, "busca": PREFIXO + fonte}
        chave = regional.registrar(db, dia, b, len(itens), [], erro, marcador)
        if chave and itens:
            with closing(db.cursor()) as cur:
                cur.executemany(
                    regional.inserir("monitor_frotas", marcador),
                    [(*chave, *item) for item in itens.values()],
                )
        resultado[fonte] = "erro" if erro else len(itens)
    return resultado


def nuvem(dia):
    from .postgres import transacao

    with transacao() as db:
        feitas = regional.anteriores(db, dia, "%s")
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
    visitas = coletar(feitas, urls=urls)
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


def relatorio(db, dia=None, marcador="?"):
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
                    if canal.institucional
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
                writer.writerow(
                    (
                        *base,
                        evento,
                        *item[:5],
                        atual and atual.centavos,
                        anterior and anterior.centavos,
                        item.url,
                        None,
                    )
                )
        anteriores[fonte] = data, atuais
        conhecidos.update(atuais)
    return destino.getvalue()
