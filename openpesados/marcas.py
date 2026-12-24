"""Busca nacional complementar por marca, versão e ano."""

import csv
import io
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.client import HTTPException
from threading import Lock
from time import monotonic
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from . import (
    axor_brasil,
    bancos,
    canais_norte,
    complementares,
    desmobilizacoes,
    nacional,
    norte_nordeste,
    ofertas_uf,
    portais_regionais,
    redes,
    regional,
    venda_direta,
    volksconfia,
    vw30,
)
from . import ofertas_marcas as ofertas
from .alocacao import vendedor
from .amostragem import base_frota, linhas_dia
from .chromium import navegador
from .descricoes import ler_ficha
from .fontes import verificar_acesso
from .geografia import REGIOES
from .ranking import EXPANSAO, segmentos_mercado

MODELOS = frozenset(
    {
        *EXPANSAO,
        ofertas.AXOR,
        "M.BENZ/ACCELO 1117",
        "M.BENZ/ATEGO 3033",
        "M.BENZ/ATEGO 2429",
        "M.BENZ/ATEGO 1719",
        "SCANIA/R560",
        "SCANIA/R 460",
        "VW TRUCK E BUS/18.260",
        "VW TRUCK E BUS/26.320",
        "VW TRUCK E BUS/17.210",
        "VW TRUCK E BUS/9.180",
    }
)
CATALOGOS = {
    "selectrucks": "https://selectrucks.com.br/seminovos-mercedes-benz/pagina/todos?est_m=Mercedes-Benz",
    "codema": "https://www.codemaseminovos.com.br/estoque",
    "carrosp": "https://www.carrosp.com.br/caminhoes/mercedes-benz/accelo/",
    "rodoeverton": "https://www.rodoevertonseminovos.com.br/19/Estoque.aspx",
    "g10": "https://www.g10seminovos.com.br/caminhoes/",
}
FILTROS = {
    "pesados/mercedes-benz-axor-2545": "pesados mercedes benz axor 2545",
    "2545s/mercedes-benz-axor": "2545s mercedes benz axor",
    "pesados/mt/mercedes-benz-axor": "pesados mercedes benz axor em MT",
    "pesados/mt/2026/mercedes-benz": "pesados 2026 mercedes benz em MT",
}
FILTROS.update(
    {
        caminho: caminho.replace("/", " ").replace("-", " ")
        for caminho in (
            "pesados/2026/mercedes-benz-axor",
            "pesados/2025/mercedes-benz-axor",
            "pesados/mercedes-benz-axor",
            "1117/mercedes-benz-accelo",
            "pesados/mercedes-benz-atego-3033",
            "pesados/mercedes-benz-atego-2429",
            "scania/r560",
            "scania/r460",
            "volkswagen/18-260",
            "volkswagen/26-320",
            "volkswagen/17-210",
            "volkswagen/9-180",
        )
    }
)
FILTROS.update(
    {
        f"sp/volkswagen/{ano}": f"volkswagen {ano} em SP"
        for ano in (2024, 2023, 2025, 2022)
    }
)
FILTROS["pesados/mercedes-benz-atego-1719"] = "pesados mercedes benz atego 1719"

