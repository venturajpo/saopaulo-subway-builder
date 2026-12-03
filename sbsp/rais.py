"""Empregos formais por CEP e atividade: RAIS 2025 (Ministério do Trabalho), estabelecimentos.

Cada estabelecimento traz município, CEP, classe CNAE e vínculos ativos em 31/12. A RAIS
conta o vínculo no endereço declarado do estabelecimento. Duas exceções vão para um
"bolo" do município, espalhado como os empregos sem registro (pelos endereços de trabalho
do CNEFE), em vez de ficarem num único CEP:
  - serviços prestados no cliente: locação de mão de obra (CNAE 78), vigilância (80) e
    limpeza/facilities (81) — o trabalhador fica na empresa contratante;
  - administração pública (84) acima de ACIMA_DE vínculos num endereço, e qualquer
    estabelecimento acima de MUITO_GRANDE: órgãos que declaram todo o quadro na sede.
"""
import csv
import io
import subprocess
from collections import defaultdict

import config as C
from .common import log

DEPLOYED = {"78", "80", "81"}
ACIMA_DE = 2000
MUITO_GRANDE = 10000

# grupos de atividade (pela divisão CNAE, 2 dígitos) usados para escolher o tipo de prédio
GROUPS = [
    ("agro", range(1, 4)), ("industria", range(5, 40)), ("escritorio", range(41, 44)),
    ("comercio", (45, 47)), ("deposito", (46,)), ("deposito", range(49, 54)), ("comercio", range(55, 57)),
    ("escritorio", range(58, 84)), ("escritorio", (84,)), ("ensino", (85,)), ("saude", range(86, 89)),
    ("comercio", range(90, 94)), ("religioso", ()), ("escritorio", (94,)), ("comercio", (95, 96)),
    ("domestico", (97,)), ("escritorio", (99,)),
]
DIV_GROUP = {}
for g, divs in GROUPS:
    for d in divs:
        DIV_GROUP.setdefault(d, g)


def group_of(cnae):
    cnae = cnae.strip()
    if cnae.startswith("9491"):  # organizações religiosas
        return "religioso"
    return DIV_GROUP.get(int(cnae[:2]) if cnae[:2].isdigit() else 0, "escritorio")


def load(mun_codes):
    """({(cep8, município, grupo): vínculos}, {município: vínculos para o bolo do município})."""
    path = C.RAW / "rais" / C.RAIS_ESTAB_FILE
    by6 = {m // 10: m for m in mun_codes}
    proc = subprocess.Popen(["7z", "e", "-so", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    rd = csv.reader(io.TextIOWrapper(proc.stdout, encoding="latin-1", newline=""))
    head = next(rd)
    col = {h: i for i, h in enumerate(head)}
    i_uf, i_mun, i_cep, i_cnae, i_vinc = (col[k] for k in (
        "UF - Código", "Município - Código", "CEP Estab", "CNAE 2.0 Subclasse - Codigo", "Qtd Vínculos Ativos"))
    jobs, pool = defaultdict(float), defaultdict(float)
    n_est = n_pool = 0
    for r in rd:
        if r[i_uf] != "35":
            continue
        m = by6.get(int(r[i_mun])) if r[i_mun].isdigit() else None
        v = int(r[i_vinc]) if r[i_vinc].isdigit() else 0
        if m is None or v <= 0:
            continue
        cnae = r[i_cnae].strip()
        div = cnae[:2]
        n_est += 1
        if div in DEPLOYED:
            pool[m] += v
            n_pool += v
            continue
        cap = ACIMA_DE if div == "84" else MUITO_GRANDE
        if v > cap:
            pool[m] += v - cap
            n_pool += v - cap
            v = cap
        cep = "".join(ch for ch in r[i_cep] if ch.isdigit()).zfill(8)
        jobs[(cep, m, group_of(cnae))] += v
    proc.wait()
    total = sum(jobs.values()) + n_pool
    log(f"RAIS 2025: {n_est:,} estabelecimentos no mapa, {total:,.0f} vínculos ativos; "
        f"{n_pool:,.0f} ({n_pool / total:.0%}) vão para o bolo do município "
        f"(terceirizados no cliente e sedes muito grandes)")
    return jobs, pool
