from openpesados.iprf_v3 import rotina_mercado
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(rotina_mercado)
