"""Histórico local de ofertas. Uma coleta publicada por fonte, origem e dia."""

import argparse
import csv
import os
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from .anuncios import FONTES, catalogo
from .apresentacao import montar_painel
from .estoques import coletar_fonte
from .fontes import LOCAL
from .maquinas import ROTA as ROTA_MAQUINAS
from .marketplaces import ROTA_CARRETAS, ROTA_TRUCADAO
from .rodolatina import ROTA as ROTA_RODOLATINA

BANCO = LOCAL / "openpesados.sqlite3"
FUSO = ZoneInfo("America/Sao_Paulo")
CAMPOS_ESTOQUE = (
    "e.dia,e.fonte,e.categoria,e.marca,e.titulo,e.versao,e.uf,e.ano_modelo,e.leitura,e.unidade,"
    "e.exibido_centavos,e.modelo,e.status,e.url,c.modelo AS alvo,c.resultado,"
    "c.tracao AS tracao_ficha,c.status AS status_ficha"
)
ESTOQUE = (
    f"SELECT {CAMPOS_ESTOQUE} FROM estoque_frotistas e "
    "LEFT JOIN complementares c USING (dia,fonte,codigo)"
)
VISOES = (
    "buscas_axor",
    "ofertas_axor",
    "amostra_regional",
    "amostra_localizada",
    "amostra_aplicacoes",
    "amostra_vinculos",
    "perfis_empresas",
    "vinculos_frota",
    "aplicacoes",
    "verificacoes_uf",
    "buscas_regionais",
    "ofertas_regionais",
    "triagem_carajas",
    "triagem_setorial",
    "scania_regionais",
    "triagem_direta",
    "monitor_frotas",
    "amostra_geral",
    "fichas_complementares",
    "complementares",
    "amostra_expandida",
    "visitas_frotistas",
    "estoque_frotistas",
    "amostra",
    "buscas_top20",
    "ofertas_top20",
    "publicacoes",
    "historico",
    "anuncios",
    "cobertura",
    "variacoes",
    "movimentos",
    "possiveis_republicacoes",
    "coletas",
)


