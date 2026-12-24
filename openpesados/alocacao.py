"""Cobertura observada e cotas de busca. As origens são aproximações de vendedores."""

from collections import Counter, defaultdict
from urllib.parse import urlsplit

from .geografia import REGIOES


def vendedor(r):
    """Distinguir lojas por rota pública ou pelo código conferido na ficha."""
    fonte = r["fonte"]
    u = urlsplit(r.get("url") or "")
    partes = u.path.strip("/").split("/")
    if fonte == "truckradar":
        from .vw30 import origem

        try:
            loja, _ = origem(r)
        except (KeyError, ValueError):
            return fonte
        return "denigris" if loja == "de-nigris---mb" else "maquinas/" + loja
    if fonte in ("olx", "mercadolivre"):
        from .ofertas_uf import vendedor as loja_publica

        return loja_publica(r)
    if fonte == "maquinalista":
        from .nacional import loja as loja_maquinalista

        return loja_maquinalista(r)
    if partes[-1] != str(r["codigo"]):
        return fonte
    if (
        fonte in {"maquinas", "carretas"}
        and u.hostname
        in {"www.maquinasdeconstrucao.com.br", "www.caminhoesecarretas.com.br"}
        and len(partes) >= 9
        and partes[0] == "veiculo"
    ):
        loja = partes[-2]
        if loja.upper() in REGIOES and len(partes) >= 10:
            loja = partes[-3]
        if loja == "de-nigris---mb":
            return "denigris"
        return "maquinas/" + loja if loja else "maquinas"
    if (
        fonte == "scvirtual"
        and u.hostname == "www.socaminhoesvirtual.com.br"
        and len(partes) in (9, 10, 11)
        and partes[0] == "caminhao"
    ):
        return fonte + "/" + partes[-2]
    return fonte


def cobertura(validos):
    blocos = defaultdict(Counter)
    for r in validos:
        loja = vendedor(r)
        blocos[r["modelo"], "Brasil"][loja] += 1
        if regiao := REGIOES.get(r["uf"]):
            blocos[r["modelo"], regiao][loja] += 1
    saida = defaultdict(dict)
    for (modelo, area), contagem in blocos.items():
        maior = max(contagem.values())
        n = sum(contagem.values())
        canal = ""
        if 2 * maior > n:
            canal = contagem.most_common(1)[0][0].split("/")[0]
        saida[modelo][area] = [n, len(contagem), maior, canal]
    return dict(saida)


CAMPOS = (
    "regiao",
    "meta_modelo",
    "ofertas_modelo",
    "ofertas_com_uf",
    "origens_modelo",
    "maior_origem_modelo",
    "ofertas_regiao",
    "origens_regiao",
    "maior_origem_regiao",
    "frota_regiao",
    "esperado_regiao",
    "canal_dominante",
    "prioridade_coleta",
    "posicao_rodizio",
    "reforco",
)


def perfis(d, s):
    contagens = d["cobertura"].get(s["modelo"], {})
    vazio = (0, 0, 0, "")
    n, lojas, maior, canal = contagens.get("Brasil", vazio)
    com_uf = sum(v[0] for k, v in contagens.items() if k != "Brasil")
    total = d["resumo"][0]
    meta = max(5, total["validos"] * s["frota"] / max(total["frota"], 1))
    volume = max(0, 1 - n / meta)
    concentrado = lojas < 3 or 2 * maior > n
    for area, (frota, *_) in s["regioes"].items():
        if not frota:
            continue
        a, k, m, local = contagens.get(area, vazio)
        esperado = com_uf * frota / s["frota"]
        deficit = max(0, 1 - a / esperado) if esperado else 1
        pouca_diversidade = k < 3 or 2 * m > a
        # Uma vaga por lacuna regional e outra se também faltar cobertura nacional.
        vagas = int(deficit > 0 or pouca_diversidade) + int(volume > 0 or concentrado)
        atributos = {
            "regiao": area,
            "meta_modelo": round(meta, 2),
            "ofertas_modelo": n,
            "ofertas_com_uf": com_uf,
            "origens_modelo": lojas,
            "maior_origem_modelo": maior,
            "ofertas_regiao": a,
            "origens_regiao": k,
            "maior_origem_regiao": m,
            "frota_regiao": frota,
            "esperado_regiao": round(esperado, 2) if com_uf else None,
            "canal_dominante": local or canal,
        }
        pontos = 25 * volume + 25 * deficit + 10 * concentrado + 10 * pouca_diversidade
        yield area, (atributos, pontos, vagas)


def selecionar(d, s, candidatos):
    """Manter os dez do rodízio original e acrescentar até dois por região."""
    areas = dict(perfis(d, s))
    base, extras = [], defaultdict(list)
    for a in candidatos:
        area = REGIOES[a["uf"]]
        if area not in areas:
            continue
        atributos, pontos, _ = areas[area]
        # A posição original combina os rankings municipais de saldo, idade e IPRF.
        nota = pontos + 15 / a["posicao"] + 0.15 * (a["iprf"] or 0)
        reforco = len(base) >= 10
        item = dict(
            a,
            **atributos,
            posicao_rodizio=a["posicao"],
            prioridade_coleta=round(nota, 4),
            reforco=reforco,
        )
        if reforco:
            extras[area].append(item)
        else:
            base.append(item)

    def ordem(a):
        return -a["prioridade_coleta"], a["posicao"], a["codigo_ibge"]

    for area, grupo in extras.items():
        base.extend(sorted(grupo, key=ordem)[: areas[area][2]])
    for posicao, a in enumerate(sorted(base, key=ordem), 1):
        a["posicao"] = posicao
        yield a
