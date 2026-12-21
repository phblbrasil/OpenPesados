from openpesados.postgres import coletar_axor
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(coletar_axor)
