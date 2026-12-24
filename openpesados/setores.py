"""Leitores das vitrines das transportadoras. Setor não prova o uso da unidade."""

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import unquote, urljoin, urlsplit

from . import axor2545
from .fontes_axor import texto, valor
from .geografia import REGIOES
from .normalizacao import tracao
from .uso import normalizar
from .vitrines import CAVALO, INDEFINIDO, RIGIDO

MINA = "Mineração"
AGRO = "Agronegócio"
COMB = "Combustíveis"
FRIO = "Transporte frigorificado"


@dataclass(frozen=True)
class Catalogo:
    nome: str
    url: str
    rota: str
    setores: tuple
    referencia: str
    cartao: str
    titulo: str


FONTES = {
    "viadupla": Catalogo(
        "Via Dupla",
        "https://seminovos.viadupla.com/",
        r"/vehicle/([A-Za-z0-9_-]+)",
        (COMB, AGRO),
        "https://viadupla.com/",
        "article",
        "h2",
    ),
    "lenarge": Catalogo(
        "Renova Lenarge",
        "https://renova.lenarge.com.br/catalogo/",
        r"/([a-z0-9-]*\d[a-z0-9-]*)/",
        (MINA, AGRO),
        "https://www.lenarge.com.br/",
        "",
        "h3",
    ),
    "klog": Catalogo(
        "K Log Caminhões",
        "https://klogcaminhoes.com.br/",
        r"/carros/((?:[a-z0-9-]|%[89a-f][0-9a-f])+)/",
        (FRIO, AGRO),
        "https://kothe.com.br/a-kothe/",
        ".jet-listing-grid__item",
        ".jet-listing-dynamic-field__content",
    ),
    "transmaria": Catalogo(
        "Transmaria",
        "https://transmaria.com.br/seminovos-list/",
        r"/seminovos/([a-z0-9-]+)/",
        (FRIO, AGRO),
        "https://transmaria.com.br/",
        "article.et_pb_post",
        "h2",
    ),
    "dgranel": Catalogo(
        "D'Granel Seminovos",
        "https://dgranelseminovos.com.br/estoque/",
        r"/produto/([a-z0-9-]+)/",
        (MINA, AGRO),
        "https://dgranel.com.br/cargas-transportadas/",
        ".e-loop-item",
        "h2",
    ),
}
ROTAS = {k: (urlsplit(v.url).netloc, v.rota) for k, v in FONTES.items()}
INDISPONIVEL = re.compile(
    r"\b(?:vendid[oa]s?|reservad[oa]s?|indisponivel|esgotado|retirado de venda|leilao|arrematado)\b"
)


def modelo(titulo):
    from .portais_regionais import identificar

    if axor2545.com_marca(titulo):
        return axor2545.MODELO
    s = normalizar(titulo.replace("×", "x")).upper()
    s = re.sub(r"^(?:CAMINHAO |CAVALO (?:MECANICO )?)", "", s)
    s = re.sub(r"^(?:MB|M BENZ|MERCEDES(?: BENZ)?) ", "MERCEDES-BENZ ", s)
    s = re.sub(r"^(?:VW(?: TRUCK E BUS)?|VOLKS) ", "VOLKSWAGEN ", s)
    s = re.sub(r"\b(?:GLOBETROTTER|HIGHLINE) ", "", s)
    s = re.sub(r"\b(FH|VM|XF)(?=\d{3}\b)", r"\1 ", s)
    s = (
        re.sub(r"\b(\d{2}|9) ?(\d{3})\b", r"\1.\2", s)
        if s.startswith("VOLKSWAGEN ")
        else s
    )
    if len(re.findall(r"\b(?:VOLVO|SCANIA|DAF|MERCEDES-BENZ|VOLKSWAGEN)\b", s)) != 1:
        return None
    if len(re.findall(r"\b(?:FH|VM|XF|R\d*|ATEGO|ACCELO|AXOR|METEOR)\b", s)) > 1:
        return None
    if s.startswith("VOLKSWAGEN "):
        if len(re.findall(r"\b\d{1,2}\.\d{3}\b", s)) != 1:
            return None
        s = re.sub(r"^VOLKSWAGEN METEOR 29\.520\b", "VOLKSWAGEN 29.520 METEOR", s)
    elif (
        len(
            re.findall(
                r"\b(?:R?(?:290|360|420|450|460|480|500|530|540|560)|817|1117|1719|2429|3033|2545S?|3344S?)\b",
                s,
            )
        )
        > 1
    ):
        return None
    return identificar(s)


def rotulo(fonte, titulo):
    # Nesta vitrine a sigla de configuração substitui a família no cartão.
    # A inclusão ainda exige que a ficha especifique o XF.
    if fonte == "dgranel":
        titulo = re.sub(r"^DAF (FT[ST]) ", r"DAF XF \1 ", titulo, flags=re.IGNORECASE)
    return modelo(titulo)


