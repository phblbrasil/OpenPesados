"""Rodada nacional guiada pelo ranking municipal congelado no início da coleta."""

import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from time import monotonic

from psycopg.types.json import Jsonb

from . import (
    alocacao,
    frotas_regionais,
    iprf_painel,
    lacunas,
    regional,
    renovacao,
    revendas_regionais,
)
from . import buscas_regionais as br
from . import fontes_municipais as fontes
from .amostragem import linhas_dia
from .chromium import navegador
from .descricoes import ler_ficha
from .locais_anuncios import ibge
from .norte_nordeste import renderizar, repetida
from .postgres import transacao
from .ranking import ranking

PREFIXO = "municipal/"
PASTA = lacunas.RAIZ / ".local" / "direcionada"


@dataclass
class Tarefa:
    fonte: str
    chave: str
    alvos: list
    filtro: dict | None = None
    adicional: bool = False

    @property
    def id(self):
        return self.fonte, ("adicional/" if self.adicional else "") + self.chave


def alvos(d):
    # Intercalar três rankings por modelo sem repetir município ou perder a cota.
    from itertools import zip_longest

    grupos = defaultdict(list)
    saida = []
    for tipo, linhas in (
        ("iprf", iprf_painel.ordenar(d)),
        ("idade", renovacao.ordenar(d)),
        ("saldo", lacunas.ordenar(d)),
    ):
        for r in linhas:
            if r[1] and (r[7] or not d["resumo"][r[1]]["localizados"]):
                grupos[r[1], tipo].append(r)
    for i, s in enumerate(d["resumo"][1:], 1):
        vistos = set()
        candidatos = []
        for par in zip_longest(
            grupos[i, "iprf"], grupos[i, "idade"], grupos[i, "saldo"]
        ):
            for tipo, r in zip(("iprf", "idade", "saldo"), par, strict=True):
                if not r or r[0] in vistos:
                    continue
                c, _, n, _, p12, _, a, baixa, *perfil = r
                vistos.add(c)
                uf, cidade = d["mapa"][c]
                candidatos.append(
                    {
                        "modelo": s["modelo"],
                        "codigo_ibge": c,
                        "municipio": cidade,
                        "uf": uf,
                        "posicao": len(vistos),
                        "saldo": n - p12 if p12 is not None else None,
                        "anuncios": a,
                        "criterio": "pouca_oferta" if baixa else "sem_amostra",
                        "origem": tipo,
                        "iprf": r[12] if len(r) > 12 else None,
                        "cinco": perfil[2] if perfil else None,
                        "dez": perfil[3] if perfil else None,
                    }
                )
        if "cobertura" in d and "regioes" in s:
            saida.extend(alocacao.selecionar(d, s, candidatos))
        else:
            saida.extend(candidatos[:10])
    return sorted(
        saida,
        key=lambda x: (*prioridade(x), x["anuncios"], x["codigo_ibge"]),
    )


def prioridade(a):
    if "prioridade_coleta" in a:
        return a["posicao"], -a["prioridade_coleta"]
    if a.get("origem") == "iprf":
        return a["posicao"], -a["iprf"]
    return a["posicao"], -(a["cinco"] if a.get("origem") == "idade" else a["saldo"])


