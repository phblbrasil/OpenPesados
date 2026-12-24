"""Proveniência comercial e declarações de frota. Não extrair nomes livres."""

import re
from typing import NamedTuple
from urllib.parse import urljoin

from . import friobom, maquinas, setores
from .empresas import FONTES
from .uso import normalizar

VERSAO = 1
# Em portais de terceiros a loja exige código, nome e rota pública concordantes.
LOJAS = {
    9752: ("botuvera", "Seminovos Botuverá", "rondonopolis/mt/loja/seminovos-botuvera"),
    15151: (
        "viadupla",
        "Via Dupla Transportes",
        "araucaria/pr/loja/via-dupla-transportes",
    ),
    18381: ("axon", "Axon Logística", "sao-jose-dos-pinhais/pr/loja/axon-logistica"),
    21230: ("cearalog", "Cearalog", "fortaleza/ce/loja/cearalog"),
    12909: (
        "rodoeverton",
        "Rodoeverton Seminovos",
        "jaguaruna/sc/loja/rodoeverton-seminovos",
    ),
    8761: (
        "gabardo",
        "Transportes Gabardo",
        "porto-alegre/rs/loja/transportes-gabardo",
    ),
    658: ("jaloto", "Jaloto Transportes", "maringa/pr/loja/jaloto-transportes"),
    10254: ("dgranel", "D'GRANEL Seminovos", "sabara/mg/loja/d'granel-seminovos"),
}
CANAIS = {
    **{fonte: fonte for fonte in setores.FONTES},
    "unidas": "unidas",
    "vamos": "vamos",
    "rodolatina": "rodolatina",
    "salvador_seminovos": "salvador",
    "rodoeverton": "rodoeverton",
    "g10": "g10",
    "vuc": "vuc",
}
# Evitar nomes abreviados comuns e referências a clientes ou à marca do anúncio.
ANTERIOR = re.compile(
    r"\b(?:antig[oa] proprietari[oa]|proprietari[oa] anterior|ex proprietari[oa]|pertencia a|"
    r"era de propriedade (?:da|do)|ex frota (?:da|do)) (?:empresa )?(?:a |o )?"
)
NEGAR = re.compile(
    r"\b(?:nunca|nao|sem vinculo|jamais|consigna\w*|terceiros|sua frota|para renovar|"
    r"ideal para|procura se|compramos|financiamos a renovacao|ajudamos)\b"
)
BAIXA = re.compile(
    r"\b(?:renovando (?:a )?nossa frota|renovacao (?:da nossa|de|da) frota|"
    r"desmobilizacao (?:da nossa|de|da) frota|empresa encerrando atividades)\b"
)
FROTA = re.compile(
    r"\b(?:veiculos? de frota propria|(?:de |da )?frota propria (?:do|da)|"
    r"toda a nossa frota|veiculo da nossa frota|da frota da empresa)\b"
)
EMPRESA = re.compile(
    r"\b(?:era de empresa|pertence a empresa|pertencia a empresa|empresa unica dona|"
    r"empresa unica proprietaria|ex frota de empresa|ex proprietario empresa)\b"
)


class Vinculo(NamedTuple):
    tipo: str
    empresa: str = ""
    evidencia: str = ""
    desmobilizacao: int = 0


def canal(r, pagina):
    if r["fonte"] != "maquinas":
        return CANAIS.get(r["fonte"], "")
    v = maquinas.dados(pagina)["veiculo"]
    codigo = v.get("idRevenda")
    if codigo not in LOJAS:
        return ""
    chave, nome, rota = LOJAS[codigo]
    caminho = f"{rota}/veiculo/{codigo}"
    url = urljoin(maquinas.BASE, caminho)
    if (
        v["nomeRevenda"].strip() != nome
        or v["urlRevenda"].strip("/") != caminho
        or not any(
            urljoin(maquinas.BASE, x["href"]) == url for x in pagina.select("a[href]")
        )
    ):
        raise ValueError("Identificação de loja divergente")
    return chave


def identificar(texto, loja=""):
    """Distinguir declaração sobre o veículo, origem institucional e venda."""
    anteriores = set()
    marca_friobom = False
    original = False
    anuncio = normalizar(texto or "")
    frota = baixa = empresa = conflito = False
    for frase in re.split(r"[\n\r.;!?|•]+", texto or ""):
        t = normalizar(frase)
        if NEGAR.search(t):
            continue
        for trecho in re.finditer(
            r"\b(?:(?:renovacao|desmobilizacao|venda) (?:de|da)|ex) frota (?:da |do )?(?:empresa )?",
            t,
        ):
            referencia = t[trecho.end() :]
            if (
                friobom.MARCA.match(referencia)
                or friobom.DISTRIBUIDORA.match(referencia)
                or friobom.TRANSPORTADORA.match(referencia)
            ):
                marca_friobom = True
        for m in ANTERIOR.finditer(t):
            dono = t[m.end() :]
            if friobom.DISTRIBUIDORA.match(dono):
                anteriores.add("friobom")
            elif friobom.MARCA.match(dono) or friobom.TRANSPORTADORA.match(dono):
                marca_friobom = True
            for chave, ref in FONTES.items():
                if re.match(re.escape(normalizar(ref.nome)) + r"\b", t[m.end() :]):
                    anteriores.add(chave)
        if loja:
            compra = r"\b(?:adquirido|comprado) (?:0|zero) km pel[ao] " + re.escape(
                normalizar(FONTES[loja].nome)
            )
            # Algumas fichas põem “único dono” na linha seguinte à compra.
            if re.search(compra + r"\b", t) and re.search(
                compra + r" unico dono\b", anuncio
            ):
                original = True
        empresa |= bool(EMPRESA.search(t))
        frota |= bool(FROTA.search(t))
        if m := BAIXA.search(t):
            baixa = True
            # Uma renovação nomeada incompatível com a loja exige revisão.
            for chave, ref in FONTES.items():
                if chave != loja and re.match(
                    r" (?:da |do )?" + re.escape(normalizar(ref.nome)) + r"\b",
                    t[m.end() :],
                ):
                    conflito = True
    if (
        len(anteriores) > 1
        or conflito
        or (anteriores and (frota or baixa) and loja and loja not in anteriores)
    ):
        return Vinculo("conflito")
    if original and anteriores:
        return Vinculo("conflito")
    if original:
        return Vinculo(
            "original", loja, "Compra zero km e único dono declarados", int(baixa)
        )
    if anteriores:
        return Vinculo(
            "anterior",
            anteriores.pop(),
            "Antigo proprietário citado na ficha",
            int(baixa),
        )
    if marca_friobom:
        return Vinculo(
            "frota_sem_nome",
            evidencia="Friobom citada, empresa a conferir",
            desmobilizacao=int(baixa),
        )
    if frota or baixa:
        motivo = "Renovação ou saída de frota" if baixa else "Frota própria declarada"
        return Vinculo("frota" if loja else "frota_sem_nome", loja, motivo, int(baixa))
    if empresa:
        return Vinculo("empresa_sem_nome", evidencia="Empresa citada sem identificação")
    if loja:
        return Vinculo("canal", loja, "Canal de venda")
    return Vinculo("sem_vinculo")


def analisar(r, pagina, texto):
    return identificar(texto, canal(r, pagina))
