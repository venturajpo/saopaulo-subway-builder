"""Áreas de ponderação do Censo 2022 (resultados da amostra, publicados em 2026).

- Composição: a que área de ponderação pertence cada setor censitário.
- Tabela 10.1: ocupados de 10 anos ou mais, por local de trabalho, em cada área:
  no domicílio, no município fora do domicílio, em outro município...

Viajantes de cada área = trabalham fora de casa no próprio município + em outro
município (a mesma conta da tabela municipal 10329, agora numa área bem menor:
a capital tem 332 áreas).
"""
import pickle

import config as C
from .common import log

DIR = "censo2022amostra"


def _rows(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    return wb.active.iter_rows(values_only=True)


def load():
    """{"setor": {cd_setor(str): ap(int)}, "ap": {ap: (viajantes, fração no próprio município)}}"""
    cache = C.WORK / "areas_ponderacao.pkl"
    if cache.exists():
        with open(cache, "rb") as f:
            return pickle.load(f)
    setor = {}
    for r in _rows(C.RAW / DIR / "composicao_areas.xlsx"):
        if r and isinstance(r[0], int) and str(r[0]).startswith("35"):
            setor[str(r[0])] = int(r[2])
    ap = {}
    for r in _rows(C.RAW / DIR / "XLS" / "Tab10_1.xlsx"):
        if not r or not isinstance(r[2], int) or not str(r[2]).startswith("35"):
            continue
        own = r[13] if isinstance(r[13], (int, float)) else 0
        other = r[16] if isinstance(r[16], (int, float)) else 0
        if own + other > 0:
            ap[int(r[2])] = (float(own + other), own / (own + other))
    data = {"setor": setor, "ap": ap}
    with open(cache, "wb") as f:
        pickle.dump(data, f)
    log(f"áreas de ponderação (Censo 2022): {len(set(setor.values())):,} áreas em SP, {len(setor):,} setores, "
        f"{len(ap):,} com ocupados por local de trabalho")
    return data
