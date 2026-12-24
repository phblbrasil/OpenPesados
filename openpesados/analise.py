"""Fase 2. Estatísticas descritivas por dia, modelo, tração e ano-modelo."""

from collections import Counter, defaultdict
from statistics import median, quantiles
from urllib.parse import urlsplit

from .geografia import REGIOES
from .indicadores import ler, panorama, por_rede
from .maquinas import ROTA
from .ranking import mapa_buscas, ranking


def localidade(r):
    """Só usar UF explícita do anúncio. A sede de uma rede não localiza o caminhão."""
    if r.get("uf_fonte") in REGIOES:
        return r["uf_fonte"]
    if r.get("uf_confirmada") in REGIOES:
        return r["uf_confirmada"]
    if r["fonte"] not in {"trucadao", "maquinas", "carretas"}:
        return ""
    partes = urlsplit(r["url"]).path.split("/")
    uf = partes[3].upper() if len(partes) > 3 else ""
    return uf if uf in REGIOES else ""


def escrever_amostra(writer, campos, linhas):
    """No CSV, preservar os campos da fonte ao lado do recorte usado pelo painel."""
    writer.writerow([*campos, "uf", "regiao"])
    for linha in linhas:
        uf = localidade(dict(zip(campos, linha, strict=True)))
        writer.writerow([*linha, uf, REGIOES.get(uf, "")])


def origem(r):
    # Um marketplace sem identificação verificável de loja conta como um bloco.
    if r["fonte"] == "maquinas" and (
        caminho := ROTA.fullmatch(urlsplit(r["url"]).path)
    ):
        return "maquinas/" + caminho["loja"]
    if r.get("codigo") and r["fonte"] in (
        "maquinas",
        "maquinalista",
        "mercadolivre",
        "olx",
    ):
        from .alocacao import vendedor

        return vendedor(r)
    return r["fonte"]


MIN_OFERTAS = 5
MIN_ORIGENS = 3


def grupos_piloto(linhas):
    """Fixar as exclusões antes de comparar cenários de cobertura."""
    grupos = defaultdict(list)
    for r in linhas:
        if r["status"] != "candidato" or r["tipo_ano"] != "modelo" or not r["km"]:
            continue
        if int(r["km"]) < 10000 and int(r["dia"][:4]) - int(r["ano_informado"]) >= 2:
            continue
        chave = (r["dia"], r["modelo"], r["tracao"], int(r["ano_informado"]))
        grupos[chave].append(r)
    for chave, itens in sorted(grupos.items()):
        kms = Counter(int(r["km"]) for r in itens)
        unicos = [r for r in itens if kms[int(r["km"])] == 1]
        yield chave, unicos, len(itens) - len(unicos)


def motivo_insuficiencia(n, blocos):
    if n < MIN_OFERTAS:
        return f"Menos de {MIN_OFERTAS} ofertas"
    if len(blocos) < MIN_ORIGENS or 2 * max(blocos.values(), default=0) > n:
        return "Origem concentrada"
    return ""


def resumir(linhas):
    resultado = []
    for (dia, modelo, eixos, ano), unicos, excluidas in grupos_piloto(linhas):
        blocos = Counter(origem(r) for r in unicos)
        n = len(unicos)
        maior = max(blocos.values(), default=0)
        motivo = motivo_insuficiencia(n, blocos)
        q1 = q2 = q3 = km_mediana = None
        if not motivo:
            valores = [float(r["preco_anunciado_brl"]) for r in unicos]
            q1, _, q3 = quantiles(valores, n=4, method="inclusive")
            q2 = median(valores)
            km_mediana = median(int(r["km"]) for r in unicos)
        resultado.append(
            {
                "dia": dia,
                "modelo": modelo,
                "tracao": eixos,
                "ano": ano,
                "ofertas": n,
                "excluidas": excluidas,
                "origens": len(blocos),
                "maior_origem": maior,
                "km_mediana": km_mediana,
                "q1": q1,
                "mediana": q2,
                "q3": q3,
                "motivo": motivo,
            }
        )
    return resultado


def preparar(dados):
    from .axor_brasil import FONTES as BRASIL
    from .canais_norte import FONTES as NORTE
    from .complementares import AXOR, MODELOS, identificar
    from .curva import curvas
    from .fontes_axor import FONTES
    from .nacional import FONTES as NACIONAIS
    from .ofertas_marcas import FONTES as MARCAS
    from .ofertas_uf import FONTES as VITRINES
    from .portais_regionais import FONTES as REGIONAIS
    from .redes import FONTES as REDES
    from .setores import FONTES as TRANSPORTADORAS
    from .venda_direta import FONTES as DIRETAS

    fontes = dados.setdefault("fontes", {})
    for chave, (nome, canal) in (
        REGIONAIS | MARCAS | REDES | NORTE | DIRETAS | BRASIL | NACIONAIS | VITRINES
    ).items():
        fontes[chave] = {"nome": nome, "canal": canal, "exclusiva_regional": True}
    fontes["truckradar"] = {
        "nome": "Truck Radar",
        "canal": "Marketplace",
        "exclusiva_regional": True,
    }
    for chave, ref in TRANSPORTADORAS.items():
        fontes[chave] = {
            "nome": ref.nome,
            "canal": "Catálogo de transportadora",
            "exclusiva_regional": True,
            "setores": ref.setores,
            "referencia": ref.referencia,
        }
    for chave, (nome, canal, _, _) in FONTES.items():
        fontes.setdefault(chave, {"nome": nome, "canal": canal, "exclusiva_axor": True})
    dados["axor"] = AXOR
    dados["fontes_axor"] = list(FONTES)

    dados["extras"] = MODELOS
    for r in dados.get("estoque", []):
        if (
            not r.get("alvo")
            and not r["modelo"]
            and r["categoria"] in {"Caminhão", "Cavalo mecânico"}
        ):
            r["alvo"] = identificar(r["marca"], r["titulo"] + " " + r["versao"])
            if r["alvo"]:
                r["status_ficha"] = "pendente"

    for visita in dados.get("visitas_frotistas", []):
        dados["coletas"].append(dict(visita, origem="site"))
    for r in dados["historico"]:
        r["uf"] = localidade(r)
        r["regiao"] = REGIOES.get(r["uf"], "Não informada")
    dados["analise"] = resumir(
        r
        for r in dados["historico"]
        if r.get("origem")
        not in {"top20", "frotista", "complementar", "axor", "regional"}
    )
    previstas = Counter(b["modelo"] for b in mapa_buscas())
    dados["ranking"] = [
        dict(r, buscas_previstas=previstas[r["modelo"]]) for r in ranking()
    ]
    dados["mercado"] = panorama(
        dados["ranking"], MODELOS, ler("serie_top20.csv"), ler("frota_mercado.csv")
    )
    dados["curvas"] = curvas(
        (r for r in dados["historico"] if r.get("origem") != "regional"), AXOR
    )
    dados["redes"] = por_rede(dados["historico"])
    dados["usados"] = ler("transferencias_familias.csv")
    return dados
