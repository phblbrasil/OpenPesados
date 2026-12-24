"""Classificação conservadora por menção explícita no evento ou no próprio lote."""

import re

from .uso import normalizar

REGRAS = (
    ("renovacao_frota", r"renovacao (?:de |da )?frota", "renovação de frota"),
    ("desmobilizacao", r"desmobilizacao (?:de |da )?frota", "desmobilização de frota"),
    (
        "retomada_financeira",
        r"(?:recuperad[oa]s?|retomad[oa]s?) de financiamento",
        "recuperação de financiamento",
    ),
    ("apreensao", r"veiculos? apreendidos?", "veículos apreendidos"),
    (
        "sinistro",
        r"sinistrad[oa]|(?:pequena|media|grande) monta",
        "sinistro ou monta declarada",
    ),
    ("alienacao_judicial", r"(?:leilao|alienacao) judicial", "leilão judicial"),
)


def classificar(s, campo):
    if not s:
        return None
    t = normalizar(s)
    if re.search(
        r"\b(?:nao|sem|exceto) (?:e |foi |ser |de |registro de )?(?:sinistr|monta|apreend|retom|recuperad)",
        t,
    ):
        return None
    achados = [
        (origem, campo + " · " + evidencia)
        for origem, regra, evidencia in REGRAS
        if re.search(r"\b(?:" + regra + r")\b", t)
    ]
    return achados[0] if len(achados) == 1 else None


def aplicar(db, lote, prova):
    if prova:
        db.execute(
            """UPDATE leilao_lotes SET origem=%s,evidencia_origem=%s
             WHERE (fonte,evento,codigo)=(%s,%s,%s)""",
            (*prova, lote.fonte, lote.evento, lote.codigo),
        )