def tarefas(lista):
    por_uf = defaultdict(list)
    por_modelo = defaultdict(list)
    for a in lista:
        por_uf[a["uf"]].append(a)
        por_modelo[a["modelo"], a["uf"]].append(a)
    if not lista:
        return []
    saida = [Tarefa("napista", uf, grupo) for uf, grupo in por_uf.items()]
    saida.append(Tarefa("scvirtual", "mapa", lista))
    for b in br.rotas():
        # Esses três códigos redirecionaram para a página inicial sem manter o filtro.
        if b["fonte"] != "maquinas" or b["busca"] in {"26653", "26659", "26656"}:
            continue
        if grupo := por_modelo.get((b["modelo"], b["uf"])):
            saida.append(Tarefa("maquinas", b["chave"], grupo, b))
    for b in br.versoes():
        if b["fonte"] == "trucadao" and b["modelo"] == fontes.axor2545.MODELO:
            grupo = [a for a in lista if a["modelo"] == b["modelo"]]
            if grupo:
                saida.append(Tarefa("trucadao", b["busca"], grupo, b))
    for f, (_, cidade, uf, _) in fontes.CANAIS.items():
        if f in revendas_regionais.CANAIS or f in frotas_regionais.CANAIS:
            foco = (
                frotas_regionais.FOCO
                if f in frotas_regionais.CANAIS
                else revendas_regionais.FOCO
            )
            grupo = [a for a in lista if a["modelo"] in foco]
            if grupo:
                saida.append(Tarefa(f, "estoque", grupo))
            continue
        c = ibge(uf, cidade) if uf else None
        grupo = [a for a in lista if not c or a["codigo_ibge"] == c]
        if grupo:
            # Priorizar o recorte local, sem descartar alertas de outros modelos da rede.
            saida.append(
                Tarefa(
                    f,
                    "estoque",
                    grupo + [a for a in lista if c and a["codigo_ibge"] != c],
                )
            )
    # A vitrine limitada do portal deve primeiro explorar origens alternativas.
    for t in saida:
        if t.fonte not in fontes.CANAIS:
            t.alvos = sorted(t.alvos, key=lambda a: t.fonte == a.get("canal_dominante"))

    def ordem(t):
        a = t.alvos[0]
        return t.fonte == a.get("canal_dominante"), *prioridade(a), t.id

    return sorted(saida, key=ordem)


def preparar(dia):
    with transacao() as db:
        linha = db.execute(
            "SELECT mes,alvos FROM roteiros_municipais WHERE dia=%s", (dia,)
        ).fetchone()
        if not linha:
            base = db.execute(
                "SELECT mes,conteudo FROM lacunas_mercado WHERE dia=%s AND mes=(SELECT max(mes) FROM renavam_edicoes)",
                (dia,),
            ).fetchone()
            if not base:
                return None
            mes, bloco = base
            lista = alvos(json.loads(gzip.decompress(bloco)))
            db.execute(
                "INSERT INTO roteiros_municipais VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (dia, mes, Jsonb(lista)),
            )
            linha = db.execute(
                "SELECT mes,alvos FROM roteiros_municipais WHERE dia=%s", (dia,)
            ).fetchone()
        _, lista = linha
        feitas = db.execute(
            """SELECT fonte,busca,erro FROM visitas_municipais WHERE dia=%s""", (dia,)
        ).fetchall()
        vistas = {
            (f, c)
            for f, c in db.execute(
                "SELECT fonte,codigo FROM amostra_localizada WHERE dia=%s UNION SELECT fonte,codigo FROM scania_regionais WHERE dia=%s",
                (dia, dia),
            )
        }
        restritas = {
            f
            for f, _, e in regional.anteriores(db, dia, "%s")
            if e in ("AcessoRestrito", "PermissionError")
        }
    return lista, feitas, vistas, restritas


def fila(lista, feitas, restritas, *, anteriores=None):
    """Uma ampliação no mesmo dia deve preservar os pares e visitas já congelados."""
    if anteriores is not None:
        pares = {(a["modelo"], a["codigo_ibge"]) for a in anteriores}
        lista = [a for a in lista if (a["modelo"], a["codigo_ibge"]) not in pares]
    prontas = {(f, b) for f, b, e in feitas if e is None}
    erros = Counter((f, b) for f, b, e in feitas if e)
    bloqueadas = restritas | {
        f for f, _, e in feitas if e in ("AcessoRestrito", "PermissionError")
    }
    faltam = []
    for t in tarefas(lista):
        if anteriores is not None:
            if t.fonte in fontes.CANAIS:
                continue  # A triagem dos estoques não depende do filtro municipal.
            t.adicional = True
        if t.id not in prontas and erros[t.id] < 2 and t.fonte not in bloqueadas:
            faltam.append(t)
    return sorted(faltam, key=lambda t: erros[t.id])


