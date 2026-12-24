"""Acesso transacional ao schema privado do Supabase e cópia local do histórico."""

import argparse
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing, contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

from . import (
    aplicacoes,
    axor,
    complementares,
    frotistas,
    historico,
    inventario,
    localizacao,
    regional,
    top20,
)
from .anuncios import FONTES
from .estoques import coletar_fonte
from .publicacoes import CAMPOS as PUBLICACOES

RAIZ = Path(__file__).resolve().parents[1]
MIGRACAO = RAIZ / "supabase/migrations/20261220000100_historico.sql"
MIGRACAO_FROTISTAS = MIGRACAO.with_name("20261221000100_frotistas.sql")
MIGRACAO_COMPLEMENTARES = MIGRACAO.with_name("20261221000200_complementares.sql")
MIGRACAO_LOCALIZACAO = MIGRACAO.with_name("20261221000500_localizacao.sql")
MIGRACAO_REGIONAL = MIGRACAO.with_name("20261221000400_regional.sql")
MIGRACAO_CARAJAS = MIGRACAO.with_name("20261222000100_carajas.sql")
MIGRACAO_APLICACOES = MIGRACAO.with_name("20261222000200_aplicacoes.sql")
MIGRACAO_VINCULOS = MIGRACAO.with_name("20261222000300_vinculos.sql")
MIGRACAO_SETORES = MIGRACAO.with_name("20261222000400_setores.sql")
MIGRACAO_SCANIA = MIGRACAO.with_name("20261222000500_scania_regionais.sql")
MIGRACAO_DIRETA = MIGRACAO.with_name("20261222000600_triagem_direta.sql")
MIGRACAO_MONITOR = MIGRACAO.with_name("20261222000700_monitor_frotas.sql")
MIGRACAO_RENAVAM = MIGRACAO.with_name("20261222000800_renavam.sql")
MIGRACAO_GEOGRAFIA = MIGRACAO.with_name("20261222000900_renavam_ibge.sql")
MIGRACAO_AXOR = MIGRACAO.with_name("20261221000300_axor.sql")
MIGRACAO_TOP20 = MIGRACAO.with_name("20261220000300_top20.sql")
MIGRACAO_PUBLICACOES = MIGRACAO.with_name("20261220000200_publicacoes.sql")
COLETAS = "id, dia, fonte, origem, registrado_em, paginas, erro"
OBS = (
    "coleta_id, codigo, modelo, tracao, ano_informado, tipo_ano, km, url, "
    "status, exibido_centavos, preco_centavos"
)
INSERIR = f"INSERT INTO observacoes ({OBS}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"


@contextmanager
def transacao(admin=False):
    chave = "POSTGRES_URL_NON_POOLING" if admin else "POSTGRES_URL"
    # O pooler aceita apenas opções do libpq. Descartar parâmetros de integração.
    with psycopg.connect(
        os.environ[chave].split("?", 1)[0],
        sslmode="verify-full",
        sslrootcert=str(Path(__file__).with_name("supabase-ca.crt")),
        connect_timeout=12,
        prepare_threshold=None,
    ) as db:
        if not admin:
            db.execute("SET LOCAL ROLE openpesados_app")
        db.execute("SET LOCAL search_path = mercado29, openpesados, pg_catalog")
        db.execute("SET LOCAL TIME ZONE 'America/Sao_Paulo'")
        yield db


def normalizar(valor):
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def registros(cursor):
    return [tuple(map(normalizar, linha)) for linha in cursor]


def conferir(local, remoto):
    """Comparar as tabelas e todas as visões, preservando inclusive os nulos."""
    for nome in ("observacoes", *historico.VISOES):
        consulta = f"SELECT * FROM {nome}"
        a = local.execute(consulta).fetchall()
        b = registros(remoto.execute(consulta))
        if sorted(a, key=repr) != sorted(b, key=repr):
            raise ValueError(f"Divergência entre SQLite e Supabase em {nome}")
        print(f"{nome} — {len(b)}")


