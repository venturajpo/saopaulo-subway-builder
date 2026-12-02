"""Gera o mapa de São Paulo para o Subway Builder.

Uso:
    python run.py              # todas as etapas
    python run.py demanda      # só uma etapa (download, osm, costa, profundidade, geo, tiles, demanda, pacote)
    python run.py tiles pacote # várias etapas
"""
import sys
import time

from sbsp import coast, demand, depth, download, geo, osm, package, tiles
from sbsp.common import log

STEPS = {
    "download": download.run,
    "osm": osm.run,
    "costa": coast.run,
    "profundidade": depth.run,
    "geo": geo.run,
    "tiles": tiles.run,
    "demanda": demand.run,
    "pacote": package.run,
}

if __name__ == "__main__":
    chosen = sys.argv[1:] or list(STEPS)
    bad = [s for s in chosen if s not in STEPS]
    if bad:
        sys.exit(f"etapa desconhecida: {', '.join(bad)}. Opções: {', '.join(STEPS)}")
    t0 = time.time()
    for s in chosen:
        log(f"=== {s} ===")
        STEPS[s]()
    log(f"pronto em {(time.time() - t0) / 60:.1f} min")
