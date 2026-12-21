"""UF de registro no Renavam ou de localização informada no anúncio."""

from unicodedata import normalize

ESTADOS = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}
SIGLAS = {
    normalize("NFKD", nome).encode("ascii", "ignore").decode().upper(): uf
    for uf, nome in ESTADOS.items()
}
SIGLAS["Sem Informação"] = "NI"
REGIOES = {
    uf: regiao
    for regiao, estados in {
        "Norte": "AC AM AP PA RO RR TO",
        "Nordeste": "AL BA CE MA PB PE PI RN SE",
        "Centro-Oeste": "DF GO MS MT",
        "Sudeste": "ES MG RJ SP",
        "Sul": "PR RS SC",
    }.items()
    for uf in estados.split()
}