def scv(alvos, ler, vistos, abrir):
    url = fontes.SCV + "sitemap.xml"
    links = fontes.mapa_scv(ler(url), alvos, vistos)
    res = fontes.Resultado([url], len(links))
    for link, (_, m, c) in links[:18]:
        s = abrir(link)
        res.paginas.append(link)
        r = fontes.ficha_scv(link, s, m, c)
        if r:
            res.ofertas.append((r, c))
    if len(links) > 18:
        res.avisos.append("limite de 18 fichas")
    return res


class Prazo(Exception):
    pass


def coletar(
    roteiro, vistos, *, janela=155, ler=ler_ficha, render=None, empacotado=True
):
    grupos = defaultdict(list)
    for t in roteiro:
        grupos[t.fonte].append(t)
    limite = monotonic() + janela

    def consultar(grupo):
        def baixar(u):
            if monotonic() >= limite:
                raise Prazo
            return ler(u)

        def abrir(link):
            if monotonic() >= limite:
                raise Prazo
            if render:
                return render(link)
            nonlocal aba
            if aba is None:
                browser = stack.enter_context(navegador(empacotado=empacotado))
                aba = browser.new_page()
            if t.fonte in revendas_regionais.DINAMICOS:
                return revendas_regionais.renderizar(aba, link)
            s = renderizar(aba, link)
            if aba.url != link:
                raise ValueError("Redirecionamento de ficha")
            return s

        from contextlib import ExitStack

        aba = None
        resultado = []
        ids = vistos.copy()
        with ExitStack() as stack:
            for t in grupo:
                if monotonic() >= limite:
                    break
                f = t.fonte
                try:
                    if f == "napista":
                        res = fontes.napista(t.chave, t.alvos, baixar, ids.copy())
                    elif f == "maquinas":
                        res = fontes.maquinas(t.filtro, t.alvos, baixar, ids.copy())
                    elif f == "scvirtual":
                        res = scv(t.alvos, baixar, ids, abrir)
                    elif f == "trucadao":
                        res = fontes.axor(t.filtro, t.alvos, baixar, ids)
                    elif f in frotas_regionais.CANAIS:
                        res = frotas_regionais.monitorar(
                            f, t.alvos, baixar, fontes.Resultado()
                        )
                    elif f in revendas_regionais.CANAIS:
                        res = revendas_regionais.monitorar(
                            f, t.alvos, baixar, abrir, fontes.Resultado()
                        )
                    else:
                        res = fontes.direto(f, t.alvos, baixar)
                except Prazo:
                    break
                except Exception as exc:  # noqa: BLE001 - isolar o erro por fonte e filtro
                    restrito = isinstance(exc, PermissionError) or getattr(
                        exc, "code", None
                    ) in (401, 403, 429)
                    resultado.append(
                        (
                            t,
                            fontes.Resultado(),
                            "AcessoRestrito" if restrito else type(exc).__name__,
                        )
                    )
                    if restrito:
                        break
                else:
                    ids.update((f, r["codigo"]) for r, _ in res.ofertas)
                    resultado.append((t, res, None))
        return resultado

    with ThreadPoolExecutor(max_workers=6) as pool:
        return [v for grupo in pool.map(consultar, grupos.values()) for v in grupo]


def selecionar(t, res, atuais, segmentos):
    pares = {(a["modelo"], a["codigo_ibge"]): a["uf"] for a in t.alvos}
    novas = []
    for r, c in res.ofertas:
        if pares.get((r["modelo"], c)) != r["uf"] or not c:
            raise ValueError("Oferta fora da prioridade municipal")
        if repetida(t.fonte, r, atuais) or any(
            k["codigo"] == r["codigo"]
            and br.rede(k["fonte"], k.get("url", "")) == br.rede(t.fonte, r["url"])
            for k in atuais
        ):
            continue
        v = dict(
            r,
            fonte=t.fonte,
            segmento=segmentos.get(r["modelo"], "Pesado"),
            codigo_ibge=c,
        )
        novas.append(v)
        atuais.append(v)
    return novas


