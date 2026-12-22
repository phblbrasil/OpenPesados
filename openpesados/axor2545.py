"""Grafias comerciais do Axor 2545 S. Busca ampla, identificação pela ficha."""

import re

from .uso import normalizar

MODELO = "M.BENZ/AXOR 2545S"
CODIGO = re.compile(r"\b2545s?\b")
OUTRO = re.compile(
    r"\b(?:actros|atego|accelo|atron|ls|l s|2545ls|axor (?!2545)\d{4}\w*|"
    r"25(?!45)\d\d(?:ls|s)?|3344s?|6x2r|volvo|scania|iveco|daf|volkswagen)\b"
)


def grafia(titulo):
    s = normalizar(titulo.replace("×", "x").replace("_", " "))
    s = re.sub(
        r"\b(?:m benz|m b|mb|mercedes(?: benz)?)(?=axor|25)", "mercedes benz ", s
    )
    s = re.sub(r"\baxor(?=25)", "axor ", s)
    s = re.sub(r"\b25 ?45 ?s(?=\b|6 ?x)", "2545s ", s)
    s = re.sub(r"\b25 ?45(?=\b|6 ?x)", "2545 ", s)
    s = re.sub(r"\b([468]) *x *([246])(?: *t)?\b", r"\1x\2 ", s)
    return " ".join(s.split())


def candidato(titulo):
    s = grafia(titulo)
    return bool(CODIGO.search(s) and not OUTRO.search(s))


def confirmar(titulo, *, exigir_tracao=True):
    s = grafia(titulo)
    eixos = set(re.findall(r"\b[468]x[246]\b", s))
    return bool(
        re.search(r"\baxor\b", s)
        and re.search(r"\b2545s\b", s)
        and not OUTRO.search(s)
        and (eixos == {"6x2"} or (not exigir_tracao and not eixos))
    )


def com_marca(titulo):
    s = grafia(titulo)
    return bool(
        re.match(
            r"^(?:caminhao |cavalo (?:mecanico )?)?(?:m b|m benz|mb|mercedes(?: benz)?)\b",
            s,
        )
        and confirmar(s, exigir_tracao=False)
    )
