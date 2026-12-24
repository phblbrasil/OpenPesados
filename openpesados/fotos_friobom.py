"""Monitor local. Mantém atributos e hashes, nunca cópias das fotos."""

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, build_opener

from bs4 import BeautifulSoup

from . import fontes, ofertas_uf, rntrc
from . import refrigerados as frio
from . import visual_friobom as visao
from .descricoes import ler_ficha
from .fontes_axor import texto
from .historico import FUSO
from .redes import conferir
from .saidas_friobom import PASTA

TRUCADAO = "https://www.trucadao.com.br/caminhao/volkswagen"
ROTA = r"/caminhao/volkswagen/[a-z]{2}/[a-z0-9-]+/\d+"
FOTOS = {
    "maquinalista": r"https://www\.maquinalista\.com/_next/image/\?url=https%3A%2F%2Fstorage\.maquinalista\.com%2Fmachinery-images%2F(?:original%2Fv[0-9]+%2Fml%2F)?[a-zA-Z0-9_-]+\.(?:jpg|jpeg|png|webp)&w=\d+&q=\d+",
    "trucadao": r"https://d2o450bmsmjkde\.cloudfront\.net/system/imagens_anuncios/imagems/\d+/\d+/\d+/large/[a-f0-9]+\.(?:jpg|jpeg|png|webp)",
    "olx": r"https://img\.olx\.com\.br/images/\d+/\d+\.(?:jpg|webp)",
    "vanlex": r"https://d36qmzp7jiean8\.cloudfront\.net/cliente_000683/veiculos/\d+_[a-zA-Z0-9_-]+\.webp",
    "mercadolivre": r"https://http2\.mlstatic\.com/[a-zA-Z0-9_-]+\.(?:webp|jpg)",
}
CHAVES = ("fonte", "url", "modelo", "ano_evidencia")
CAMPOS = (
    *CHAVES,
    "sha256",
    "metodo",
    *visao.OPCOES,
    "friobom_ocr",
    "marca_ocr",
    "marca_visual",
    "coincidencias_accelo",
    "coincidencias_vw",
    "refrigerador_vw",
    "cabine_entrega_vw",
    "triagem",
)
ERROS = (
    *frio.ERROS,
    IndexError,
    StopIteration,
    ImportError,
    SyntaxError,
    RuntimeError,
)
LIMITE = 6000000


def baixar(fonte, url):
    conferir(re.fullmatch(FOTOS[fonte], url))
    fontes.verificar_acesso(url)
    req = Request(url, headers={"User-Agent": fontes.AGENTE})
    with build_opener(visao.SemRedirecionar()).open(req, timeout=20) as resp:
        conferir(
            resp.status == 200
            and resp.url == url
            and resp.headers.get_content_type()
            in ("image/jpeg", "image/png", "image/webp")
        )
        dados = resp.read(LIMITE + 1)
        conferir(0 < len(dados) <= LIMITE)
        return dados


def ler_csv(arquivo):
    if not arquivo.exists():
        return []
    with arquivo.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def veiculos(pasta, dia):
    for r in ler_csv(pasta / "fila_visual.csv"):
        if r["dia"] == dia:
            yield r
    for r in ler_csv(pasta / "refrigerados.csv"):
        if r["ultima_observacao"] == dia and r["ano_evidencia"] != "outro_ano":
            yield r


def trucadao(abrir):
    p = abrir(TRUCADAO)
    cards = p.select('a[href^="/caminhao/volkswagen/"]')
    conferir(cards)
    for a in cards:
        m = frio.versao(texto(a))
        ano = frio.PAR.search(texto(a))
        if (
            m
            and ano
            and ano[1] in ("21", "2021")
            and ano[2] in ("21", "22", "2021", "2022")
            and re.fullmatch(ROTA, a["href"])
        ):
            yield {
                "fonte": "trucadao",
                "url": urljoin(TRUCADAO, a["href"]),
                "modelo": m,
                "ano_evidencia": "fabricacao_declarada",
            }


def imagens(r, abrir):
    fonte, url = r["fonte"], r["url"]
    if fonte == "maquinalista":
        return [r["foto"]] if r["foto"] else []
    if fonte == "trucadao":
        conferir(re.fullmatch("https://www\\.trucadao\\.com\\.br" + ROTA, url))
        p = abrir(url)
        conferir(
            frio.versao(texto(p.h1)) == r["modelo"]
            and p.find("link", rel="canonical", href=url)
        )
        return [
            t["src"] for t in p.select('img[src*="/imagens_anuncios/"][src*="/large/"]')
        ]
    if fonte == "vanlex":
        m = re.fullmatch(
            r"https://www\.vanlexcaminhoes\.com\.br/15/DetalhesVeiculo\.aspx\?veiculo=(\d+)",
            url,
        )
        conferir(m)
        p = abrir(url)
        conferir(frio.versao(texto(p.h1)) == r["modelo"])
        return [t["src"] for t in p.select(f'img[src*="/veiculos/{m[1]}_"]')]
    if fonte in ("olx", "mercadolivre"):
        ofertas_uf.codigo(fonte, url)
        if fonte == "olx":
            fontes.verificar_acesso("https://img.olx.com.br/images/")
        _, obj, _, _ = ofertas_uf.anuncio(fonte, url, abrir(url))
        conferir(frio.versao(obj["name"].split(" Ñ ")[0]) == r["modelo"])
        if fonte == "olx":
            return [a["contentUrl"] for a in obj["image"]]
        return [obj["image"]]
    return []


