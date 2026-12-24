"""Variação municipal por versão antes e depois da entrega de novembro de 2025."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import frota, renavam, rntrc
from .serie_friobom import CIDADES

INICIO = "2025-09"
FIM = "2026-01"
PASTA = rntrc.PASTA / "saidas_friobom"
# Grafias de caminhões fora do catálogo de preços. Não incluir ônibus EOD/ORE.
ADICIONAIS = (
    "8.150E DELIVERY",
    "8.160 DRC 4X2",
    "13.180 EURO3 WORKER",
    "13.180 CNM",
    "15.180 EURO3 WORKER",
    "15.190 CRM 4X2",
    "15.190 CRM 4X2 4P",
    "17.190 CRM 4X2",
    "17.190 CRM 4X2 ROB",
    "17.190 CRM 4X2 4P",
    "17.190 WORKER",
    "24.250 CNC 6X2",
    "24.260 CRM 6X2",
    "24.280 CRM 6X2",
    "24.280 CRM 6X2 4P",
    "25.460 CTM 6X2",
    "30.280 CRM 8X2",
    "30.330 CRC 8X2",
    "31.280 CRM 6X4",
    "31.330 CRC 6X4",
)


def catalogo():
    registros = {k: m for k, (m, _) in renavam.catalogo().items()}
    for r in ADICIONAIS:
        codigo = r.split()[0].removesuffix("E")
        registros[("VW/" + r).encode()] = "VW TRUCK E BUS/" + codigo
    return registros


def maranhao(entrada):
    """Seleciona linhas inteiras em blocos, preservando o cabeçalho nacional."""
    yield entrada.readline()
    prefixos = tuple(f"MARANHAO;{c};".encode() for c in CIDADES)
    while bloco := entrada.read(2**20):
        if not bloco.endswith(b"\n"):
            bloco += entrada.readline()
        if b"MARANHAO;" in bloco:
            yield from (s for s in bloco.splitlines() if s.startswith(prefixos))


def extrair(arquivo, sha, registros):
    with arquivo.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("ZIP do RENAVAM divergente")
    with ZipFile(arquivo) as z:
        (info,) = z.infolist()
        if info.file_size > 2_500_000_000:
            raise ValueError("Edição acima do limite")
        with z.open(info) as entrada:
            dados = frota.contar(
                maranhao(entrada),
                {k: (k.decode(), m) for k, m in registros.items()},
                por_ano=True,
                por_municipio=True,
            )
    linhas = [
        (cidade, registro, int(ano), n)
        for (registro, _, _, ano, cidade), n in dados.items()
        if ano.isdigit() and 1900 <= int(ano) < 2025
    ]
    if {r[0] for r in linhas} != set(CIDADES):
        raise ValueError("Recorte municipal incompleto")
    return linhas


def mensal(mes, registros, pasta=PASTA):
    meta = json.loads((renavam.PASTA / "mensal" / mes / "origem.json").read_text())
    if meta["mes"] != mes or not meta["fonte"].startswith(renavam.BASE):
        raise ValueError("Origem do RENAVAM divergente")
    versao = hashlib.sha256(b"\n".join(sorted(registros))).hexdigest()[:12]
    cache = pasta / f"{mes}-{versao}-{meta['sha256']}.json"
    if cache.exists():
        linhas = json.loads(cache.read_text())
    else:
        with TemporaryDirectory() as tmp:
            arquivo = renavam.CACHE / "zips" / (mes + ".zip")
            if not arquivo.is_file():
                arquivo = renavam.baixar(meta["fonte"], Path(tmp))
            linhas = extrair(arquivo, meta["sha256"], registros)
        rntrc.gravar(cache, json.dumps(linhas))
    return Counter({(c, r, a): n for c, r, a, n in linhas})


def comparar(serie, registros):
    """Uma linha por queda líquida. Conservar a evolução da mesma versão nas outras cidades."""
    meses = list(serie)
    if (
        meses != [m for m in renavam.sequencia(max(meses)) if m >= INICIO]
        or FIM not in serie
    ):
        raise ValueError("Série incompleta")
    perdas = serie[INICIO] - serie[FIM]
    for cidade, registro, ano in sorted(
        perdas, key=lambda k: (k[0], -perdas[k], k[1:])
    ):
        chave = cidade, registro, ano
        yield {
            "municipio": cidade,
            "modelo": registros[registro.encode()],
            "registro": registro,
            "fabricacao": ano,
            "saldo_jan26_menos_set25": -perdas[chave],
            **{mes: serie[mes][chave] for mes in meses},
            **{
                f"saldo_{c.lower().replace(' ', '_')}": serie[FIM][c, registro, ano]
                - serie[INICIO][c, registro, ano]
                for c in CIDADES
            },
        }


def atualizar():
    edicoes = sorted((renavam.PASTA / "mensal").glob("????-??/origem.json"))
    if not edicoes or edicoes[-1].parent.name < FIM:
        raise ValueError("Faltam edições do RENAVAM")
    registros = catalogo()
    serie = {
        m: mensal(m, registros)
        for m in renavam.sequencia(edicoes[-1].parent.name)
        if m >= INICIO
    }
    linhas = list(comparar(serie, registros))
    rntrc.salvar_csv(PASTA / "variacoes.csv", linhas)
    return linhas