# O portal sugere outras versões mesmo em buscas por potência.
CONSTELLATION = (
    "VW TRUCK E BUS/17.210",
    redes.VW,
    "VW TRUCK E BUS/31.320",
    "VW TRUCK E BUS/30.320",
    complementares.CONSTELLATION,
    "VW TRUCK E BUS/26.260",
    "VW TRUCK E BUS/26.320",
)
VOLKSWAGEN = (
    *CONSTELLATION,
    "VW TRUCK E BUS/9.180",
    "VW TRUCK E BUS/11.180",
    complementares.METEOR,
)
COMPLEMENTOS = {
    "pesados/mercedes-benz-axor-2545-6x2": (ofertas.AXOR,),
    "pesados/mercedes-benz-accelo": (redes.ACCELO, "M.BENZ/ACCELO 817"),
    "1117/mercedes-benz": (redes.ACCELO,),
    "volkswagen/constellation-18-260": (redes.VW,),
    "pesados/2025/mercedes-benz": tuple(m for m in MODELOS if m.startswith("M.BENZ/")),
    "volkswagen/2024": VOLKSWAGEN,
    "volkswagen/constellation": CONSTELLATION,
    "pesados/sp/mercedes-benz-axor": (ofertas.AXOR, complementares.AXOR),
    "go/volkswagen": VOLKSWAGEN,
    "pr/volkswagen": VOLKSWAGEN,
    **{
        f"scania/r{sep}{pot}": (f"SCANIA/R {pot}",)
        for pot in (420, 450, 540)
        for sep in ("", "-")
    },
    "volkswagen/31-320": ("VW TRUCK E BUS/31.320",),
    "volkswagen/30-320": ("VW TRUCK E BUS/30.320",),
    "pesados/mercedes-benz-accelo-817": ("M.BENZ/ACCELO 817",),
    "scania/r-460": ("SCANIA/R 460",),
    "scania/r-560": ("SCANIA/R560",),
    "scania/2024": ("SCANIA/R 460", "SCANIA/R560"),
    "scania/2025": ("SCANIA/R 460", "SCANIA/R560"),
    "volvo/vm-290": ("VOLVO/VM 290",),
    "volvo/vm-360": ("VOLVO/VM 360",),
    "daf/xf/530": ("DAF/XF 530",),
    "daf/xf/480": ("DAF/XF 480",),
}
FILTROS.update({c: c.replace("/", " ").replace("-", " ") for c in COMPLEMENTOS})
FILTROS["pesados/sp/mercedes-benz-axor"] = "pesados mercedes benz axor em SP"
FILTROS["go/volkswagen"] = "volkswagen em GO"
FILTROS["pr/volkswagen"] = "volkswagen em PR"
FILTROS.update(axor_brasil.TERMOS)
COMPLEMENTOS.update(dict.fromkeys(axor_brasil.TERMOS, (ofertas.AXOR,)))
# Reaproveitar as consultas de marca existentes em GO e PR e as chaves da nuvem.
ROTAS_UF = {"pesados/2024": "pesados 2024", "pesados/2025": "pesados 2025"}
for uf in sorted(REGIOES):
    ROTAS_UF[uf.lower() + "/volkswagen"] = "volkswagen em " + uf
    ROTAS_UF["pesados/" + uf.lower() + "/mercedes-benz-accelo"] = (
        "pesados mercedes benz accelo em " + uf
    )
for rota, termo in ROTAS_UF.items():
    FILTROS[rota] = termo
    COMPLEMENTOS.setdefault(rota, ofertas_uf.ALVOS)
CONSULTAS = {f: {"marcas/estoque": url} for f, url in CATALOGOS.items()}
CONSULTAS["carrosp"].update(
    {
        "marcas/" + marca: f"https://www.carrosp.com.br/caminhoes/{marca}/"
        for marca in ("mercedes-benz", "scania", "volkswagen")
    }
)
CONSULTAS["napista"] = {"marcas/" + c: portais_regionais.NAPISTA + c for c in FILTROS}
CONSULTAS.update(redes.CONSULTAS)
CONSULTAS.update(venda_direta.CONSULTAS)
CONSULTAS.update(axor_brasil.CONSULTAS)
for fonte, filtros in canais_norte.CONSULTAS.items():
    CONSULTAS.setdefault(fonte, {}).update(filtros)
for fonte, filtros in nacional.CONSULTAS.items():
    CONSULTAS.setdefault(fonte, {}).update(filtros)
CONSULTAS.update(ofertas_uf.CONSULTAS)
PLANO_UF = ofertas_uf.CONSULTAS | {
    "napista": {"marcas/" + k: CONSULTAS["napista"]["marcas/" + k] for k in ROTAS_UF}
}
for fonte, filtros in vw30.CONSULTAS.items():
    CONSULTAS[fonte] = CONSULTAS.get(fonte, {}) | filtros
    PLANO_UF[fonte] = PLANO_UF.get(fonte, {}) | filtros
for fonte in ("bravo_ba", "reche_am", "cavalheiro"):
    PLANO_UF[fonte] = canais_norte.CONSULTAS[fonte]
NAVEGADOR = Lock()
JANELA = 200


class JanelaEncerrada(Exception):
    """O filtro incompleto volta à fila na próxima execução."""


@dataclass
class Visita:
    fonte: str
    busca: str
    cartoes: int = 0
    erro: str | None = None
    itens: list = field(default_factory=list)
    paginas: dict = field(default_factory=dict, repr=False)
    lotes: list = field(default_factory=list)


def ler_publica(url):
    if url == CATALOGOS["selectrucks"]:
        # A resposta traz também os demais fabricantes e todas as páginas.
        return ler_ficha(url, limite=12 * 1024 * 1024)
    return ler_ficha(url)


