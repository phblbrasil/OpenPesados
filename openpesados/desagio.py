"""Deságio bruto por lote em relação a preços pedidos, em janelas separadas."""

import csv
import io
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from psycopg.types.json import Jsonb

from . import historico_leiloes as h
from .analise import motivo_insuficiencia, origem
from .configuracao_leiloes import CAVALO, RIGIDO
from .leiloes import catalogo
from .postgres import transacao

VERSAO = "1.0"
DIAS = 30
CENTAVOS = Decimal("0.01")
MODOS = {
    "desagios": "vendas",
    "desagios_origem": "vendas",
    "comparaveis": "pares",
    "cobertura_desagios": "cobertura",
}
CHAVE = ("fonte", "evento", "codigo")
ATRIBUTOS = ("modelo", "ano_modelo", "tipo_veiculo", "tracao", "carroceria", "origem")


def percentual(valor, referencia):
    if not referencia:
        return None
    return ((1 - Decimal(valor) / referencia) * 100).quantize(
        CENTAVOS, rounding=ROUND_HALF_UP
    )


def preco(r):
    return Decimal(r["valor_exibido_brl"])


def valida(r):
    return (
        r["status"] in ("candidato", "exploratorio")
        and r["tipo_ano"] == "modelo"
        and r["ano_informado"]
        and r["valor_exibido_brl"]
        and preco(r) > 0
        and not (
            r["km"] is not None
            and (
                r["km"] <= 0
                or r["km"] > 3000000
                or (r["km"] < 10000 and r["dia"].year - r["ano_informado"] >= 2)
            )
        )
    )


def pendencia(v):
    if not v["ano_modelo"]:
        return "Ano-modelo não confirmado"
    if not v["tracao"]:
        return "Tração não informada"
    if v["tipo_veiculo"] not in (CAVALO, RIGIDO):
        return "Tipo não confirmado"
    if v["tipo_veiculo"] == RIGIDO and not v["carroceria"]:
        return "Carroceria não informada"
    return ""


def compativel(v, r):
    return (
        not pendencia(v)
        and v["modelo"] == r["modelo"]
        and v["ano_modelo"] == r["ano_informado"]
        and v["tipo_veiculo"] == r["tipo_veiculo"]
        and v["tracao"] == r["tracao"]
        and (v["carroceria"] or "") == (r["carroceria"] or "")
    )


def janela(v, ofertas, posterior):
    # Uma observação por anúncio, a mais próxima da venda do lado escolhido.
    por_id = {}
    for r in ofertas:
        dias = (r["dia"] - v["data_evento"]).days
        if not 1 <= (dias if posterior else -dias) <= DIAS:
            continue
        k = r["fonte"], r["codigo"]
        if k not in por_id or abs(dias) < abs(
            (por_id[k]["dia"] - v["data_evento"]).days
        ):
            por_id[k] = r
    # Um preço antigo válido não deve substituir uma revisão que invalidou a ficha.
    unicos = [r for r in por_id.values() if valida(r) and compativel(v, r)]
    kms = Counter(r["km"] for r in unicos if r["km"])
    return [r for r in unicos if not r["km"] or kms[r["km"]] == 1]


def saida_frota(r):
    return r["desmobilizacao"] == 1 and r["vinculo_posterior"] == 0