def cartoes(fonte, pagina):
    ref = FONTES[fonte]
    if fonte == "lenarge":
        # O menor bloco que contém o título e os dois links do mesmo item.
        blocos = [
            a.find_parent(lambda n: n.find("h3") is not None)
            for a in pagina.select("a[href]")
            if normalizar(texto(a)) == "ver detalhes"
        ]
    else:
        blocos = pagina.select(ref.cartao)
    itens = {}
    for bloco in blocos:
        destinos = set()
        for a in bloco.select("a[href]"):
            url = urljoin(ref.url, a["href"])
            if fonte == "lenarge":
                url = url.lower().rstrip("/") + "/"
            partes = urlsplit(url)
            host, rota = ROTAS[fonte]
            if (
                partes.scheme == "https"
                and partes.netloc == host
                and not partes.query
                and not partes.fragment
            ) and (m := re.fullmatch(rota, partes.path)):
                destinos.add((m[1], url))
        if len(destinos) != 1 or not (nome := bloco.select_one(ref.titulo)):
            raise ValueError("Cartão ou endereço divergente")
        codigo, url = destinos.pop()
        itens[codigo] = (url, texto(nome))
    if not itens:
        raise ValueError("Catálogo ausente ou estrutura alterada")
    if pagina.select_one(
        "a.next.page-numbers, a[rel=next], .pagination a.next, .alignleft a[href*='/page/']"
    ):
        raise ValueError("Catálogo passou a ter mais páginas")
    return itens


def preco(campo):
    s = campo.strip()
    if mil := re.fullmatch(r"R\$\s*(\d{1,4})\s*mil", s, re.IGNORECASE):
        return int(mil[1]) * 100000 or None
    if re.fullmatch(r"R\$\s*[\d.]+(?:,\d{2})?", s):
        return valor(s)
    return None


def odometro(campo):
    m = re.fullmatch(
        r"(\d{1,3}(?:\.\d{3})+|\d{1,7})(?:\s*km)?", campo.strip(), re.IGNORECASE
    )
    return (int(m[1].replace(".", "")) or None) if m else None


def ano(campo):
    m = re.fullmatch(r"((?:19|20)\d\d)(?:\s*/\s*((?:19|20)\d\d))?", campo.strip())
    if not m or m[2] and int(m[2]) - int(m[1]) not in (0, 1):
        raise ValueError("Ano divergente")
    return int(m[2] or m[1]), "modelo" if m[2] else "informado"


def campos(blocos):
    dados = {}
    for x in blocos:
        chave, separador, conteudo = texto(x).partition(":")
        nome = normalizar(chave)
        if separador and nome in {
            "ano",
            "ano modelo",
            "marca",
            "modelo",
            "descricao",
            "km",
            "tipo",
            "tracao",
            "localizacao",
            "cor",
            "valor",
            "quilometragem",
        }:
            if nome in dados and dados[nome] != conteudo.strip():
                raise ValueError("Valores conflitantes na ficha")
            dados[nome] = conteudo.strip()
    return dados


def trecho(pagina, seletor):
    itens = pagina.select(seletor)
    if len(itens) != 1:
        raise ValueError("Campo obrigatório ausente ou ambíguo")
    return texto(itens[0])


def dados(fonte, pagina):
    """Só o corpo da oferta. Não coletar contatos, placas ou recomendações."""
    if fonte == "viadupla":
        nome = trecho(pagina, "article > h1")
        v = {
            normalizar(texto(x)): texto(x.find_next_sibling("dd"))
            for x in pagina.select("article dt")
        }
        v["modelo"] = v["marca"] + " " + v["modelo"]
        v["valor"] = trecho(pagina, "article > h1 ~ p:first-of-type")
        v["descricao"] = (
            trecho(pagina, "article > h2 + p")
            if pagina.select_one("article > h2 + p")
            else ""
        )
        return nome, v
    if fonte == "dgranel":
        nome = trecho(pagina, ".product_title")
        if not pagina.select_one(".product.instock"):
            return nome, None
        v = {
            normalizar(texto(f[0])): texto(f[1])
            for tr in pagina.select(
                ".woocommerce-product-details__short-description tr"
            )
            if len(f := tr.select("td")) == 2
        }
        v["valor"] = trecho(pagina, ".price ins bdi, .price > span > bdi")
        if pagina.select_one(".woocommerce-breadcrumb"):
            v["tipo"] = texto(pagina.select_one(".woocommerce-breadcrumb"))
        return nome, v
    if fonte == "lenarge":
        titulos = [texto(x) for x in pagina.select("h1")]
        nomes = [n for n in titulos if modelo(n)]
        if len(nomes) != 1:
            raise ValueError("Modelo da Lenarge divergente")
        v = campos(pagina.select("h2"))
        v["tipo"] = " ".join(titulos)
        return nomes[0], v
    if fonte == "klog":
        principal = pagina.select_one(".elementor-location-single")
        blocos = [
            x
            for x in principal.select(
                ".jet-listing-dynamic-field__content, .jet-listing-dynamic-terms"
            )
            if not x.find_parent(class_="jet-listing-grid__item") and texto(x)
        ]
        v = campos(blocos)
        if v.get("modelo") is None:
            raise ValueError("Ficha sem identificação")
        precos = {texto(x) for x in blocos if texto(x).startswith("R$")}
        v["valor"] = precos.pop() if len(precos) == 1 else ""
        v["quilometragem"] = v.get("km", "")
        return texto(blocos[0]), v
    if fonte == "transmaria":
        nome = trecho(pagina, "h1")
        v = campos(pagina.select(".entry-content .et-box-content h5"))
        v["ano"] = v.get("ano modelo") or v.get("ano", "")
        v["descricao"] = v.get("descricao", "")
        return nome, v
    raise ValueError("Catálogo desconhecido")


