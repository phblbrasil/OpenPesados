"""Treino offline congelado. Nenhum registro posterior a dezembro de 2024."""

import hashlib
import io
import math
import zipfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from . import iprf
from . import iprf_v2 as v2
from . import validacao as v

FONTE = (
    "https://ftp.ibge.gov.br/Pib_Municipios/2017/base/base_de_dados_2010_2017_txt.zip"
)
SHA = "71ac6c22f39c38ecb59d44a532f8a04c2eddad3337cac3ad6f6ff5487fa5bb6d"
GRUPOS = {
    "Administração": "Administração e serviços públicos",
    "Demais": "Serviços e comércio",
    "Comércio": "Serviços e comércio",
    "Agricultura": "Agropecuária, floresta e pesca",
    "Pecuária": "Agropecuária, floresta e pesca",
    "Produção": "Agropecuária, floresta e pesca",
    "Indústrias de transformação": "Transformação e construção",
    "Construção": "Transformação e construção",
    "Indústrias extrativas": "Indústrias extrativas",
    "Eletricidade": "Energia e saneamento",
}


def perfis():
    arquivo = Path(".local/v2/ibge.zip")
    if not arquivo.is_file():
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(FONTE, timeout=90) as resposta:
            dados = resposta.read()
        if hashlib.sha256(dados).hexdigest() != SHA:
            raise ValueError("Arquivo do IBGE alterado")
        arquivo.write_bytes(dados)
    if hashlib.sha256(arquivo.read_bytes()).hexdigest() != SHA:
        raise ValueError("Rever cópia local do IBGE")
    saida = {}
    with zipfile.ZipFile(arquivo) as z:
        (nome,) = [x for x in z.namelist() if x.endswith(".txt")]
        with io.TextIOWrapper(z.open(nome), encoding="cp1252") as f:
            for l in f:
                if l[:4] == "2017":
                    codigo = l[46:53]
                    atividade = l[1055:1149].strip()
                    (setor,) = [
                        s
                        for prefixo, s in GRUPOS.items()
                        if atividade.startswith(prefixo)
                    ]
                    if not codigo.isdigit() or codigo in saida:
                        raise ValueError("Código IBGE inválido")
                    saida[codigo] = setor
    if len(saida) != 5570:
        raise ValueError("Base do IBGE incompleta")
    return saida


def atributos(r):
    return [
        math.log1p(r.frota),
        math.log1p(r.quatro),
        r.anos_limitados / r.validos,
        r.um_ou_menos / r.validos,
        r.coincidencias / (r.exposicao + 10),
        float(bool(r.exposicao)),
    ]


def historico(db, modelos):
    dados = []
    anos = range(2020, int(v.CORTE[:4]) + 1)
    anterior = None
    locais = set()
    for ano in anos:
        mes = f"{ano}-12"
        atual = iprf.carregar(db, mes)
        cidades, detalhe = v.edicao(db, mes, modelos)
        if anterior:
            novos = v.fabricados(mes, modelos, detalhe)
            for p in v.observar(anterior, anterior, atual, novos, cidades, locais):
                if p.substituicao is not None:
                    dados.append((ano, anterior[p.codigo, p.modelo], p))
        anterior, locais = atual, cidades
    base = [r for r in atual.values() if r.i and r.pontos is not None and r.frota]
    return dados, base


