"""Etapa 3: roads.geojson, runways_taxiways.geojson e buildings_index.bin."""
import gzip
import json
import math
import pickle
import struct

import numpy as np
import shapely
from shapely.geometry import box, mapping

import config as C
from .common import LocalProj, log

ROAD_CLASS = {"motorway": "highway", "trunk": "highway", "primary": "major", "secondary": "major"}
GEOJSON_ROADS = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
                 "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified", "residential"}


def _round(v):
    return round(v, 6)


def write_roads(osm):
    clip = box(*C.BBOX)
    feats = []
    for r in osm["roads"]:
        if r["highway"] not in GEOJSON_ROADS:
            continue
        # tira os vértices que desviam menos de ~2 m da linha (as pontas ficam,
        # então os cruzamentos continuam ligados): metade dos pontos, menos memória
        g = shapely.simplify(shapely.LineString(r["coords"]), C.ROAD_SIMPLIFY_M / 111_000)
        if not clip.contains(g):
            g = g.intersection(clip)
            if g.is_empty:
                continue
        props = {"roadClass": ROAD_CLASS.get(r["highway"], "minor"),
                 "structure": "bridge" if r["bridge"] else "tunnel" if r["tunnel"] else "normal",
                 "name": r["name"]}
        parts = [g] if g.geom_type == "LineString" else [p for p in getattr(g, "geoms", []) if p.geom_type == "LineString"]
        for p in parts:
            feats.append({"type": "Feature", "properties": props,
                          "geometry": {"type": "LineString",
                                       "coordinates": [[_round(x), _round(y)] for x, y in p.coords]}})
    with open(C.OUT / "roads.geojson", "w") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"))
    log(f"roads.geojson: {len(feats)} trechos de rua")


def write_runways(osm):
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)
    clip = box(*C.BBOX)
    feats = []
    for a in osm["aeroways"]:
        if "coords" in a:
            width = a.get("width") or (45.0 if a["aeroway"] == "runway" else 20.0)
            g = proj.geom_inv(proj.geom_fwd(shapely.LineString(a["coords"])).buffer(width / 2, cap_style="flat"))
        else:
            g = shapely.from_wkb(a["wkb"])
        g = g.intersection(clip)
        if g.is_empty:
            continue
        polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
        for p in polys:
            feats.append({"type": "Feature",
                          "properties": {"roadType": a["aeroway"], "z_order": 0, "osm_way_id": str(a["id"]), "area": 0},
                          "geometry": json.loads(json.dumps(mapping(shapely.set_precision(p, 1e-6))))})
    with open(C.OUT / "runways_taxiways.geojson", "w") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"))
    log(f"runways_taxiways.geojson: {len(feats)} pistas/taxiways")


# --------------------------------------------------------------------------- prédios
def load_buildings(with_type=False):
    """Retorna (ids, alturas, subsolos, polígonos lon/lat) só dos prédios dentro do mapa;
    com `with_type`, também o tipo do prédio no OSM (`building=*`, ou amenity/shop)."""
    with open(C.WORK / "osm_buildings.pkl", "rb") as f:
        raw = pickle.load(f)
    ids = np.array([r[0] for r in raw], dtype=np.int64)
    btype = np.array([(r[4] if len(r) > 4 else "") or "" for r in raw], dtype=object) if with_type else None
    heights = np.array([r[1] if r[1] else np.nan for r in raw], dtype=float)
    under = np.array([r[2] if r[2] else 0 for r in raw], dtype=float)
    geoms = shapely.from_wkb([r[3] for r in raw])
    del raw
    # maior parte de cada multipolígono
    nparts = shapely.get_num_geometries(geoms)
    polys = shapely.get_geometry(geoms, 0)
    for i in np.nonzero(nparts > 1)[0]:
        parts = shapely.get_parts(geoms[i])
        polys[i] = parts[np.argmax(shapely.area(parts))]
    cx, cy = shapely.get_coordinates(shapely.centroid(polys)).T
    x0, y0, x1, y1 = C.BBOX
    keep = (cx >= x0) & (cx <= x1) & (cy >= y0) & (cy <= y1) & shapely.is_valid_input(polys) & ~shapely.is_empty(polys)
    heights = np.where(np.isnan(heights), C.DEFAULT_BUILDING_HEIGHT, heights)
    if with_type:
        return ids[keep], heights[keep], under[keep], polys[keep], btype[keep]
    return ids[keep], heights[keep], under[keep], polys[keep]


def foundation_depths(under):
    """Profundidade da fundação (m). Igual às cidades oficiais: 1 m para quase todos os
    prédios, mais fundo só onde o OSM informa subsolos (building:levels:underground)."""
    return np.clip(np.maximum(1.0, np.round(under * 3.5)), 1, 60)


