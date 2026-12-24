"""Extrai apenas atributos citados na descrição do lote, sem guardar o texto livre."""

import re
from dataclasses import dataclass

from .uso import normalizar

CAVALO = "Cavalo mecânico"
RIGIDO = "Caminhão rígido"


@dataclass(frozen=True)
class Configuracao:
    ano_modelo: int | None
    ano_informado: int | None
    tipo_veiculo: str | None
    tracao: str | None
    carroceria: str | None


def ano_curto(valor, ano_evento):
    ano = 2000 + int(valor)
    return ano if ano <= ano_evento + 1 else ano - 100


def extrair(texto, data, *, abreviado=False):
    t = normalizar(texto)
    limite = data.year + 1 if data else 2100
    ano = informado = None
    if m := re.search(r"\bano (?:de )?modelo (19\d\d|20\d\d)\b", t):
        ano = int(m[1])
    elif m := re.search(r"\b((?:19|20)\d\d)\s*/\s*((?:19|20)\d\d)\b", texto):
        if int(m[2]) - int(m[1]) in (0, 1):
            ano = int(m[2])
    elif abreviado and data and (m := re.search(r"\b(\d\d)/(\d\d)\b", texto)):
        fab, mod = (ano_curto(x, data.year) for x in m.groups())
        if mod - fab in (0, 1):
            ano = mod
    elif m := re.search(r"\bano (19\d\d|20\d\d)\b", t):
        informado = int(m[1])
    if ano and ano > limite:
        ano = None

    eixos = set(re.findall(r"\b[ab]?([468]x[246])[tr]?\b", t))
    tracao = next(iter(eixos)) if len(eixos) == 1 else None
    carroceria = None
    for padrao, nome in [
        ("carroceria aberta cabine suplementar", "Aberta com cabine suplementar"),
        ("carroceria aberta", "Aberta"),
        ("carroceria fechada", "Fechada"),
        ("bau frigorifico", "Baú Frigorífico"),
        ("bau furgao", "Baú Furgão"),
        ("cacamba basculante", "Caçamba Basculante"),
    ]:
        if padrao in t:
            carroceria = nome
            break
    cavalo = bool(
        re.search(r"\b(?:cavalo mecanico|caminhao trator|[ab]?[468]x[246]t)\b", t)
    )
    rigido = bool(carroceria or re.search(r"\b(?:caminhao rigido|[468]x[246]r)\b", t))
    tipo = None if cavalo == rigido else (CAVALO if cavalo else RIGIDO)
    return Configuracao(ano, informado, tipo, tracao, carroceria)


def gravar(db, chave, cfg):
    if cfg is None:
        return
    db.execute(
        """UPDATE leilao_lotes SET
        ano_modelo=coalesce(%s,ano_modelo),ano_informado=coalesce(%s,ano_informado),
        tipo_veiculo=coalesce(%s,tipo_veiculo),tracao=coalesce(%s,tracao),
        carroceria=coalesce(%s,carroceria) WHERE (fonte,evento,codigo)=(%s,%s,%s)""",
        (
            cfg.ano_modelo,
            cfg.ano_informado,
            cfg.tipo_veiculo,
            cfg.tracao,
            cfg.carroceria,
            *chave,
        ),
    )