def estoque_dinamico(url):
    verificar_acesso(url)
    qt = url in nacional.CONSULTAS["querotruck"].values()
    empacotado = (url not in (nacional.MAGGI, vw30.BELCAR) and not qt) or bool(
        os.getenv("VERCEL")
    )
    with NAVEGADOR, navegador(empacotado=empacotado) as browser:
        pagina = browser.new_page()
        pagina.route(
            "**/*",
            lambda r: (
                r.abort()
                if r.request.resource_type in ("image", "media", "font")
                else r.continue_()
            ),
        )
        resposta = pagina.goto(url, wait_until="domcontentloaded", timeout=30000)
        if resposta and resposta.status in (401, 403, 429):
            raise PermissionError
        if not resposta or resposta.status != 200 or pagina.url != url:
            raise ValueError("Resposta de estoque inválida")
        if url == vw30.BELCAR:
            pagina.locator(".product-list a[data-car-link-id]").first.wait_for(
                state="attached", timeout=16000
            )
            return pagina.content()
        if qt:
            pagina.locator(
                'a[href^="/anuncio/"], :text("Nenhum resultado encontrado")'
            ).first.wait_for(state="attached", timeout=15000)
            return pagina.content()
        if url == nacional.MAGGI:
            return nacional.render_maggi(pagina)
        if url == volksconfia.BASE:
            return volksconfia.coletar(pagina)
        if url == canais_norte.SCANIA:
            from .seminovos_scania import vitrine

            return vitrine(pagina)
        if url == redes.SAVAR:
            redes.completar_savar(pagina)
        else:
            pagina.locator(".cards .card a.card-link").first.wait_for(
                state="attached", timeout=16000
            )
        return pagina.content()


def pesquisar(
    fonte, busca, vistos, ler=ler_publica, render=estoque_dinamico, limite=float("inf")
):
    visita = Visita(fonte, busca)
    base = CONSULTAS[fonte][busca]

    def detalhe(url):
        if url in visita.paginas:
            return visita.paginas[url]
        if monotonic() >= limite:
            raise JanelaEncerrada
        html = ler(url)
        visita.paginas[url] = html
        return html

    if busca.startswith(vw30.PREFIXO):
        visita.cartoes, visita.itens = vw30.pesquisar(fonte, busca, detalhe, render)
        visita.paginas = {r["url"]: visita.paginas[r["url"]] for r in visita.itens}
        return visita
    if fonte in ofertas_uf.FONTES:
        html = detalhe(base)
        visita.cartoes, visita.itens = ofertas_uf.pesquisar(fonte, base, html, detalhe)
        visita.paginas = {r["url"]: visita.paginas[r["url"]] for r in visita.itens}
        return visita
    if busca.startswith(nacional.PREFIXO) and fonte != "denigris":
        html = render(base) if fonte in ("maggi", "querotruck") else ler(base)
        visita.cartoes, visita.itens = nacional.pesquisar(fonte, busca, html, detalhe)
        visita.paginas = {r["url"]: visita.paginas[r["url"]] for r in visita.itens}
        return visita
    if base == volksconfia.BASE:
        visita.cartoes, visita.itens, visita.paginas = render(base)
        return visita
    html = (
        render(base)
        if fonte in ("rodoeverton", "savar", "rede_scania", "peres_diesel")
        else ler(base)
    )
    if fonte in redes.CONSULTAS:
        visita.cartoes, visita.itens, visita.paginas = redes.pesquisar(
            fonte, html, detalhe, vistos
        )
        vistos.update((fonte, r["codigo"]) for r in visita.itens)
        return visita
    if busca.startswith(axor_brasil.PREFIXO):
        visita.cartoes, visita.itens, visita.paginas = axor_brasil.pesquisar(
            fonte, html, detalhe
        )
        return visita
    if fonte in bancos.ROTAS:
        visita.cartoes, visita.lotes = bancos.pesquisar(
            fonte, base, html, detalhe, vistos
        )
    elif busca.startswith(venda_direta.PREFIXO):
        visita.cartoes, visita.itens = venda_direta.pesquisar(
            fonte, html, detalhe, vistos
        )
    elif busca.startswith(canais_norte.PREFIXO):
        visita.cartoes, visita.itens = canais_norte.pesquisar(
            fonte, busca, html, detalhe, vistos
        )
    elif fonte == "napista":
        p = BeautifulSoup(html, "html.parser")
        caminho = busca.removeprefix("marcas/")
        consulta = {
            "termo": FILTROS[caminho],
            "modelos": COMPLEMENTOS.get(caminho, MODELOS),
            "uf": FILTROS[caminho].partition(" em ")[2],
        }
        visita.cartoes, visita.itens = portais_regionais.napista(
            consulta, p, detalhe, vistos, nacional=True
        )
    else:
        p = BeautifulSoup(html, "html.parser")
        cards = list(ofertas.cartoes(fonte, base, p))
        visita.cartoes = len(cards)
        alvos = [(ofertas.modelo(nome), href, nome, card) for href, nome, card in cards]
        for modelo, href, nome, card in sorted(
            alvos, key=lambda x: x[0] != ofertas.AXOR
        ):
            if modelo not in MODELOS:
                continue
            codigo, url = ofertas.endereco(fonte, base, href)
            if (fonte, codigo) in vistos or url in visita.paginas:
                continue
            try:
                ficha = BeautifulSoup(detalhe(url), "html.parser")
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                continue
            try:
                r = ofertas.ficha(fonte, url, codigo, nome, card, ficha)
            except (ValueError, KeyError, AttributeError, IndexError, TypeError):
                continue
            visita.itens.append(r)
    visita.paginas = {
        r["url"]: visita.paginas[r["url"]]
        for r in visita.itens
        if r["modelo"] not in canais_norte.OUTROS
    }
    vistos.update((fonte, r["codigo"]) for r in visita.itens)
    return visita


