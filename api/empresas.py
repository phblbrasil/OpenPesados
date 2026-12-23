from openpesados.aplicacoes import atualizar_empresas
from openpesados.servidor import Rotina


class handler(Rotina):
    executar = staticmethod(atualizar_empresas)