def ficha(fonte, url, codigo, esperado, pagina, dia=None):
    canonicas = {a["href"] for a in pagina.select("link[rel=canonical][href]")}
    if canonicas != {url} and not (fonte == "klog" and canonicas == {unquote(url)}):
        raise ValueError("Endereço canônico divergente")
    titulo, v = dados(fonte, pagina)
    if rotulo(fonte, titulo) != esperado:
        raise ValueError("Cartão e ficha divergentes")
    if v is None or INDISPONIVEL.search(
        normalizar(titulo + " " + v.get("descricao", ""))
    ):
        return "inativa", None, None
    if fonte == "transmaria":
        # O arquivo de seminovos conserva anúncios antigos por vários anos.
        meta = pagina.select_one('meta[property="article:modified_time"]')
        if not meta:
            raise ValueError("Sem data de atualização")
        if dia:
            idade = (
                date.fromisoformat(dia) - date.fromisoformat(meta["content"][:10])
            ).days
            if not 0 <= idade <= 90:
                return "historica", None, None
    if fonte in {"viadupla", "dgranel", "klog"}:
        nome_modelo = v["modelo"] + " " + tracao(titulo, False)
        marca = normalizar(v["marca"])
        if marca not in {
            "vw",
            "volkswagen",
            "mb",
            "mercedes benz",
            "mercedes",
            "volvo",
            "daf",
            "scania",
        }:
            raise ValueError("Marca desconhecida")
        if not normalizar(nome_modelo).startswith(marca + " "):
            nome_modelo = marca + " " + nome_modelo
        if modelo(nome_modelo) != esperado:
            raise ValueError("Modelo divergente")
    eixos = tracao(" ".join((titulo, v.get("modelo", ""), v.get("tracao", ""))), False)
    if esperado == axor2545.MODELO:
        especificacao = " ".join((titulo, v.get("modelo", ""), v.get("tracao", "")))
        if not axor2545.confirmar(especificacao):
            raise ValueError("Axor sem confirmação de 6x2")
        eixos = "6x2"
    if not eixos and (tracao(titulo, False) or esperado == "M.BENZ/AXOR 3344S"):
        raise ValueError("Tração divergente")
    ano_lido, tipo_ano = ano(v["ano"])
    tipo = normalizar(v.get("tipo", ""))
    veiculo = CAVALO if "cavalo" in tipo else RIGIDO if "rigido" in tipo else INDEFINIDO
    m = re.fullmatch(r"[\w .'-]+[-/]\s*([A-Z]{2})", v.get("localizacao", ""))
    uf = m[1] if m and m[1] in REGIOES else "NI"
    km = odometro(v.get("quilometragem", ""))
    for leitura in re.findall(r"\b[\d.]+\s*km\b", v.get("descricao", "").lower()):
        if (n := odometro(leitura)) and n >= 10000 and n != km:
            km = None
    r = {
        "codigo": codigo,
        "url": url,
        "modelo": esperado,
        "tracao": eixos,
        "uf": uf,
        "tipo_veiculo": veiculo,
        "carroceria": "",
        "ano_informado": ano_lido,
        "tipo_ano": tipo_ano,
        "km": km,
        "exibido_centavos": preco(v.get("valor", "")),
    }
    return "incluida", r, v.get("descricao", "")


def descricao(r, pagina):
    _, item, s = ficha(r["fonte"], r["url"], r["codigo"], r["modelo"], pagina)
    if item and r.get("ano_chave") and r["ano_chave"] != item["ano_informado"]:
        raise ValueError("Ano divergente")
    return s
