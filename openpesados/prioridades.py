"""Gera o roteiro regional de busca a partir da frota, sem inferir compras."""

from collections import Counter, defaultdict
from zipfile import ZipFile

from . import frota, lotes
from .fontes import documento, salvar
from .geografia import REGIOES, SIGLAS

REGIOES_ALVO = ("Norte", "Nordeste", "Centro-Oeste")


def principais(cidades):
    ranking = sorted(cidades.items(), key=lambda par: (-par[1], par[0]))
    return " | ".join(f"{local} ({n})" for local, n in ranking[:3] if n)


def agregar(contagens):
    estoque = defaultdict(Counter)
    recentes = defaultdict(Counter)
    anos = defaultdict(Counter)
    for (modelo, _, estado, ano, cidade), n in contagens.items():
        uf = SIGLAS[estado]
        regiao = REGIOES.get(uf)
        if regiao not in REGIOES_ALVO:
            continue
        chave = modelo, regiao
        local = f"{cidade}/{uf}"
        estoque[chave][local] += n
        anos[chave][ano] += n
        if ano in {"2025", "2026"}:
            recentes[chave][local] += n
    return [
        {
            "mes": "2026-10",
            "modelo": modelo,
            "regiao": regiao,
            "frota": sum(estoque[modelo, regiao].values()),
            "fabricados_2025": anos[modelo, regiao]["2025"],
            "fabricados_2026": anos[modelo, regiao]["2026"],
            "municipios_fabricados_2025_2026": principais(recentes[modelo, regiao]),
            "municipios_frota_total": principais(estoque[modelo, regiao]),
        }
        for modelo in sorted(lotes.alvos())
        for regiao in REGIOES_ALVO
    ]


def main():
    catalogo = frota.mercado(frota.catalogo())
    modelos = {k: v for k, v in catalogo.items() if v[0] in lotes.alvos()}
    with ZipFile(documento("frota.zip", frota.URL, frota.SHA256)) as z:
        (nome,) = z.namelist()
        with z.open(nome) as arquivo:
            contagens = frota.contar(arquivo, modelos, por_ano=True, por_municipio=True)
    salvar(lotes.PRIORIDADES, agregar(contagens))


if __name__ == "__main__":
    main()