def migrar_iprf(remoto):
    if not remoto.execute("SELECT to_regclass('openpesados.iprf_mensal')").fetchone()[
        0
    ]:
        remoto.execute(
            MIGRACAO.with_name("20261222001200_iprf.sql").read_text(encoding="utf-8")
        )

    if not remoto.execute("SELECT to_regclass('openpesados.iprf_setores')").fetchone()[
        0
    ]:
        remoto.execute(
            MIGRACAO.with_name("20261222001300_iprf_setores.sql").read_text(
                encoding="utf-8"
            )
        )

    if not remoto.execute(
        "SELECT to_regclass('openpesados.validacao_iprf')"
    ).fetchone()[0]:
        remoto.execute(
            MIGRACAO.with_name("20261222001400_validacao_iprf.sql").read_text(
                encoding="utf-8"
            )
        )

    if not remoto.execute(
        "SELECT to_regclass('openpesados.treino_iprf_v2')"
    ).fetchone()[0]:
        remoto.execute(
            MIGRACAO.with_name("20261223001500_iprf_v2.sql").read_text(encoding="utf-8")
        )

    if not remoto.execute(
        "SELECT to_regclass('openpesados.taxas_renovacao')"
    ).fetchone()[0]:
        remoto.execute(
            MIGRACAO.with_name("20261223001600_taxas_renovacao.sql").read_text(
                encoding="utf-8"
            )
        )

    if not remoto.execute(
        "SELECT to_regclass('openpesados.treino_iprf_v3')"
    ).fetchone()[0]:
        remoto.execute(
            MIGRACAO.with_name("20261223001700_iprf_v3.sql").read_text(encoding="utf-8")
        )


def migrar_renavam(remoto):
    if not remoto.execute(
        "SELECT to_regclass('openpesados.renavam_edicoes')"
    ).fetchone()[0]:
        remoto.execute(MIGRACAO_RENAVAM.read_text(encoding="utf-8"))
    if not remoto.execute(
        "SELECT to_regclass('openpesados.renavam_geografia')"
    ).fetchone()[0]:
        from .serie_renavam import geografia

        remoto.execute(MIGRACAO_GEOGRAFIA.read_text(encoding="utf-8"))
        with (
            remoto.cursor() as cur,
            cur.copy("COPY renavam_geografia FROM STDIN") as copia,
        ):
            for chave, valor in geografia().items():
                copia.write_row((*chave, *valor))


