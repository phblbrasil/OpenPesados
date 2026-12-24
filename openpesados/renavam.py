"""Série de estoque mensal nacional, com origem e cobertura por município."""

import csv
import gzip
import hashlib
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
from zipfile import ZipFile

from bs4 import BeautifulSoup

from . import frota
from .fontes import abrir, verificar_acesso
from .geografia import ESTADOS, SIGLAS

CATALOGO = "https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam"
BASE = "https://dados.transportes.gov.br/dataset/12686da0-3d71-4499-b432-d270f785c907/resource/"
MESES = [
    "janeiro",
    "fevereiro",
    "marco",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
NOME = "i_frota_por_uf_municipio_marca_e_modelo_ano_"
RAIZ = Path(__file__).resolve().parents[1]
CACHE = RAIZ / ".local" / "renavam"
PASTA = CACHE.parent / "renavam29"
CAMPOS = ("mes", "uf", "municipio", "modelo", "tracao", "ano_fabricacao", "frota")


def catalogo():
    recorte = frota.mercado(frota.catalogo())
    if len({m for m, t in recorte.values()}) != 29:
        raise ValueError("Catálogo de Mercado divergente")
    return recorte


def listar(html):
    fontes = {}
    for a in BeautifulSoup(html, "html.parser").select("a[href]"):
        url = urljoin(CATALOGO, a["href"])
        if not url.startswith(BASE):
            continue
        m = re.fullmatch(
            r"[a-f\d-]{36}/download/" + NOME + r"([a-z]+)_(20\d\d)\.zip",
            url[len(BASE) :],
        )
        if not m or m[2] < "2020":
            continue
        mes = f"{m[2]}-{MESES.index(m[1]) + 1:02}"
        if fontes.setdefault(mes, url) != url:
            raise ValueError(f"Duas fontes para {mes}")
    if not fontes:
        raise ValueError("Catálogo sem edições mensais reconhecidas")
    return dict(sorted(fontes.items()))


def descobrir():
    verificar_acesso(CATALOGO)
    with abrir(CATALOGO) as resp:
        return listar(resp.read())


def sequencia(fim):
    ano, mes = map(int, fim.split("-"))
    for n in range((ano - 2020) * 12 + mes):
        yield f"{2020 + n // 12}-{n % 12 + 1:02}"


@dataclass
class Edicao:
    mes: str
    fonte: str
    sha256: str
    modelos: tuple
    locais: dict
    detalhe: bytes
    crc_fonte: str

    def resumo(self):
        return {
            "mes": self.mes,
            "frota": sum(map(sum, self.locais.values())),
            "municipios": sum(uf in ESTADOS for uf, _ in self.locais),
            "com_frota": sum(
                any(v) for (uf, _), v in self.locais.items() if uf in ESTADOS
            ),
            "sem_uf": sum(sum(v) for (uf, _), v in self.locais.items() if uf == "NI"),
            "crc_fonte": self.crc_fonte,
            "sha256": self.sha256,
            "fonte": self.fonte,
        }

    def matriz(self):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(("mes", "uf", "municipio", *self.modelos))
        for (uf, municipio), valores in sorted(self.locais.items()):
            w.writerow((self.mes, uf, municipio, *valores))
        return gzip.compress(buf.getvalue().encode(), compresslevel=6, mtime=0)


def processar(mes, url, arquivo, esperado=None):
    """Lê toda a edição e conserva inclusive localidades sem modelos do recorte."""
    with arquivo.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    if esperado and sha != esperado:
        raise ValueError(f"Arquivo alterado em {mes}")
    recorte = catalogo()
    modelos = tuple(sorted({modelo for modelo, _ in recorte.values()}))
    cidades = set()
    with ZipFile(arquivo) as z:
        (info,) = z.infolist()
        if info.file_size > 2_500_000_000:
            raise ValueError("Edição maior que o limite de leitura")
        with z.open(info) as entrada, io.BufferedReader(entrada, 1024 * 1024) as linhas:
            contagens = frota.contar(
                linhas, recorte, por_ano=True, por_municipio=True, localidades=cidades
            )
    sem_uf = {"Não se Aplica", "Não Identificado"}
    locais = {
        (SIGLAS[estado], cidade): [0] * len(modelos)
        for estado, cidade in cidades
        if estado not in sem_uf
    }
    if (
        not set(ESTADOS).issubset({uf for uf, _ in locais})
        or len(locais) < 5500
        or not contagens
    ):
        raise ValueError(f"Cobertura insuficiente em {mes}")
    pos = {m: i for i, m in enumerate(modelos)}
    buf = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6, mtime=0) as gz,
        io.TextIOWrapper(gz, encoding="utf-8", newline="") as texto,
    ):
        w = csv.writer(texto, lineterminator="\n")
        w.writerow(CAMPOS)
        for (modelo, tracao, estado, ano, cidade), q in sorted(contagens.items()):
            uf = SIGLAS[estado]
            locais[uf, cidade][pos[modelo]] += q
            w.writerow((mes, uf, cidade, modelo, tracao, ano, q))
    return Edicao(mes, url, sha, modelos, locais, buf.getvalue(), f"{info.CRC:08x}")


