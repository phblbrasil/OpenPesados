"""Indicadores de fabricação e prioridade de pesquisa, sem inferir propriedade."""

import csv
import gzip
import io
from collections import defaultdict

from .geografia import REGIOES
from .renavam import CAMPOS
from .serie_renavam import geografia

COLUNAS = (
    "com_ano_valido",
    "sem_ano_valido",
    "idade_media",
    "de_0_a_4",
    "de_5_a_9",
    "dez_ou_mais",
    "cinco_ou_mais",
    "percentual_5_mais",
)


def perfis(mes, modelos, detalhe, matriz, *, coortes=None):
    """Conciliar as quantidades inclusive sem ano. Uma posição por modelo, zero para o total."""
    indice = {m: i for i, m in enumerate(modelos, 1)}
    mapa = geografia()
    # Total, conhecidos, soma de idades ponderada, 5+, 10+.
    soma = defaultdict(lambda: [0] * 5)
    ano = int(mes[:4])
    with gzip.open(io.BytesIO(detalhe), "rt", encoding="utf-8") as f:
        leitor = csv.reader(f)
        if tuple(next(leitor)) != CAMPOS:
            raise ValueError("Cabeçalho de fabricação divergente")
        for ref, uf, cidade, m, _, fabricacao, q in leitor:
            if ref != mes or m not in indice or not q.isdigit():
                raise ValueError("Detalhe de fabricação divergente")
            if uf == "NI":
                continue
            c = mapa[uf, cidade][0]
            n = int(q)
            idade = (
                ano - int(fabricacao)
                if fabricacao.isdecimal()
                and len(fabricacao) == 4
                and 2000 <= int(fabricacao) <= ano
                else None
            )
            for i in (0, indice[m]):
                v = soma[c, i]
                v[0] += n
                if idade is not None:
                    v[1] += n
                    v[2] += idade * n
                    v[3] += n * (idade >= 5)
                    v[4] += n * (idade >= 10)
                    if coortes is not None:
                        extra = coortes.setdefault((c, i), [0, 0, 0, 0])
                        extra[0] += n * min(idade, 10)
                        extra[1] += n * (idade >= 4)
                        extra[2] += n * (idade <= 2)
                        extra[3] += n * (idade <= 1)
    if any(
        c not in matriz or matriz[c][i] != v[0] for (c, i), v in soma.items()
    ) or any(
        n and (c, i) not in soma
        for c, vetor in matriz.items()
        for i, n in enumerate(vetor)
    ):
        raise ValueError("Idades não conciliam com a matriz municipal")
    return {chave: v[1:] for chave, v in soma.items()}


def valores(n, conhecidos=0, soma=0, cinco=0, dez=0):
    return (
        conhecidos,
        n - conhecidos,
        round(soma / conhecidos, 2) if conhecidos else "",
        conhecidos - cinco,
        cinco - dez,
        dez,
        cinco,
        round(100 * cinco / conhecidos, 2) if conhecidos else "",
    )


def incorporar(d, perfis):
    regioes = defaultdict(lambda: [0] * 5)
    d["regioes"] = {uf: REGIOES[uf] for uf, _ in d["mapa"].values()}
    for r in d["linhas"]:
        c, i, n = r[:3]
        perfil = perfis.get((c, i), (0, 0, 0, 0))
        r.extend(perfil)
        regiao = d["regioes"][d["mapa"][c][0]]
        v = regioes[i, regiao]
        for j, x in enumerate((n, *perfil)):
            v[j] += x
    for i, s in enumerate(d["resumo"]):
        s["regioes"] = {
            nome: regioes[i, nome] for nome in sorted(set(d["regioes"].values()))
        }
    return d


def ordenar(d):
    return sorted(
        (r for r in d["linhas"] if len(r) > 8 and r[10]),
        key=lambda r: (r[1], -r[10], -r[11], r[6], r[0]),
    )


def regionais(d):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(("mes", "modelo", "regiao", "frota", *COLUNAS))
    for s in d["resumo"]:
        for nome, v in sorted(s["regioes"].items(), key=lambda x: -x[1][3]):
            w.writerow((d["meses"][0], s["modelo"], nome, v[0], *valores(*v)))
    return out.getvalue()


