"""Consulta da série histórica. A edição mais recente é determinada na leitura."""

import csv
import gzip
import json
import re
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .geografia import ESTADOS
from .renavam import PASTA, carregar, consolidar, sequencia

ARQUIVOS = {"frota", "municipios"}
UFS = {"BR": "Brasil", **ESTADOS, "NI": "Sem UF informada"}


@lru_cache(maxsize=1)
def geografia():
    path = Path(__file__).resolve().parents[1] / "dados" / "municipios_renavam.csv"
    with path.open(encoding="utf-8") as f:
        return {
            (r["uf"], r["municipio_fonte"]): (r["codigo_ibge"], r["nome_ibge"])
            for r in csv.DictReader(f)
        }


def municipio(uf, nome):
    return geografia().get((uf, nome), ("", nome))[1]


def acumular(serie, mes, valores):
    if mes in serie:
        serie[mes] = [x + y for x, y in zip(serie[mes], valores, strict=True)]
    else:
        serie[mes] = valores


def periodos(linhas):
    """Manter lacunas explícitas e sinalizar repetições, sem interpolar frotas."""
    if not linhas:
        raise ValueError("Série sem dados")
    meses = list(sequencia(max(linhas)))
    crc = {}
    avisos = {}
    for mes in meses:
        if mes not in linhas:
            avisos[mes] = "Edição ausente"
            continue
        chave = linhas[mes]
        if chave in crc:
            avisos[mes] = f"Fonte repetida de {crc[chave]}"
        crc[chave] = mes
    return meses, avisos


def dados(db, uf="BR", cidade=""):
    if uf not in UFS or len(cidade) > 150 or (cidade and uf in ("BR", "NI")):
        raise ValueError("Localidade inválida")
    linhas = db.execute(
        "SELECT mes,crc_fonte,modelos FROM renavam_edicoes ORDER BY mes"
    ).fetchall()
    meses, avisos = periodos({mes: crc for mes, crc, _ in linhas})
    modelos = linhas[-1][2]
    if any(m != modelos for _, _, m in linhas):
        raise ValueError("Catálogo divergente")
    nome = municipio(uf, cidade)
    grafias = (
        [c for (u, c), (_, n) in geografia().items() if u == uf and n == nome]
        if cidade
        else []
    )
    consulta = db.execute(
        """SELECT mes,quantidades FROM renavam_locais
        WHERE uf=%s AND municipio=ANY(%s)""",
        (uf, grafias or [cidade]),
    )
    serie = {}
    for mes, valores in consulta:
        acumular(serie, mes, valores)
    if not serie:
        raise ValueError("Localidade desconhecida")
    cidades = []
    if uf in ESTADOS and not cidade:
        cidades = sorted(
            {
                municipio(uf, r[0])
                for r in db.execute(
                    """SELECT DISTINCT municipio FROM renavam_locais
            WHERE uf=%s AND municipio<>''""",
                    (uf,),
                )
            }
        )
    return {
        "uf": uf,
        "municipio": nome,
        "municipios": cidades,
        "meses": meses,
        "avisos": avisos,
        "modelos": modelos,
        "serie": serie,
    }


def arquivo(db, tipo, mes):
    if tipo not in ARQUIVOS or not re.fullmatch(r"20[2-9][0-9]-(0[1-9]|1[0-2])", mes):
        raise ValueError("Edição inválida")
    consulta = (
        "SELECT detalhe FROM renavam_edicoes WHERE mes=%s"
        if tipo == "frota"
        else "SELECT matriz FROM renavam_edicoes WHERE mes=%s"
    )
    linha = db.execute(consulta, (mes,)).fetchone()
    if not linha:
        raise ValueError("Edição indisponível")
    return linha[0]


def pagina(inicial, local=""):
    base = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    alvo = "../lacunas/index.html" if local else "/api/lacunas"
    if not local or (PASTA.parent / "lacunas/index.html").exists():
        base = base.replace(
            "<main>",
            f'<main><a href="{alvo}">Ver crescimento, oferta e compradores</a>',
        )
    inicial = {**inicial, "ufs": UFS}
    return base.replace(
        "__INICIAL__",
        json.dumps(inicial, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        ),
    ).replace("__LOCAL__", local)


