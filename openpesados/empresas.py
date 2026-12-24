"""Cadastro empresarial de fontes públicas conhecidas. Não consultar pessoas físicas."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from .descricoes import ler_ficha
from .historico import FUSO
from .uso import normalizar

BRASIL = "https://brasilapi.com.br/api/cnpj/v1/"
IBGE = "https://servicodados.ibge.gov.br/api/v2/cnae/subclasses/"


@dataclass(frozen=True)
class Empresa:
    nome: str
    url: str
    trecho: str
    cnpj: str = ""
    razao: str = ""
    site_cadastro: str = ""
    # Somente quando a fonte atribui os ativos anunciados à sua própria frota.
    frota: str = ""


FONTES = {
    "friobom": Empresa(
        "Friobom Distribuidora",
        "https://friobomdistribuidora.com.br/",
        "caminhoes na frota",
    ),
    "botuvera": Empresa(
        "Seminovos Botuverá",
        "https://botuvera.com/seminovos/",
        "na nossa frota voce nao perde tempo veiculos revisados",
    ),
    "vuc": Empresa(
        "VUC Locadora",
        "https://www.vuclocadora.com.br/venda-de-seminovos.html",
        "nossa frota de locacao ao comprar um seminovo da vuc locadora",
    ),
    "unidas": Empresa(
        "Unidas",
        "https://seminovospesados.unidas.com.br/faq/o-que-e-a-unidas-seminovos-pesados",
        "unidas seminovos pesados",
        "75609123000123",
        "Unidas Locações e Serviços S/A",
        "https://ri.unidas.com.br/dados-cadastrais/",
        "os ativos vem da nossa propria operacao",
    ),
    "vamos": Empresa(
        "Vamos",
        "https://vamos.com.br/seminovos-vamos",
        "vamos locacao de caminhoes maquinas e equipamentos",
        "23373000000132",
        "Vamos Locação de Caminhões, Máquinas e Equipamentos S.A.",
    ),
    "salvador": Empresa(
        "Grupo Salvador",
        "https://salvadorseminovos.com.br/sobre-nos/",
        "salvador seminovos integra o grupo salvador",
        "50899090000172",
        "Salvador Seminovos Ltda",
        frota="os equipamentos anunciados sao ativos de frota propria do grupo",
    ),
    "viadupla": Empresa(
        "Via Dupla Transportes",
        "https://seminovos.viadupla.com/sobre",
        "via dupla transportes e uma transportadora",
        "78141694000174",
        "Via Dupla Transportes Rodoviários Ltda",
        "https://viadupla.com/",
        "os seminovos disponiveis sao veiculos da frota propria",
    ),
    "lenarge": Empresa(
        "Lenarge Transportes e Serviços",
        "https://renova.lenarge.com.br/",
        "a renova lenarge faz parte",
        frota="nossos veiculos fazem parte da frota da lenarge transportes e servicos",
    ),
    "klog": Empresa(
        "Kothe",
        "https://klogcaminhoes.com.br/vender/",
        "pertencente ao grupo kothe",
        frota="vender somente veiculos utilizados nas operacoes da kothe",
    ),
    "transmaria": Empresa(
        "Transmaria Transportes",
        "https://transmaria.com.br/seminovos-list/",
        "transmaria transportes",
        frota="a transmaria esta em constante renovacao da frota por isso nesta aba voce encontra nossos seminovos",
    ),
    "axon": Empresa(
        "Axon Logística",
        "https://www.axon.log.br/pt",
        "axon logistica",
        "03357962000190",
        "Axon Logística S/A",
    ),
    "rodoeverton": Empresa(
        "Rodoeverton Transportes",
        "https://rodoeverton.com.br/politica-de-privacidade/",
        "everton transportes e suas unidades",
        "85142446000103",
        "Rodoeverton Transportes Ltda",
    ),
    "g10": Empresa(
        "G10 Seminovos",
        "https://cordiolli.com/seminovos/",
        "conheca o site da g10 seminovos",
    ),
    "gabardo": Empresa(
        "Transportes Gabardo",
        "https://gabardo.com/veiculos",
        "transportes gabardo",
        "92644483000185",
        "Transportes Gabardo Ltda",
    ),
    "rodolatina": Empresa(
        "Rodolatina",
        "https://rodolatinaseminovos.com.br/consignado/",
        "voce deixa o caminhao na nossa loja",
    ),
    "jaloto": Empresa(
        "Jaloto Transportes",
        "https://jaloto.com.br/servicos-e-frota",
        "jaloto transportes atua no transporte rodoviario de cargas",
    ),
    "dgranel": Empresa(
        "D'Granel Seminovos",
        "https://dgranelseminovos.com.br/",
        "d granel seminovos",
    ),
    "cearalog": Empresa(
        "Cearalog",
        "https://www.maquinasdeconstrucao.com.br/fortaleza/ce/loja/cearalog/veiculo/21230",
        "cearalog",
    ),
}
SEGMENTOS = {
    "4930202": "Transporte rodoviário de carga",
    "4930203": "Transporte de produtos perigosos",
    "7711000": "Locação de veículos",
    "4511102": "Comércio de veículos usados",
}


def conferir(ok):
    if not ok:
        raise ValueError("Referência corporativa divergente")


def cadastro(empresa, ler):
    """Só o CNPJ empresarial predefinido é enviado. Descartar os demais campos."""
    info = json.loads(ler(BRASIL + empresa.cnpj))
    conferir(
        info["cnpj"] == empresa.cnpj
        and normalizar(info["razao_social"]) == normalizar(empresa.razao)
        and info["descricao_situacao_cadastral"] == "ATIVA"
    )
    cnae = str(info["cnae_fiscal"])
    conferir(re.fullmatch(r"\d{7}", cnae))
    item = json.loads(ler(IBGE + cnae))
    conferir(
        item["id"] == cnae
        and normalizar(item["descricao"]) == normalizar(info["cnae_fiscal_descricao"])
    )
    return cnae, item["descricao"], SEGMENTOS.get(cnae, item["descricao"])


def consultar(chave, dia, ler=ler_ficha):
    empresa = FONTES[chave]
    estado = "institucional"
    cnpj = cnae = atividade = segmento = ""
    frota = 0
    try:
        site = BeautifulSoup(ler(empresa.url), "html.parser").get_text(" ", strip=True)
        texto = normalizar(site)
        conferir(empresa.trecho in texto)
        if empresa.frota:
            conferir(empresa.frota in texto)
            frota = 1
        if empresa.cnpj:
            if empresa.site_cadastro:
                site = BeautifulSoup(
                    ler(empresa.site_cadastro), "html.parser"
                ).get_text(" ", strip=True)
            numeros = re.findall(
                r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)", site
            )
            conferir(empresa.cnpj in {re.sub(r"\D", "", s) for s in numeros})
            cnae, atividade, segmento = cadastro(empresa, ler)
            cnpj = empresa.cnpj
            estado = "validado"
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        estado = "divergente"
    except HTTPError as e:
        estado = "restrita" if e.code in (401, 403, 429) else "erro"
    except PermissionError:
        estado = "restrita"
    except (OSError, HTTPException):
        estado = "erro"
    return (
        dia,
        chave,
        datetime.now(FUSO).isoformat(),
        empresa.nome,
        estado,
        cnpj,
        cnae,
        atividade,
        segmento,
        empresa.url,
        empresa.site_cadastro,
        frota,
    )


def atualizar(dia, chaves, ler=ler_ficha, janela=float("inf")):
    # Consultas em série. Uma chamada por subclasse distinta. Uma negativa
    # de acesso interrompe as consultas ao domínio durante esta rodada.
    from urllib.parse import urlsplit

    class FimDaJanela(Exception):
        pass

    limite = monotonic() + janela
    bloqueios = set()
    subclasses = {}

    def buscar(url):
        if monotonic() >= limite:
            raise FimDaJanela
        dominio = urlsplit(url).netloc
        if dominio in bloqueios:
            raise PermissionError
        if url in subclasses:
            return subclasses[url]
        try:
            resposta = ler(url)
        except (PermissionError, HTTPError) as e:
            if isinstance(e, PermissionError) or e.code in (401, 403, 429):
                bloqueios.add(dominio)
            raise
        if url.startswith(IBGE):
            subclasses[url] = resposta
        return resposta

    linhas = []
    for chave in chaves:
        try:
            linhas.append(consultar(chave, dia, buscar))
        except FimDaJanela:
            break
    return linhas