def canais(refs, estoques, cadastro, notas=None):
    """Somente o par exato de município e modelo, sem ratear lotes ou estoque."""
    saida = []
    for ref in refs:
        cinco, dez = estoques.get((ref["codigo"], ref["modelo"]), (0, 0))
        if ref["codigo"] and (
            cinco or (notas or {}).get((ref["codigo"], ref["modelo"]), 0) > 0
        ):
            saida.append((ref, cinco, dez))
    for ref, cinco, dez in sorted(
        saida,
        key=lambda x: (
            -(notas or {}).get((x[0]["codigo"], x[0]["modelo"]), 0),
            -x[1],
            -x[2],
            not x[0]["compra"],
            x[0]["organizacao"],
            x[0]["codigo"],
            x[0]["modelo"],
        ),
    ):
        fontes = [
            f for f, canal in cadastro.items() if canal.empresa == ref["organizacao"]
        ]
        for f in fontes or [""]:
            yield f, ref, cinco, dez


def empresas(db, d):
    from .compradores import CANAIS, PREFIXO
    from .lotes import PUBLICACOES

    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        (
            "dia",
            "mes",
            "organizacao",
            "modelo",
            "codigo_ibge",
            "municipio",
            "uf",
            "frota_municipal_5_mais",
            "frota_municipal_10_mais",
            "anuncios",
            "vinculo",
            "compra_quantificada",
            "fonte_vinculo",
            "canal",
            "pagina",
            "consulta",
            "sinais_do_modelo",
            "sinais_a_revisar",
            "fontes_nacionais_lidas",
            "fontes_nacionais_previstas",
            "fontes_com_mencao_da_organizacao",
            "iprf_municipal_modelo",
        )
    )
    visitas = {}
    for f, erro, m, sinal in db.execute(
        """
        SELECT b.fonte,b.erro,m.modelo,m.sinal FROM buscas_regionais b
        LEFT JOIN monitor_frotas m USING(dia,fonte,busca,registrado_em)
        WHERE b.dia=%s AND b.busca=%s||b.fonte ORDER BY b.registrado_em
    """,
        (d["dia"], PREFIXO),
    ):
        if erro:
            visitas.setdefault(f, (erro, []))
            continue
        if f not in visitas or visitas[f][0] != "concluida":
            visitas[f] = ("concluida", [])
        if m and sinal == "possivel_desmobilizacao":
            visitas[f][1].append(m)
    estoques = {
        (r[0], d["resumo"][r[1]]["modelo"]): r[10:12] for r in d["linhas"] if r[1]
    }
    anuncios = {(r[0], d["resumo"][r[1]]["modelo"]): r[6] for r in d["linhas"] if r[1]}
    lidas = [
        k
        for k in PUBLICACOES
        if k != "rodomano" and visitas.get(k, ("",))[0] == "concluida"
    ]
    notas = {
        (r[0], d["resumo"][r[1]]["modelo"]): r[12]
        for r in d["linhas"]
        if r[1] and len(r) > 12 and r[12] is not None
    }
    for f, ref, cinco, dez in canais(d["refs"], estoques, CANAIS, notas):
        codigo = ref["codigo"]
        uf, cidade = d["mapa"][codigo]
        mencoes = [CANAIS[k].url for k in lidas if ref["organizacao"] in visitas[k][1]]
        status, sinais = visitas.get(f, ("pendente" if f else "sem_canal", []))
        modelo = ref["modelo"]
        ok = status == "concluida"
        w.writerow(
            (
                d["dia"],
                d["meses"][0],
                ref["organizacao"],
                modelo,
                codigo,
                cidade,
                uf,
                cinco,
                dez,
                anuncios[codigo, modelo],
                ref["tipo"],
                int(ref["compra"]),
                ref["fonte"],
                f,
                CANAIS[f].url if f else "",
                status,
                sinais.count(modelo) if ok else "",
                sum(x.startswith("Revisar ") for x in sinais) if ok else "",
                len(lidas),
                len(PUBLICACOES.keys() - {"rodomano"}),
                " | ".join(mencoes),
                notas.get((codigo, modelo)),
            )
        )
    return out.getvalue()