# Referências conferidas nas fotos indicadas em dados/visual_friobom.csv.
# A imagem da entrega não mostra baús ou refrigeradores identificáveis.
ACCELO = {
    "cabine": "vermelha",
    "cor_bau": "branca",
    "refrigeracao": "frontal",
    "grafismo": "vermelho",
}


# Vídeo institucional, t=13,35 s. Sem atribuir ano, versão ou cor do adesivo sob luz noturna.
CONSTELLATION = {"cabine": "branca", "cor_bau": "branca", "refrigeracao": "frontal"}


def contrastar(d):
    iguais = [k for k, v in ACCELO.items() if d[k] == v]
    vw = [k for k, v in CONSTELLATION.items() if d[k] == v]
    marcas = {d["marca_ocr"], d["marca_visual"]} - {visao.INCERTO}
    refrigerador = "indefinido"
    if d["refrigeracao"] == "frontal" and marcas:
        if len(marcas) > 1:
            refrigerador = "conflito"
        else:
            refrigerador = "coincide" if "thermoking" in marcas else "difere"
    cabine = d["cabine"]
    return {
        "coincidencias_accelo": "|".join(iguais),
        "coincidencias_vw": "|".join(vw),
        "refrigerador_vw": refrigerador,
        "cabine_entrega_vw": "indefinida"
        if cabine == visao.INCERTO
        else ("branca" if cabine == "branca" else "outra"),
    }


def comparar(d):
    # As cabines brancas da entrega e as vermelhas dos Accelo são referências distintas.
    if d["friobom_ocr"] == "revisar":
        return "revisar_texto"
    if contrastar(d)["refrigerador_vw"] == "conflito":
        return "revisar_conflito"
    if d["grafismo"] == "vermelho" and d["cor_bau"] == "branca":
        return "revisar_grafismo"
    if (
        all(d[k] == valor for k, valor in CONSTELLATION.items())
        and contrastar(d)["refrigerador_vw"] == "coincide"
    ):
        return "revisar_configuracao_vw"
    if d["refrigeracao"] == "frontal" and d["cor_bau"] == "branca":
        return "bau_branco_e_frio_frontal"
    if d["refrigeracao"] in ("frontal", "outro_local"):
        return "revisar_equipamento"
    return "inconclusivo"


def inferir(dados, pasta, digest):
    sha = hashlib.sha256(dados).hexdigest()
    conferir(re.fullmatch(r"[a-f0-9]{64}", digest))
    metodo = visao.MODELO + "@" + digest[:12] + "-" + visao.VERSAO
    cache = pasta / "atributos" / f"{digest}-{visao.VERSAO}-{sha}.json"
    if cache.exists():
        d = json.loads(cache.read_text())
    else:
        d = visao.analisar(dados)
        rntrc.gravar(cache, json.dumps(d))
    return dict(sha256=sha, metodo=metodo, **d, **contrastar(d), triagem=comparar(d))


def codigo(exc):
    if isinstance(exc, PermissionError):
        return "acesso_restrito"
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    return type(exc).__name__


def monitorar(dia, pasta=PASTA, ler=ler_ficha, obter=baixar, extras=()):
    def abrir(url):
        return BeautifulSoup(ler(url), "html.parser")

    fila = {r["url"]: r for r in [*veiculos(pasta, dia), *extras]}
    status = []
    try:
        for r in trucadao(abrir):
            fila[r["url"]] = r
    except ERROS as exc:
        status.append({"url": TRUCADAO, "analisadas": 0, "erro": codigo(exc)})
    # Reavaliar os dois anúncios históricos apenas quando solicitados. A rotina acompanha ofertas novas.
    fotos = []
    tentadas = 0
    try:
        digest = visao.instalado()
    except ERROS:
        digest = ""
    for url, r in fila.items():
        n = 0
        erro = ""
        try:
            if r["fonte"] not in FOTOS:
                erro = "fonte_sem_galeria"
            elif not digest:
                erro = "modelo_indisponivel"
            elif tentadas >= 36:
                erro = "limite_diario"
            else:
                links = list(dict.fromkeys(imagens(r, abrir)))
                if not links:
                    erro = "sem_foto"
                for link in links[: min(2, 36 - tentadas)]:
                    tentadas += 1
                    dados = obter(r["fonte"], link)
                    atributos = inferir(dados, pasta, digest)
                    fotos.append({k: r[k] for k in CHAVES} | atributos)
                    n += 1
        except ERROS as exc:
            erro = codigo(exc)
        status.append({"url": url, "analisadas": n, "erro": erro})
    frio.historico(pasta / "visual.csv", CAMPOS, fotos, dia)
    frio.gravar(
        pasta / "fontes_visuais.csv",
        ("dia", "url", "analisadas", "erro"),
        [dict(dia=dia, **s) for s in status],
    )
    return {
        "fotos": len(fotos),
        "anuncios": len({r["url"] for r in fotos}),
        "pendencias": dict(Counter(s["erro"] for s in status if s["erro"])),
    }


if __name__ == "__main__":
    print(monitorar(datetime.now(FUSO).date().isoformat()))
