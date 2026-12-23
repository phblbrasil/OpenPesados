"""Gera a home pública usando somente os arquivos indicados abaixo."""

import argparse
import json
from shutil import copyfile

from .amostragem import cobertura_regional
from .distribuicao import distribuicao
from .indicadores import ler, panorama
from .ranking import DADOS, PERIODO, ranking

RAIZ = DADOS.parent
MARCA = (
    "cavalo-mecanico.svg",
    "icone.svg",
    "openpesados-inversa.svg",
    "manrope-latin.woff2",
    "OFL.txt",
)


def modelos_publicos():
    tabela = ranking()
    if PERIODO != "2026-11" or {linha["ate"] for linha in tabela} != {PERIODO}:
        raise ValueError("Atualize o período, os meses e a fonte na home.")
    serie = panorama(tabela, {}, ler("serie_top20.csv"), [])
    return {
        linha["modelo"]: {
            "nome": serie[linha["modelo"]]["nome"],
            "mensais": serie[linha["modelo"]]["mensais"],
            "acumulado": int(linha["emplacamentos_acumulados"]),
            "posicao": int(linha["posicao_geral"]),
            "segmento": linha["segmento"],
        }
        for linha in tabela
    }


def gerar(destino, *, painel="https://openpesados.pedrobrasil.com.br/painel"):
    site = RAIZ / "site"
    (destino / "marca").mkdir(parents=True, exist_ok=True)
    for nome in MARCA:
        copyfile(RAIZ / "marca" / nome, destino / "marca" / nome)
    copyfile(site / "estilo.css", destino / "estilo.css")
    for nome in (
        "serie_top20.csv",
        "frota_mercado.csv",
        "amostra_uf.csv",
        "amostra_regiao.csv",
    ):
        copyfile(DADOS / nome, destino / nome)
    html = (site / "index.html").read_text(encoding="utf-8")
    html = html.replace("__PAINEL__", painel)
    html = html.replace("__COBERTURA_REGIONAL__", cobertura_regional())
    (destino / "index.html").write_text(
        html.replace("__DISTRIBUICAO__", distribuicao()), encoding="utf-8"
    )
    js = (site / "mercado.js").read_text(encoding="utf-8")
    dados = json.dumps(modelos_publicos(), ensure_ascii=False)
    todos = {
        r["modelo"]: r["modelo"]
        .replace("VW TRUCK E BUS/", "VW ")
        .replace("M.BENZ/", "Mercedes-Benz ")
        .replace("/", " ")
        for r in ler("frota_mercado.csv")
    }
    js = js.replace("__CATALOGO__", json.dumps(todos, ensure_ascii=False))
    (destino / "mercado.js").write_text(
        js.replace("__MODELOS__", dados), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", action="store_true", help="Gerar junto ao painel na Vercel")
    if parser.parse_args().public:
        gerar(RAIZ / "public", painel="/painel")
    else:
        gerar(RAIZ / ".local" / "home")
