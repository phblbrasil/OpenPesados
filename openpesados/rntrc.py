"""Dados públicos da ANTT. Nunca guardar a relação nacional de transportadores."""

import codecs
import csv
import io
import json
import os
import re
from collections import Counter
from datetime import date
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryFile
from urllib.request import urlopen

from .uso import normalizar

RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "dados"
PASTA = RAIZ / ".local" / "rntrc"
PORTAL = "https://dados.antt.gov.br"
CIDADES = {
    ("BA", "mata de sao joao"): "2921005",
    ("PE", "recife"): "2611606",
    ("MA", "bacabal"): "2101202",
}
UFS = {uf for uf, _ in CIDADES}
ROTAS = {
    "rntrc": "b4a055d1-97a2-46f1-9461-cb17fbc6b6b3",
    "rntrc-veiculos": "2b564396-5593-4b5c-ba2c-3de3fa0a92c0",
}
# Recursos documentados para quando a API do catálogo estiver indisponível.
REFERENCIAS = {
    "rntrc": "https://dados.antt.gov.br/dataset/b4a055d1-97a2-46f1-9461-cb17fbc6b6b3/resource/6026280b-d547-4702-a0ac-3539ae8ff4a3/download/transportadores_rntrc_10_2026.csv",
    "rntrc-veiculos": "https://dados.antt.gov.br/dataset/2b564396-5593-4b5c-ba2c-3de3fa0a92c0/resource/73efb515-d639-46b7-8c7d-1013320763eb/download/rntrc-veiculos.csv",
}


def ler(nome):
    with (DADOS / nome).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def gravar(destino, conteudo):
    destino.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=destino.parent, delete=False) as tmp:
        tmp.write(conteudo.encode("utf-8"))
    os.replace(tmp.name, destino)


