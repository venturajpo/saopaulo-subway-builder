"""Matriz de deslocamento casa→trabalho entre municípios, Censo 2010 (amostra).

O Censo 2022 diz quantos trabalhadores de cada município trabalham em outro
município, mas ainda não publicou para qual. A amostra de 2010 tem essa resposta
por pessoa (V0660 = 3 "em outro município" e V6604 = município de trabalho), com
peso amostral (V0010). Aqui ela vira uma matriz município × município, usada só
como proporção entre destinos: os totais continuam os de 2022.

Layout (Documentação dos microdados da amostra 2010, arquivo de pessoas):
  V0001 UF 1–2 · V0002 município 3–7 · V0010 peso 29–44 (13 decimais)
  V0660 onde trabalha 328 · V6602 UF de trabalho 329–335 · V6604 município de trabalho 336–342
"""
import io
import json
import zipfile
from collections import defaultdict

import config as C
from .common import log

FILES = (("SP1.zip", "Amostra_Pessoas_35_outras.txt"), ("SP2_RM.zip", "Amostra_Pessoas_35_RMSP.txt"))


def _norm(code):
    """Códigos de município de 2010 vêm com 7 dígitos (UF + 5); devolve int de 7 dígitos."""
    code = code.strip()
    return int(code) if code.isdigit() and len(code) == 7 else None


def build():
    """{(origem, destino): trabalhadores} para todos os pares (inclusive origem == destino)."""
    flows = defaultdict(float)
    n = 0
    for zname, member in FILES:
        with zipfile.ZipFile(C.RAW / "censo2010" / zname) as z:
            name = next(m for m in z.namelist() if m.endswith(member))
            with z.open(name) as fh:
                for line in io.TextIOWrapper(fh, encoding="latin-1"):
                    where = line[327]
                    if where not in "23":
                        continue
                    orig = int(line[0:7])
                    w = int(line[28:44]) / 1e13
                    if where == "2":
                        dest = orig
                    else:
                        dest = _norm(line[335:342])
                        if dest is None:
                            continue
                    flows[(orig, dest)] += w
                    n += 1
    log(f"Censo 2010: {n:,} pessoas da amostra que trabalham fora de casa, "
        f"{sum(flows.values()):,.0f} trabalhadores expandidos, {len(flows):,} pares de municípios")
    return flows


def load():
    """Matriz em cache (data/work/<código>/od2010.json)."""
    path = C.WORK / "od2010.json"
    if not path.exists():
        flows = build()
        path.write_text(json.dumps([[o, d, round(w, 1)] for (o, d), w in flows.items()]))
    return {(o, d): w for o, d, w in json.loads(path.read_text())}
