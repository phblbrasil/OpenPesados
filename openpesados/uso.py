"""Regras de aplicação. Só saem deste módulo rótulos e evidências padronizadas."""

import re
from typing import NamedTuple
from unicodedata import normalize

VERSAO = 1
LONGA = "Rodoviária de longa distância"
REGIONAL = "Transporte regional"
MINERACAO = "Mineração e operação severa"
CONSTRUCAO = "Construção pesada"
AGRO = "Agronegócio"
CLASSES = (LONGA, REGIONAL, MINERACAO, CONSTRUCAO, AGRO)

# O nome do portal, localização, carroceria cadastrada, marca, eixos e
# quilometragem não são entradas. Um sinal no texto não basta para declarar uso.
USOS = (
    (
        LONGA,
        "Longa distância",
        r"longas? distancias?|longos? (?:percursos?|cursos?|trajetos?)|viage(?:m|ns) longas?|longas? viage(?:m|ns)|rotas? de longa distancia",
    ),
    (
        REGIONAL,
        "Distribuição urbana ou regional",
        r"(?:rotas?|viage(?:m|ns)|transportes?|coletas?|entregas?|distribuicao|distribuicoes|operacoes|operacao|uso|trafego|servicos?) (?:urban[ao]s?|regiona(?:l|is)|loca(?:l|is)|municipa(?:l|is)|dentro da cidade)|perimetro urbano|dentro da cidade|distribuicao de bebidas|ultima milha",
    ),
    (
        MINERACAO,
        "Mineração",
        r"mineracao|mineradoras?|pedreiras?|minas? (?:de (?:ferro|ouro|cobre|carvao|minerio)|a ceu aberto|subterraneas?)|(?:na|da|em) mina(?!s gerais)|minerios?|lavra mineral",
    ),
    (
        MINERACAO,
        "Operação severa",
        r"(?:operacao|operacoes|regime|servico|uso) sever[ao]s?",
    ),
    (
        CONSTRUCAO,
        "Terraplenagem ou obras",
        r"terrapl[ae]nagem|obras? (?:rodoviarias?|pesadas?|de infraestrutura|de pavimentacao)|pavimentacao|construcao (?:civil|pesada)|canteiros? de obras?|usina de asfalto",
    ),
    (
        CONSTRUCAO,
        "Concreto",
        r"concreteiras?|betoneiras?|transporte de concreto|concreto usinado",
    ),
    (
        AGRO,
        "Atividade agrícola",
        r"agronegocio|agropecuaria|agricultura|lavouras?|(?:servico|uso|setor|producao|atividade|implemento|transporte|operacao) agricolas?|safra de (?:soja|milho|cana|graos)|colheita|fazendas?|graneleir[oa]s?|graos|soja|milho|algodao|adubo|fertilizantes?",
    ),
    (
        AGRO,
        "Cana-de-açúcar",
        r"canavieir[oa]s?|cana de acucar|cana picada|usina de cana|setor sucroalcooleiro|(?:transporte de|puxava|puxou|na) cana",
    ),
    (
        AGRO,
        "Pecuária",
        r"boiadeir[oa]s?|gado|pecuaria|transporte de bovinos|suinos|aves vivas",
    ),
)
PARCIAIS = (
    (
        "Carga refrigerada",
        r"camaras? (?:frias?|frigorificas?)|bau (?:frio|refrigerado|frigorifico|com freezer)|frigorific[oa]|carga refrigerada",
    ),
    ("Rodocaçamba", r"rodocacamba|rodo cacamba"),
    ("Sider", r"sider"),
    ("Cegonha", r"cegonha"),
    ("Comércio eletrônico", r"e ?com{1,2}erce|mercado livre"),
    ("Carreta LS", r"carreta ls"),
    ("Tanque", r"tanque|combustiveis|combustivel|produtos quimicos"),
    ("Baú", r"bau"),
    ("Contêiner", r"conteiner(?:es)?|containers?"),
    ("Carga seca", r"cargas? secas?"),
    ("Madeira ou biomassa", r"madeira|biomassa|cavaco|florestal|toras"),
    ("Rodoviário sem distância informada", r"asfalto|rodovias?|estradas?|rodoviario"),
)
IMPLEMENTOS = (
    (
        "Baú refrigerado",
        r"bau (?:frio|refrigerado|frigorifico|com freezer)|camara (?:fria|frigorifica)",
    ),
    ("Sider", r"sider"),
    ("Baú", r"bau(?! de ferramentas)"),
    ("Caçamba", r"cacamba|basculante(?! de cabine)"),
    ("Pipa", r"caminhao pipa|tanque pipa|pipa de agua"),
    ("Guindaste", r"munck|guindauto|guindaste"),
    ("Poliguindaste", r"poli ?guindaste|roll on roll off"),
    ("Plataforma de guincho", r"guincho plataforma|plataforma de guincho"),
    ("Compactador", r"compactador de (?:lixo|residuos)"),
)
HISTORICO = re.compile(
    r"\b(?:trabalh(?:ou|ava|ando|a)|oper(?:ou|ava|ando)|rod(?:ou|avam?|ando)|andava|pux(?:ou|avam?|ando|a)|carreg(?:ou|avam?|ando)|transport(?:ou|avam?|ando|a)|(?:utilizad|usad)[oa] (?:somente |exclusivamente )?(?:em|na|no|para|com|pelo|pela)|atu(?:ou|ava)|prestava servico|fazia|fazendo|era d[aeo]|veio d[aeo]|proveniente d[aeo]|procedente d[aeo]|ex frota|desde (?:novo|zero)|sempre (?:em|na|no)|uso (?:anterior|exclusivo)|ultimo servico|aplicacao anterior|historico de uso)\b"
)
NEGACAO = re.compile(
    r"\b(?:nao|nem|nunca|jamais|nada de|sem (?:uso|historico|passagem|ter)|livre de|exceto|fora de cogitacao|zero km|0 km|0km)\b"
)
PUBLICIDADE = re.compile(
    r"\b(?:ideal|indicad[oa]|indica(?:da|do)s|recomendad[oa]|perfeit[oa]|projetad[oa]|preparad[oa] para|pront[oa] (?:para|pra)|vocacao|vocacional|versatil|versatilidade|adaptacao|gama de implementos|excelente (?:opcao|para)|performance|desempenho|armazenamento|setores|referencia em|suporta|capaz de|apto|se voce|sua (?:empresa|frota)|atende|adequad[oa]|pode(?:ra)?|serve para|feito para|propri[oa] para|plano safra|financiamento|parcela|solucao para|pensad[oa] para|desenvolvid[oa] para|aplicacoes|qualquer|aceito|aceitamos|troco|troca|opcionais|vendemos|disponivel para)\b"
)
# O equipamento especializado descreve a montagem, não atesta uso anterior.
EQUIPAMENTO = re.compile(r"betoneira|canavieir|boiadeir|graneleir")
ROTULO = re.compile(
    r"(?:^|\b)(?:aplicacao|tipo de uso|uso|atividade)(?: do veiculo)?\s*$"
)
EXCLUIR = re.compile(
    r"\b(?:telefone|endereco|bairro|avenida|rua|cep|vendedor|comercio|pecas|locacao de|seminovos|loja|compativel|opcao de|opcao para|possibilidade|adaptacao|ou caminhao|sem implemento|sem carroceria)\b"
)


