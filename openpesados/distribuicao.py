"""Componente da frota compartilhado pela home e pelo painel privado."""

import json
from collections import defaultdict
from pathlib import Path

from .geografia import ESTADOS, REGIOES
from .indicadores import ler


def distribuicao():
    dados = defaultdict(list)
    for r in ler("frota_mercado.csv"):
        if r["mes"] != "2026-10" or REGIOES.get(r["uf"], "Sem UF") != r["regiao"]:
            raise ValueError("Período ou região divergente no Renavam")
        dados[r["modelo"]].append(
            [r["tracao"], r["uf"], r["ano_fabricacao"], int(r["frota"])]
        )
    base = {
        "linhas": dados,
        "regioes": dict(REGIOES, NI="Sem UF"),
        "estados": dict(ESTADOS, NI="Sem UF"),
    }
    html = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return html.replace(
        "__FROTA__",
        json.dumps(base, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        ),
    )
