"""Etapa 2b: monta o mar a partir da linha de costa do OSM.

No OSM o oceano não é um polígono: só existe a linha de costa (natural=coastline),
desenhada com a terra à esquerda e o mar à direita. Aqui a área do mapa é
cortada pelas linhas de costa e cada pedaço é classificado como terra ou mar.
"""
import pickle

import numpy as np
import osmium
import shapely
from scipy.spatial import cKDTree

import config as C
from .common import log


def read_coastlines(region):
    x0, y0, x1, y1 = region.bounds
    idx_file = C.WORK / "coast_locations.idx"
    C.WORK.mkdir(parents=True, exist_ok=True)
    fp = (osmium.FileProcessor(str(C.RAW / "sudeste-latest.osm.pbf"))
          .with_locations(f"sparse_file_array,{idx_file}")
          .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
          .with_filter(osmium.filter.TagFilter(("natural", "coastline"))))
    lines = []
    log("lendo a linha de costa do OpenStreetMap (leva alguns minutos)...")
    for w in fp:
        try:
            coords = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            continue
        if len(coords) < 2:
            continue
        xs, ys = zip(*coords)
        if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
            continue
        lines.append(coords)
    idx_file.unlink(missing_ok=True)
    return lines


def sea_polygons(lines, region):
    # segmentos com direção, para saber de que lado fica o mar
    segs = []
    for c in lines:
        a = np.asarray(c)
        segs.append(np.hstack([a[:-1], a[1:]]))
    segs = np.vstack(segs)
    mid = (segs[:, :2] + segs[:, 2:]) / 2
    tree = cKDTree(mid)

    clipped = shapely.intersection(np.array([shapely.LineString(c) for c in lines], dtype=object), region)
    noded = shapely.union_all(np.append(clipped[~shapely.is_empty(clipped)], region.boundary))
    faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(noded)))

    rng = np.random.default_rng(0)
    sea = []
    for f in faces:
        # vota com vários pontos dentro do pedaço: mar fica à direita da costa
        pts = [shapely.point_on_surface(f)]
        minx, miny, maxx, maxy = f.bounds
        cand = np.column_stack([rng.uniform(minx, maxx, 200), rng.uniform(miny, maxy, 200)])
        inside = shapely.contains_xy(f, cand[:, 0], cand[:, 1])
        pts += list(shapely.points(cand[inside][:20]))
        votes = 0
        for p in pts:
            px, py = p.x, p.y
            _, k = tree.query((px, py), k=8)
            best, side = np.inf, 0.0
            for i in np.atleast_1d(k):
                ax, ay, bx, by = segs[i]
                dx, dy = bx - ax, by - ay
                t = np.clip(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy + 1e-30), 0, 1)
                d = (ax + t * dx - px) ** 2 + (ay + t * dy - py) ** 2
                if d < best:
                    best, side = d, dx * (py - ay) - dy * (px - ax)
            votes += 1 if side < 0 else -1
        if votes > 0:
            sea.append(f)
    return shapely.union_all(sea) if sea else shapely.GeometryCollection()


def run():
    m = 0.02
    bx0, by0, bx1, by1 = C.BBOX
    region = shapely.box(bx0 - m, by0 - m, bx1 + m, by1 + m)
    lines = read_coastlines(region)
    log(f"{len(lines)} trechos de costa na área")
    sea = sea_polygons(lines, region) if lines else shapely.GeometryCollection()
    sea = sea.intersection(shapely.box(*C.BBOX))
    km2 = shapely.area(sea) * (111.32 ** 2) * np.cos(np.radians((by0 + by1) / 2))
    log(f"mar: {km2:,.0f} km² ({km2 / ((bx1 - bx0) * (by1 - by0) * 111.32 ** 2 * np.cos(np.radians((by0 + by1) / 2))):.0%} do mapa)")
    with open(C.WORK / "sea.pkl", "wb") as f:
        pickle.dump(shapely.to_wkb(sea), f)