def expansao():
    return {
        "napista": {
            "marcas/" + rota: CONSULTAS["napista"]["marcas/" + rota]
            for rota, alvos in COMPLEMENTOS.items()
            if len(alvos) == 1 and alvos[0] in EXPANSAO
        }
    }


def coletar(
    feitas,
    ler=ler_publica,
    render=estoque_dinamico,
    janela=JANELA,
    *,
    existentes=(),
    plano=None,
):
    limite = monotonic() + janela
    plano = CONSULTAS if plano is None else plano
    prontas = {(f, b) for f, b, e in feitas if e is None}
    bloqueadas = {f for f, _, e in feitas if e == "AcessoRestrito"}

    def consultar(fonte):
        visitas = []
        vistos = set(existentes) if fonte == "napista" else set()
        for busca in plano[fonte]:
            if monotonic() >= limite:
                break
            if (fonte, busca) in prontas:
                continue
            try:
                v = pesquisar(fonte, busca, vistos, ler, render, limite)
            except JanelaEncerrada:
                break
            except (HTTPError, PermissionError) as exc:
                restrito = isinstance(exc, PermissionError) or exc.code in (
                    401,
                    403,
                    429,
                )
                v = Visita(
                    fonte, busca, erro="AcessoRestrito" if restrito else "HTTPError"
                )
            except (
                OSError,
                HTTPException,
                ValueError,
                AttributeError,
                KeyError,
                IndexError,
                TypeError,
            ) as exc:
                v = Visita(fonte, busca, erro=type(exc).__name__)
            except Exception as exc:
                # A dependência do navegador só é carregada em tempo de execução.
                if not type(exc).__module__.startswith("playwright."):
                    raise
                v = Visita(fonte, busca, erro=type(exc).__name__)
            visitas.append(v)
            if v.erro == "AcessoRestrito":
                break
        return visitas

    # Requisições em série por domínio. Os catálogos diretos precedem o marketplace.
    with ThreadPoolExecutor(len(plano)) as pool:
        grupos = pool.map(consultar, [f for f in plano if f not in bloqueadas])
        return [v for grupo in grupos for v in grupo]


