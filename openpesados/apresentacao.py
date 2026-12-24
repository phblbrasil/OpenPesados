"""Monta o painel como um HTML autônomo para a réplica local e a nuvem."""

import json
from base64 import b64encode
from pathlib import Path

from .amostragem import cobertura_regional
from .analise import preparar
from .distribuicao import distribuicao

PASTA = Path(__file__).resolve().parent
MARCA = PASTA.parent / "marca"


def recurso(arquivo, tipo):
    conteudo = b64encode((MARCA / arquivo).read_bytes()).decode("ascii")
    return f"data:{tipo};base64,{conteudo}"


def montar_painel(dados, *, visoes_remotas=()):
    html = (PASTA / "painel.html").read_text(encoding="utf-8")
    modulo = (PASTA / "validacao.html").read_text(encoding="utf-8")
    cache = MARCA.parent / ".local" / "validacao" / "painel.json"
    local_iprf = (
        cache.read_text(encoding="utf-8")
        if not visoes_remotas and cache.exists()
        else "null"
    )
    html = html.replace(
        "__RENOVACAO__",
        modulo.replace("__IPRF_LOCAL__", local_iprf.replace("<", r"\u003c")),
    )
    for tabela in visoes_remotas:
        html = html.replace(f'href="{tabela}.csv"', f'href="/api/painel?csv={tabela}"')
    html = html.replace("__DISTRIBUICAO__", distribuicao())
    local = MARCA.parent / ".local" / "renavam29" / "index.html"
    url = "/api/renavam" if visoes_remotas else "../renavam29/index.html"
    link = (
        f'<p><a href="{url}">Consultar série mensal por município desde 2020</a></p>'
        if visoes_remotas or local.exists()
        else ""
    )
    if visoes_remotas or (MARCA.parent / ".local/lacunas/index.html").exists():
        alvo = "/api/lacunas" if visoes_remotas else "../lacunas/index.html"
        link += f'<p><a href="{alvo}">Ver crescimento da frota, oferta e compradores por município</a></p>'
    html = html.replace("__SERIERENAVAM__", link)
    html = html.replace("__BASE__", "Base na nuvem" if visoes_remotas else "Base local")
    html = html.replace(
        "__ESTILOS__", (PASTA / "painel.css").read_text(encoding="utf-8")
    )
    html = html.replace("__LICENCA__", (MARCA / "OFL.txt").read_text(encoding="utf-8"))
    html = html.replace("__FONTE__", recurso("manrope-latin.woff2", "font/woff2"))
    html = html.replace("__ICONE__", recurso("icone.svg", "image/svg+xml"))
    html = html.replace(
        "__MARCA__", recurso("openpesados-inversa.svg", "image/svg+xml")
    )
    html = html.replace("__CAMINHAO__", recurso("cavalo-mecanico.svg", "image/svg+xml"))
    conteudo = json.dumps(preparar(dados), ensure_ascii=False).replace("<", r"\u003c")
    html = html.replace(
        "__COBERTURA_REGIONAL__", cobertura_regional(dados["historico"])
    )
    return html.replace("__DADOS__", conteudo)
