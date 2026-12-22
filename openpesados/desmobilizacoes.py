"""Busca diária dos 23 modelos em estoques de transportadoras, por setor."""

import csv
import io
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from . import aplicacoes, norte_nordeste, regional, setores
from .amostragem import linhas_dia
from .descricoes import ler_ficha, validar_url
from .ranking import ranking

BUSCA = "setores/23"


@dataclass
class Visita:
    fonte: str
    cartoes: int = 0
    erro: str | None = None
    triagem: list = field(default_factory=list)
    itens: list = field(default_factory=list)
    # Respostas restritas à execução. Evita buscar a ficha novamente para classificá-la.
    paginas: dict = field(default_factory=dict, repr=False)


def pesquisar(fonte, dia, modelos, ler=ler_ficha, limite=float("inf")):
    def abrir(url):
        if monotonic() >= limite:
            raise TimeoutError
        return ler(url)

    pagina = BeautifulSoup(abrir(setores.FONTES[fonte].url), "html.parser")
    cartoes = setores.cartoes(fonte, pagina)
    visita = Visita(fonte, len(cartoes))
    for codigo, (url, titulo) in cartoes.items():
        modelo = setores.rotulo(fonte, titulo)
        if modelo not in modelos:
            continue
        if not validar_url({"fonte": fonte, "codigo": codigo, "url": url}):
            raise ValueError("Ficha não autorizada")
        r = None
        try:
            html = abrir(url)
            motivo, r, _ = setores.ficha(
                fonte, url, codigo, modelo, BeautifulSoup(html, "html.parser"), dia
            )
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
            motivo = "inativa"
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            motivo = "divergente"
        visita.triagem.append((codigo, modelo, motivo, url))
        if r:
            visita.itens.append(r)
            visita.paginas[url] = html
    return visita


def coletar(dia, feitas, ler=ler_ficha, janela=145):
    limite = monotonic() + janela
    modelos = set(aplicacoes.modelos())
    pular = {
        f for f, b, e in feitas if (b == BUSCA and e is None) or e == "AcessoRestrito"
    }

    def consultar(f):
        try:
            return pesquisar(f, dia, modelos, ler, limite)
        except (HTTPError, PermissionError) as exc:
            restrito = isinstance(exc, PermissionError) or exc.code in (401, 403, 429)
            return Visita(f, erro="AcessoRestrito" if restrito else "HTTPError")
        except (
            OSError,
            HTTPException,
            ValueError,
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            return Visita(f, erro=type(exc).__name__)

    # Um domínio por tarefa. A ordem de gravação é estável mesmo em caso de empate.
    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(consultar, [f for f in setores.FONTES if f not in pular]))


def salvar(db, dia, visitas, marcador="?"):
    ofertas = list(linhas_dia(db, dia, marcador))
    if not ofertas:
        raise ValueError("Execute a coleta diária antes das desmobilizações")
    segmentos = {r["modelo"]: r["segmento"] for r in ranking()}
    resultado = {}
    paginas = {}
    for visita in visitas:
        fonte = visita.fonte
        aceitas = []
        repetidas = set()
        for r in visita.itens:
            if norte_nordeste.repetida(fonte, r, ofertas):
                repetidas.add(r["codigo"])
                continue
            aceitas.append(dict(r, segmento=segmentos.get(r["modelo"], "Pesado")))
            ofertas.append(dict(r, fonte=fonte))
        chave = regional.registrar(
            db,
            dia,
            {"fonte": fonte, "busca": BUSCA},
            visita.cartoes,
            aceitas,
            visita.erro,
            marcador,
        )
        if not chave:
            continue
        if visita.triagem:
            with closing(db.cursor()) as cursor:
                cursor.executemany(
                    regional.inserir("triagem_setorial", marcador),
                    [
                        (*chave, c, m, "repetida" if c in repetidas else motivo, url)
                        for c, m, motivo, url in visita.triagem
                    ],
                )
        if visita.erro:
            resultado[fonte] = "restrito" if visita.erro == "AcessoRestrito" else "erro"
        else:
            resultado[fonte] = len(aceitas)
        for r in aceitas:
            paginas[r["url"]] = visita.paginas[r["url"]]
    classificar(db, dia, paginas, marcador)
    return resultado


