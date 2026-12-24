"""Páginas por UF do NaPista e catálogo público de Salvador Seminovos."""

import re
from urllib.error import HTTPError
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from . import axor2545, carajas, terceirizadas
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .maquinas import dados
from .normalizacao import tracao
from .vitrines import CAVALO, INDEFINIDO, RIGIDO, registro

NAPISTA = "https://napista.com.br/busca/pesados/"
SALVADOR = "https://salvadorseminovos.com.br/equipamentos/"
FONTES = {
    **carajas.FONTES,
    **terceirizadas.FONTES,
    "napista": ("NaPista", "Marketplace"),
    "salvador_seminovos": ("Salvador Seminovos", "Revenda"),
    "querotruck": ("QueroTruck", "Marketplace"),
    "scvirtual": ("Só Caminhões Virtual", "Marketplace"),
    "tracbel": ("Seminovos Tracbel", "Concessionária"),
    "avanthy": ("Avanthy Caminhões", "Concessionária"),
    "tiaomaquinas": ("Tião Máquinas", "Revenda"),
    "popagro": ("PopAgro", "Marketplace"),
    "mercadocaminhoes": ("Mercado Caminhões", "Marketplace"),
    "superpesados": ("Super Pesados Brasil", "Marketplace"),
    "selectrucks": ("SelecTrucks", "Concessionária"),
    "revemar": ("Revemar Seminovos", "Revenda"),
}


def regionais(prioridades):
    for uf, regiao in REGIOES.items():
        if regiao not in {"Norte", "Nordeste"} and uf not in {"ES", "MT"}:
            continue
        modelos = {m: q for (m, u), q in prioridades.items() if u == uf and q > 0}
        if not modelos:
            continue
        yield {
            "fonte": "napista",
            "busca": uf,
            "chave": "pesados/" + uf,
            "url": NAPISTA + uf.lower(),
            "uf": uf,
            "modelos": modelos,
            "alvos": {uf: max(modelos.values())},
        }
        if uf == "ES" and "VW TRUCK E BUS/11.180" in modelos:
            yield {
                "fonte": "salvador_seminovos",
                "busca": "delivery",
                "chave": "delivery/ES",
                "url": SALVADOR,
                "uf": uf,
                "alvos": {uf: modelos["VW TRUCK E BUS/11.180"]},
            }


def identificar(titulo):
    if axor2545.com_marca(titulo):
        return axor2545.MODELO if axor2545.confirmar(titulo) else None
    s = re.sub(r"\b(2545|3344) +S\b", r"\1S", titulo.upper())
    if m := re.match(r"VOLVO (FH|VM)[ -](460|500|540|290|360)\b", s):
        if (m[1] == "VM") != (m[2] in {"290", "360"}):
            return None
        return f"VOLVO/{m[1]} {m[2]}"
    if m := re.match(r"DAF XF (?:FTT |FTS )?(480|530)\b", s):
        return "DAF/XF " + m[1]
    if m := re.match(r"SCANIA R[ -]?(420|450|460|540|560)\b", s):
        return "SCANIA/R560" if m[1] == "560" else "SCANIA/R " + m[1]
    if m := re.match(
        r"VOLKSWAGEN (?:DELIVERY |CONSTELLATION )?(11\.180|9\.180|17\.210|18\.260|26\.260|26\.320|30\.320|31\.320|25\.420|29\.520)\b",
        s,
    ):
        if m[1] == "29.520":
            return "VW TRUCK E BUS/METEOR 29.520" if "METEOR" in s else None
        if "METEOR" not in s:
            return "VW TRUCK E BUS/" + m[1]
    if s.startswith("MERCEDES-BENZ "):
        for familia, numeros in (
            ("ACCELO", ("1117", "817")),
            ("ATEGO", ("1719", "2429", "3033")),
            ("AXOR", ("3344S",)),
        ):
            for n in numeros:
                if re.search(rf"\b{familia}\b", s) and re.search(rf"\b{n}\b", s):
                    if n == "3344S" and tracao(s, piloto=False) != "6x4":
                        continue
                    return f"M.BENZ/{familia} {n}"
    return None