def medir(v, ofertas):
    antes = janela(v, ofertas, False)
    depois = janela(v, ofertas, True)
    candidatos = [r for r in antes if r["status"] == "candidato" and r["km"]]
    motivo = pendencia(v) or motivo_insuficiencia(
        len(candidatos), Counter(map(origem, candidatos))
    )
    recorte = "sem_referencia"
    grupo = []
    if not motivo:
        recorte, grupo = "anterior", candidatos
    else:
        for rotulo, amostra in [
            ("exploratorio_anterior", antes),
            ("exploratorio_posterior", depois),
        ]:
            if len(amostra) >= 3 and len(set(map(origem, amostra))) >= 2:
                recorte, grupo = rotulo, amostra
                break
    referencia = median(map(preco, grupo)) if grupo else None
    preco_venda = v["arrematacao_brl"]
    comissao = v["comissao_fixa_brl"]
    if comissao is None:
        comissao = v["comissao_calculada_brl"]
    despesas = v["despesas_brl"]
    custo = (
        preco_venda + comissao + despesas
        if comissao is not None and despesas is not None
        else None
    )
    # A indicação de saída de frota não identifica a modalidade de leilão.
    frota = [r for r in grupo if saida_frota(r)]
    mesma_frota = v["origem"] in ("renovacao_frota", "desmobilizacao")
    referencia_frota = (
        median(map(preco, frota))
        if mesma_frota
        and not motivo_insuficiencia(len(frota), Counter(map(origem, frota)))
        else None
    )
    com_km = [r for r in grupo if r["km"]]
    mediana_km = (
        median(map(preco, com_km))
        if len(com_km) >= 3 and len(set(map(origem, com_km))) >= 2
        else None
    )
    chave = {k: v[k] for k in CHAVE}
    resumo = dict(
        chave,
        numero=v["numero"],
        data_evento=v["data_evento"],
        **{k: v[k] for k in ATRIBUTOS},
        ano_informado=v["ano_informado"],
        arrematacao_brl=preco_venda,
        comissao_brl=comissao,
        despesas_brl=despesas,
        custo_com_encargos_brl=custo,
        anteriores=len(antes),
        posteriores=len(depois),
        candidatos_anteriores=len(candidatos),
        recorte=recorte,
        restricao=motivo,
        anuncios=len(grupo),
        origens_comerciais=len(set(map(origem, grupo))),
        sem_km=sum(r["km"] is None for r in grupo),
        mediana_anuncios_com_km_brl=mediana_km,
        desagio_anuncios_com_km_pct=percentual(preco_venda, mediana_km),
        url_lote=v["documento"]
        or h.leiloes.Lote(v["fonte"], v["codigo"], v["modelo"], v["evento"]).url,
        primeiro_anuncio=min((r["dia"] for r in grupo), default=None),
        ultimo_anuncio=max((r["dia"] for r in grupo), default=None),
        mediana_anunciada_brl=referencia,
        desagio_bruto_pct=percentual(preco_venda, referencia),
        desagio_com_encargos_pct=percentual(custo, referencia)
        if custo is not None
        else None,
        anuncios_saida_frota=len(frota),
        mediana_saida_frota_brl=referencia_frota,
        desagio_saida_frota_pct=percentual(preco_venda, referencia_frota),
    )
    pares = [
        dict(
            chave,
            modelo=v["modelo"],
            data_evento=v["data_evento"],
            origem_lote=v["origem"],
            recorte=recorte,
            fonte_anuncio=r["fonte"],
            codigo_anuncio=r["codigo"],
            dia=r["dia"],
            dias_desde_evento=(r["dia"] - v["data_evento"]).days,
            ano_modelo=r["ano_informado"],
            tipo_veiculo=r["tipo_veiculo"],
            tracao=r["tracao"],
            carroceria=r["carroceria"],
            km=r["km"],
            status=r["status"],
            preco_brl=preco(r),
            indicio_saida_frota=saida_frota(r),
            url=r["url"],
        )
        for r in grupo
    ]
    return resumo, pares


def cruzar(vendas, anuncios, dia):
    modelos = sorted(catalogo())
    ofertas = defaultdict(list)
    for r in anuncios:
        if r["dia"] <= dia:
            ofertas[r["modelo"]].append(r)
    resumos = []
    pares = []
    for v in vendas:
        if (
            v["modelo"] not in modelos
            or v["situacao"] != "vendido"
            or not v["arrematacao_brl"]
            or not v["data_evento"]
            or v["data_evento"] > dia
        ):
            continue
        resumo, itens = medir(v, ofertas[v["modelo"]])
        resumos.append(resumo)
        pares.extend(itens)
    cobertura = []
    for modelo in modelos:
        vendas_modelo = [v for v in resumos if v["modelo"] == modelo]
        anuncios_modelo = [r for r in ofertas[modelo] if valida(r)]
        cobertura.append(
            {
                "modelo": modelo,
                "anuncios_distintos": len(
                    {(r["fonte"], r["codigo"]) for r in anuncios_modelo}
                ),
                "vendas": len(vendas_modelo),
                "configuracao_completa": sum(not pendencia(v) for v in vendas_modelo),
                "anteriores": sum(v["recorte"] == "anterior" for v in vendas_modelo),
                "exploratorios": sum(
                    v["recorte"].startswith("exploratorio") for v in vendas_modelo
                ),
                "sem_referencia": sum(
                    v["recorte"] == "sem_referencia" for v in vendas_modelo
                ),
            }
        )
    return resumos, pares, cobertura


def registros(cursor):
    nomes = [c.name for c in cursor.description]
    for row in cursor:
        yield dict(zip(nomes, row, strict=True))


def serializar(linhas):
    return Jsonb(
        [
            {
                k: f"{v:.2f}"
                if isinstance(v, Decimal)
                else str(v)
                if isinstance(v, date)
                else v
                for k, v in linha.items()
            }
            for linha in linhas
        ]
    )