def gravar(edicao, pasta=PASTA):
    destino = pasta / "mensal" / edicao.mes
    destino.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destino.parent) as tmp:
        base = Path(tmp)
        (base / "frota.csv.gz").write_bytes(edicao.detalhe)
        (base / "municipios.csv.gz").write_bytes(edicao.matriz())
        (base / "origem.json").write_text(
            json.dumps(edicao.resumo(), ensure_ascii=False), encoding="utf-8"
        )
        base.rename(destino)


def carregar(mes, pasta=PASTA):
    base = pasta / "mensal" / mes
    origem = json.loads((base / "origem.json").read_text(encoding="utf-8"))
    with gzip.open(base / "municipios.csv.gz", "rt", encoding="utf-8") as f:
        reader = csv.reader(f)
        modelos = tuple(next(reader)[3:])
        locais = {
            (uf, cidade): list(map(int, valores))
            for periodo, uf, cidade, *valores in reader
            if periodo == mes
        }
    edicao = Edicao(
        mes,
        origem["fonte"],
        origem["sha256"],
        modelos,
        locais,
        (base / "frota.csv.gz").read_bytes(),
        origem["crc_fonte"],
    )
    if edicao.resumo() != origem:
        raise ValueError(f"Resumo divergente em {mes}")
    return edicao


def consolidar(edicao):
    """Adicionar totais de UF e Brasil aos registros do arquivo, sem ratear NI."""
    totais = {}
    for (uf, cidade), vetor in edicao.locais.items():
        if not cidade or len(vetor) != len(edicao.modelos) or min(vetor) < 0:
            raise ValueError("Matriz municipal inválida")
        yield edicao.mes, uf, cidade, vetor
        for sigla in ("BR", uf):
            if sigla not in totais:
                totais[sigla] = [0] * len(vetor)
            for i, n in enumerate(vetor):
                totais[sigla][i] += n
    for sigla, vetor in totais.items():
        yield edicao.mes, sigla, "", vetor


def validar(edicao):
    """Conferir células municipais com a soma por tração e fabricação."""
    if edicao.modelos != tuple(sorted({m for m, _ in catalogo().values()})):
        raise ValueError("Ordem dos modelos divergente")
    saldo = {k: v.copy() for k, v in edicao.locais.items()}
    pos = {m: i for i, m in enumerate(edicao.modelos)}
    with gzip.open(io.BytesIO(edicao.detalhe), "rt", encoding="utf-8") as f:
        leitor = csv.reader(f)
        if tuple(next(leitor)) != CAMPOS:
            raise ValueError("Cabeçalho do detalhe divergente")
        for mes, uf, cidade, modelo, _, _, n in leitor:
            if mes != edicao.mes or not n.isdigit():
                raise ValueError("Detalhe mensal inválido")
            saldo[uf, cidade][pos[modelo]] -= int(n)
    if any(any(v) for v in saldo.values()):
        raise ValueError(f"Contagem municipal divergente em {edicao.mes}")


