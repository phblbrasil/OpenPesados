"""Estoque da Rodolatina. Conferir o par cartão/ficha por endereço e título."""

import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from .normalizacao import preco_brl, revisar_atributos

BASE = "https://rodolatinaseminovos.com.br/seminovos/"
ROTA = re.compile(r"/produto/(daf-xf-(?:ft[ts]-)?530-6x[24]-[a-z0-9-]+)/?")


def rodolatina(soup, base, buscar):
    cards = soup.select(
        'li.product.instock a[href*="/produto/"]:has(.woocommerce-loop-product__title)'
    )
    if not cards:
        raise ValueError("Listagem da Rodolatina ausente")
    for card in cards:
        titulo = (
            card.select_one(".woocommerce-loop-product__title")
            .get_text(" ", strip=True)
            .upper()
        )
        m = re.fullmatch(
            r"(DAF XF (?:FT[TS] )?530 (6X[24])(?: SPECIAL EDITION| EURO 5)?) (\d{4})",
            titulo,
        )
        if not m:
            continue
        url = card["href"]
        if not url.startswith(
            base.split("/seminovos")[0] + "/produto/"
        ) or not ROTA.fullmatch(urlsplit(url).path):
            raise ValueError("Endereço inesperado da Rodolatina")
        valor = card.select_one(".price")
        preco = preco_brl(valor.get_text(strip=True)) if valor else ""
        ficha = BeautifulSoup(buscar(url), "html.parser")
        blocos = [
            " ".join(e.get_text(" ", strip=True).split())
            for e in ficha.select(".et_pb_text_inner")
        ]
        dados = next((e for e in blocos if e.startswith("Marca: DAF Modelo: ")), "")
        atributos = re.fullmatch(
            r"Marca: DAF Modelo: (?:DAF )?(XF .+?) Ano: ((?:\d{4}/)?(\d{4})) REF: [A-Za-z0-9-]+ KM: ([\d.]+)",
            dados,
        )
        if not atributos:
            raise ValueError("Ficha sem atributos verificáveis na Rodolatina")
        valores = [preco_brl(e.replace(" ", "")) for e in blocos if e.startswith("R$")]
        revisao = revisar_atributos(titulo, m[2].lower(), [])
        if "DAF " + atributos[1].upper() != m[1] or atributos[3] != m[3]:
            revisao = "modelo_ou_ano_divergente"
        elif valores != [preco]:
            revisao = "preco_divergente"
        yield {
            "modelo": "DAF/XF 530",
            "tracao": m[2].lower(),
            "ano_informado": m[3],
            "tipo_ano": "modelo" if "/" in atributos[2] else "nao_especificado",
            "km": atributos[4].replace(".", ""),
            "preco_brl": preco,
            "url": url,
            "descricao": dados,
            "revisao": revisao,
        }
