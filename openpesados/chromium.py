"""Prepara o Chromium no build e abre uma instância descartável por janela de coleta."""

import hashlib
import io
import os
import shutil
import sys
import tarfile
from base64 import b64decode
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.request import urlopen
from zipfile import ZipFile

PASTA = Path(__file__).with_name("navegador")
VERSAO = "158.0.1"
PACOTE = f"https://registry.npmjs.org/@sparticuz/chromium/-/chromium-{VERSAO}.tgz"
SHA512 = "Dke+49EVhHZTFiaNV65V7+U0WCQMvQp1cDSs14zy5lSPu5hQgkv0Z13L9JOCfTKMGImHEhN9R/BlOugLE+G5Vw=="
ARQUIVOS = ("chromium.br", "al2023.tar.br", "fonts.tar.br", "swiftshader.tar.br")


WHEEL = "https://files.pythonhosted.org/packages/27/9c/103a5037789062bdab27c7dca53f3ca6b075b572ab2cd96eec825b3aec4e/playwright-1.63.0-py3-none-manylinux1_x86_64.whl"
DRIVER = PASTA / "playwright.whl"
SHA256 = "ad21bc07516b187965a7521c5cf0df0bd657b17482eaad74335272d35a2b07de"
TRAVA = Lock()
_instalacao = None


def preparar():
    """Nenhum download de executáveis na função em produção."""
    PASTA.mkdir(exist_ok=True)
    if not DRIVER.exists() or hashlib.sha256(DRIVER.read_bytes()).hexdigest() != SHA256:
        with urlopen(WHEEL, timeout=90) as resposta:
            wheel = resposta.read()
        if hashlib.sha256(wheel).hexdigest() != SHA256:
            raise ValueError("Distribuição do Playwright divergente")
        DRIVER.write_bytes(wheel)
    with urlopen(PACOTE, timeout=90) as resposta:
        pacote = resposta.read()
    if hashlib.sha512(pacote).digest() != b64decode(SHA512):
        raise ValueError("Pacote de Chromium divergente")
    with tarfile.open(fileobj=io.BytesIO(pacote), mode="r:gz") as arq:
        for nome in ARQUIVOS:
            with (
                arq.extractfile("package/bin/" + nome) as entrada,
                (PASTA / nome).open("wb") as saida,
            ):
                shutil.copyfileobj(entrada, saida)


def extrair(pasta):
    import brotli

    chromium = pasta / "chromium"
    descompressor = brotli.Decompressor()
    with (PASTA / "chromium.br").open("rb") as entrada, chromium.open("wb") as saida:
        while bloco := entrada.read(1024 * 1024):
            saida.write(descompressor.process(bloco))
    if not descompressor.is_finished():
        raise ValueError("Chromium incompleto")
    chromium.chmod(0o700)
    for base in ("al2023", "fonts", "swiftshader"):
        conteudo = brotli.decompress((PASTA / (base + ".tar.br")).read_bytes())
        with tarfile.open(fileobj=io.BytesIO(conteudo)) as arq:
            arq.extractall(
                pasta if base == "swiftshader" else pasta / base, filter="data"
            )
    config = pasta / "fonts" / "fonts.conf"
    config.write_text(config.read_text().replace("/tmp/fonts", str(pasta / "fonts")))
    return chromium


def instalar():
    """Um diretório por processo, reutilizado só enquanto a função estiver quente."""
    global _instalacao
    with TRAVA:
        if _instalacao is None:
            temp = TemporaryDirectory(prefix="openpesados-bin-")
            pasta = Path(temp.name)
            extrair(pasta)
            if hashlib.sha256(DRIVER.read_bytes()).hexdigest() != SHA256:
                raise ValueError("Playwright divergente")
            with ZipFile(DRIVER) as wheel:
                wheel.extractall(pasta)
            (pasta / "playwright/driver/node").chmod(0o700)
            sys.path.insert(0, str(pasta))
            _instalacao = temp
        return Path(_instalacao.name)


@contextmanager
def navegador(*, empacotado=False):
    binarios = instalar() if empacotado else None
    from playwright.sync_api import sync_playwright

    with (
        TemporaryDirectory(prefix="openpesados-chrome-") as temp,
        sync_playwright() as play,
    ):
        pasta = Path(temp)
        # O processo que abre páginas externas não recebe o ambiente do banco nem do Cron.
        env = {
            k: os.environ[k]
            for k in ("PATH", "LANG", "TZ", "SSL_CERT_FILE")
            if k in os.environ
        }
        env.update(HOME=temp, TMPDIR=temp)
        if binarios:
            pasta = binarios
            exe = str(pasta / "chromium")
            env.update(
                LD_LIBRARY_PATH=f"{pasta}/al2023/lib:{pasta}",
                FONTCONFIG_PATH=f"{pasta}/fonts",
            )
        else:
            exe = shutil.which("google-chrome") or shutil.which("chromium")
        with play.chromium.launch(
            executable_path=exe,
            env=env,
            args=[
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--no-zygote",
                "--single-process",
                "--in-process-gpu",
                "--disable-webgl",
            ]
            if empacotado
            else [],
        ) as browser:
            yield browser


if __name__ == "__main__":
    preparar()
