"""Cruza referências municipais e pessoas jurídicas, sem inferir propriedade."""

import csv
import gzip
import io
import json
import re
from collections import Counter
from datetime import datetime
from urllib.error import HTTPError

from bs4 import BeautifulSoup

from . import renavam, rntrc
from .descricoes import ler_ficha
from .redes import VW_30
from .serie_renavam import geografia
from .uso import normalizar

GUIA = "https://guiadotrc.com.br/transportadora/"
# Declarações institucionais conferidas em 24/12/2026. Não somar à frota municipal.
DECLARACOES = {
    "Masterboi": "mais de 200",
    "Friobom Distribuidora": "140+",
    "Medeiros Distribuidora": "111",
}


def municipal(pasta=renavam.PASTA):
    """No CI, usar o retrato público com competência explícita."""
    edicoes = sorted((pasta / "mensal").glob("????-??/origem.json"))
    if not edicoes:
        return rntrc.ler("vw30320_renavam.csv")
    mes = edicoes[-1].parent.name
    edicao = renavam.carregar(mes, pasta)
    renavam.validar(edicao)
    geo = geografia()
    contagem = Counter()
    with gzip.open(io.BytesIO(edicao.detalhe), "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["modelo"] != VW_30:
                continue
            chave = r["uf"], normalizar(r["municipio"])
            if chave not in rntrc.CIDADES:
                continue
            ibge = rntrc.CIDADES[chave]
            if r["mes"] != mes or geo[r["uf"], r["municipio"]][0] != ibge:
                raise ValueError("Código ou competência divergente")
            ano = r["ano_fabricacao"]
            contagem[ibge, ano if ano.isdigit() else "sem_ano"] += int(r["frota"])
    linhas = []
    for (uf, nome), codigo in rntrc.CIDADES.items():
        cidade = geo[uf, nome.upper()][1]
        total = sum(q for (c, _), q in contagem.items() if c == codigo)
        linhas.append(
            {
                "codigo_ibge": codigo,
                "uf": uf,
                "municipio": cidade,
                "mes_renavam": mes,
                "vw30320_municipio": total,
                "ate_2024": sum(
                    q
                    for (c, a), q in contagem.items()
                    if c == codigo and a.isdigit() and a <= "2024"
                ),
                "ano_2025": contagem[codigo, "2025"],
                "ano_2026": contagem[codigo, "2026"],
                "apos_2026": sum(
                    q
                    for (c, a), q in contagem.items()
                    if c == codigo and a.isdigit() and a > "2026"
                ),
                "sem_ano": contagem[codigo, "sem_ano"],
                "fonte_renavam": edicao.fonte,
            }
        )
    return linhas


def ficha(html, cnpj):
    p = BeautifulSoup(html, "html.parser")
    ids = {
        re.sub(r"\D", "", x.get_text(strip=True))
        for x in p.select("p")
        if re.fullmatch(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}", x.get_text(strip=True))
    }
    if ids != {cnpj}:
        raise ValueError("CNPJ divergente")
    registro = p.find("h2", string=re.compile("Registro ANTT"))
    data = re.search(
        r"Última atualização em (\d{2}/\d{2}/\d{4})", p.get_text(" ", strip=True)
    )
    local = next(
        (
            x.get_text(" ", strip=True).split(" / ")
            for x in p.select("nav")
            if "Transportadoras /" in x.get_text(" ", strip=True)
        ),
        [],
    )
    if not registro or not data or len(local) < 4:
        raise ValueError("Ficha incompleta")
    m = re.search(
        r"\(RNTRC\) (\d+) Situação (.+?) Categoria (\w+) Primeiro cadastro",
        registro.parent.get_text(" ", strip=True),
    )
    if not m or m[3] != "ETC":
        raise ValueError("Registro inesperado")
    porte = p.find("dt", string=re.compile("^Porte$"))
    return {
        "porte_cadastral": porte.find_next_sibling("dd").get_text(strip=True)
        if porte and porte.find_next_sibling("dd")
        else "",
        "rntrc": m[1],
        "situacao": m[2],
        "categoria": m[3],
        "municipio_registro": local[3],
        "uf_registro": local[2],
        "referencia": datetime.strptime(data[1], "%d/%m/%Y").date().isoformat(),
        "fonte_registro": GUIA + cnpj,
        "origem": "Guia do TRC",
    }


def complementar(alvos, pasta, abrir=ler_ficha):
    # Guardar apenas os campos do registro inspecionado, sem HTML ou contatos.
    caminho = pasta / "guia.json"
    anteriores = {r.pop("cnpj"): r for r in rntrc.ler("rntrc_referencias.csv")}
    if caminho.exists():
        for doc, dados in json.loads(caminho.read_text()).items():
            if dados["referencia"] > anteriores.get(doc, {}).get("referencia", ""):
                anteriores[doc] = dados
    fichas = {}
    restrito = False
    for cnpj in sorted(alvos):
        estado = "domínio suspenso"
        if not restrito:
            try:
                nova = ficha(abrir(GUIA + cnpj), cnpj)
                if nova["referencia"] < anteriores.get(cnpj, {}).get("referencia", ""):
                    raise ValueError("Ficha anterior à última leitura")
                anteriores[cnpj] = nova
                estado = "consultado"
            except HTTPError as exc:
                estado = f"HTTP {exc.code}"
                restrito = exc.code in {401, 403, 429}
            except PermissionError:
                restrito = True
                estado = "acesso restrito"
            except (OSError, ValueError) as exc:
                estado = type(exc).__name__
        fichas[cnpj] = {**anteriores.get(cnpj, {}), "leitura_guia": estado}
    rntrc.gravar(caminho, json.dumps(anteriores, ensure_ascii=False))
    return fichas


def cruzar(municipios, cadastro, guia):
    cidades = {m["codigo_ibge"]: m for m in municipios}
    if len(cidades) != len(municipios) or cidades.keys() != set(rntrc.CIDADES.values()):
        raise ValueError("Cobertura municipal incompleta")
    pistas = {
        r["organizacao"]: r
        for r in rntrc.ler("monitor_regional.csv")
        if r["modelo"] == VW_30 and r["segmento"]
    }
    locais = {}
    for r in rntrc.ler("locais_frotas.csv"):
        cod = rntrc.CIDADES.get((r["uf"], normalizar(r["municipio"])))
        if (
            cod
            and r["organizacao"] in pistas
            and locais.setdefault(r["organizacao"], cod) != cod
        ):
            raise ValueError("Mais de um município alvo para a empresa")
    linhas = []
    for alvo in rntrc.ler("cnpjs_vw30320.csv"):
        cnpj = alvo["cnpj"]
        org = alvo["organizacao"]
        m = cidades[locais[org]]
        oficial = cadastro.get("empresas", {}).get(cnpj)
        registro = guia.get(cnpj, {})
        if oficial:
            registro = {
                **oficial,
                "origem": "ANTT",
                "referencia": cadastro["chave"][0],
                "fonte_registro": cadastro["fonte"],
            }
        mesmo_local = ""
        if registro.get("rntrc"):
            chave = registro["uf_registro"], normalizar(registro["municipio_registro"])
            mesmo_local = (
                "sim" if rntrc.CIDADES.get(chave) == m["codigo_ibge"] else "não"
            )
        # Não transferir o porte de uma marca para homônimos ou outro CNPJ.
        frota = DECLARACOES.get(org, "") if alvo["vinculo"] == "matriz" else ""
        linhas.append(
            {
                "municipio_alvo": m["municipio"],
                "uf_alvo": m["uf"],
                "codigo_ibge": m["codigo_ibge"],
                **alvo,
                "segmento": pistas[org]["segmento"],
                "mes_renavam": m["mes_renavam"],
                "vw30320_no_municipio_nao_somar": m["vw30320_municipio"],
                "erro_ultima_antt": cadastro.get("erro", ""),
                "mes_consultado_antt": cadastro.get("chave", [""])[0],
                "resultado_antt": "localizado"
                if oficial
                else ("sem correspondência ETC" if cadastro else "indisponível"),
                **{
                    k: registro.get(k, "")
                    for k in (
                        "rntrc",
                        "situacao",
                        "categoria",
                        "uf_registro",
                        "municipio_registro",
                        "porte_cadastral",
                        "equiparado",
                        "faixa_automotores",
                        "origem",
                        "referencia",
                        "fonte_registro",
                        "leitura_guia",
                    )
                },
                "registro_no_municipio": mesmo_local,
                "caminhoes_operacao_total_declarado_2026_12_24": frota,
                "evidencia_operacional": pistas[org]["criterio"],
                "fonte_operacao": pistas[org]["fonte"],
            }
        )
    return linhas


def executar(pasta=rntrc.PASTA):
    fontes = rntrc.coletar(pasta)
    cadastro = fontes["rntrc"]
    alvos = {r["cnpj"] for r in rntrc.ler("cnpjs_vw30320.csv")}
    guia = complementar(alvos - cadastro.get("empresas", {}).keys(), pasta)
    municipios = municipal()
    linhas = cruzar(municipios, cadastro, guia)
    if not cadastro and not any(r["rntrc"] for r in linhas):
        raise ValueError("Sem cadastro consultável. Mantidos os relatórios anteriores.")
    mes = municipios[0]["mes_renavam"]
    if not re.fullmatch(r"20[0-9]{2}-[01][0-9]", mes) or any(
        m["mes_renavam"] != mes for m in municipios
    ):
        raise ValueError("Edições municipais divergentes")
    rntrc.salvar_csv(pasta / "mensal" / mes / "vw30320_renavam.csv", municipios)
    rntrc.salvar_csv(pasta / "mensal" / mes / "vw30320_rntrc.csv", linhas)
    rntrc.salvar_csv(pasta / "vw30320_renavam.csv", municipios)
    rntrc.salvar_csv(pasta / "vw30320_rntrc.csv", linhas)
    print(len(linhas), "CNPJs", Counter(r["origem"] or "sem ficha" for r in linhas))
    if not all(fontes.values()) or any(d.get("erro") for d in fontes.values()):
        print(
            "::warning::ANTT incompleta. Conferir fonte e data de cada registro. Sem inferência de frota por proprietário."
        )


if __name__ == "__main__":
    executar()
