"""Downloads públicos sob demanda e gravação local dos resultados."""

import csv
import hashlib
import shutil
import time
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

LOCAL = Path(".local")
AGENTE = "OpenPesados/0.1 (+https://github.com/phblbrasil/OpenPesados)"


def abrir(url):
    return urlopen(Request(url, headers={"User-Agent": AGENTE}), timeout=60)


@lru_cache
def robots(url):
    regras = RobotFileParser()
    try:
        with abrir(url) as resposta:
            regras.parse(resposta.read().decode("utf-8").splitlines())
    except HTTPError as erro:
        if erro.code == 404:
            return
        raise
    return regras


def verificar_acesso(url):
    regras = robots(urljoin(url, "/robots.txt"))
    if regras is None:
        time.sleep(1)
        return
    if not regras.can_fetch(AGENTE, url):
        raise PermissionError(f"Coleta vedada por robots.txt em {url}")
    time.sleep(max(1, regras.crawl_delay(AGENTE) or 0))


def documento(nome, url, sha256=None):
    """Reutiliza boletins e arquivos de referência. Confere os binários fixos."""
    destino = LOCAL / "fontes" / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    arquivo = destino
    if not destino.exists():
        verificar_acesso(url)
        arquivo = destino.with_suffix(".part")
        with abrir(url) as resposta, arquivo.open("wb") as saida:
            shutil.copyfileobj(resposta, saida)
    if sha256:
        with arquivo.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha256:
                raise ValueError(
                    f"Conteúdo de {nome} mudou. Confira a edição e o formato."
                )
    if arquivo != destino:
        arquivo.replace(destino)
    return destino


def salvar(caminho, linhas):
    if not linhas:
        raise ValueError(f"Sem registros para {caminho}")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    with temporario.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(linhas[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(linhas)
    temporario.replace(caminho)
    print(f"{caminho} — {len(linhas)} linhas")
