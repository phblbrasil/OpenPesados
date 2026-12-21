from openpesados.postgres import coletar_frotistas
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(coletar_frotistas)
