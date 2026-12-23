"""Renovação observada sobre a frota inicial. Referência contemporânea sem a própria cidade."""

import csv
import gzip
import io
import json
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from . import iprf, lacunas
from . import validacao as v
from .postgres import transacao
from .serie_renavam import geografia

VERSAO = 1
ARQUIVO = Path(__file__).resolve().parents[1] / "dados" / "perfis_taxas.csv"
MIN_CIDADES = 10
MIN_PARES = 100
MIN_FROTA = 10
MIN_MOVIMENTOS = 2
PESO = 20
# O código também é usado na comparação com o mesmo mês do ano anterior.
ESTADOS = [
    "Sem base",
    "Sem referência",
    "Frota pequena",
    "Dentro ou abaixo",
    "Acima",
    "Destaque",
]


def gerar_perfis():
    from .treinar_iprf import perfis

    mapa = perfis()
    with ARQUIVO.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["codigo_ibge", "perfil"])
        w.writerows(sorted(mapa.items()))


def perfis():
    with ARQUIVO.open(encoding="utf-8") as f:
        nomes = {r["codigo_ibge"]: r["perfil"] for r in csv.DictReader(f)}
    perfis = sorted(set(nomes.values()))
    if len(nomes) != 5570 or len(perfis) != 6:
        raise ValueError("Base de perfis econômicos incompleta")
    return perfis, {c: perfis.index(s) for c, s in nomes.items()}


class Linha(NamedTuple):
    codigo: str
    modelo: int
    setor: int
    frota: int
    movimentos: int | None
    cidades: int
    pares: int
    soma: int
    estado: int
    anterior: int | None

    @property
    def referencia(self):
        return self.soma / self.pares if self.estado >= 2 else None

    @property
    def taxa(self):
        return self.movimentos / self.frota if self.movimentos is not None else None

    @property
    def acima(self):
        if self.estado < 2:
            return None
        return self.movimentos * self.pares > self.frota * self.soma

    @property
    def margem(self):
        if self.estado >= 2:
            return (self.movimentos - self.frota * self.referencia) / (
                self.frota + PESO
            )


def classificar(n, y, k, frota, soma):
    if y is None:
        return 0
    if not 0 <= y <= n or not 0 <= soma <= frota or n <= 0:
        raise ValueError("Volume incompatível com a frota")
    if k < MIN_CIDADES or frota < MIN_PARES:
        return 1
    if n < MIN_FROTA:
        return 2
    if y * frota <= soma * n:
        return 3
    return 5 if y >= MIN_MOVIMENTOS and soma > 0 else 4


def comparar(amostra, anterior):
    totais = defaultdict(lambda: [0, 0, 0])
    for c, i, s, n, y in amostra:
        if y is not None and s >= 0:
            grupo = totais[i, s]
            grupo[0] += 1
            grupo[1] += n
            grupo[2] += y
    linhas = []
    for c, i, s, n, y in amostra:
        k = frota = soma = 0
        if y is not None and s >= 0:
            a, b, d = totais[i, s]
            k, frota, soma = a - 1, b - n, d - y
        estado = classificar(n, y, k, frota, soma)
        linhas.append(
            Linha(c, i, s, n, y, k, frota, soma, estado, anterior.get((c, i)))
        )
    return linhas


def resumo(linhas):
    cont = defaultdict(lambda: [0] * 10)
    for r in linhas:
        for chave in [(r.modelo, r.setor), (r.modelo, -2), (0, r.setor), (0, -2)]:
            a = cont[chave]
            a[0] += 1
            if r.movimentos is None:
                continue
            a[1] += 1
            a[2] += r.frota
            a[3] += r.movimentos
            a[4] += r.estado >= 2
            a[5] += bool(r.acima)
            a[6] += r.estado == 5
            if r.estado >= 3 and r.anterior is not None and r.anterior >= 3:
                a[7] += r.anterior == 5
                a[8] += r.anterior == 5 and r.acima
                a[9] += r.anterior == 5 and r.estado == 5
    return [[i, s, *val] for (i, s), val in sorted(cont.items())]


def periodo(mes):
    ano = int(mes[:4]) - 1
    return f"{ano}-12", f"{ano}-{mes[5:]}"


def ler(db, mes):
    r = db.execute(
        "SELECT dados FROM taxas_renovacao WHERE iprf=%s AND versao=%s AND mes=%s",
        (iprf.VERSAO, VERSAO, mes),
    ).fetchone()
    if not r:
        raise ValueError("Competência ainda não processada")
    return r[0]


