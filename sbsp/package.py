"""Etapa 6: config.json, miniatura .svg e o .zip para importar no Railyard."""
import json
import zipfile

import numpy as np
import shapely

import config as C
from .common import log


def thumbnail():
    with open(C.OUT / "roads.geojson") as f:
        roads = json.load(f)["features"]
    x0, y0, x1, y1 = C.BBOX
    k = np.cos(np.radians((y0 + y1) / 2))
    W = 600
    H = int(W * (y1 - y0) / ((x1 - x0) * k))

    def path(coords):
        line = shapely.simplify(shapely.LineString(coords), (x1 - x0) / W)
        pts = [f"{(x - x0) / (x1 - x0) * W:.0f},{(y1 - y) / (y1 - y0) * H:.0f}" for x, y in line.coords]
        return "M" + "L".join(pts)

    style = {"highway": ("#e8a33d", 1.6)}
    lines = []
    for cls, (color, width) in style.items():
        d = "".join(path(f["geometry"]["coordinates"]) for f in roads if f["properties"]["roadClass"] == cls)
        lines.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
                     f'stroke-linecap="round" stroke-linejoin="round"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
           f'<rect width="{W}" height="{H}" fill="#1d2230"/>{"".join(reversed(lines))}</svg>')
    (C.OUT / f"{C.CODE}.svg").write_text(svg)


def run():
    meta = json.loads((C.WORK / "demand_meta.json").read_text())
    cfg = {
        "name": C.NAME, "code": C.CODE, "description": C.DESCRIPTION,
        "population": meta["population"], "country": C.COUNTRY,
        "bbox": list(C.BBOX), "creator": C.CREATOR, "version": C.VERSION,
        "minZoom": C.MIN_ZOOM, "initialViewState": C.INITIAL_VIEW,
    }
    (C.OUT / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    thumbnail()
    files = ["config.json", "demand_data.json", "roads.geojson", "runways_taxiways.geojson",
             "buildings_index.bin", "ocean_depth_index.json", f"{C.CODE}.pmtiles", f"{C.CODE}.svg"]
    zpath = C.OUT.parent / f"{C.CODE}-sao-paulo-{C.VERSION}.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in files:
            p = C.OUT / name
            if not p.exists():
                raise FileNotFoundError(f"faltou {p} — rode as etapas anteriores")
            # pmtiles já é comprimido por dentro
            z.write(p, arcname=name,
                    compress_type=zipfile.ZIP_STORED if name.endswith(".pmtiles") else zipfile.ZIP_DEFLATED)
    log(f"pacote pronto: {zpath} ({zpath.stat().st_size / 1e6:.0f} MB)")
    # o registro do Railyard exige um manifest.json anexado à Release junto com o .zip
    manifest = {"id": C.REGISTRY_ID, "name": C.NAME, "version": C.VERSION,
                "dependencies": {"subway-builder": C.GAME_VERSION_RANGE}}
    mpath = C.OUT.parent / "manifest.json"
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    log(f"manifest da Release: {mpath}")
    log("Importe no Railyard (Import → escolha o .zip) e ative o mapa.")