def salvar(db, dia, visitas):
    db.execute("SELECT pg_advisory_xact_lock(724001)")
    atuais = list(linhas_dia(db, dia, "%s"))
    if not atuais:
        raise ValueError("Sem amostra do dia")
    atuais.extend(
        dict(zip(("fonte", "codigo", "modelo", "ano_informado", "km"), x, strict=True))
        for x in db.execute(
            "SELECT fonte,codigo,modelo,ano_informado,km FROM scania_regionais WHERE dia=%s",
            (dia,),
        )
    )
    feitas = {
        (f, b)
        for f, b in db.execute(
            "SELECT fonte,busca FROM visitas_municipais WHERE dia=%s AND erro IS NULL",
            (dia,),
        )
    }
    segmentos = {x["modelo"]: x["segmento"] for x in ranking()}
    total = 0
    for t, res, erro in visitas:
        if t.id in feitas:
            continue
        novas = selecionar(t, res, atuais, segmentos)
        if novas:
            b = {"fonte": t.fonte, "busca": PREFIXO + t.id[1]}
            if not regional.registrar(db, dia, b, res.cartoes, novas, None, "%s"):
                raise ValueError("Visita já registrada")
            with db.cursor() as cur:
                cur.executemany(
                    """INSERT INTO locais_anuncios(fonte,codigo,modelo,url,uf,dia,codigo_ibge)
                    VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    [
                        (
                            t.fonte,
                            x["codigo"],
                            x["modelo"],
                            x["url"],
                            x["uf"],
                            dia,
                            x["codigo_ibge"],
                        )
                        for x in novas
                    ],
                )
        resultado = {
            "cartoes": res.cartoes,
            "paginas": res.paginas,
            "pistas": res.pistas,
            "avisos": res.avisos,
            "validadas": len(res.ofertas),
            "novas": [[x["modelo"], x["codigo_ibge"], x["url"]] for x in novas],
        }
        if t.adicional:
            resultado["alvos_adicionais"] = t.alvos
        db.execute(
            "INSERT INTO visitas_municipais(dia,fonte,busca,resultado,erro) VALUES (%s,%s,%s,%s,%s)",
            (dia, *t.id, Jsonb(resultado), erro),
        )
        total += len(novas)
        if not erro:
            feitas.add(t.id)
    return total


def nuvem(dia, **opcoes):
    base = preparar(dia)
    if not base:
        return {"situacao": "aguardando ranking do dia"}
    lista, feitas, vistos, restritas = base
    roteiro = fila(lista, feitas, restritas)
    visitas = coletar(roteiro, vistos, **opcoes)
    novas = 0
    if visitas:
        with transacao() as db:
            novas = salvar(db, dia, visitas)
    # Reexecutável se a própria publicação falhar depois de gravar as ofertas.
    lacunas.atualizar(dia, buscar=False)
    feitas.extend((*t.id, e) for t, _, e in visitas)
    return {
        "alvos": len(lista),
        "consultas": len(visitas),
        "novas": novas,
        "pendentes": len(fila(lista, feitas, restritas)),
        "falhas": len(
            {(f, b) for f, b, e in feitas if e}
            - {(f, b) for f, b, e in feitas if not e}
        ),
    }


def simulacao(d):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        (
            "dia_base",
            "mes",
            "modelo",
            "codigo_ibge",
            "municipio",
            "uf",
            "posicao",
            "ranking",
            "criterio",
            "saldo_12m",
            "cinco_ou_mais",
            "dez_ou_mais",
            "iprf",
            "anuncios",
            *alocacao.CAMPOS,
        )
    )
    for a in alvos(d):
        w.writerow(
            (
                d["dia"],
                d["meses"][0],
                a["modelo"],
                a["codigo_ibge"],
                a["municipio"],
                a["uf"],
                a["posicao"],
                a["origem"],
                a["criterio"],
                a["saldo"],
                a["cinco"],
                a["dez"],
                a["iprf"],
                a["anuncios"],
                *(a.get(k) for k in alocacao.CAMPOS),
            )
        )
    return out.getvalue()


def relatorio(db, modo):
    dia, mes, lista = db.execute(
        "SELECT dia,mes,alvos FROM roteiros_municipais ORDER BY dia DESC LIMIT 1"
    ).fetchone()
    visitas = {
        (f, b): (res, erro)
        for f, b, res, erro in db.execute(
            "SELECT fonte,busca,resultado,erro FROM visitas_municipais WHERE dia=%s ORDER BY registrado_em",
            (dia,),
        )
    }
    roteiro = tarefas(lista)
    adicionais = {}
    for (fonte, busca), (resultado, _) in visitas.items():
        if grupo := resultado.get("alvos_adicionais"):
            roteiro.append(Tarefa(fonte, busca, grupo))
            for a in grupo:
                adicionais[a["modelo"], a["codigo_ibge"]] = a
    lista = [*lista, *adicionais.values()]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    if modo == "fila":
        w.writerow(
            [
                "dia",
                "mes",
                "posicao",
                "modelo",
                "codigo_ibge",
                "municipio",
                "uf",
                "saldo_12m",
                "anuncios_antes",
                "criterio",
                "novas",
                "consultas_concluidas",
                "fontes",
                "ranking",
                "cinco_ou_mais",
                "dez_ou_mais",
                "iprf",
                *alocacao.CAMPOS,
                "rodada",
            ]
        )
        indices = defaultdict(list)
        inclusoes = Counter()
        for t in roteiro:
            if t.id not in visitas or visitas[t.id][1]:
                continue
            for a in t.alvos:
                if t.fonte in fontes.CANAIS:
                    continue
                indices[a["modelo"], a["codigo_ibge"]].append(t.fonte)
            inclusoes.update((m, c) for m, c, _ in visitas[t.id][0]["novas"])
        for a in lista:
            chave = a["modelo"], a["codigo_ibge"]
            w.writerow(
                [
                    dia,
                    mes,
                    a["posicao"],
                    a["modelo"],
                    a["codigo_ibge"],
                    a["municipio"],
                    a["uf"],
                    a["saldo"],
                    a["anuncios"],
                    a["criterio"],
                    inclusoes[chave],
                    len(indices[chave]),
                    " | ".join(sorted(set(indices[chave]))),
                    a.get("origem", "saldo"),
                    a.get("cinco"),
                    a.get("dez"),
                    a.get("iprf"),
                    *(a.get(k) for k in alocacao.CAMPOS),
                    "adicional" if chave in adicionais else "inicial",
                ]
            )
    elif modo == "buscas":
        w.writerow(
            [
                "dia",
                "fonte",
                "busca",
                "situacao",
                "cartoes",
                "validadas",
                "novas",
                "pistas",
                "avisos",
                "catalogos",
            ]
        )
        for t in roteiro:
            r, e = visitas.get(t.id, ({}, "pendente"))
            w.writerow(
                [
                    dia,
                    *t.id,
                    e or "concluida",
                    r.get("cartoes"),
                    r.get("validadas"),
                    len(r.get("novas", [])),
                    len(r.get("pistas", [])),
                    " | ".join(r.get("avisos", [])),
                    " | ".join(r.get("paginas", [])),
                ]
            )
    elif modo == "resultados":
        w.writerow(
            [
                "dia",
                "fonte",
                "canal",
                "modelo",
                "codigo_ibge",
                "municipio",
                "uf",
                "situacao",
                "url",
            ]
        )
        locais = {x["codigo_ibge"]: (x["municipio"], x["uf"]) for x in lista}
        for (f, _), (r, _) in visitas.items():
            for m, c, u in r["novas"]:
                w.writerow([dia, f, "Marketplace", m, c, *locais[c], "incluida", u])
            for m, u, motivo in r["pistas"]:
                w.writerow([dia, f, fontes.CANAIS[f][0], m, "", "", "", motivo, u])
    else:
        raise ValueError("Relatório inválido")
    return out.getvalue()


def exportar():
    PASTA.mkdir(parents=True, exist_ok=True)
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        for nome in ("fila", "buscas", "resultados"):
            temp = PASTA / (nome + ".tmp")
            temp.write_text(relatorio(db, nome), encoding="utf-8")
            temp.replace(PASTA / (nome + ".csv"))


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(lacunas.RAIZ / ".env.local", interpolate=False)
    exportar()