def calcular(db, mes, modelos, setores, codigos, base):
    inicio, antes = periodo(mes)
    atual = iprf.carregar(db, mes)
    cidades, det = v.edicao(db, mes, modelos)
    novos = v.fabricados(mes, modelos, det)
    a, locais = base
    pares = list(v.observar(a, a, atual, novos, cidades, locais))
    # Sem ano válido também precisa aparecer na auditoria, fora do denominador.
    sem_ano = [r for r in a.values() if r.i and r.frota and r.pontos is None]
    passado = (
        json.loads(gzip.decompress(ler(db, antes))) if antes >= "2021-01" else None
    )
    if passado and (passado["modelos"] != modelos or passado["perfis"] != setores):
        raise ValueError("Catálogo ou perfis alterados")
    dados = {
        "mes": mes,
        "inicio": inicio,
        "modelos": modelos,
        "perfis": setores,
        "peso": PESO,
        "estados": ESTADOS,
    }
    sumario = {}
    for teste in v.TESTES:
        amostra = [
            (p.codigo, p.modelo, codigos.get(p.codigo, -1), p.inicio, getattr(p, teste))
            for p in pares
        ]
        amostra.extend(
            (r.codigo, r.i, codigos.get(r.codigo, -1), r.frota, None) for r in sem_ano
        )
        anterior = {(r[0], r[1]): r[8] for r in passado[teste]} if passado else {}
        linhas = comparar(amostra, anterior)
        dados[teste] = linhas
        sumario[teste] = resumo(linhas)
    return sumario, dados


