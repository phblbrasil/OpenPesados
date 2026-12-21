"""Associação transversal entre preço pedido, idade, quilometragem e região."""

from collections import Counter, defaultdict
from math import exp, expm1, log
from statistics import fmean, median

from .geografia import REGIOES


def ajustar(linhas):
    """MQO de log(preço) com intercepto por região. Centralizar elimina os interceptos."""
    grupos = defaultdict(list)
    for r in linhas:
        idade = int(r["dia"][:4]) - r["ano_informado"]
        grupos[r["regiao"]].append(
            (idade, r["km"] / 100_000, log(r["valor_exibido_brl"]))
        )
    medias = {
        reg: tuple(map(fmean, zip(*pontos, strict=True)))
        for reg, pontos in grupos.items()
    }
    xx = xy = yy = xz = yz = 0.0
    for reg, pontos in grupos.items():
        a, b, c = medias[reg]
        for idade, km, preco in pontos:
            x, y, z = idade - a, km - b, preco - c
            xx += x * x
            xy += x * y
            yy += y * y
            xz += x * z
            yz += y * z
    det = xx * yy - xy * xy
    if det <= 1e-8 * xx * yy:
        return None
    idade = (xz * yy - yz * xy) / det
    km = (yz * xx - xz * xy) / det
    return {
        "idade": idade,
        "km": km,
        "interceptos": {r: c - idade * a - km * b for r, (a, b, c) in medias.items()},
    }


def validar(linhas):
    """Retirar juntos os anúncios com mesmo ano e preço para testar tabelas repetidas."""
    erros = []
    base = []
    lotes = defaultdict(list)
    for r in linhas:
        lotes[r["ano_informado"], r["valor_exibido_brl"]].append(r)
    for lote, pontos in lotes.items():
        treino = [r for k, rs in lotes.items() if k != lote for r in rs]
        modelo = ajustar(treino)
        if not modelo:
            return None
        simples = median(r["valor_exibido_brl"] for r in treino)
        for r in pontos:
            a = modelo["interceptos"].get(r["regiao"])
            if a is None:
                return None
            idade = int(r["dia"][:4]) - r["ano_informado"]
            previsto = exp(
                a + modelo["idade"] * idade + modelo["km"] * r["km"] / 100_000
            )
            preco = r["valor_exibido_brl"]
            erros.append(abs(previsto / preco - 1))
            base.append(abs(simples / preco - 1))
    return {"grupos": len(lotes), "erro": median(erros), "referencia": median(base)}


def estimar(linhas):
    """Somente uma data e uma origem. Sem extrapolação por ano ou praça."""
    anos = Counter(r["ano_informado"] for r in linhas)
    por_ano = [r for r in linhas if anos[r["ano_informado"]] >= 5]
    pares = Counter((r["regiao"], r["ano_informado"]) for r in por_ano)
    reg_anos = defaultdict(set)
    for (regiao, ano), n in pares.items():
        if n >= 2:
            reg_anos[regiao].add(ano)
    regioes = {
        reg
        for reg, aa in reg_anos.items()
        if len(aa) >= 2 and sum(pares[reg, a] for a in aa) >= 5
    }
    amostra = [
        r
        for r in por_ano
        if r["regiao"] in regioes and r["ano_informado"] in reg_anos[r["regiao"]]
    ]
    anos = Counter(r["ano_informado"] for r in amostra)
    if len(anos) < 3 or min(anos.values()) < 5 or len(regioes) < 2 or len(amostra) < 20:
        return None
    modelo = ajustar(amostra)
    if not modelo:
        return None
    recortes = {}
    for regiao in sorted(regioes):
        pontos = []
        for ano in sorted(reg_anos[regiao]):
            grupo = [
                r
                for r in amostra
                if r["regiao"] == regiao and r["ano_informado"] == ano
            ]
            km = [r["km"] for r in grupo]
            pontos.append(
                {
                    "ano": ano,
                    "n": len(grupo),
                    "min": min(km),
                    "max": max(km),
                    "mediana": median(r["valor_exibido_brl"] for r in grupo)
                    if len(grupo) >= 5
                    else None,
                }
            )
        recortes[regiao] = pontos
    return dict(
        modelo,
        n=len(amostra),
        recortes=recortes,
        validacao=validar(amostra),
        por_ano=expm1(modelo["idade"]),
        por_100mil=expm1(modelo["km"]),
    )


def curvas(historico, modelo):
    """Uma curva por dia e fonte, sem acumular aparições da mesma oferta no tempo."""
    datas = defaultdict(list)
    for r in historico:
        if r.get("modelo") == modelo and r.get("tracao") == "6x4":
            datas[r["dia"]].append(r)
    resultado = {}
    for dia, linhas in datas.items():
        km = Counter((r["ano_informado"], r["km"]) for r in linhas if r["km"])
        fontes = defaultdict(list)
        for r in linhas:
            if (
                r["status"] == "exploratorio"
                and r["tipo_ano"] == "modelo"
                and r["tipo_veiculo"] == "Cavalo mecânico"
                and not r["carroceria"]
                and r["uf"] in REGIOES
                and r["ano_informado"] <= int(dia[:4])
                and 10000 <= (r["km"] or 0) <= 3_000_000
                and km[r["ano_informado"], r["km"]] == 1
                and (r["valor_exibido_brl"] or 0) >= 10000
            ):
                fontes[r["fonte"]].append(r)
        ajustes = {}
        for fonte, rs in sorted(fontes.items(), key=lambda par: -len(par[1])):
            if ajuste := estimar(rs):
                ajustes[fonte] = ajuste
        resultado[dia] = {
            "total": len(linhas),
            "elegiveis": sum(map(len, fontes.values())),
            "ajustes": ajustes,
        }
    return resultado
