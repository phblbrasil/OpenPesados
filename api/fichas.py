from openpesados.postgres import coletar_complementares
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(coletar_complementares)