def write_buildings_index(polys, depths, path):
    """Formato binário 'SBBI' v1 (o mesmo que o Railyard/depot gera para o jogo ≥1.3)."""
    CS = 0.0009
    r5 = lambda a: np.floor(np.asarray(a) * 100000.0 + 0.5) / 100000.0
    rings, ring_owner = shapely.get_rings(polys, return_index=True)
    ring_owner_counts = np.bincount(ring_owner, minlength=len(polys))
    coords, coord_owner = shapely.get_coordinates(rings, return_index=True)
    coords = r5(coords)
    coord_counts = np.bincount(coord_owner, minlength=len(rings))
    b = r5(shapely.bounds(polys))
    min_lon, min_lat = r5(b[:, 0].min()), r5(b[:, 1].min())
    max_lon, max_lat = r5(b[:, 2].max()), r5(b[:, 3].max())
    cell_lon = CS / math.cos(math.radians((min_lat + max_lat) / 2))
    cols = math.ceil((max_lon - min_lon) / cell_lon)
    rows = math.ceil((max_lat - min_lat) / CS)
    c0 = np.clip(np.floor((b[:, 0] - min_lon) / cell_lon).astype(np.int64), 0, cols - 1)
    c1 = np.clip(np.floor((b[:, 2] - min_lon) / cell_lon).astype(np.int64), 0, cols - 1)
    r0 = np.clip(np.floor((b[:, 1] - min_lat) / CS).astype(np.int64), 0, rows - 1)
    r1 = np.clip(np.floor((b[:, 3] - min_lat) / CS).astype(np.int64), 0, rows - 1)
    # pares (célula, prédio)
    ncell_each = (c1 - c0 + 1) * (r1 - r0 + 1)
    bid = np.repeat(np.arange(len(polys)), ncell_each)
    start = np.repeat(np.cumsum(ncell_each) - ncell_each, ncell_each)
    k = np.arange(len(bid)) - start
    wcols = np.repeat(c1 - c0 + 1, ncell_each)
    ccol = np.repeat(c0, ncell_each) + k % wcols
    crow = np.repeat(r0, ncell_each) + k // wcols
    order = np.lexsort((bid, ccol, crow))
    ccol, crow, bid = ccol[order], crow[order], bid[order]
    key = crow * (cols + 1) + ccol
    cell_start = np.concatenate(([0], np.nonzero(np.diff(key))[0] + 1))
    cell_cols = ccol[cell_start]
    cell_rows = crow[cell_start]
    ncells = len(cell_start)
    nb, nrings, ncoords, nrefs = len(polys), len(rings), len(coords), len(bid)

    o = 88
    off_bounds = o; o += nb * 32
    off_depth = o; o += nb * 4
    o = (o + 7) & ~7
    off_ring = o; o += (nb + 1) * 4
    off_coordoff = o; o += (nrings + 1) * 4
    o = (o + 7) & ~7
    off_coords = o; o += ncoords * 16
    off_rowstart = o; o += (rows + 1) * 4
    off_cellcols = o; o += ncells * 4
    off_celloff = o; o += (ncells + 1) * 4
    off_ids = o; o += nrefs * 4
    buf = bytearray(o)
    struct.pack_into("<IBBHI IIIIIII d ddddd", buf, 0, 0x49424253, 1, 0, 0, nb, cols, rows, nrings, ncoords,
                     ncells, nrefs, 0, CS, float(depths.max()), min_lon, min_lat, max_lon, max_lat)

    def put(off, arr, dt):
        a = np.ascontiguousarray(arr, dtype=dt)
        buf[off:off + a.nbytes] = a.tobytes()

    put(off_bounds, b, "<f8")
    put(off_depth, depths, "<f4")
    put(off_ring, np.concatenate(([0], np.cumsum(ring_owner_counts))), "<u4")
    put(off_coordoff, np.concatenate(([0], np.cumsum(coord_counts))), "<u4")
    put(off_coords, coords, "<f8")
    put(off_rowstart, np.searchsorted(cell_rows, np.arange(rows + 1), side="left"), "<u4")
    put(off_cellcols, cell_cols, "<u4")
    put(off_celloff, np.concatenate((cell_start, [nrefs])), "<u4")
    put(off_ids, bid, "<u4")
    with open(path, "wb") as f:
        f.write(buf)
    log(f"buildings_index.bin: {nb} prédios, grade {cols}x{rows}, {ncells} células, {len(buf) / 1e6:.0f} MB")
    return buf


def check_buildings_index(path):
    """Relê o arquivo e confere consistência (mesma leitura que o jogo faria)."""
    raw = open(path, "rb").read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    h = struct.unpack_from("<IBBHI IIIIIII d ddddd", raw, 0)
    assert h[0] == 0x49424253 and h[1] == 1
    nb, cols, rows, nrings, ncoords, ncells, nrefs = h[4:11]
    o = 88 + nb * 32
    depth = np.frombuffer(raw, "<f4", nb, o); o += nb * 4; o = (o + 7) & ~7
    ring = np.frombuffer(raw, "<u4", nb + 1, o); o += (nb + 1) * 4
    coff = np.frombuffer(raw, "<u4", nrings + 1, o); o += (nrings + 1) * 4; o = (o + 7) & ~7
    o += ncoords * 16
    rs = np.frombuffer(raw, "<u4", rows + 1, o); o += (rows + 1) * 4
    cc = np.frombuffer(raw, "<u4", ncells, o); o += ncells * 4
    co = np.frombuffer(raw, "<u4", ncells + 1, o); o += (ncells + 1) * 4
    ids = np.frombuffer(raw, "<u4", nrefs, o); o += nrefs * 4
    assert o == len(raw), (o, len(raw))
    assert ring[-1] == nrings and coff[-1] == ncoords and co[-1] == nrefs and rs[-1] == ncells
    assert np.all(np.diff(rs.astype(np.int64)) >= 0) and cc.max() < cols and ids.max() < nb
    assert np.all(depth >= 0)
    return True


def run():
    C.OUT.mkdir(parents=True, exist_ok=True)
    with open(C.WORK / "osm.pkl", "rb") as f:
        osm = pickle.load(f)
    write_roads(osm)
    write_runways(osm)
    ids, heights, under, polys = load_buildings()
    depths = foundation_depths(under)
    write_buildings_index(polys, depths, C.OUT / "buildings_index.bin")
    check_buildings_index(C.OUT / "buildings_index.bin")
    log("buildings_index.bin conferido")