def conectar(caminho=BANCO):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(caminho, timeout=15)
    db.execute("PRAGMA foreign_keys=ON")
    versao = db.execute("PRAGMA user_version").fetchone()[0]
    if versao == 0:
        sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in (0, 1):
        sql = Path(__file__).with_name("publicacoes.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in (0, 1, 2):
        sql = Path(__file__).with_name("top20.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in (0, 1, 2, 3):
        sql = Path(__file__).with_name("frotistas.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in (0, 1, 2, 3, 4):
        sql = Path(__file__).with_name("complementares.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in (0, 1, 2, 3, 4, 5):
        sql = Path(__file__).with_name("axor.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(7):
        sql = Path(__file__).with_name("regional.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(8):
        sql = Path(__file__).with_name("localizacao.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(9):
        sql = Path(__file__).with_name("carajas.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(10):
        sql = Path(__file__).with_name("aplicacoes.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(11):
        sql = Path(__file__).with_name("vinculos.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(12):
        sql = Path(__file__).with_name("setores.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(13):
        sql = (
            Path(__file__).with_name("scania_regionais.sql").read_text(encoding="utf-8")
        )
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(14):
        sql = Path(__file__).with_name("triagem_direta.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    if versao in range(15):
        sql = Path(__file__).with_name("monitor_frotas.sql").read_text(encoding="utf-8")
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")
    elif versao != 15:
        db.close()
        raise ValueError("Versão de banco incompatível")
    return db


def codigo(fonte, url):
    partes = urlsplit(url)
    if partes.scheme != "https" or partes.netloc != urlsplit(FONTES[fonte].url).netloc:
        raise ValueError("Origem inesperada para a oferta")
    if fonte == "caminho":
        resultado = re.fullmatch(r"/seminovos/[\w-]+-([A-Za-z0-9]+)/?", partes.path)
        if resultado:
            return resultado[1]
    elif fonte == "rodolatina":
        if resultado := ROTA_RODOLATINA.fullmatch(partes.path):
            return resultado[1]
    elif fonte == "maquinas":
        if resultado := ROTA_MAQUINAS.fullmatch(partes.path):
            return resultado["id"]
    elif fonte in ("trucadao", "carretas"):
        rota = ROTA_TRUCADAO if fonte == "trucadao" else ROTA_CARRETAS
        if resultado := rota.fullmatch(partes.path):
            return resultado.groups()[-1]
    elif partes.path.lower() == "/15/detalhesveiculo.aspx":
        ids = parse_qs(partes.query).get("veiculo", [])
        if len(ids) == 1 and ids[0].isdigit():
            return ids[0]
    raise ValueError("Anúncio sem identificador reconhecido")


def centavos(texto):
    if not texto:
        return None
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", texto):
        raise ValueError("Esperado preço em reais com até duas casas decimais")
    return int(Decimal(texto) * 100)


def registrar(db, dia, fonte, origem, paginas, linhas, erro=None):
    if date.fromisoformat(dia).isoformat() != dia or fonte not in FONTES:
        raise ValueError("Data ou fonte inválida")
    if erro and linhas:
        raise ValueError("Falha de coleta não pode ter observações")
    with db:
        coleta = db.execute(
            """INSERT INTO coletas (dia, fonte, origem, registrado_em, paginas, erro)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                dia,
                fonte,
                origem,
                datetime.now(FUSO).isoformat(timespec="seconds"),
                paginas,
                erro,
            ),
        ).lastrowid
        for r in linhas:
            db.execute(
                """INSERT INTO observacoes
                   (coleta_id, codigo, modelo, tracao, ano_informado, tipo_ano, km,
                    url, status, exibido_centavos, preco_centavos)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (coleta, *valores(dia, fonte, r)),
            )


def valores(dia, fonte, r):
    if r["data_coleta"] != dia or r["fonte"] != fonte:
        raise ValueError("Data ou fonte diferente da coleta")
    return (
        codigo(fonte, r["url"]),
        r["modelo"],
        r["tracao"],
        int(r["ano_informado"]),
        r["tipo_ano"],
        int(r["km"]) if r["km"] else None,
        r["url"],
        r["status"],
        centavos(r["valor_exibido_brl"]),
        centavos(r["preco_anunciado_brl"]),
    )


def concluida(db, dia, fonte, origem):
    return (
        db.execute(
            "SELECT 1 FROM coletas WHERE dia=? AND fonte=? AND origem=? AND erro IS NULL",
            (dia, fonte, origem),
        ).fetchone()
        is not None
    )


def importar(db, pasta=LOCAL / "anuncios"):
    """Importa somente amostras antigas no formato AAAA-MM-DD.csv, por fonte."""
    total = 0
    for arquivo in sorted(pasta.glob("????-??-??.csv")):
        grupos = defaultdict(list)
        with arquivo.open(encoding="utf-8-sig", newline="") as f:
            for linha in csv.DictReader(f):
                grupos[linha["fonte"]].append(linha)
        for fonte, linhas in grupos.items():
            if not concluida(db, arquivo.stem, fonte, "csv"):
                registrar(db, arquivo.stem, fonte, "csv", 1, linhas)
                total += len(linhas)
    return total


def coletar(db, dia, consultar=coletar_fonte):
    falhas = []
    for fonte in FONTES:
        if concluida(db, dia, fonte, "site"):
            continue
        try:
            paginas, linhas = consultar(fonte, dia)
            if not linhas:
                raise ValueError(
                    "Nenhuma oferta no recorte. Verifique o estoque e os seletores."
                )
            registrar(db, dia, fonte, "site", paginas, linhas)
            print(f"{fonte} — {paginas} página(s), {len(linhas)} anúncios")
        except Exception as exc:  # noqa: BLE001 — limite entre coletores independentes
            # Isola a falha por loja. Nunca persistir HTML ou informações de contato no log.
            falhas.append(fonte)
            motivo = type(exc).__name__
            if hasattr(exc, "code"):
                motivo += f" {exc.code}"
            registrar(db, dia, fonte, "site", 0, [], erro=motivo)
            print(f"{fonte} — falha {motivo}", file=sys.stderr)
    return falhas


def resumo(db):
    print("Dia | Fonte | Origem | Anúncios | Candidatos | Sem preço | Revisão")
    for linha in db.execute("""
        SELECT h.dia,h.fonte,h.origem,count(*),count(preco_anunciado_brl),
               sum(status='sem_preco'), sum(status NOT IN ('sem_preco','candidato'))
        FROM historico h
        WHERE dia=(SELECT max(dia) FROM coletas)
        GROUP BY h.dia,h.fonte,h.origem ORDER BY h.fonte
    """):
        print(" | ".join(map(str, linha)))
    for fonte, erro in db.execute("""
        SELECT fonte, erro FROM coletas WHERE dia=(SELECT max(dia) FROM coletas)
        AND erro IS NOT NULL AND id IN (SELECT max(id) FROM coletas WHERE origem='site' GROUP BY fonte)
    """):
        print(f"{fonte} — pendente ({erro})")


def painel(db, pasta):
    dados = {"fontes": catalogo()}
    for nome, consulta in {
        "estoque": ESTOQUE + " ORDER BY e.fonte,e.categoria,e.titulo,e.codigo",
        "buscas_axor": "SELECT dia, fonte, cartoes, confirmados, erro FROM buscas_axor ORDER BY registrado_em",
        "visitas_frotistas": "SELECT dia, fonte, erro FROM visitas_frotistas ORDER BY registrado_em",
        "buscas": "SELECT dia, fonte, busca, modelo, erro FROM buscas_top20 ORDER BY registrado_em",
        "coletas": "SELECT dia, fonte, origem, erro FROM coletas ORDER BY id",
        "publicacoes": "SELECT fonte, codigo, modelo, publicado_em, consultado_em FROM publicacoes ORDER BY publicado_em",
        "historico": """SELECT h.*, v.variacao_brl, v.dia_anterior
            FROM amostra_vinculos h LEFT JOIN variacoes v USING (fonte, codigo, dia)
            ORDER BY modelo, tracao, ano_informado DESC, km""",
    }.items():
        cursor = db.execute(consulta)
        campos = [c[0] for c in cursor.description]
        dados[nome] = [dict(zip(campos, linha, strict=True)) for linha in cursor]
    tmp = pasta / "painel.tmp"
    tmp.write_text(montar_painel(dados), encoding="utf-8")
    tmp.replace(pasta / "painel.html")


def exportar(db, pasta=LOCAL / "relatorios"):
    from .aplicacoes import relatorio as resumo_uso
    from .compradores import relatorio as resumo_compradores
    from .desmobilizacoes import relatorio as resumo_setores
    from .lotes import CADASTRO, CANAIS_POLOS, FROTA_POLOS, PRIORIDADES, REGIONAL, mapa
    from .marcas import relatorio as resumo_marcas
    from .terceirizadas import relatorio

    pasta.mkdir(parents=True, exist_ok=True)
    for tabela in VISOES:
        cursor = db.execute(f"SELECT * FROM {tabela} ORDER BY 1, 2, 3")
        destino = pasta / f"{tabela}.csv"
        temporario = destino.with_suffix(".tmp")
        with temporario.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            campos = [campo[0] for campo in cursor.description]
            if tabela in (
                "amostra_localizada",
                "amostra_aplicacoes",
                "amostra_vinculos",
            ):
                from .analise import escrever_amostra

                escrever_amostra(writer, campos, cursor)
            else:
                writer.writerow(campos)
                writer.writerows(cursor)
        temporario.replace(destino)
    tmp = pasta / "aplicacao_modelos.tmp"
    tmp.write_text(resumo_uso(db), encoding="utf-8")
    tmp.replace(pasta / "aplicacao_modelos.csv")
    tmp = pasta / "terceirizadas.tmp"
    tmp.write_text(relatorio(db), encoding="utf-8")
    tmp.replace(pasta / "terceirizadas.csv")
    tmp = pasta / "desmobilizacoes.tmp"
    tmp.write_text(resumo_setores(db), encoding="utf-8")
    tmp.replace(pasta / "desmobilizacoes.csv")
    tmp = pasta / "compradores_axor.tmp"
    tmp.write_text(resumo_compradores(db), encoding="utf-8")
    tmp.replace(pasta / "compradores_axor.csv")
    for nome, conteudo in (
        ("compradores_23", resumo_compradores(db, todos=True)),
        ("mapa_compradores", mapa()),
        ("frota_polos", FROTA_POLOS.read_text(encoding="utf-8")),
        ("canais_polos", CANAIS_POLOS.read_text(encoding="utf-8")),
        ("monitor_regional", REGIONAL.read_text(encoding="utf-8")),
        ("prioridades_regionais", PRIORIDADES.read_text(encoding="utf-8")),
        ("compras_frotas", CADASTRO.read_text(encoding="utf-8")),
    ):
        tmp = pasta / f"{nome}.tmp"
        tmp.write_text(conteudo, encoding="utf-8")
        tmp.replace(pasta / f"{nome}.csv")
    tmp = pasta / "ampliacao_marcas.tmp"
    tmp.write_text(resumo_marcas(db), encoding="utf-8")
    tmp.replace(pasta / "ampliacao_marcas.csv")
    painel(db, pasta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "comando", choices=["importar", "coletar", "resumo", "exportar"]
    )
    args = parser.parse_args()
    os.umask(0o077)
    with closing(conectar()) as db:
        falhas = []
        if args.comando == "importar":
            print(f"{importar(db)} observações importadas")
        elif args.comando == "coletar":
            falhas = coletar(db, datetime.now(FUSO).date().isoformat())
        if args.comando != "resumo":
            exportar(db)
        resumo(db)
        if falhas:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
