"""Inventário diário de frotistas. Uma transação por estoque completo."""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import datetime

from . import frotistas, historico
from .estoques import sessao

CHAVE = ("dia", "fonte", "registrado_em")
CAMPOS = (
    "codigo",
    "url",
    "categoria",
    "marca",
    "titulo",
    "versao",
    "uf",
    "ano_fabricacao",
    "ano_modelo",
    "leitura",
    "unidade",
    "exibido_centavos",
    "tracao",
    "tipo_veiculo",
    "carroceria",
    "modelo",
    "segmento",
    "status",
)
TABELAS = {
    "visitas_frotistas": CHAVE + ("paginas", "anuncios", "erro"),
    "estoque_frotistas": CHAVE + CAMPOS,
}


def inserir(tabela, marcador):
    campos = TABELAS[tabela]
    return f"INSERT INTO {tabela} ({','.join(campos)}) VALUES ({','.join([marcador] * len(campos))})"


def registrar(db, dia, fonte, paginas, itens, erro=None, marcador="?"):
    chave = (dia, fonte, datetime.now(historico.FUSO).isoformat())
    criada = db.execute(
        inserir("visitas_frotistas", marcador)
        + " ON CONFLICT DO NOTHING RETURNING fonte",
        (*chave, paginas, len(itens), erro),
    ).fetchone()
    if criada and itens:
        with closing(db.cursor()) as cursor:
            cursor.executemany(
                inserir("estoque_frotistas", marcador),
                [(*chave, *(r[c] for c in CAMPOS)) for r in itens],
            )


def concluidas(db, dia, marcador="?"):
    return {
        r[0]
        for r in db.execute(
            f"SELECT fonte FROM visitas_frotistas WHERE dia={marcador} AND erro IS NULL",
            (dia,),
        )
    }


def coletar(feitas, gravar, consultar=frotistas.coletar):
    resultados = {f: "concluida" for f in feitas}
    with ThreadPoolExecutor(max_workers=2) as pool:
        pendentes = {
            pool.submit(consultar, f, sessao()): f
            for f in frotistas.FONTES
            if f not in feitas
        }
        for tarefa in as_completed(pendentes):
            fonte = pendentes[tarefa]
            try:
                paginas, itens = tarefa.result()
                if not paginas or not itens:
                    raise ValueError("Estoque vazio")
            except Exception as exc:  # noqa: BLE001 — falha isolada sem persistir HTML ou URLs
                gravar(fonte, 0, [], type(exc).__name__)
                resultados[fonte] = "erro"
            else:
                gravar(fonte, paginas, itens)
                resultados[fonte] = len(itens)
    return resultados


def local(db, dia, consultar=frotistas.coletar):
    def gravar(*args):
        with db:
            registrar(db, dia, *args)

    return coletar(concluidas(db, dia), gravar, consultar)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supabase", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    dia = datetime.now(historico.FUSO).date().isoformat()
    if args.supabase:
        from dotenv import load_dotenv

        from .postgres import RAIZ, coletar_frotistas

        load_dotenv(RAIZ / ".env.local", interpolate=False)
        resultado = coletar_frotistas(dia)
    else:
        with closing(historico.conectar()) as db:
            resultado = local(db, dia)
            historico.exportar(db)
    print(resultado)
    if "erro" in resultado.values():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