def migrar(local):
    """Primeira carga atômica. Só cria o schema se ainda não existir."""
    with transacao(admin=True) as remoto:
        if not remoto.execute("SELECT to_regnamespace('openpesados')").fetchone()[0]:
            remoto.execute(MIGRACAO.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    f"INSERT INTO coletas ({COLETAS}) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    local.execute(f"SELECT {COLETAS} FROM coletas"),
                )
                cursor.executemany(
                    INSERIR, local.execute(f"SELECT {OBS} FROM observacoes")
                )
            remoto.execute("""SELECT setval('coletas_id_seq', coalesce(max(id),1),
                              max(id) IS NOT NULL) FROM coletas""")
        if not remoto.execute(
            "SELECT to_regclass('openpesados.publicacoes')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_PUBLICACOES.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    f"INSERT INTO publicacoes ({PUBLICACOES}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    local.execute(f"SELECT {PUBLICACOES} FROM publicacoes"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.buscas_top20')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_TOP20.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                for tabela in top20.TABELAS:
                    cursor.executemany(
                        top20.inserir(tabela, "%s"),
                        local.execute(f"SELECT * FROM {tabela}"),
                    )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.visitas_frotistas')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_FROTISTAS.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                for tabela in inventario.TABELAS:
                    cursor.executemany(
                        inventario.inserir(tabela, "%s"),
                        local.execute(f"SELECT * FROM {tabela}"),
                    )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.fichas_complementares')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_COMPLEMENTARES.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    complementares.inserir("%s"),
                    local.execute("SELECT * FROM fichas_complementares"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.buscas_axor')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_AXOR.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                for tabela in axor.TABELAS:
                    cursor.executemany(
                        axor.inserir(tabela, "%s"),
                        local.execute(f"SELECT * FROM {tabela}"),
                    )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.buscas_regionais')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_REGIONAL.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                for tabela in ("buscas_regionais", "ofertas_regionais"):
                    cursor.executemany(
                        regional.inserir(tabela, "%s"),
                        local.execute(f"SELECT * FROM {tabela}"),
                    )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.verificacoes_uf')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_LOCALIZACAO.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    localizacao.inserir("verificacoes_uf", "%s"),
                    local.execute("SELECT * FROM verificacoes_uf"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.triagem_carajas')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_CARAJAS.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    regional.inserir("triagem_carajas", "%s"),
                    local.execute("SELECT * FROM triagem_carajas"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.aplicacoes')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_APLICACOES.read_text(encoding="utf-8"))
            aplicacoes.gravar(remoto, local.execute("SELECT * FROM aplicacoes"), "%s")
        if not remoto.execute(
            "SELECT to_regclass('openpesados.vinculos_frota')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_VINCULOS.read_text(encoding="utf-8"))
            for tabela in ("perfis_empresas", "vinculos_frota"):
                aplicacoes.gravar(
                    remoto, local.execute(f"SELECT * FROM {tabela}"), "%s", tabela
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.triagem_setorial')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_SETORES.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    regional.inserir("triagem_setorial", "%s"),
                    local.execute("SELECT * FROM triagem_setorial"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.scania_regionais')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_SCANIA.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    regional.inserir("scania_regionais", "%s"),
                    local.execute("SELECT * FROM scania_regionais"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.triagem_direta')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_DIRETA.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    regional.inserir("triagem_direta", "%s"),
                    local.execute("SELECT * FROM triagem_direta"),
                )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.monitor_frotas')"
        ).fetchone()[0]:
            remoto.execute(MIGRACAO_MONITOR.read_text(encoding="utf-8"))
            with remoto.cursor() as cursor:
                cursor.executemany(
                    regional.inserir("monitor_frotas", "%s"),
                    local.execute("SELECT * FROM monitor_frotas"),
                )
        migrar_renavam(remoto)
        migrar_iprf(remoto)
        if not remoto.execute(
            "SELECT to_regclass('openpesados.leilao_lotes')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261224000100_leiloes.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.leilao_arquivos')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261224000200_arquivos_leiloes.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            """SELECT 1 FROM information_schema.columns
               WHERE table_schema='openpesados' AND table_name='leilao_lotes'
               AND column_name='origem'"""
        ).fetchone():
            remoto.execute(
                MIGRACAO.with_name("20261224000300_origens_leiloes.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.leilao_desagio_diario')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261224000400_desagio_leiloes.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.roteiros_municipais')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261222001100_coleta_municipal.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            "SELECT to_regclass('openpesados.lacunas_mercado')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261222001000_lacunas.sql").read_text(
                    encoding="utf-8"
                )
            )
        if not remoto.execute(
            "SELECT to_regclass('mercado29.renavam_edicoes')"
        ).fetchone()[0]:
            remoto.execute(
                MIGRACAO.with_name("20261224000500_mercado29.sql").read_text(
                    encoding="utf-8"
                )
            )
        remoto.execute(
            MIGRACAO.with_name("20261224000600_scania_mercado.sql").read_text(
                encoding="utf-8"
            )
        )
        conferir(local, remoto)


def sincronizar_frotistas(local, remoto):
    """Uma visita gravada é imutável. Trazer só as fichas de visitas novas."""
    consulta = "SELECT * FROM visitas_frotistas"
    visitas = set(registros(remoto.execute(consulta)))
    existentes = set(local.execute(consulta))
    if not existentes <= visitas:
        raise ValueError("Histórico dos frotistas divergente. Cópia preservada.")
    for linha in sorted(visitas - existentes):
        local.execute(inventario.inserir("visitas_frotistas", "?"), linha)
        itens = registros(
            remoto.execute(
                "SELECT * FROM estoque_frotistas WHERE dia=%s AND fonte=%s AND registrado_em=%s",
                linha[:3],
            )
        )
        if len(itens) != linha[4]:
            raise ValueError("Inventário remoto incompleto")
        local.executemany(inventario.inserir("estoque_frotistas", "?"), itens)


def sincronizar(local):
    """Acrescentar as visitas remotas na cópia SQLite, sem sobrescrever linhas."""
    with transacao() as remoto, local:
        remoto.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        iniciais = local.execute(
            f"SELECT {COLETAS} FROM coletas ORDER BY id"
        ).fetchall()
        coletas = registros(
            remoto.execute(f"SELECT {COLETAS} FROM coletas ORDER BY id")
        )
        if iniciais != coletas[: len(iniciais)]:
            raise ValueError("Histórico local divergente. Cópia preservada.")
        consulta = f"SELECT {PUBLICACOES} FROM publicacoes"
        arquivo = set(registros(remoto.execute(consulta)))
        locais = set(local.execute(consulta))
        if not locais <= arquivo:
            raise ValueError("Publicações locais divergentes. Cópia preservada.")
        local.executemany(
            f"INSERT INTO publicacoes ({PUBLICACOES}) VALUES (?,?,?,?,?,?,?,?,?)",
            sorted(arquivo - locais),
        )
        for modulo in (top20, axor, regional, localizacao, aplicacoes):
            for tabela in modulo.TABELAS:
                consulta = f"SELECT * FROM {tabela}"
                arquivo = set(registros(remoto.execute(consulta)))
                locais = set(local.execute(consulta))
                if not locais <= arquivo:
                    raise ValueError(
                        f"Cópia local divergente em {tabela}. Cópia preservada."
                    )
                local.executemany(modulo.inserir(tabela, "?"), arquivo - locais)
        sincronizar_frotistas(local, remoto)
        consulta = "SELECT * FROM fichas_complementares"
        fichas = set(registros(remoto.execute(consulta)))
        existentes = set(local.execute(consulta))
        if not existentes <= fichas:
            raise ValueError("Fichas complementares divergentes. Cópia preservada.")
        local.executemany(complementares.inserir("?"), sorted(fichas - existentes))
        novas = coletas[len(iniciais) :]
        if novas:
            local.executemany(
                f"INSERT INTO coletas ({COLETAS}) VALUES (?,?,?,?,?,?,?)", novas
            )
            consulta = remoto.execute(
                f"SELECT {OBS} FROM observacoes WHERE coleta_id >= %s", (novas[0][0],)
            )
            local.executemany(
                f"INSERT INTO observacoes ({OBS}) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                consulta,
            )
    historico.exportar(local)
    return len(novas)


def gravar(fonte, dia, paginas, linhas, erro=None):
    with transacao() as db:
        inserida = db.execute(
            """
            INSERT INTO coletas (dia, fonte, origem, registrado_em, paginas, erro)
            VALUES (%s, %s, 'site', now(), %s, %s)
            ON CONFLICT DO NOTHING RETURNING id
        """,
            (dia, fonte, paginas, erro),
        ).fetchone()
        if inserida and linhas:
            with db.cursor() as cursor:
                cursor.executemany(
                    INSERIR,
                    [
                        (inserida[0], *historico.valores(dia, fonte, linha))
                        for linha in linhas
                    ],
                )


def coletar(dia, consultar=coletar_fonte):
    with transacao() as db:
        feitas = {
            r[0]
            for r in db.execute(
                "SELECT fonte FROM coletas WHERE dia=%s AND origem='site' AND erro IS NULL",
                (dia,),
            )
        }
    resultado = {fonte: "concluida" for fonte in FONTES if fonte in feitas}
    # Cada fonte usa um domínio distinto e uma sessão própria. Só as leituras
    # de rede são paralelas. Gravar cada fonte assim que ela terminar.
    with ThreadPoolExecutor(max_workers=3) as pool:
        pendentes = {
            pool.submit(consultar, fonte, dia): fonte
            for fonte in FONTES
            if fonte not in feitas
        }
        for tarefa in as_completed(pendentes):
            fonte = pendentes[tarefa]
            try:
                paginas, linhas = tarefa.result()
                if not linhas:
                    raise ValueError("Amostra vazia")
                gravar(fonte, dia, paginas, linhas)
                resultado[fonte] = len(linhas)
            except Exception as exc:  # noqa: BLE001 — isolar falhas por fonte
                gravar(fonte, dia, 0, [], type(exc).__name__)
                resultado[fonte] = "erro"
    return resultado


def coletar_top20(dia, janela=165, consultar_busca=top20.consultar):
    with transacao() as db:
        anteriores = top20.historico_buscas(db, dia, "%s")

    def gravar(*args):
        with transacao() as db:
            top20.registrar(db, dia, *args, marcador="%s")

    return top20.coletar(dia, anteriores, gravar, consultar_busca, janela)


def coletar_axor(dia, janela=165, consultar_busca=axor.consultar):
    with transacao() as db:
        anteriores = axor.anteriores(db, dia, "%s")

    def gravar(*args):
        with transacao() as db:
            axor.registrar(db, dia, *args, marcador="%s")

    return axor.coletar(dia, anteriores, gravar, consultar_busca, janela)


def coletar_regional(dia, janela=165, consultar_busca=regional.consultar):
    with transacao() as db:
        anteriores = regional.anteriores(db, dia, "%s")
        ofertas = list(regional.linhas_dia(db, dia, "%s"))

    def gravar(*args):
        with transacao() as db:
            regional.registrar(db, dia, *args, marcador="%s")

    return regional.coletar(dia, anteriores, ofertas, gravar, consultar_busca, janela)


def localizar(dia, janela=155):
    with transacao() as db:
        pendentes, referencias = localizacao.pendentes(db, dia, "%s")

    def gravar(lote):
        with transacao() as db:
            localizacao.gravar(db, lote, "%s")

    return localizacao.verificar(pendentes, referencias, gravar, janela=janela)


def coletar_frotistas(dia, consultar=frotistas.coletar):
    with transacao() as db:
        feitas = inventario.concluidas(db, dia, "%s")

    def gravar(*args):
        with transacao() as db:
            inventario.registrar(db, dia, *args, marcador="%s")

    return inventario.coletar(feitas, gravar, consultar)


def coletar_complementares(dia, janela=195, ler=None):
    with transacao() as db:
        itens = complementares.pendentes(db, dia, "%s")

    def gravar(lote):
        with transacao() as db, db.cursor() as cursor:
            cursor.executemany(complementares.inserir("%s"), lote)

    return complementares.coletar(itens, gravar, ler, janela)


def main():
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=["migrar", "sincronizar", "conferir"])
    args = parser.parse_args()
    os.umask(0o077)
    load_dotenv(RAIZ / ".env.local", interpolate=False)
    if args.acao == "sincronizar":
        with closing(historico.conectar()) as db:
            print(f"{sincronizar(db)} coletas novas")
        return
    if args.acao == "migrar":
        with closing(historico.conectar()) as db:
            db.execute("BEGIN")
            migrar(db)
        return
    with closing(sqlite3.connect(f"file:{historico.BANCO}?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        with transacao() as remoto:
            conferir(db, remoto)


if __name__ == "__main__":
    main()
