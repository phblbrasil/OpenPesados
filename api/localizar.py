from openpesados.postgres import localizar
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(localizar)
