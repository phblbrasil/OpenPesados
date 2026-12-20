from openpesados.postgres import coletar_top20
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(coletar_top20)
