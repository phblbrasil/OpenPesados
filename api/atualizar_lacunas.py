from openpesados.lacunas import atualizar
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(atualizar)
