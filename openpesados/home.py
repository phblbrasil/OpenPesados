"""Gera a home pública usando somente os arquivos indicados abaixo."""

import json
from shutil import copyfile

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


def gerar(destino):
    site = RAIZ / "site"
    (destino / "marca").mkdir(parents=True, exist_ok=True)
    for nome in MARCA:
        copyfile(RAIZ / "marca" / nome, destino / "marca" / nome)
    for nome in ("index.html", "estilo.css"):
        copyfile(site / nome, destino / nome)
    copyfile(DADOS / "serie_top20.csv", destino / "serie_top20.csv")
    js = (site / "mercado.js").read_text(encoding="utf-8")
    dados = json.dumps(modelos_publicos(), ensure_ascii=False)
    (destino / "mercado.js").write_text(
        js.replace("__MODELOS__", dados), encoding="utf-8"
    )


if __name__ == "__main__":
    gerar(RAIZ / ".local" / "home")
