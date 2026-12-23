from openpesados.aplicacoes import nuvem
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(nuvem)