def atualizar(limite=None):
    with transacao() as db:
        modelos, _ = v.pendentes(db)
        meses = [
            m
            for (m,) in db.execute(
                """SELECT i.mes FROM iprf_mensal i LEFT JOIN taxas_renovacao t
            ON (i.mes,i.versao,%s)=(t.mes,t.iprf,t.versao)
            WHERE i.versao=%s AND i.mes>='2021-01' AND t.mes IS NULL ORDER BY i.mes""",
                (VERSAO, iprf.VERSAO),
            )
        ]
        if db.execute(
            "SELECT 1 FROM iprf_mensal WHERE versao=%s AND mes>='2020-12' AND repetida LIMIT 1",
            (iprf.VERSAO,),
        ).fetchone():
            raise ValueError("Revisar mês repetido")
    setores, codigos = perfis()
    ultimo = None
    feitas = 0
    for mes in meses[:limite]:
        inicio, _ = periodo(mes)
        with transacao() as db:
            if inicio != ultimo:
                base = iprf.carregar(db, inicio), v.edicao(db, inicio, modelos)[0]
                ultimo = inicio
            dados, linhas = calcular(db, mes, modelos, setores, codigos, base)
            feitas += db.execute(
                """INSERT INTO taxas_renovacao VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    iprf.VERSAO,
                    VERSAO,
                    mes,
                    lacunas.compactar(dados),
                    lacunas.compactar(linhas),
                ),
            ).rowcount
        print("Taxas", mes, flush=True)
    return {"novas": feitas, "pendentes": len(meses) - feitas}


def meses(db):
    return [
        m
        for (m,) in db.execute(
            "SELECT mes FROM taxas_renovacao WHERE iprf=%s AND versao=%s ORDER BY mes DESC",
            (iprf.VERSAO, VERSAO),
        )
    ]


def numero(valor):
    return None if valor is None else round(valor, 7)


def municipais(dados, teste, *, selecionado=0, destaques=False):
    if teste not in v.TESTES or not 0 <= selecionado <= len(dados["modelos"]):
        raise ValueError("Recorte inválido")
    locais = {c: (u, n) for (u, _), (c, n) in geografia().items()}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "mes",
            "ibge",
            "uf",
            "municipio",
            "modelo",
            "perfil_ibge",
            "frota_inicial",
            "sinal",
            "taxa",
            "referencia",
            "esperado",
            "excesso_ajustado",
            "outras_cidades",
            "frota_pares",
            "sinais_pares",
            "acima",
            "situacao",
            "destaque_ano_anterior",
        ]
    )
    linhas = [
        Linha(*r)
        for r in dados[teste]
        if (not selecionado or r[1] == selecionado) and (not destaques or r[8] == 5)
    ]
    linhas.sort(
        key=lambda r: (
            r.estado == 5,
            r.margem if r.margem is not None else -1,
            r.frota,
        ),
        reverse=True,
    )
    for r in linhas:
        ref = r.referencia
        w.writerow(
            [
                dados["mes"],
                r.codigo,
                *locais[r.codigo],
                dados["modelos"][r.modelo - 1],
                dados["perfis"][r.setor] if r.setor >= 0 else "",
                r.frota,
                r.movimentos,
                numero(r.taxa),
                numero(ref),
                numero(ref * r.frota if ref is not None else None),
                numero(r.margem),
                r.cidades,
                r.pares,
                r.soma,
                int(r.acima) if r.acima is not None else None,
                ESTADOS[r.estado],
                int(r.anterior == 5)
                if r.anterior is not None and r.anterior >= 3
                else None,
            ]
        )
    return out.getvalue()


def serie(db):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "mes",
            "teste",
            "modelo",
            "perfil",
            "pares_iniciais",
            "elegiveis",
            "frota_inicial",
            "sinais",
            "taxa",
            "com_referencia",
            "acima",
            "destaques",
            "destaques_anteriores_comparaveis",
            "seguem_acima",
            "repetiram_destaque",
        ]
    )
    ref = meses(db)
    if not ref:
        raise ValueError("Série vazia")
    dados = json.loads(gzip.decompress(ler(db, ref[0])))
    for mes, blob in db.execute(
        "SELECT mes,resumo FROM taxas_renovacao WHERE iprf=%s AND versao=%s ORDER BY mes",
        (iprf.VERSAO, VERSAO),
    ):
        for teste, linhas in json.loads(gzip.decompress(blob)).items():
            totais = {(i, s): campos for i, s, *campos in linhas}
            for i, modelo in enumerate(["Todos", *dados["modelos"]]):
                for s, perfil in [
                    (-2, "Todos"),
                    (-1, "Sem perfil"),
                    *enumerate(dados["perfis"]),
                ]:
                    a = totais.get((i, s), [0] * 10)
                    w.writerow(
                        [
                            mes,
                            teste,
                            modelo,
                            perfil,
                            *a[:4],
                            numero(a[3] / a[2]) if a[2] else None,
                            *a[4:],
                        ]
                    )
    return out.getvalue()


def parear(atuais, anteriores):
    """Atribui aos controles o mesmo peso por estrato dos destaques anteriores."""
    from bisect import bisect_right

    historico = {(r[0], r[1]): r[3] for r in anteriores}
    grupos = defaultdict(lambda: [0, 0, 0, 0])
    for r in atuais:
        if r[8] < 3 or (r[9] or 0) < 3:
            continue
        porte = bisect_right((25, 50, 100), historico[r[0], r[1]])
        g = grupos[r[1], r[2], porte]
        j = 0 if r[9] == 5 else 2
        g[j] += 1
        g[j + 1] += r[4] * r[6] > r[7] * r[3]
    saida = defaultdict(lambda: [0, 0, 0, 0.0])
    for (i, s, _), (n, y, k, z) in grupos.items():
        if not n or k < 3:
            continue
        for chave in [(i, s), (i, -1), (0, s), (0, -1)]:
            r = saida[chave]
            r[0] += n
            r[1] += y
            r[2] += k
            r[3] += n * z / k
    return {
        f"{i}/{s}": [n, y, k, y / n, esperado / n]
        for (i, s), (n, y, k, esperado) in saida.items()
    }


def detalhar(dados, passado):
    dados["comparacao"] = {
        t: parear(dados[t], passado[t]) if passado else {} for t in v.TESTES
    }
    return lacunas.compactar(dados)


def bloco(db, mes, blob):
    _, ant = periodo(mes)
    passado = json.loads(gzip.decompress(ler(db, ant))) if ant >= "2021-01" else None
    return detalhar(json.loads(gzip.decompress(blob)), passado)


def exportar(db, pasta, pacote):
    from base64 import b64encode

    edicoes = meses(db)
    if not edicoes:
        return
    (pasta / "serie-taxas.csv").write_text(serie(db), encoding="utf-8")
    relatorio = io.StringIO()
    w = csv.writer(relatorio, lineterminator="\n")
    w.writerow(
        [
            "mes",
            "teste",
            "modelo",
            "perfil",
            "destaques_comparados",
            "acima",
            "controles",
            "proporcao_destaques",
            "proporcao_controles_ponderada",
        ]
    )
    anteriores = {}
    for mes, blob in db.execute(
        "SELECT mes,dados FROM taxas_renovacao WHERE iprf=%s AND versao=%s ORDER BY mes",
        (iprf.VERSAO, VERSAO),
    ):
        d = json.loads(gzip.decompress(blob))
        _, ant = periodo(mes)
        passado = (
            json.loads(gzip.decompress(anteriores.pop(ant)))
            if ant in anteriores
            else None
        )
        anteriores[mes] = blob
        pacote["taxas-" + mes] = b64encode(detalhar(d, passado)).decode()
        for t in v.TESTES:
            for chave, valores in sorted(d["comparacao"][t].items()):
                i, s = map(int, chave.split("/"))
                w.writerow(
                    [
                        mes,
                        t,
                        d["modelos"][i - 1] if i else "Todos",
                        d["perfis"][s] if s >= 0 else "Todos",
                        *valores,
                    ]
                )
        if mes == edicoes[0]:
            for t in v.TESTES:
                acima = [r for r in d[t] if Linha(*r).acima]
                (pasta / f"acima-{t}-{mes}.csv").write_text(
                    municipais({**d, t: acima}, t), encoding="utf-8"
                )
                for prefixo, destaques in [("taxas", False), ("destaques", True)]:
                    (pasta / f"{prefixo}-{t}-{mes}.csv").write_text(
                        municipais(d, t, destaques=destaques), encoding="utf-8"
                    )

    (pasta / "comparacao-portes.csv").write_text(relatorio.getvalue(), encoding="utf-8")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(".env.local", interpolate=False)
    print(atualizar())