def classificar(db, dia, paginas, marcador):
    """Reusar apenas as páginas das ofertas incluídas na própria transação."""
    if paginas:

        def fila(origem):
            return [
                r
                for r in aplicacoes.pendentes(db, dia, marcador, origem=origem)
                if r["url"] in paginas
            ]

        usos, vinculos, _ = aplicacoes.processar(
            fila(False), fila(True), set(), float("inf"), paginas.__getitem__
        )
        aplicacoes.gravar(db, usos, marcador)
        aplicacoes.gravar(db, vinculos, marcador, "vinculos_frota")


def nuvem(dia, janela=145):
    from .postgres import transacao

    with transacao() as db:
        feitas = regional.anteriores(db, dia, "%s")
    visitas = coletar(dia, feitas, janela=janela)
    if not visitas:
        return {}
    with transacao() as db:
        db.execute("SELECT pg_advisory_xact_lock(724001)")
        return salvar(db, dia, visitas, "%s")


def relatorio(db, dia=None, marcador="?"):
    """Uma linha por tentativa por catálogo, inclusive falhas e buscas sem resultado."""
    destino = io.StringIO()
    writer = csv.writer(destino, lineterminator="\n")
    writer.writerow(
        (
            "dia",
            "fonte",
            "setores_da_transportadora",
            "cartoes",
            "nos_23_modelos",
            "historicas",
            "inativas",
            "divergentes",
            "repetidas",
            "incluidas",
            "com_indicacao_de_desmobilizacao",
            "com_anuncio_semelhante_em_outro_canal",
            "modelos_incluidos",
            "erro",
            "catalogo",
            "referencia_setores",
        )
    )
    filtro = f" AND b.dia={marcador}" if dia else ""
    linhas = db.execute(
        f"""
        WITH ofertas AS (
            SELECT dia,fonte,codigo,modelo,ano_informado,tracao,valor_exibido_brl,
                   empresa_ref,desmobilizacao FROM amostra_vinculos
            WHERE empresa_ref<>''
        )
        SELECT b.dia,b.fonte,b.registrado_em,b.cartoes,b.erro,
               t.motivo,t.modelo,a.desmobilizacao, EXISTS (
                   SELECT 1 FROM ofertas o WHERE o.dia=a.dia AND o.fonte<>a.fonte
                   AND o.empresa_ref=a.empresa_ref AND o.modelo=a.modelo
                   AND o.ano_informado=a.ano_informado AND o.tracao=a.tracao
                   AND a.tracao<>'' AND o.valor_exibido_brl=a.valor_exibido_brl
               )
        FROM buscas_regionais b
        LEFT JOIN triagem_setorial t USING(dia,fonte,busca,registrado_em)
        LEFT JOIN ofertas a ON a.dia=t.dia AND a.fonte=t.fonte
            AND a.codigo=t.codigo AND t.motivo='incluida'
        WHERE b.busca={marcador}{filtro}
        ORDER BY b.dia,b.fonte,b.registrado_em,t.codigo
    """,
        (BUSCA, dia) if dia else (BUSCA,),
    )
    grupos = {}
    for data, fonte, instante, n, erro, motivo, modelo, baixa, semelhante in linhas:
        contagem, aceitos = grupos.setdefault(
            (str(data), fonte, instante, n, erro), (Counter(), set())
        )
        if motivo:
            contagem["fichas"] += 1
            contagem[motivo] += 1
        if motivo == "incluida":
            aceitos.add(modelo)
            contagem["desmobilizacao"] += baixa or 0
            contagem["semelhante"] += int(semelhante)
    for (data, f, _, n, erro), (c, modelos) in grupos.items():
        ref = setores.FONTES[f]
        writer.writerow(
            (
                data,
                f,
                " | ".join(ref.setores),
                n,
                c["fichas"],
                c["historica"],
                c["inativa"],
                c["divergente"],
                c["repetida"],
                c["incluida"],
                c["desmobilizacao"],
                c["semelhante"],
                " | ".join(sorted(modelos)),
                erro,
                ref.url,
                ref.referencia,
            )
        )
    return destino.getvalue()