def contexto(trecho, m):
    prefixo = trecho[: m.start()]
    antes = prefixo[-85:]
    # Separar a declaração de utilização de uma observação anterior sobre
    # a loja, o financiamento ou a condição do veículo.
    acao = re.search(r"\b(?:puxavam?|puxou|trabalhou|transportava)\b", antes)
    if acao and not NEGACAO.search(antes[: acao.start()][-24:]):
        antes = antes[acao.start() :]
    if (
        EXCLUIR.search(antes[-42:])
        or PUBLICIDADE.search(prefixo[-200:])
        or NEGACAO.search(antes)
        or re.match(r" (?:nao|nunca|jamais)\b", trecho[m.end() :])
    ):
        return ""
    if re.search(
        r"\b(?:sem|ou|para receber|para montar|preparado para|adaptado para)(?: uma?)? $",
        antes,
    ):
        return ""
    if HISTORICO.search(antes) or re.match(r"puxou |puxava ", m[0]):
        return "historico"
    if ROTULO.search(antes) or (
        EQUIPAMENTO.match(m[0]) and not antes.endswith("para ")
    ):
        return "indicio"
    return "mencao"


class Resultado(NamedTuple):
    situacao: str
    aplicacao: str = ""
    hipotese: str = ""
    evidencia: str = ""


def normalizar(s):
    s = normalize("NFKD", s.casefold()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^\w\s]", " ", s).split())


def classificacao(descricao):
    if not descricao or not descricao.strip():
        return Resultado("sem_descricao")
    declaradas = {}
    indicios = {}
    parciais = {}
    montagens = {}
    for frase in re.split(
        r"[\n\r.;!?|•]+|\b(?:mas|porém)\b",
        descricao,
        flags=re.IGNORECASE,
    ):
        trecho = normalizar(frase)
        if not trecho:
            continue
        # A menção explícita a cargas de setores diferentes não estabelece
        # qual atividade predominou ao longo do uso do caminhão.
        misto = re.search(
            r"\b(?:terra|areia|brita) e (?:soja|milho|graos)\b|\b(?:soja|milho|graos) e (?:terra|areia|brita)\b",
            trecho,
        )
        if misto and contexto(trecho, misto) == "historico":
            parciais["Carga mista de grãos e material a granel"] = None
            trecho = trecho[: misto.start()] + trecho[misto.end() :]
        for classe, rotulo, padrao in USOS:
            for m in re.finditer(rf"\b(?:{padrao})\b", trecho):
                contexto_uso = contexto(trecho, m)
                if contexto_uso == "historico":
                    declaradas.setdefault(classe, rotulo)
                elif contexto_uso == "indicio":
                    indicios.setdefault(classe, rotulo)
        for rotulo, padrao in PARCIAIS:
            for m in re.finditer(rf"\b(?:{padrao})\b", trecho):
                if contexto(trecho, m) == "historico":
                    parciais[rotulo] = None
        for rotulo, padrao in IMPLEMENTOS:
            for m in re.finditer(rf"\b(?:{padrao})\b", trecho):
                if contexto(trecho, m) and not re.search(
                    r"\b(?:cabine|cabina|banco|painel|chave|motor|vidro|kit|para|para implementar|poli) $",
                    trecho[: m.start()],
                ):
                    montagens[rotulo] = None
    sinais = declaradas or indicios
    if len(sinais) > 1:
        return Resultado("conflito", evidencia=" / ".join(sorted(sinais.values())))
    if declaradas:
        classe, rotulo = next(iter(declaradas.items()))
        return Resultado("declarada", aplicacao=classe, evidencia=rotulo)
    if indicios:
        classe, rotulo = next(iter(indicios.items()))
        return Resultado("indicio", hipotese=classe, evidencia=rotulo)
    if parciais:
        return Resultado("uso_parcial", evidencia=" / ".join(parciais))
    if montagens:
        if "Baú refrigerado" in montagens or "Sider" in montagens:
            montagens.pop("Baú", None)
        return Resultado("implemento", evidencia=" / ".join(montagens))
    return Resultado("sem_evidencia")