def repetida(fonte, r, atuais):
    if fonte == "truckradar":
        _, numero = vw30.origem(r)
        if any(
            a["fonte"] in ("maquinas", "carretas") and str(a["codigo"]) == numero
            for a in atuais
        ):
            return True
    if fonte in ("maquinas", "carretas") and any(
        a["fonte"] == "truckradar" and vw30.origem(a)[1] == str(r["codigo"])
        for a in atuais
    ):
        return True
    if fonte in ("maquinalista", "truckradar", "vamos", *ofertas_uf.FONTES) and any(
        a.get("url") == r["url"] for a in atuais
    ):
        return True
    if fonte in ("denigris", "maquinas", "rodorental", "maquinalista"):
        loja = vendedor(dict(r, fonte=fonte))
        if loja in ("denigris", "rodorental"):
            for a in atuais:
                if (
                    a["fonte"] == fonte
                    or a["modelo"] != r["modelo"]
                    or a["ano_informado"] != r["ano_informado"]
                ):
                    continue
                if vendedor(a) != loja:
                    continue
                preco = a.get("exibido_centavos")
                if preco is None and a.get("valor_exibido_brl"):
                    preco = round(a["valor_exibido_brl"] * 100)
                if not preco or preco != r["exibido_centavos"]:
                    continue
                if (
                    loja == "denigris"
                    and a["km"]
                    and r["km"]
                    and abs(a["km"] - r["km"]) <= 100
                ):
                    return True
                if (
                    loja == "rodorental"
                    and not a["km"]
                    and not r["km"]
                    and a["uf"] == r["uf"]
                ):
                    return True
    if fonte == "rodoeverton" and any(
        a["fonte"] == "maquinas"
        and a["codigo"] == r["codigo"]
        and "/rodoeverton-seminovos/" in a["url"]
        for a in atuais
    ):
        return True
    return norte_nordeste.repetida(fonte, r, atuais)


