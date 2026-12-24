"""Validação incremental de modelos de usados fora do Top 20 de novos."""

import argparse
import os
import re
from contextlib import closing
from datetime import datetime
from time import monotonic

from bs4 import BeautifulSoup

from . import frotistas, historico
from .estoques import sessao
from .marketplaces import texto
from .normalizacao import tracao
from .ranking import EXPANSAO

AXOR = "M.BENZ/AXOR 3344S"
SEM_SUFIXO = "M.BENZ/AXOR 3344"
METEOR = "VW TRUCK E BUS/METEOR 29.520"
CONSTELLATION = "VW TRUCK E BUS/25.420"
MODELOS = {AXOR: "Axor 3344 S", CONSTELLATION: "VW 25.420", METEOR: "VW Meteor 29.520"}
MODELOS.update(
    {
        m: m.replace("VW TRUCK E BUS/", "VW ")
        .replace("M.BENZ/", "MB ")
        .replace("/", " ")
        for m in EXPANSAO
    }
)
ROTAS = {
    "unidas": r"https://seminovospesados\.unidas\.com\.br/pesados/[a-z0-9-]+",
    "vamos": r"https://vamos\.com\.br/seminovo/[a-z0-9-]+-\d+",
}
COLUNAS = "dia,fonte,codigo,verificado_em,modelo,tracao,resultado,erro"


def identificar(marca, descricao):
    fabricante = marca.upper().replace("-", " ")
    s = descricao.upper()
    if fabricante == "MERCEDES BENZ":
        versoes = set(re.findall(r"\bAXOR[ -]*(\d{4})[ -]*([A-Z]?)\b", s))
        if versoes == {("3344", "S")}:
            return AXOR
        if versoes == {("3344", "")}:
            return SEM_SUFIXO
    elif fabricante == "VOLKSWAGEN":
        codigos = set(re.findall(r"(?<!\d)(\d{2})[. -]?(\d{3})(?!\d)", s))
        if codigos == {("25", "420")} and "METEOR" not in s:
            return CONSTELLATION
        if codigos == {("29", "520")} and re.search(r"\bMETEOR\b", s):
            return METEOR
    return None


def pendentes(db, dia, marcador="?"):
    consulta = db.execute(
        f"""
       SELECT e.*,coalesce(a.tentativas,0) AS tentativas
       FROM estoque_frotistas e
       LEFT JOIN (SELECT dia,fonte,codigo,count(*) AS tentativas,
                    count(*) FILTER (WHERE erro IS NULL) AS feitas
                  FROM fichas_complementares WHERE dia={marcador}
                  GROUP BY dia,fonte,codigo) a USING(dia,fonte,codigo)
       WHERE e.dia={marcador} AND e.modelo IS NULL AND coalesce(a.feitas,0)=0
         AND e.categoria IN ('Cavalo mecânico','Caminhão')
       ORDER BY e.fonte,e.codigo""",
        (dia, dia),
    )
    campos = [x[0] for x in consulta.description]
    itens = []
    for linha in consulta:
        r = dict(zip(campos, linha, strict=True))
        alvo = identificar(r["marca"], r["titulo"] + " " + r["versao"])
        if alvo:
            r["alvo"] = alvo
            itens.append(r)
    ordem = [AXOR, SEM_SUFIXO, CONSTELLATION, METEOR]
    return sorted(itens, key=lambda r: (r["tentativas"], ordem.index(r["alvo"])))


def validar(r, ler):
    """Não inferir eixos ou sufixos pelo catálogo, URL ou preço."""
    fonte = r["fonte"]
    if not re.fullmatch(ROTAS[fonte], r["url"]):
        raise ValueError("Endereço de ficha inesperado")
    x = BeautifulSoup(ler(r["url"]), "html.parser")
    detalhe = dict(r)
    if fonte == "vamos":
        ok = frotistas.ficha_vamos(detalhe, x)
        descricao = texto(x, "h1.edt-title") + " " + texto(x, ".edt-sub")
    else:
        ok = frotistas.ficha_unidas(detalhe, x)
        descricao = texto(x, "h1")
    if not ok or not r["ano_modelo"] or identificar(r["marca"], descricao) != r["alvo"]:
        return "ficha_divergente", ""
    eixos = tracao(descricao, piloto=False)
    if (r["tracao"] and eixos != r["tracao"]) or eixos != detalhe["tracao"]:
        return "tracao_divergente", ""
    if r["alvo"] == SEM_SUFIXO:
        return "sem_sufixo", eixos
    if r["alvo"] == AXOR and eixos != "6x4":
        return "tracao_divergente", eixos
    return "confirmado", eixos


def inserir(marcador):
    valores = ",".join([marcador] * len(COLUNAS.split(",")))
    return f"INSERT INTO fichas_complementares ({COLUNAS}) VALUES ({valores}) ON CONFLICT DO NOTHING"


def coletar(itens, gravar, ler=None, janela=None):
    """Uma requisição por vez. Persistir lotes antes do limite da função."""
    inicio = monotonic()
    ler = ler or sessao()
    lote = []
    bloqueadas = set()
    feitos = erros = 0
    for r in itens:
        if janela is not None and monotonic() - inicio >= janela:
            break
        if r["fonte"] in bloqueadas:
            continue
        erro = None
        try:
            resultado, eixos = validar(r, ler)
        except Exception as exc:  # noqa: BLE001 — persistir apenas a classe do erro
            resultado, eixos, erro = "erro", "", type(exc).__name__
            erros += 1
            if isinstance(exc, PermissionError) or getattr(exc, "code", None) in (
                403,
                429,
            ):
                bloqueadas.add(r["fonte"])
        else:
            feitos += 1
        lote.append(
            (
                r["dia"],
                r["fonte"],
                r["codigo"],
                datetime.now(historico.FUSO).isoformat(),
                r["alvo"],
                eixos,
                resultado,
                erro,
            )
        )
        if len(lote) >= 10:
            gravar(lote)
            lote = []
    if lote:
        gravar(lote)
    return {
        "fichas": feitos,
        "pendentes": len(itens) - feitos,
        "estado": "erro"
        if erros
        else "pendente"
        if feitos < len(itens)
        else "concluida",
    }


def local(db, dia, ler=None):
    def gravar(lote):
        with db:
            db.executemany(inserir("?"), lote)

    return coletar(pendentes(db, dia), gravar, ler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, coletar_complementares

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = coletar_complementares(dia, janela=None)
    else:
        with closing(historico.conectar()) as db:
            resultado = local(db, dia)
            historico.exportar(db)
    print(resultado)
    if resultado["estado"] != "concluida":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
