from openpesados.postgres import coletar_regional
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(coletar_regional)
