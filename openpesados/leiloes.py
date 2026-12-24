"""Leilões públicos: identificar o lote, ler somente valores com rótulo e lances datados."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from functools import cache
from urllib.parse import urljoin

from . import configuracao_leiloes as config
from .aplicacoes import modelos
from .fontes_axor import texto
from .historico import FUSO
from .ofertas_marcas import modelo
from .origens_leiloes import classificar
from .uso import normalizar

GUT = "https://gutembergaraujoleiloes.com.br/"
LEILO = "https://leilo.com.br/"
BASES = {
    "gutemberg": GUT,
    "joao_emilio": "https://www.joaoemilio.com.br/",
    "ferronato": "https://www.ferronatoleiloes.com.br/",
    "sn": "https://www.snleiloes.com.br/",
    "lance": "https://www.lanceleiloes.com.br/",
}
JUSTO = "https://lancejusto.com.br/"
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
DINHEIRO = r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})"


@cache
def catalogo():
    return frozenset(modelos())


def identificar(titulo):
    nome = normalizar(titulo)
    if re.search(r"\b(?:onibus|microonibus|micro onibus|comil|marcopolo)\b", nome):
        return None
    # A potência vem depois da versão na nomenclatura do registro.
    nome = re.sub(r"^daf xf (?:fts|ftt) (480|530)\b", r"daf xf \1", nome)
    nome = re.sub(r"^volvo vm (290|360) r\b", r"volvo vm \1", nome)
    if re.fullmatch(r"(?:m benz|mb|mercedes benz) axor 3344 ?s(?: 20\d\d)?", nome):
        return "M.BENZ/AXOR 3344S"
    m = modelo(nome)
    return m if m in catalogo() else None


@dataclass(frozen=True)
class Lote:
    fonte: str
    codigo: str
    modelo: str
    evento: str = ""
    prova: tuple | None = None

    @property
    def url(self):
        if re.fullmatch(r"[0-9]+", self.codigo):
            if self.fonte == "lance_justo":
                return JUSTO + f"lote/{self.codigo}"
            if self.fonte in BASES:
                return BASES[self.fonte] + f"item/{self.codigo}/detalhes"
        if self.fonte == "leilo" and re.fullmatch(UUID, self.codigo):
            return LEILO + f"lote/{self.codigo}/"
        raise ValueError("Fonte ou código inválido")


@dataclass
class Leitura:
    evento: str
    numero: str
    situacao: str
    data_evento: date | None = None
    inicial: int | None = None
    atual: int | None = None
    arrematacao: int | None = None
    comissao_pct: Decimal | None = None
    comissao_fixa: int | None = None
    despesas: int | None = None
    total_lances: int | None = None
    lances: set = field(default_factory=set)
    prova: tuple | None = None
    documento: str | None = None
    configuracao: config.Configuracao | None = None


def reais(s):
    m = re.fullmatch(DINHEIRO, s.strip())
    if not m:
        raise ValueError("Valor monetário inesperado")
    return int(m[1].replace(".", "")) * 100 + int(m[2])


def taxa(r, s):
    m = re.search(r"comissão\s*:?\s*(\d+(?:[,.]\d+)?)\s*%", s, re.IGNORECASE)
    if m:
        r.comissao_pct = Decimal(m[1].replace(",", "."))
        if r.comissao_pct > 100:
            raise ValueError("Comissão incompatível")
    for rotulo, campo in [("comissão", "comissao_fixa"), ("despesas", "despesas")]:
        m = re.search(rotulo + r"\s*:?\s*(" + DINHEIRO + r")(?!\d)", s, re.IGNORECASE)
        if m:
            setattr(r, campo, reais(m[1]))


def situacao(s):
    nome = normalizar(s)
    if nome in ("vendido", "arrematado", "lote arrematado", "lote vendido"):
        return "vendido"
    if "condicional" in nome:
        return "condicional"
    if nome in ("sem licitante", "sem lances", "nao vendido", "sem arrematante"):
        return "sem_venda"
    if nome in ("aberto para lances", "aberto", "em andamento", "recebendo lances"):
        return "aberto"
    if nome in ("encerrado", "leilao encerrado", "lote encerrado"):
        return "encerrado"
    if nome in ("retirado", "cancelado", "suspenso"):
        return "suspenso"
    return "indefinido"


def conferir(r, lote, titulo):
    if (
        not r.evento
        or (lote.evento and r.evento != lote.evento)
        or identificar(titulo) != lote.modelo
    ):
        raise ValueError("Evento ou modelo divergente")
    # Exigir que o último lance publicado confirme o valor vencedor.
    if (
        r.situacao == "vendido"
        and r.arrematacao is None
        and r.atual
        and r.lances
        and max(r.lances)[1] == r.atual
    ):
        r.arrematacao = r.atual
    if r.situacao != "vendido":
        r.arrematacao = None
    if r.inicial is r.atual is r.arrematacao is None and r.situacao == "indefinido":
        raise ValueError("Ficha sem situação ou valores reconhecidos")
    return r


def gutemberg(lote, s):
    if not s.find(id="lote_" + lote.codigo):
        raise ValueError("Código do lote divergente")
    retorno = s.find(
        "a",
        href=re.compile(
            re.escape(BASES[lote.fonte]) + r"leilao/\d+/lotes(?:\?page=\d+)?$"
        ),
    )
    if not retorno:
        raise ValueError("Evento ausente")
    evento = retorno["href"].split("/")[4]
    numero = texto(s.select_one("h1.float-lg-left"))
    r = Leitura(
        evento,
        re.fullmatch(r"LOTE (\d+)", numero)[1],
        situacao(
            texto(
                s.select_one("#status_lote")
                or s.select_one(".detalhes-lote .btn-block strong")
            )
        ),
    )
    for h in s.select("h6"):
        campo = texto(h)
        if campo.startswith("Lance Inicial:"):
            r.inicial = reais(campo.split(":", 1)[1])
        if campo.startswith("Data do Leilão:") and not r.data_evento:
            r.data_evento = datetime.strptime(campo.split()[3], "%d/%m/%Y").date()
        if campo.startswith("Encerramento:"):
            r.data_evento = datetime.strptime(campo.split()[1], "%d/%m/%Y").date()
    if obs := s.select_one("#obs_lance"):
        taxa(r, texto(obs))
    if atual := s.select_one(".maior-lance #valor_lance"):
        r.atual = reais(texto(atual))
    for item in s.select(".ultimos-lances-item:not(.tpl-lances)"):
        instante = datetime.strptime(
            texto(item.select_one(".ult_data_lance")), "%d/%m/%Y %H:%M:%S"
        ).replace(tzinfo=FUSO)
        r.lances.add((instante, reais(texto(item.select_one(".ult_valor_lance")))))
    titulo = texto(s.select_one("h1:not(.float-lg-left)"))
    descricao = s.select_one(".detalhes-lote .text-justify")
    r.configuracao = config.extrair(
        titulo + " " + (texto(descricao) if descricao else ""), r.data_evento
    )
    return conferir(r, lote, titulo)


def leilo(lote, s):
    link = s.select_one('a[href*="/leilao/evento/"][href*="evento="]')
    m = re.search(r"[?&]evento=(" + UUID + r")(?:&|$)", link["href"]) if link else None
    if not m:
        raise ValueError("Evento ausente")
    numero = re.search(
        r"\bLOTE (\d+)\b",
        texto(s.select_one('[class*="pagina-lote-"][class$="__meta"]')),
    )
    status = s.select_one(
        '[class*="pagina-lote-"][class$="__status"],[class*="painel-lances-"][class$="__status"]'
    )
    # O cabeçalho informa a fase do evento inteiro, nunca uma venda individual.
    fase = situacao(
        texto(s.select_one('[class*="cabecalho-leilao-"][class$="__status"]'))
    )
    r = Leitura(
        m[1],
        numero[1],
        situacao(texto(status))
        if status
        else fase
        if fase in ("aberto", "encerrado")
        else "indefinido",
    )
    meta = s.select_one('[class*="cabecalho-leilao-"][class$="__meta"]')
    if meta and (data := re.search(r"\d\d/\d\d/\d{4}", texto(meta))):
        r.data_evento = datetime.strptime(data[0], "%d/%m/%Y").date()
    for bloco in s.select('[class*="painel-lances-"][class$="__oferta"]'):
        label = normalizar(texto(bloco.select_one('[class$="__label"]')))
        valor = texto(bloco.select_one('[class$="__valor"]'))
        if label == "lance inicial":
            r.inicial = reais(valor)
        elif label in ("lance atual", "maior lance", "ultimo lance", "lance vencedor"):
            r.atual = reais(valor)
        elif label in ("arrematado por", "valor de arrematacao", "valor arrematado"):
            r.arrematacao = reais(valor)
            r.situacao = "vendido"
    for item in s.select('[class*="informacoes-lote-"][class*="__item"]'):
        if texto(item).startswith("Tipo Retomada"):
            r.prova = classificar(texto(item), "tipo de retomada")
        if texto(item).startswith("Comissão"):
            taxa(r, texto(item))
    titulo = texto(s.select_one("h1.nome-lote"))
    r.configuracao = config.extrair(titulo, r.data_evento)
    return conferir(r, lote, titulo)


def descobrir_leilo(abrir):
    s = abrir(LEILO + "leilao/pesados/")
    total = normalizar(texto(s.select_one(".lista-cards__resultados")))
    m = re.match(r"(\d+) lotes?\b", total)
    links = s.select('a[href^="/lote/"]')
    if not m and re.fullmatch(r"\d+ veiculos?", total) and not links:
        return
    if not m:
        raise ValueError("Total de lotes ausente")
    vistos = set()
    for a in links:
        rota = re.fullmatch(r"/lote/(" + UUID + r")/(?:\?.*)?", a["href"])
        if not rota or rota[1] in vistos:
            raise ValueError("Link de lote inválido ou repetido")
        vistos.add(rota[1])
        if nome := identificar(texto(a.select_one("h2"))):
            yield Lote("leilo", rota[1], nome)
    if len(vistos) != int(m[1]):
        raise ValueError("Catálogo Leilo incompleto")


def descobrir_gutemberg(abrir, encerrados=False):
    s = abrir(GUT + ("leiloes/encerrados" if encerrados else ""))
    cards = s.select(".box-leilao .card-body")
    if not cards:
        raise ValueError("Agenda ausente")
    for card in cards:
        a = card.select_one("a[href]")
        match = re.fullmatch(
            re.escape(GUT) + r"leilao/(\d+)/lotes", urljoin(GUT, a["href"])
        )
        if not match:
            raise ValueError("Link de evento inválido")
        yield from catalogo_evento("gutemberg", match[1], abrir)


def catalogo_evento(fonte, evento, abrir):
    if not re.fullmatch(r"[0-9]+", evento):
        raise ValueError("Evento inválido")
    raiz = BASES[fonte]
    base = raiz + f"leilao/{evento}/lotes"
    vistos = set()
    total = None
    for pagina in range(1, 21):
        s = abrir(base if pagina == 1 else base + f"?page={pagina}")
        m = re.search(r"\bTotal (\d+) Lotes?\b", texto(s))
        if (
            pagina == 1
            and not m
            and "NENHUM LOTE ENCONTRADO NO MOMENTO" in texto(s)
            and not s.select_one('a[href*="/item/"]')
        ):
            return
        if not m or total not in (None, int(m[1])):
            raise ValueError("Total do evento divergente")
        total = int(m[1])
        prova = origem_evento(s)
        for item in s.select(".card-body"):
            if not item.select_one('a[href*="/item/"]'):
                # Cartões desativados também entram no total da página.
                if fonte == "joao_emilio" and (
                    titulo := item.select_one('a[href="#"] h5')
                ):
                    codigo = re.fullmatch(r"Lote (\d+)", texto(item.select_one("h4")))
                    if codigo and not identificar(texto(titulo)):
                        vistos.add("desativado-" + codigo[1])
                continue
            h = item.select_one("a[href] h5")
            nome = identificar(texto(h))
            rota = re.fullmatch(
                re.escape(raiz) + r"item/(\d+)/detalhes(?:\?page=\d+)?",
                urljoin(raiz, h.find_parent("a")["href"]),
            )
            if not rota or rota[1] in vistos:
                raise ValueError("Lote inválido ou repetido")
            vistos.add(rota[1])
            if nome:
                yield Lote(fonte, rota[1], nome, evento, prova)
        if len(vistos) == total:
            break
        if not s.find("a", href=base + f"?page={pagina + 1}"):
            raise ValueError("Evento incompleto")
    else:
        raise ValueError("Limite de páginas")


def origem_evento(s):
    campos = s.select("h1")
    return classificar(" ".join(texto(x) for x in campos), "descrição do evento")