def painel_local(pasta=PASTA):
    edicoes = sorted(
        p.name
        for p in (pasta / "mensal").glob("????-??")
        if (p / "origem.json").exists()
    )
    linhas = {}
    locais = {}
    modelos = None
    for mes in edicoes:
        e = carregar(mes, pasta)
        if modelos and e.modelos != modelos:
            raise ValueError("Catálogo divergente")
        modelos = e.modelos
        linhas[mes] = e.crc_fonte
        for _, uf, cidade, valores in consolidar(e):
            acumular(
                locais.setdefault(uf, {}).setdefault(municipio(uf, cidade), {}),
                mes,
                valores,
            )
    meses, avisos = periodos(linhas)
    inicial = {
        "uf": "BR",
        "municipio": "",
        "municipios": [],
        "meses": meses,
        "avisos": avisos,
        "modelos": modelos,
        "serie": locais["BR"][""],
    }
    compactado = gzip.compress(
        json.dumps(locais, ensure_ascii=False, separators=(",", ":")).encode(),
        compresslevel=5,
        mtime=0,
    )
    tmp = pasta / "index.tmp"
    tmp.write_text(pagina(inicial, b64encode(compactado).decode()), encoding="utf-8")
    tmp.replace(pasta / "index.html")


def responder(handler):
    from .postgres import transacao

    params = parse_qs(urlsplit(handler.path).query)
    if any(len(v) != 1 for v in params.values()):
        raise ValueError("Parâmetro repetido")
    with transacao() as db:
        db.execute("SET TRANSACTION READ ONLY")
        if set(params) == {"arquivo", "mes"}:
            tipo = params["arquivo"][0]
            mes = params["mes"][0]
            corpo = arquivo(db, tipo, mes)
            handler.send_response(200)
            handler.send_header("Content-Type", "application/gzip")
            handler.send_header(
                "Content-Disposition",
                f'attachment; filename="renavam-{mes}-{tipo}.csv.gz"',
            )
            handler.send_header("Content-Length", str(len(corpo)))
            handler.send_header("Cache-Control", "private, no-store")
            handler.end_headers()
            handler.wfile.write(corpo)
            return
        if params.keys() - {"uf", "municipio"}:
            raise ValueError("Parâmetro inválido")
        conteudo = dados(
            db, params.get("uf", ["BR"])[0], params.get("municipio", [""])[0]
        )
    if params:
        return handler.enviar(
            200, json.dumps(conteudo, ensure_ascii=False), "application/json"
        )
    return handler.enviar(200, pagina(conteudo), "text/html")


def exportar(pasta=PASTA):
    """Gerar arquivos locais nacionais, série completa e trilha de origem."""
    destino = pasta / "serie_municipal.csv.gz"
    fontes = {}
    with (
        gzip.open(destino.with_suffix(".tmp"), "wt", encoding="utf-8", newline="") as f,
        (pasta / "nacional.tmp").open("w", encoding="utf-8", newline="") as pais,
    ):
        cidades = csv.writer(f, lineterminator="\n")
        nacional = csv.writer(pais, lineterminator="\n")
        nacional.writerow(("mes", "modelo", "frota", "sem_uf"))
        for p in sorted((pasta / "mensal").glob("????-??")):
            e = carregar(p.name, pasta)
            if not fontes:
                cidades.writerow(("mes", "uf", "codigo_ibge", "municipio", *e.modelos))
            grupos = {}
            for _, uf, nome, v in consolidar(e):
                if uf == "BR":
                    for i, n in enumerate(v):
                        nacional.writerow(
                            (
                                p.name,
                                e.modelos[i],
                                n,
                                grupos.get(("NI", "", "Sem Informação"), [0] * len(e.modelos))[i],
                            )
                        )
                elif nome:
                    cod, local = geografia().get((uf, nome), ("", nome))
                    acumular(grupos, (uf, cod, local), v)
            for chave, valores in sorted(grupos.items()):
                cidades.writerow((p.name, *chave, *valores))
            fontes[p.name] = e.resumo()
            fontes[p.name]["municipios"] = sum(uf in ESTADOS for uf, _, _ in grupos)
            fontes[p.name]["com_frota"] = sum(
                any(v) for (uf, _, _), v in grupos.items() if uf in ESTADOS
            )
    meses, avisos = periodos({m: r["crc_fonte"] for m, r in fontes.items()})
    if set(meses) != set(fontes):
        raise ValueError("Há lacunas na série local")
    with (pasta / "fontes.tmp").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[*next(iter(fontes.values())), "observacao"],
            lineterminator="\n",
        )
        w.writeheader()
        for mes, linha in fontes.items():
            w.writerow(dict(linha, observacao=avisos.get(mes, "")))
    destino.with_suffix(".tmp").replace(destino)
    (pasta / "nacional.tmp").replace(pasta / "nacional.csv")
    (pasta / "fontes.tmp").replace(pasta / "fontes.csv")
    painel_local(pasta)