def ajustar(treino, base, perfis, teste, modelos):
    import numpy as np
    from scipy.sparse import csr_matrix, hstack
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    amostra = [
        (a, r, int(getattr(p, teste) > 0))
        for a, r, p in treino
        if getattr(p, teste) is not None
    ]
    if any(a > 2024 for a, _, _ in amostra):
        raise ValueError("Desfecho posterior ao corte")
    n = len(amostra)
    y = np.array([t for _, _, t in amostra])
    regs = [r for _, r, _ in amostra] + base
    x = np.array([atributos(r) for r in regs])
    scaler = StandardScaler().fit(x[:n])
    z = scaler.transform(x)
    areas = sorted(set(perfis.values()))
    segmentos = [perfis.get(r.codigo, "Sem perfil") for r in regs]
    colunas = [
        [str(r.i) for r in regs],
        segmentos,
        [f"{r.i}/{s}" for r, s in zip(regs, segmentos)],
    ]
    # Efeito comum e desvios L2 por modelo, setor e cruzamento com suporte.
    design = [csr_matrix(z)]
    efeitos = []
    encoders = []
    escores = []
    for j, chaves in enumerate(colunas):
        cont = Counter(zip(chaves[:n], y))
        validas = sorted(
            k
            for k in set(chaves[:n])
            if min(cont[k, 0], cont[k, 1]) >= v.MINIMO and "Sem perfil" not in k
        )
        efeitos.append((validas, cont))
        enc = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(
            np.array(chaves[:n])[:, None]
        )
        if j < 2:
            encoders.append(enc.transform(np.array(chaves)[:, None]))
        for k in validas:
            indicador = (np.array(chaves) == k).astype(float)[:, None]
            design.append(csr_matrix(indicador * np.column_stack((np.ones(len(z)), z))))
        if j in (0, 2):
            matriz = hstack(design, format="csr")
            log = LogisticRegression(C=0.1, max_iter=1000, tol=1e-7).fit(matriz[:n], y)
            escores.append(log.predict_proba(matriz[n:])[:, 1])
    arvores = np.column_stack([z, *encoders])
    for estimador in (
        RandomForestClassifier(
            n_estimators=180,
            min_samples_leaf=25,
            max_features="sqrt",
            random_state=42,
            n_jobs=2,
        ),
        HistGradientBoostingClassifier(
            max_iter=100,
            max_leaf_nodes=12,
            min_samples_leaf=40,
            l2_regularization=2,
            learning_rate=0.06,
            early_stopping=False,
            random_state=42,
        ),
    ):
        estimador.fit(arvores[:n], y)
        escores.append(estimador.predict_proba(arvores[n:])[:, 1])
    if not np.isfinite(escores).all():
        raise ValueError("Previsão inválida")
    b = np.r_[log.intercept_, log.coef_.ravel()]
    p = len(v2.CAMPOS) + 1
    geral = b[:p]
    mapa = {}
    pos = p
    for j, (validas, _) in enumerate(efeitos):
        for k in validas:
            mapa[j, k] = b[pos : pos + p]
            pos += p
    pesos = []
    for i in range(1, len(modelos) + 1):
        for s in areas:
            chaves = [str(i), s, f"{i}/{s}"]
            beta = geral.copy()
            ativos = []
            for j, k in enumerate(chaves):
                if (j, k) in mapa:
                    beta += mapa[j, k]
                    ativos.append(["modelo", "perfil", "interação"][j])
            cont = efeitos[2][1]
            k = chaves[2]
            pesos.append(
                [
                    i,
                    s,
                    int(cont[k, 0] + cont[k, 1]),
                    int(cont[k, 1]),
                    " + ".join(["global", *ativos]),
                    *beta.round(8).tolist(),
                ]
            )
    return {
        "n": n,
        "positivos": int(y.sum()),
        "media": scaler.mean_.tolist(),
        "escala": scaler.scale_.tolist(),
        "pesos": pesos,
        "scores": np.column_stack(escores).round(9).tolist(),
    }


def treinar():
    import sklearn
    from threadpoolctl import threadpool_limits

    from .postgres import transacao

    perf = perfis()
    with transacao() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        modelos = db.execute(
            "SELECT modelos FROM renavam_edicoes WHERE mes=%s", (v.CORTE,)
        ).fetchone()[0]
        treino, base = historico(db, modelos)
    print(len(treino), len(base), flush=True)
    saida = {
        "corte": v.CORTE,
        "modelos": modelos,
        "versao": v2.VERSAO,
        "sklearn": sklearn.__version__,
        "fonte": FONTE,
        "sha": SHA,
        "locais": [[r.codigo, r.i, perf.get(r.codigo, "Sem perfil")] for r in base],
    }
    with threadpool_limits(limits=2):
        for teste in v.TESTES:
            saida[teste] = ajustar(treino, base, perf, teste, modelos)
            print(teste, saida[teste]["n"], saida[teste]["positivos"], flush=True)
    return saida


if __name__ == "__main__":
    import argparse

    from dotenv import load_dotenv

    from .lacunas import compactar

    parser = argparse.ArgumentParser()
    parser.add_argument("--publicar", action="store_true")
    args = parser.parse_args()
    load_dotenv(".env.local", interpolate=False)
    dados = treinar()
    destino = Path(".local/v2/treino.json.gz")
    destino.write_bytes(compactar(dados))
    if args.publicar:
        v2.publicar(dados)
