"""Recupera datas de publicação em páginas públicas, sem retroagir o preço consultado."""

import argparse
import json
import os
import re
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from . import historico
from .anuncios import preco_brl, tracao
from .estoques import sessao
from .fontes import salvar
from .rodolatina import BASE, ROTA

SICOOB = (
    "https://www.sicoob.com.br/web/sicoobunicidades/bens-a-venda/-/asset_publisher/G193ZO11bQTd/content/id/327774899",
    "https://www.sicoob.com.br/web/sicoobunicidades/bens-a-venda/-/asset_publisher/G193ZO11bQTd/content/id/330051304",
    "https://www.sicoob.com.br/web/sicoobcredipinho/noticias/-/asset_publisher/xAioIawpOI5S/content/id/326008642",
)
CAMPOS = "fonte, codigo, publicado_em, consultado_em, modelo, tracao, contexto, valor_na_consulta_centavos, url"


def publicacoes(ler, dia):
    lista = BeautifulSoup(ler(BASE), "html.parser")
    cards = lista.select('li.product.instock a[href*="/produto/daf-xf-"]')
    if not cards:
        raise ValueError("Estoque da Rodolatina ausente")
    for card in cards:
        url = card["href"]
        if not ROTA.fullmatch(urlsplit(url).path) or not url.startswith(
            "https://rodolatinaseminovos.com.br/produto/"
        ):
            continue
        titulo = card.select_one(".woocommerce-loop-product__title").get_text(
            strip=True
        )
        if "530" not in titulo or not tracao(titulo):
            continue
        ficha = BeautifulSoup(ler(url), "html.parser")
        # A própria página aponta para a representação pública do produto.
        endpoint = ficha.select_one('link[rel="alternate"][type="application/json"]')[
            "href"
        ]
        chave = re.fullmatch(
            r"https://rodolatinaseminovos\.com\.br/wp-json/wp/v2/product/(\d+)",
            endpoint,
        )
        if not chave:
            raise ValueError("Metadados de publicação inesperados")
        meta = json.loads(ler(endpoint))
        if (
            meta["status"] != "publish"
            or meta["link"] != url
            or str(meta["id"]) != chave[1]
        ):
            raise ValueError("Publicação divergente")
        publicado = datetime.fromisoformat(meta["date"]).date()
        if publicado.year != 2026 or publicado > dia:
            continue
        valor = preco_brl(card.select_one(".price").get_text(strip=True))
        yield (
            "rodolatina",
            chave[1],
            publicado.isoformat(),
            dia.isoformat(),
            "DAF/XF 530",
            tracao(titulo),
            "estoque",
            historico.centavos(valor),
            url,
        )
    for url in SICOOB:
        ficha = BeautifulSoup(ler(url), "html.parser")
        bloco = ficha.select_one("aside.bndu-detail-price-card")
        titulo = ficha.select_one("h1.bndu-detail-title").get_text(" ", strip=True)
        texto = " ".join(bloco.stripped_strings)
        if not re.search(r"FH\s*540\b", texto + " " + titulo, re.IGNORECASE):
            raise ValueError("Modelo ausente no anúncio do Sicoob")
        data = re.search(r"Publicado em:\s*(\d{2}/\d{2}/\d{4})", texto)
        publicado = datetime.strptime(data[1], "%d/%m/%Y").date()
        if publicado.year != 2026 or publicado > dia:
            continue
        valor = preco_brl(
            bloco.select_one(".bndu-detail-price-value").get_text(strip=True)
        )
        situacao = (
            "conjunto"
            if re.search(r"reboque|dolly", titulo, re.IGNORECASE)
            else "venda_direta"
        )
        yield (
            "sicoob",
            url.rsplit("/", 1)[1],
            publicado.isoformat(),
            dia.isoformat(),
            "VOLVO/FH 540",
            tracao(re.sub(r"([468]x[24])t\b", r"\1", texto, flags=re.IGNORECASE))
            or None,
            situacao,
            historico.centavos(valor),
            url,
        )


def inserir(linhas, remoto):
    if remoto:
        from .postgres import transacao

        with transacao() as db, db.cursor() as cur:
            cur.executemany(
                f"INSERT INTO publicacoes ({CAMPOS}) VALUES ({','.join(['%s'] * 9)}) ON CONFLICT DO NOTHING",
                linhas,
            )
    else:
        with closing(historico.conectar()) as db, db:
            db.executemany(
                f"INSERT INTO publicacoes ({CAMPOS}) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                linhas,
            )
            historico.exportar(db)


def resumo(linhas):
    totais = Counter((r[2][:7], r[0], r[4], r[6]) for r in linhas)
    return [
        {
            "mes_publicacao": mes,
            "fonte": fonte,
            "modelo": modelo,
            "contexto": tipo,
            "publicacoes": n,
        }
        for (mes, fonte, modelo, tipo), n in sorted(totais.items())
    ]


if __name__ == "__main__":
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    load_dotenv(".env.local", interpolate=False)
    linhas = list(publicacoes(sessao(), datetime.now(historico.FUSO).date()))
    inserir(linhas, args.supabase)
    salvar(Path("dados/publicacoes_2026.csv"), resumo(linhas))