def publicar(edicao):
    from .postgres import transacao

    validar(edicao)
    dados = edicao.resumo()
    with transacao() as db:
        db.execute("SELECT pg_advisory_xact_lock(724002)")
        anterior = db.execute(
            "SELECT sha256 FROM renavam_edicoes WHERE mes=%s", (edicao.mes,)
        ).fetchone()
        if anterior:
            if anterior[0] != edicao.sha256:
                raise ValueError(
                    f"Revisão da fonte em {edicao.mes}. Histórico preservado."
                )
            return False
        db.execute(
            """INSERT INTO renavam_edicoes
            (mes,fonte,sha256,crc_fonte,modelos,frota,municipios,com_frota,sem_uf,detalhe,matriz)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                edicao.mes,
                edicao.fonte,
                edicao.sha256,
                edicao.crc_fonte,
                list(edicao.modelos),
                dados["frota"],
                dados["municipios"],
                dados["com_frota"],
                dados["sem_uf"],
                edicao.detalhe,
                edicao.matriz(),
            ),
        )
        linhas = [
            {"uf": uf, "municipio": cidade, "quantidades": q}
            for _, uf, cidade, q in consolidar(edicao)
        ]
        db.execute(
            """INSERT INTO renavam_vetores (mes,uf,municipio,quantidades)
                      SELECT %s,uf,municipio,array_replace(quantidades,0,NULL::integer) FROM jsonb_to_recordset(%s::jsonb)
                      AS registro(uf text,municipio text,quantidades integer[])""",
            (edicao.mes, json.dumps(linhas, separators=(",", ":"))),
        )
    return True


def publicadas():
    from .postgres import transacao

    with transacao() as db:
        return {
            mes: (url, sha)
            for mes, url, sha in db.execute(
                "SELECT mes,fonte,sha256 FROM renavam_edicoes"
            )
        }


def baixar(url, pasta):
    """Manter o ZIP fora da memória e limitar o tamanho da transferência."""
    verificar_acesso(url)
    arquivo = pasta / "edicao.zip"
    with abrir(url) as r, arquivo.open("wb") as f:
        if r.url != url or r.status != 200:
            raise ValueError("Resposta inesperada do catálogo")
        while bloco := r.read(1024 * 1024):
            if f.tell() + len(bloco) > 350_000_000:
                raise ValueError("Arquivo acima do limite")
            f.write(bloco)
    return arquivo


def pendencias(fontes, existentes):
    faltas = set(sequencia(max(fontes))) - fontes.keys() - existentes.keys()
    revisoes = [
        mes
        for mes, (url, _) in existentes.items()
        if mes in fontes and fontes[mes] != url
    ]
    if faltas or revisoes or (existentes and max(fontes) < max(existentes)):
        raise ValueError(
            f"Verificar lacunas ou revisões do catálogo: {sorted(faltas)} {revisoes}"
        )
    return sorted(fontes.keys() - existentes.keys())


def nuvem(dia):
    # Descoberta e download fora da transação. Uma competência por execução.
    fontes = descobrir()
    faltam = pendencias(fontes, publicadas())
    if not faltam:
        return {"ultima": max(fontes), "situacao": "atualizada"}
    mes = faltam[0]
    if mes > dia[:7]:
        raise ValueError("Competência futura")
    with TemporaryDirectory() as pasta:
        arquivo = baixar(fontes[mes], Path(pasta))
        edicao = processar(mes, fontes[mes], arquivo)
    return {"mes": mes, "nova": publicar(edicao), "pendentes": len(faltam) - 1}


def atualizar(pasta=PASTA, *, enviar=False):
    """Importação incremental. Reutilizar as edições já verificadas."""
    fontes = descobrir()
    existentes = publicadas() if enviar else {}
    pendencias(fontes, existentes)
    for mes, url in fontes.items():
        destino = pasta / "mensal" / mes
        if destino.exists():
            info = json.loads((destino / "origem.json").read_text(encoding="utf-8"))
            if (
                info["fonte"] != url
                or mes in existentes
                and existentes[mes][1] != info["sha256"]
            ):
                raise ValueError(f"Origem divergente em {mes}")
            if not enviar or mes in existentes:
                continue
            edicao = carregar(mes, pasta)
        else:
            arq = (CACHE if pasta == PASTA else pasta) / "zips" / f"{mes}.zip"
            with TemporaryDirectory() as tmp:
                if not arq.is_file():
                    arq = baixar(url, Path(tmp))
                edicao = processar(mes, url, arq, existentes.get(mes, (None, None))[1])
            validar(edicao)
            gravar(edicao, pasta)
        if enviar:
            publicar(edicao)
        print(mes, edicao.resumo()["frota"], flush=True)


def main():
    import argparse

    from .serie_renavam import exportar

    parser = argparse.ArgumentParser(description=__doc__)
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument(
        "--publicar", action="store_true", help="Enviar edições novas ao Supabase"
    )
    modo.add_argument(
        "--exportar",
        action="store_true",
        help="Recriar arquivos locais sem consultar a rede",
    )
    args = parser.parse_args()
    if args.publicar:
        from dotenv import load_dotenv

        load_dotenv(RAIZ / ".env.local", interpolate=False)
    if not args.exportar:
        atualizar(enviar=args.publicar)
    exportar()


if __name__ == "__main__":
    main()