def salvar_csv(destino, linhas):
    buf = io.StringIO()
    w = csv.DictWriter(buf, list(linhas[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(linhas)
    gravar(destino, buf.getvalue())


def recurso(tipo, recursos):
    opcoes = []
    for r in recursos:
        url = r["url"]
        base = f"{PORTAL}/dataset/{ROTAS[tipo]}/resource/"
        if not url.startswith(base) or not re.fullmatch(
            r"[0-9a-f-]{36}/download/[\w.-]+\.csv", url[len(base) :], re.IGNORECASE
        ):
            continue
        revisao = r.get("last_modified") or r.get("created") or ""
        if tipo == "rntrc":
            m = re.search(r"rntrc_(0[1-9]|1[012])_(20\d\d)\.csv$", url, re.IGNORECASE)
            if not m:
                continue
            mes = f"{m[2]}-{m[1]}"
        else:
            # O mês de publicação não é uma competência da frota.
            mes = ""
        opcoes.append((mes, revisao, url))
    if not opcoes:
        raise ValueError("Sem CSV reconhecido no catálogo da ANTT")
    return max(opcoes)


def resposta(url):
    resp = urlopen(url, timeout=75)
    if resp.url != url or resp.status != 200:
        resp.close()
        raise ValueError("Resposta inesperada da ANTT")
    return resp


def tabela(arq):
    inicio = arq.read(65536)
    arq.seek(0)
    try:
        codecs.getincrementaldecoder("utf-8-sig")().decode(inicio, final=False)
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        encoding = "latin-1"
    linha = inicio.splitlines()[0] if inicio else b""
    separador = max((";", ",", "\t"), key=lambda s: linha.count(s.encode()))
    reader = csv.reader(
        io.TextIOWrapper(arq, encoding=encoding), delimiter=separador, strict=True
    )
    campos = [normalizar(x).replace(" ", "_") for x in next(reader, [])]
    if campos and campos[-1] == "":
        campos[-1] = "separador_final"
    if not campos or len(set(campos)) != len(campos):
        raise ValueError("Cabeçalho inválido")
    return campos, reader


def transportadores(arq, alvos):
    campos, leitor = tabela(arq)
    doc, numero, situacao, categoria, uf, cidade, eq = map(
        campos.index,
        (
            "cpfcnpjtransportador",
            "numero_rntrc",
            "situacao_rntrc",
            "categoria_transportador",
            "uf",
            "municipio",
            "equiparado",
        ),
    )
    achados = {}
    totais = Counter()
    for r in leitor:
        if not r:
            continue
        if len(r) != len(campos):
            raise ValueError("Linha de transportador truncada")
        if r[categoria].strip().upper() != "ETC":
            continue
        sigla = r[uf].strip().upper()
        cnpj = re.sub(r"[./\s-]", "", r[doc])
        if not re.fullmatch(r"\d{14}", cnpj):
            continue
        if sigla not in UFS and cnpj not in alvos:
            continue
        local = r[cidade].strip()
        cod = CIDADES.get((sigla, normalizar(local)))
        ativo = normalizar(r[situacao]) in {"ativo", "ativa"}
        faixa = normalizar(r[eq])
        if ativo and cod:
            totais[cod, faixa] += 1
        if cnpj not in alvos:
            continue
        if cnpj in achados or not r[numero].strip().isdigit():
            raise ValueError("RNTRC duplicado ou inválido")
        achados[cnpj] = {
            "rntrc": r[numero].strip().zfill(9),
            "situacao": r[situacao].strip(),
            "categoria": "ETC",
            "uf_registro": sigla,
            "municipio_registro": local,
            "equiparado": faixa if faixa in ("sim", "nao") else "",
            "faixa_automotores": "até 3" if ativo and faixa == "sim" else "",
        }
    if not all(totais[c, "sim"] + totais[c, "nao"] for c in CIDADES.values()):
        raise ValueError("Cobertura municipal da ANTT incompleta")
    return {
        "empresas": achados,
        "municipios": [
            {
                "codigo_ibge": c,
                "etcs_ativas": sum(n for (cod, _), n in totais.items() if cod == c),
                "ate_3_automotores": totais[c, "sim"],
                "nao_equiparadas": totais[c, "nao"],
            }
            for c in CIDADES.values()
        ],
    }


def veiculos(arq, _alvos):
    campos, leitor = tabela(arq)
    indices = [
        campos.index(c)
        for c in (
            "uf_do_veiculo",
            "categoria_do_transportador",
            "tipo_de_veiculo",
            "categoria",
            "carroceria",
            "ano_de_fabricacao_do_veiculo",
            "quantidade",
        )
    ]
    totais = Counter()
    for r in leitor:
        if not r:
            continue
        if len(r) != len(campos):
            raise ValueError("Linha de veículos truncada")
        uf, cat, tipo, classe, carroceria, ano, n = (r[i].strip() for i in indices)
        if uf not in UFS:
            continue
        if not n.isdigit() or not tipo or not cat:
            raise ValueError("Composição inválida")
        totais[uf, cat, tipo, classe, carroceria, ano] += int(n)
    if {k[0] for k in totais} != UFS:
        raise ValueError("Faltam UFs no arquivo de veículos")
    return {
        "composicao": [
            {
                "uf": u,
                "categoria_transportador": c,
                "tipo": t,
                "categoria": v,
                "carroceria": b,
                "ano_fabricacao": a,
                "quantidade": n,
            }
            for (u, c, t, v, b, a), n in sorted(totais.items())
        ]
    }


def baixar(url, analisar, alvos):
    # Leitura em arquivo temporário sem manter a base bruta no projeto.
    with resposta(url) as resp, TemporaryFile() as tmp:
        while bloco := resp.read(1024 * 1024):
            tmp.write(bloco)
            if tmp.tell() > 1_000_000_000:
                raise ValueError("CSV excedeu o limite")
        if (
            resp.headers.get("Content-Length")
            and int(resp.headers["Content-Length"]) != tmp.tell()
        ):
            raise ValueError("Transferência incompleta")
        tmp.seek(0)
        return analisar(tmp, alvos)


ERROS = (HTTPException, OSError, ValueError, csv.Error, KeyError, TypeError)


def atualizar(tipo, alvos, pasta=PASTA):
    anterior = pasta / (tipo + ".json")
    salvo = json.loads(anterior.read_text()) if anterior.exists() else {}
    try:
        with resposta(PORTAL + "/api/3/action/package_show?id=" + tipo) as resp:
            fonte = recurso(tipo, json.load(resp)["result"]["resources"])
    except ERROS:
        if salvo:
            raise
        fonte = recurso(tipo, [{"url": REFERENCIAS[tipo]}])
    mes, rev, url = fonte
    chave = [mes, rev, url, sorted(alvos) if tipo == "rntrc" else []]
    if salvo and salvo["chave"][:2] > chave[:2]:
        raise ValueError("Regressão de edição")
    if rev and salvo.get("chave") == chave:
        return salvo
    dados = baixar(url, transportadores if tipo == "rntrc" else veiculos, alvos)
    resultado = dict(chave=chave, fonte=url, coleta=str(date.today()), **dados)
    gravar(anterior, json.dumps(resultado, ensure_ascii=False))
    return resultado


def coletar(pasta=PASTA):
    alvos = {r["cnpj"] for r in ler("cnpjs_vw30320.csv")}
    resultados = {}
    for tipo in ROTAS:
        try:
            dados = atualizar(tipo, alvos, pasta)
            estado = "consultado"
        except ERROS as exc:
            estado = type(exc).__name__
            cache = pasta / (tipo + ".json")
            dados = json.loads(cache.read_text()) if cache.exists() else {}
            if dados:
                dados["erro"] = estado
        print(tipo, estado, dados.get("coleta", "sem cópia"))
        resultados[tipo] = dados
        for nome in ("municipios", "composicao"):
            if nome in dados:
                linhas = [
                    dict(
                        **r,
                        fonte=dados["fonte"],
                        coleta=dados["coleta"],
                        competencia=dados["chave"][0],
                        revisao=dados["chave"][1],
                    )
                    for r in dados[nome]
                ]
                salvar_csv(pasta / (nome + "_antt.csv"), linhas)
    return resultados


if __name__ == "__main__":
    if not all(coletar().values()):
        raise SystemExit("ANTT indisponível ou incompleta")
