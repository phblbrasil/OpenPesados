from openpesados.renavam import nuvem
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(nuvem)