def atualizar(db, dia):
    vendas = list(
        registros(
            db.execute(
                f"""SELECT * FROM ({h.consulta("lotes")}) AS l
        WHERE situacao='vendido' AND arrematacao_brl>0 AND data_evento BETWEEN DATE '2025-01-01' AND %s
        ORDER BY data_evento,fonte,evento,codigo""",
                (dia,),
            )
        )
    )
    cursor = db.execute(
        """SELECT dia,fonte,codigo,modelo,ano_informado,tipo_ano,tipo_veiculo,
      tracao,carroceria,km,status,valor_exibido_brl,url,desmobilizacao,vinculo_posterior
      FROM amostra_vinculos WHERE dia BETWEEN %s AND %s ORDER BY dia,fonte,codigo""",
        (date(2025, 1, 1) - timedelta(days=DIAS), dia),
    )
    resumos, pares, cobertura = cruzar(vendas, registros(cursor), dia)
    db.execute(
        """INSERT INTO leilao_desagio_diario(dia,versao,vendas,pares,cobertura)
         VALUES (%s,%s,%s,%s,%s) ON CONFLICT(dia) DO UPDATE SET
         atualizado_em=clock_timestamp(),versao=excluded.versao,vendas=excluded.vendas,
         pares=excluded.pares,cobertura=excluded.cobertura""",
        (dia, VERSAO, serializar(resumos), serializar(pares), serializar(cobertura)),
    )
    return {"vendas": len(resumos), "pares": len(pares), "modelos": len(cobertura)}


def nuvem(dia):
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return atualizar(db, date.fromisoformat(dia))


def por_origem(vendas):
    # Um lote pesa uma vez, independentemente de quantos anúncios o comparam.
    grupos = defaultdict(list)
    campos = (*ATRIBUTOS, "recorte")
    for venda in vendas:
        chave = (venda["data_evento"][:4], *(venda[k] for k in campos))
        grupos[chave].append(venda)
    linhas = []
    for (ano, *valores), itens in grupos.items():
        precos = [Decimal(r["arrematacao_brl"]) for r in itens]
        taxas = [
            Decimal(r["desagio_bruto_pct"])
            for r in itens
            if r["desagio_bruto_pct"] is not None
        ]
        linhas.append(
            dict(
                zip(campos, valores, strict=True),
                ano_evento=ano,
                lotes=len(itens),
                eventos=len({(r["fonte"], r["evento"]) for r in itens}),
                mediana_arrematacao_brl=median(precos).quantize(
                    CENTAVOS, rounding=ROUND_HALF_UP
                ),
                mediana_desagio_pct=median(taxas).quantize(
                    CENTAVOS, rounding=ROUND_HALF_UP
                )
                if taxas
                else None,
            )
        )
    return linhas


def relatorio(db, modo):
    campo = MODOS[modo]
    linha = db.execute(
        f"SELECT dia,versao,{campo} FROM leilao_desagio_diario ORDER BY dia DESC LIMIT 1"
    ).fetchone()
    if not linha:
        raise ValueError("Cruzamento ainda não calculado")
    dia, versao, linhas = linha
    if modo == "desagios_origem":
        linhas = por_origem(linhas)
    out = io.StringIO()
    campos = ["corte", "versao"]
    if linhas:
        chaves = (
            "modelo",
            "data_evento",
            "ano_evento",
            "ano_modelo",
            "tipo_veiculo",
            "tracao",
            "carroceria",
            "origem",
            "origem_lote",
            "recorte",
            "fonte",
            "evento",
            "codigo",
            "numero",
            "arrematacao_brl",
            "mediana_anunciada_brl",
            "desagio_bruto_pct",
            "anuncios",
        )
        campos.extend(k for k in chaves if k in linhas[0])
        campos.extend(sorted(set(linhas[0]) - set(campos)))
    w = csv.DictWriter(out, fieldnames=campos, lineterminator="\n")
    w.writeheader()
    for r in linhas:
        w.writerow(dict(corte=dia, versao=versao, **r))
    return out.getvalue()


def reserva_local():
    """A estação só calcula se a execução da noite ainda não foi registrada."""
    from datetime import datetime

    from dotenv import load_dotenv

    from .historico import FUSO

    load_dotenv(".env.local")
    agora = datetime.now(FUSO)
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        if db.execute(
            """SELECT 1 FROM leilao_desagio_diario WHERE dia=%s AND atualizado_em >= %s""",
            (agora.date(), agora.replace(hour=23, minute=45, second=0, microsecond=0)),
        ).fetchone():
            return {"atualizado": True}
        return atualizar(db, agora.date())


if __name__ == "__main__":
    print(reserva_local())
