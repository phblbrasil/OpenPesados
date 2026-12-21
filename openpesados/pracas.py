"""Filtros estaduais e fichas individuais da Bahia, do Pará e do Maranhão."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .amostragem import base_frota
from .fontes_axor import texto, valor
from .normalizacao import tracao
from .portais_regionais import NAPISTA, identificar, napista
from .vitrines import INDEFINIDO, RIGIDO

UFS = ("BA", "PA", "MA")
TIAO = "https://tiaomaquinas.com.br/"
POP = "https://www.popagro.com.br/"
PACOTE = re.compile(
    r"\b(?:lote|conjunto|sucata|vendido|leilão|tudo por|indisponível)\b|\+\s*(?:carreta|prancha|tanque|implemento)",
    re.IGNORECASE,
)


def tiao(uf, ler):
    pagina = BeautifulSoup(ler(TIAO + "maquinas/caminhao/" + uf.lower()), "html.parser")
    cards = {
        a["href"]: texto(a.parent)
        for a in pagina.select('a[href*="/maquina/"]')
        if "Ver ficha completa" in texto(a.parent)
        and "Ano Fabricação:" in texto(a.parent)
    }
    if (
        f"({uf})" not in texto(pagina.title)
        or not cards
        and not re.search(r"\b0 resultados\b", texto(pagina))
    ):
        raise ValueError("Vitrine estadual do Tião não confirmada")
    ofertas = []
    for href, cartao in cards.items():
        url = urljoin(TIAO, href)
        marca = cartao.removeprefix("Caminhão ").split(" Caminhão ")[0]
        modelo = identificar(marca)
        if not modelo or not re.fullmatch(
            re.escape(TIAO) + r"maquina/[a-z0-9-]+-" + uf.lower() + r"-[a-f0-9]{8}", url
        ):
            continue
        ficha = BeautifulSoup(ler(url), "html.parser")
        corpo = texto(ficha)
        anuncio = corpo.partition("Caminhão · Usado ")[2].split("Tenho interesse")[0]
        info = re.search(r"\bCódigo (TM\d+) ([\w .'-]+) / ([A-Z]{2}) R\$", anuncio)
        desc = corpo.partition("Sobre o equipamento ")[2].partition(
            "Ver descrição completa"
        )[0]
        ano = re.search(r"Ano: (20\d\d)/(20\d\d)", desc)
        km = re.search(r"\bKM: ([\d.]+) km\b", desc, re.IGNORECASE)
        precos = re.findall(r"R\$ [\d.]+(?:,\d\d)?", anuncio)
        # A vitrine pode indicar horas de uso. Só o valor rotulado em km vai para o odômetro.
        if (
            not info
            or info[3] != uf
            or not ano
            or not km
            or not precos
            or PACOTE.search(desc)
            or int(ano[2]) - int(ano[1]) not in (0, 1)
            or f"Ano Fabricação: {ano[1]}" not in cartao
            or f"{info[2]} / {uf}" not in cartao
            or f"Local: {info[2]}/{uf}" not in desc
            or texto(ficha.h1) != "Caminhão " + marca
            or not anuncio.startswith(texto(ficha.h1) + " " + ano[1])
            or "R$" not in cartao
            or valor(precos[-1]) != valor("R$" + cartao.rsplit("R$", 1)[1])
            or not valor(precos[-1])
            or precos[-1] not in desc
        ):
            continue
        ofertas.append(
            {
                "codigo": info[1],
                "modelo": modelo,
                "uf": uf,
                "url": url,
                "ano_informado": int(ano[2]),
                "tipo_ano": "modelo",
                "tipo_veiculo": RIGIDO if "ATEGO" in modelo else INDEFINIDO,
                "carroceria": "",
                "tracao": tracao(desc, piloto=False),
                "km": int(km[1].replace(".", "")) or None,
                "exibido_centavos": valor(precos[-1]),
            }
        )
    return len(cards), ofertas


def popagro(uf, ler):
    pagina = BeautifulSoup(
        ler(POP + "produtos/caminhoes-e-carretas/caminhoes/" + uf.lower()),
        "html.parser",
    )
    cards = {
        urljoin(POP, a["href"]): texto(a)
        for a in pagina.select('a[href*="/detalhe/"]')
        if "Para comprar" in texto(a) and f" {uf} Tenho interesse" in texto(a)
    }
    if not cards:
        raise ValueError("Sem catálogo estadual do PopAgro")
    ofertas = []
    for url, cartao in cards.items():
        titulo = cartao.partition(" ano ")[0]
        modelo = identificar(titulo.removeprefix("Caminhão "))
        if not modelo or not re.fullmatch(
            re.escape(POP)
            + r"[a-z0-9-]+/caminhoes/[a-z-]+/detalhe/[a-z0-9-]+/[a-f0-9]{24}",
            url,
        ):
            continue
        ficha = BeautifulSoup(ler(url), "html.parser")
        s = texto(ficha)
        ano = re.fullmatch(re.escape(titulo) + r" ano (20\d\d)", texto(ficha.h1))
        local = re.search(
            r"Localização (?:[\w .'-]+ / )?([A-Z]{2}) Marca (.*?) Modelo (.*?) Ano (20\d\d) Condição Usado",
            s,
        )
        preco = re.search(r"Para comprar (R\$ [\d.]+) Enviar", s)
        desc = s.partition(" Descrição ")[2].partition(" Veja também")[0]
        if (
            not ano
            or not local
            or local[1] != uf
            or local[4] != ano[1]
            or not cartao.startswith(texto(ficha.h1))
            or identificar(local[2] + " " + local[3]) != modelo
            or not preco
            or not valor(preco[1])
            or valor(cartao) != valor(preco[1])
            or not desc
            or PACOTE.search(desc)
        ):
            continue
        # Equipamentos opcionais só são admitidos quando o preço individual está discriminado.
        if re.search(r"carreta|implementos|equipamentos", desc, re.IGNORECASE):
            avulso = re.search(
                re.escape(titulo.upper())
                + r" ANO "
                + ano[1]
                + r" DE R\$ [\d.,]+ POR R\$ (\d+) MIL\b",
                desc.upper(),
            )
            if not avulso or int(avulso[1]) * 100000 != valor(preco[1]):
                continue
        km = re.search(r"Kilometragem ([\d.]+) km", s)
        ofertas.append(
            {
                "codigo": url.rsplit("/", 1)[1],
                "modelo": modelo,
                "uf": uf,
                "url": url,
                "ano_informado": int(ano[1]),
                "tipo_ano": "informado",
                "tipo_veiculo": INDEFINIDO,
                "carroceria": "",
                "tracao": tracao(titulo, piloto=False),
                "km": int(km[1].replace(".", "")) if km else None,
                "exibido_centavos": valor(preco[1]),
            }
        )
    return len(cards), ofertas


def estadual(fonte, uf, ler):
    if uf not in UFS:
        raise ValueError("Estado fora do recorte")
    if fonte == "napista":
        pagina = BeautifulSoup(ler(NAPISTA + uf.lower()), "html.parser")
        return napista(
            {"uf": uf, "modelos": {m for m, _ in base_frota()}}, pagina, ler, set()
        )
    return {"tiaomaquinas": tiao, "popagro": popagro}[fonte](uf, ler)
