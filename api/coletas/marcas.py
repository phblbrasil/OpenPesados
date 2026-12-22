from openpesados.marcas import nuvem
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(nuvem)
