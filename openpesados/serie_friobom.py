"""Contexto municipal. Nenhum veículo do RENAVAM é atribuído à Friobom."""

import csv
import gzip
import io
from collections import Counter

from . import renavam, rntrc
from .serie_renavam import geografia

CIDADES = ("BACABAL", "IMPERATRIZ", "SAO LUIS")
MODELOS = tuple("VW TRUCK E BUS/" + m for m in ("30.320", "17.210", "26.260", "11.180"))


def serie(fim, pasta=renavam.PASTA):
    anterior = {}
    geo = geografia()
    for mes in renavam.sequencia(fim):
        if mes < "2025-09":
            continue
        edicao = renavam.carregar(mes, pasta)
        anos = Counter()
        totais = Counter()
        with gzip.open(io.BytesIO(edicao.detalhe), "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cidade, m = r["municipio"], r["modelo"]
                if r["uf"] != "MA" or cidade not in CIDADES or m not in MODELOS:
                    continue
                if mes != r["mes"]:
                    raise ValueError("Competência divergente")
                totais[cidade, m] += int(r["frota"])
                if r["ano_fabricacao"] == "2025":
                    anos[cidade, m] += int(r["frota"])
        for cidade in CIDADES:
            codigo, nome = geo["MA", cidade]
            for m in MODELOS:
                total = edicao.locais["MA", cidade][edicao.modelos.index(m)]
                n = anos[cidade, m]
                if not 0 <= n <= total or totais[cidade, m] != total:
                    raise ValueError("Frota municipal divergente")
                yield {
                    "mes": mes,
                    "codigo_ibge": codigo,
                    "municipio": nome,
                    "modelo": m,
                    "estoque_total": total,
                    "fabricados_2025": n,
                    "saldo_fabricados_2025": n - anterior[cidade, m]
                    if (cidade, m) in anterior
                    else "",
                }
                anterior[cidade, m] = n


def atualizar():
    edicoes = sorted((renavam.PASTA / "mensal").glob("????-??/origem.json"))
    if not edicoes:
        return
    dados = list(serie(edicoes[-1].parent.name))
    if dados:
        rntrc.salvar_csv(rntrc.PASTA / "municipios_friobom.csv", dados)


def triagem(eventos, anuncios):
    """Primeiro as desmobilizações do 30.320. Manter entregas em separado."""
    from .redes import VW_30

    linhas = []
    for r in eventos:
        if not r["codigo"].startswith("fr-") or r["evento"] == "permanece":
            continue
        venda = r["sinal"].startswith("revisar_desmobilizacao")
        linhas.append(
            (
                r["dia"],
                "possivel_desmobilizacao" if venda else "entrega",
                r["modelo"],
                r["empresa"],
                r["canal"],
                r["sinal"],
                r["evento"],
                r["pagina"],
            )
        )
    for dia, modelo, empresa, fonte, url in anuncios:
        linhas.append(
            (
                str(dia),
                "possivel_desmobilizacao",
                modelo,
                empresa,
                fonte,
                "revisar_origem_anuncio",
                "ficha",
                url,
            )
        )
    linhas.sort(key=lambda r: r[0], reverse=True)
    return sorted(
        linhas, key=lambda r: (r[1] != "possivel_desmobilizacao", r[2] != VW_30)
    )


def monitorar():
    from .compradores import relatorio
    from .postgres import transacao

    with transacao() as db:
        eventos = csv.DictReader(io.StringIO(relatorio(db, marcador="%s", todos=True)))
        anuncios = db.execute("""
            SELECT max(dia),modelo,CASE WHEN empresa_ref='friobom' THEN 'Friobom Distribuidora'
                ELSE 'Friobom (a conferir)' END,fonte,url
            FROM amostra_vinculos
            WHERE empresa_ref='friobom' OR evidencia_vinculo='Friobom citada, empresa a conferir'
            GROUP BY 2,3,4,5 ORDER BY 1 DESC""")
        linhas = triagem(eventos, anuncios)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        (
            "dia_observacao",
            "tipo",
            "modelo",
            "referencia",
            "fonte",
            "sinal",
            "evento",
            "pagina",
        )
    )
    writer.writerows(linhas)
    rntrc.gravar(rntrc.PASTA / "triagem_friobom.csv", buf.getvalue())
    return dict(Counter(r[1] for r in linhas))


if __name__ == "__main__":
    atualizar()