def salvar(db, dia, visitas, marcador="?"):
    atuais = list(linhas_dia(db, dia, marcador))
    if not atuais:
        raise ValueError("Execute a coleta diária antes da ampliação por marca")
    anteriores = db.execute(
        f"SELECT fonte,codigo,modelo,ano_informado,km FROM scania_regionais WHERE dia={marcador}",
        (dia,),
    )
    atuais.extend(
        {"fonte": f, "codigo": c, "modelo": m, "ano_informado": ano, "km": km}
        for f, c, m, ano, km in anteriores
    )
    segmentos = dict.fromkeys(complementares.MODELOS, "Pesado") | segmentos_mercado()
    prontas = {
        (f, b) for f, b, erro in regional.anteriores(db, dia, marcador) if erro is None
    }
    resultado = {}
    locais = []
    paginas = {}
    for v in visitas:
        if (v.fonte, v.busca) in prontas:
            continue
        aceitas = []
        adicionais = []
        triagem = []
        if not v.erro:
            triagem.extend((lote, "leilao_banco") for lote in v.lotes)
        for r in v.itens:
            if v.erro:
                continue
            duplicada = repetida(v.fonte, r, atuais)
            if v.busca.startswith(venda_direta.PREFIXO):
                situacao = venda_direta.situacao(r, atuais, duplicada)
                triagem.append((r, situacao))
                if situacao != "incluida":
                    continue
            if not duplicada:
                if r["modelo"] in canais_norte.OUTROS:
                    km = r["km"]
                    situacao = "informada"
                    if km is None:
                        situacao = "ausente"
                    elif km > 3000000 or (
                        km < 10000 and int(str(dia)[:4]) - r["ano_informado"] >= 2
                    ):
                        situacao = "revisar"
                    adicionais.append(
                        dict(
                            r,
                            criterio_uf=r.get("criterio_uf", "anuncio"),
                            situacao_km=situacao,
                        )
                    )
                else:
                    aceitas.append(dict(r, segmento=segmentos[r["modelo"]]))
                atuais.append(dict(r, fonte=v.fonte))
        b = {"fonte": v.fonte, "busca": v.busca}
        ref = regional.registrar(db, dia, b, v.cartoes, aceitas, v.erro, marcador)
        if not ref:
            continue
        for r, situacao in triagem:
            db.execute(
                regional.inserir("triagem_direta", marcador),
                (
                    *ref,
                    r["codigo"],
                    r["modelo"],
                    situacao,
                    r.get("banco"),
                    r.get("ano_cartao"),
                    r.get("ano_informado"),
                    r.get("km"),
                    r.get("exibido_centavos"),
                    r["url"],
                ),
            )
        for r in adicionais:
            db.execute(
                regional.inserir("scania_regionais", marcador),
                (*ref, *(r[k] for k in regional.SCANIA)),
            )
        chave = v.fonte + "/" + v.busca
        if v.erro:
            resultado[chave] = "restrito" if v.erro == "AcessoRestrito" else "erro"
        else:
            prontas.add((v.fonte, v.busca))
            resultado[chave] = len(aceitas) + len(adicionais)
        if marcador == "%s" and (
            v.busca.startswith(nacional.PREFIXO) or v.busca in PLANO_UF.get(v.fonte, {})
        ):
            from .locais_anuncios import ibge

            locais.extend(
                (v.fonte, r["codigo"], r["modelo"], r["url"], r["uf"], dia, geo)
                for r in aceitas
                if r.get("cidade") and (geo := ibge(r["uf"], r["cidade"]))
            )
        paginas.update({r["url"]: v.paginas[r["url"]] for r in aceitas})
    if locais:
        with db.cursor() as cur:
            cur.executemany(
                """INSERT INTO locais_anuncios(fonte,codigo,modelo,url,uf,dia,codigo_ibge)
                VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                locais,
            )
    desmobilizacoes.classificar(db, dia, paginas, marcador)
    return resultado


def nuvem(dia, janela=JANELA, *, somente_expansao=False):
    from .postgres import transacao

    with transacao() as db:
        feitas = regional.anteriores(db, dia, "%s")
        existentes = db.execute(
            "SELECT fonte,codigo FROM amostra_localizada WHERE dia=%s AND fonte='napista' "
            "UNION ALL SELECT fonte,codigo FROM scania_regionais WHERE dia=%s AND fonte='napista'",
            (dia, dia),
        ).fetchall()
        cobertura = list(linhas_dia(db, dia, "%s"))
    plano = CONSULTAS
    if somente_expansao:
        plano = nacional.CONSULTAS | PLANO_UF
        plano["napista"] = expansao()["napista"] | PLANO_UF["napista"]
    plano = vw30.priorizar(plano, cobertura, base_frota())
    visitas = coletar(feitas, janela=janela, existentes=existentes, plano=plano)
    if not visitas:
        return {}
    with transacao() as db:
        db.execute("SELECT pg_advisory_xact_lock(724001)")
        return salvar(db, dia, visitas, "%s")


def relatorio(db, dia=None, marcador="?"):
    destino = io.StringIO()
    writer = csv.writer(destino, lineterminator="\n")
    writer.writerow(
        (
            "dia",
            "fonte",
            "busca",
            "cartoes",
            "incluidas",
            "axor_2545s",
            "accelo_1117",
            "vw_18260",
            "modelos_incluidos",
            "erro",
            "catalogo",
            "revisao_km",
            "scania_fora_recorte",
            "vw_30320",
            "alertas_vw_30320",
        )
    )
    filtro = f" AND b.dia={marcador}" if dia else ""
    adicionais = {
        (data, f, b, t): n
        for data, f, b, t, n in db.execute(
            f"SELECT dia,fonte,busca,registrado_em,count(*) FROM scania_regionais b WHERE 1=1{filtro} GROUP BY 1,2,3,4",
            (dia,) if dia else (),
        )
    }
    linhas = db.execute(
        f"""
        SELECT b.dia,b.fonte,b.busca,b.registrado_em,b.cartoes,b.novas,b.erro,
               o.modelo,o.km,o.ano_informado,o.tipo_ano
        FROM buscas_regionais b LEFT JOIN ofertas_regionais o USING(dia,fonte,busca,registrado_em)
        WHERE substr(b.busca,1,7)='marcas/'{filtro}
        ORDER BY b.dia,b.fonte,b.busca,b.registrado_em,o.codigo
    """,
        (dia,) if dia else (),
    )
    grupos = {}
    for data, f, b, t, n, novas, erro, modelo, km, ano, tipo in linhas:
        itens = grupos.setdefault((data, f, b, t, n, novas, erro), [])
        if modelo:
            alerta = km is not None and (
                km > 3000000
                or (tipo == "modelo" and km < 10000 and int(str(data)[:4]) - ano >= 2)
            )
            itens.append((modelo, alerta))
    for (data, f, b, t, n, novas, erro), itens in grupos.items():
        modelos = [modelo for modelo, _ in itens]
        writer.writerow(
            (
                data,
                f,
                b,
                "" if f in vw30.LOJAS else n,
                novas,
                modelos.count(ofertas.AXOR),
                modelos.count(redes.ACCELO),
                modelos.count(redes.VW),
                " | ".join(sorted(set(modelos))),
                erro,
                CONSULTAS.get(f, {}).get(b, ""),
                sum(alerta for _, alerta in itens),
                adicionais.get((data, f, b, t), 0),
                modelos.count(redes.VW_30),
                n if f in vw30.LOJAS and not erro else "",
            )
        )
    return destino.getvalue()
