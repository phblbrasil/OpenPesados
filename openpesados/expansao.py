"""Reserva da estação para o catálogo ampliado. Mesmas chaves de visita da nuvem."""

from datetime import datetime

from .historico import FUSO


def diaria(dia):
    from . import (
        compradores,
        fotos_friobom,
        iprf,
        iprf_v3,
        marcas,
        ofertas_friobom,
        serie_friobom,
    )

    # Os ZIPs são baixados pelo timer do RENAVAM. Os pesos ficam congelados.
    print(iprf.nuvem(dia), flush=True)
    print(compradores.nuvem(dia, reserva=True), flush=True)
    print(marcas.nuvem(dia, janela=600, somente_expansao=True), flush=True)
    print(iprf_v3.rotina_mercado(dia), flush=True)
    serie_friobom.atualizar()
    print("Triagem Friobom", serie_friobom.monitorar(), flush=True)
    print("Ofertas locais Friobom", ofertas_friobom.monitorar(dia), flush=True)
    print("Triagem visual Friobom", fotos_friobom.monitorar(dia), flush=True)


def leiloes():
    from . import arquivos_leiloes, coleta_pregoes, historico_leiloes

    for coleta in (historico_leiloes, arquivos_leiloes, coleta_pregoes):
        print(coleta.__name__, coleta.nuvem(), flush=True)


if __name__ == "__main__":
    import argparse

    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rotina", choices=["diaria", "leiloes"])
    load_dotenv(".env.local", interpolate=False)
    if parser.parse_args().rotina == "diaria":
        diaria(datetime.now(FUSO).date().isoformat())
    else:
        leiloes()