def napista(
    b, pagina, ler, vistos, *, nacional=False, reconhecer=None, selecionar=None
):
    if nacional:
        from .ofertas_marcas import AXOR, modelo

        reconhecer = reconhecer or modelo
    else:
        reconhecer = identificar
    termo = b["termo"] if nacional else "pesados em " + b["uf"]
    vitrine = dados(pagina)["searchResult"]
    cards = {a["href"]: a for a in pagina.select('a[href^="/anuncios/"]')}
    if (
        vitrine["nlTerms"] != termo
        or len(cards) != len(vitrine["offers"])
        or (not cards and vitrine["offersTotal"])
    ):
        raise ValueError("Vitrine do NaPista incompleta")
    aceitas = []
    for v in vitrine["offers"]:
        uf = v["location"]["uf"] if nacional else b["uf"]
        codigo = v["id"]
        caminho = "/anuncios/" + codigo
        if (
            not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", codigo)
            or caminho not in cards
            or uf not in REGIOES
            or v["location"]["uf"] != uf
        ):
            raise ValueError("Anúncio fora da vitrine estadual")
        nome = v["versionName"]
        modelo = reconhecer(nome)
        if nacional and AXOR in b["modelos"] and axor2545.candidato(nome):
            modelo = AXOR
        if (
            modelo not in b["modelos"]
            or (b.get("uf") and uf != b["uf"])
            or v["newVehicle"]
            or (
                nacional
                and (not str(v["mileage"]).isdecimal() or int(v["mileage"]) <= 1)
            )
            or ("napista", codigo) in vistos
            or (selecionar is not None and not selecionar(modelo, v))
        ):
            continue
        url = urljoin(NAPISTA, caminho)
        try:
            ficha = BeautifulSoup(ler(url), "html.parser")
        except HTTPError as exc:
            if exc.code not in (404, 410):
                raise
            continue
        a = dados(ficha)["offer"]["offer"]
        cartao = texto(cards[caminho])
        if (
            a["status"] != "PUBLISHED"
            or a["category"]["code"] != "TRUCK"
            or a["location"]["uf"] != uf
            or a["location"]["city"] != v["location"]["city"]
            or a["makeName"].casefold() != v["makeName"].casefold()
            or any(
                a[k] != v[k]
                for k in (
                    "id",
                    "versionName",
                    "modelYear",
                    "manufacturedYear",
                    "price",
                    "mileage",
                    "modelName",
                    "newVehicle",
                )
            )
            or a["modelYear"] - a["manufacturedYear"] not in (0, 1)
            or texto(ficha.h1) != nome
            or nome not in cartao
            or ", " + uf not in cartao
            or not a["price"]
            or valor(cartao) != 100 * a["price"]
        ):
            continue
        tipo = INDEFINIDO
        if re.search(r"\b[468]x[24]t\b", nome, re.IGNORECASE) or (
            nacional
            and modelo.startswith("DAF/XF ")
            and re.match(r"DAF XF FT[TS]\s*\d", nome, re.IGNORECASE)
        ):
            tipo = CAVALO
        if (
            modelo.startswith(("M.BENZ/ATEGO", "M.BENZ/ACCELO"))
            or "DELIVERY" in nome.upper()
            or re.search(r"\b[468]x[24]r\b", nome, re.IGNORECASE)
        ):
            tipo = RIGIDO
        eixos = tracao(
            re.sub(r"(\dx\d)[tr]\b", r"\1", nome, flags=re.IGNORECASE), piloto=False
        )
        if nacional and modelo == AXOR:
            if a["makeName"].casefold().replace("-", " ") not in {
                "mercedes benz",
                "mercedes",
                "mb",
            }:
                continue
            if not axor2545.confirmar(nome + " " + (a.get("description") or "")):
                continue
            eixos = "6x2"
            tipo = CAVALO
        if nacional and modelo == "M.BENZ/AXOR 3344S":
            if eixos != "6x4":
                continue
            tipo = CAVALO
        r = registro(
            url,
            codigo,
            uf,
            tipo,
            "",
            eixos,
            a["modelYear"],
            a["mileage"],
            str(a["price"]),
        )
        if nacional:
            r["cidade"] = a["location"]["city"]
        aceitas.append(dict(r, modelo=modelo, tipo_ano="modelo"))
    return len(cards), aceitas


def salvador(b, pagina, ler, vistos):
    cards = pagina.select('article.equipment-card[data-category="Caminhões"]')
    if not cards:
        raise ValueError("Catálogo de caminhões ausente")
    aceitas = []
    for card in cards:
        if (
            not re.search(r"\bvolkswagen delivery 11\.180 4x2\b", card["data-search"])
            or ", es" not in card["data-search"]
        ):
            continue
        url = card.select_one("a.equipment-photo[href]")["href"]
        if not re.fullmatch(re.escape(SALVADOR) + r"[a-z0-9-]+/", url):
            raise ValueError("Ficha fora do catálogo")
        ficha = BeautifulSoup(ler(url), "html.parser")
        codigos = set(re.findall(r"\blisting-(\d+)\b", texto(ficha)))
        corpo = texto(ficha.select_one(".detail-copy"))
        km = int(card["data-metric"])
        preco = int(card["data-price"])
        ano = card["data-year"]
        if (
            len(codigos) != 1
            or "Status Disponível" not in corpo
            or "Condição Usado" not in corpo
            or texto(ficha.h1) != f"Caminhão Volkswagen Delivery 11.180 4x2 | {ano}"
            or not re.search(r"Localização [\w .-]+, ES\b", corpo)
            or valor(corpo) != 100 * preco
            or f"Quilometragem {km:,} km".replace(",", ".") not in corpo
        ):
            continue
        codigo = codigos.pop()
        if (b["fonte"], codigo) not in vistos:
            r = registro(url, codigo, "ES", RIGIDO, "", "4x2", ano, km, str(preco))
            aceitas.append(
                dict(r, modelo="VW TRUCK E BUS/11.180", tipo_ano="informado")
            )
    return len(cards), aceitas
