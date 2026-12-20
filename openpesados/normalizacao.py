"""Regras compartilhadas para ler as informações declaradas nas ofertas."""

import re


def preco_brl(texto):
    valor = re.fullmatch(r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})", texto)
    if valor and int(valor[1].replace(".", "")) > 0:
        return valor[1].replace(".", "") + "." + valor[2]
    return ""


def tracao(texto, piloto=True):
    opcoes = set(re.findall(r"\b[468]\s*[x×]\s*[246]\b", texto.lower()))
    normalizadas = {re.sub(r"\s", "", t.replace("×", "x")) for t in opcoes}
    if len(normalizadas) == 1:
        valor = normalizadas.pop()
        if valor in {"6x2", "6x4"} or (
            not piloto and valor in {"4x2", "4x4", "6x6", "8x2", "8x4", "8x6"}
        ):
            return valor
    return ""


def modelo_estoque(titulo):
    if re.fullmatch(r"VOLVO FH \d{3}", titulo):
        return titulo.replace(" ", "/", 1)
    if re.fullmatch(r"DAF XF (?:FTT |FTS )?530", titulo):
        return "DAF/XF 530"
    return ""


def revisar_atributos(titulo, eixos, atributos):
    if (" FTT " in titulo and eixos != "6x4") or (" FTS " in titulo and eixos != "6x2"):
        return "tracao_divergente"
    if "GASOLINA" in atributos:
        return "combustivel_divergente"
    return ""
