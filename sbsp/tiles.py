"""Etapa 4: gera o mapa vetorial (SAO.pmtiles) com as camadas que o jogo desenha.

Camadas iguais às das cidades oficiais (water, parks, airports, commercial,
buildings, city/suburb/neighborhood_labels) e também a camada `landuse`
(kind=park/aerodrome) que o Map Loader do Railyard usa para cidades de mods.
"""
import gzip
import json
import math
import multiprocessing as mp
import pickle
import sqlite3

import mapbox_vector_tile
import numpy as np
import shapely
from pmtiles.convert import mbtiles_to_header_json
from pmtiles.tile import zxy_to_tileid
from pmtiles.writer import write as pm_write

import config as C
from .common import geom_to_merc, LocalProj, log, lonlat_to_merc
from .depth import water_lonlat
from .geo import load_buildings

HALF = 20037508.342789244
EXTENT = 4096
BUFFER_PX = 64

L = {}  # dados globais compartilhados com os processos filhos (fork)


def tile_bounds(z, x, y):
    size = 2 * HALF / (1 << z)
    minx = -HALF + x * size
    maxy = HALF - y * size
    return minx, maxy - size, minx + size, maxy


def tiles_for_bbox(z):
    def tx(lon):
        return int((lon + 180) / 360 * (1 << z))

    def ty(lat):
        r = math.radians(lat)
        return int((1 - math.asinh(math.tan(r)) / math.pi) / 2 * (1 << z))

    x0, y0, x1, y1 = C.BBOX
    for x in range(tx(x0), tx(x1) + 1):
        for y in range(ty(y1), ty(y0) + 1):
            yield z, x, y


class Layer:
    def __init__(self, geoms, props, minzoom=C.TILE_MIN_ZOOM, points=False):
        self.geoms = np.asarray(geoms, dtype=object)
        self.props = props
        self.minzoom = minzoom
        self.points = points
        self.tree = shapely.STRtree(self.geoms) if len(self.geoms) else None


def prepare():
    with open(C.WORK / "osm.pkl", "rb") as f:
        osm = pickle.load(f)
    clipbox = shapely.box(*C.BBOX)
    cos2 = math.cos(math.radians((C.BBOX[1] + C.BBOX[3]) / 2)) ** 2
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)

    def polys(wkbs):
        g = shapely.from_wkb(wkbs) if len(wkbs) else np.array([], dtype=object)
        g = shapely.make_valid(g)
        g = shapely.intersection(g, clipbox)
        return g[~shapely.is_empty(g)]

    # água: mar + polígonos + rios (linhas) com largura
    ids, heights, _, bpolys_ll = load_buildings()
    water = geom_to_merc(water_lonlat(osm, bpolys_ll))
    water_parts = shapely.get_parts(water)
    L["water"] = Layer(list(water_parts), [{} for _ in water_parts])

    def minus(geoms, cut_parts, label, what):
        """Recorta `cut_parts` de cima de `geoms`: o jogo desenha parques, aeroportos e
        água como camadas planas na mesma altura, e onde duas se sobrepõem a imagem pisca."""
        geoms = np.array(geoms, dtype=object)
        tree = shapely.STRtree(cut_parts)
        gi, wi = tree.query(geoms, predicate="intersects")
        for i in np.unique(gi):
            geoms[i] = shapely.make_valid(shapely.difference(geoms[i], shapely.union_all(cut_parts[wi[gi == i]])))
        geoms = shapely.get_parts(geoms)  # multipolígonos viram polígonos; coleções viram partes
        geoms = geoms[np.isin(shapely.get_type_id(geoms), (3,)) & (shapely.area(geoms) > 1.0)]
        log(f"  {len(np.unique(gi))} {label} recortados {what}")
        return geoms

    # profundidade (aparece na visão subterrânea do jogo)
    bands_file = C.WORK / "depth_bands.pkl"
    if bands_file.exists():
        with open(bands_file, "rb") as f:
            bands = pickle.load(f)
        geoms, props = [], []
        for k, wkb in bands:
            parts = list(shapely.get_parts(geom_to_merc(shapely.from_wkb(wkb))))
            geoms += parts
            props += [{"depth_min": -k} for _ in parts]
        L["ocean_foundations"] = Layer(geoms, props)
    else:
        log("AVISO: sem depth_bands.pkl, o mapa vai sair sem profundidade (rode a etapa 'profundidade')")

    aer = minus(geom_to_merc(polys([a["wkb"] for a in osm["aerodromes"]])), water_parts, "aeroportos", "da água")
    L["airports"] = Layer(aer, [{} for _ in aer])

    # gramados e bosques dentro dos aeroportos saem dos parques
    parks = minus(geom_to_merc(polys(osm["parks"])), water_parts, "parques", "da água")
    parks = minus(parks, aer, "parques", "dos aeroportos")
    parea = shapely.area(parks) * cos2
    L["parks"] = Layer(parks, [{"area": float(a)} for a in parea])

    L["landuse"] = Layer(np.concatenate([parks, aer]),
                         [{"kind": "park"} for _ in parks] + [{"kind": "aerodrome"} for _ in aer])

    # universidades e áreas comerciais: sem sobrepor água, aeroportos, parques nem umas às
    # outras (campus com gramado mapeado como parque piscava no jogo). Polígonos do mesmo
    # tipo que se tocam viram um só; a universidade fica por cima da área comercial.
    com, kinds, above = [], [], np.array([], dtype=object)
    for kind in ("college", "commercial"):
        g = polys([w for k, w in osm["commercial"] if k == kind])
        g = shapely.get_parts(shapely.union_all(geom_to_merc(g)))
        label = "universidades" if kind == "college" else "áreas comerciais"
        for cut, what in ((water_parts, "da água"), (aer, "dos aeroportos"), (parks, "dos parques"),
                          (above, "das universidades")):
            if len(cut) and len(g):
                g = minus(g, cut, label, what)
        com += list(g)
        kinds += [kind] * len(g)
        above = np.asarray(g, dtype=object)
    carea = shapely.area(np.asarray(com, dtype=object)) * cos2
    L["commercial"] = Layer(com, [{"type": k, "kind": k, "area": float(a)} for k, a in zip(kinds, carea)])

    bpolys = geom_to_merc(bpolys_ll)
    del bpolys_ll
    L["buildings"] = Layer(bpolys, [{"id": int(i), "height": round(float(h), 1)} for i, h in zip(ids, heights)],
                           minzoom=C.BUILDING_MIN_ZOOM)

    groups = {"city_labels": ("city", {"city", "town"}),
              "suburb_labels": ("suburb", {"suburb"}),
              "neighborhood_labels": ("neighborhood", {"neighbourhood", "quarter"})}
    x0, y0, x1, y1 = C.BBOX
    for name, (ltype, places) in groups.items():
        pts = [p for p in osm["places"] if p["place"] in places and x0 <= p["lon"] <= x1 and y0 <= p["lat"] <= y1]
        mx, my = lonlat_to_merc(np.array([p["lon"] for p in pts]), np.array([p["lat"] for p in pts]))
        L[name] = Layer(shapely.points(mx, my) if len(pts) else [],
                        [{"label_type": ltype, "name": p["name"], "place": p["place"]} for p in pts], points=True)
    for k, v in L.items():
        log(f"  camada {k}: {len(v.geoms)} feições")


def fill_depth_gaps(layers, water_geoms, px):
    """Faz a camada de profundidade cobrir toda a água do tile.

    Com a profundidade ligada, o jogo esconde a camada `water` e desenha só a
    `ocean_foundations`. As faixas de profundidade são finas (10 a 40 m) e somem na
    simplificação dos zooms afastados, deixando buracos. O que sobrar da água sem
    faixa vira polígono com a profundidade da faixa mais próxima, sem sobrepor nada
    (sobreposição faz a água piscar)."""
    of = next((lay for lay in layers if lay["name"] == "ocean_foundations"), None)
    bands = [f["geometry"] for f in of["features"]] if of else []
    def uncovered(grid):
        water = shapely.union_all(shapely.make_valid(np.array(water_geoms, dtype=object)), grid_size=grid)
        if not bands:
            return water
        covered = shapely.union_all(shapely.make_valid(np.array(bands, dtype=object)), grid_size=grid)
        return shapely.difference(water, covered, grid_size=grid)

    # primeiro direto na grade do tile; se o GEOS reclamar da topologia, sem grade
    try:
        gap = uncovered(px)
    except shapely.errors.GEOSException:
        try:
            gap = shapely.set_precision(shapely.make_valid(uncovered(None)), px)
        except shapely.errors.GEOSException:
            return
    parts = shapely.get_parts(gap)
    parts = parts[(shapely.get_type_id(parts) == 3) & (shapely.area(parts) > (0.5 * px) ** 2)]
    if not len(parts):
        return
    if bands:
        src, near = shapely.STRtree(bands).query_nearest(parts, all_matches=False)
        depth = np.full(len(parts), -1)
        depth[src] = [of["features"][j]["properties"]["depth_min"] for j in near]
    else:
        depth = np.full(len(parts), -1)
    feats = [{"geometry": p, "properties": {"depth_min": int(d)}} for p, d in zip(parts, depth)]
    if of:
        of["features"] += feats
    else:
        layers.append({"name": "ocean_foundations", "features": feats})


def clip(g, box):
    """Recorta no retângulo do tile. O GEOS às vezes falha em um polígono válido com um
    retângulo específico ("LinearRing found 3"); esses são recortados um a um por interseção."""
    try:
        return shapely.clip_by_rect(g, *box)
    except shapely.errors.GEOSException:
        rect = shapely.box(*box)
        out = np.empty(len(g), dtype=object)
        for i, gg in enumerate(g):
            try:
                out[i] = shapely.clip_by_rect(gg, *box)
            except shapely.errors.GEOSException:
                out[i] = shapely.intersection(shapely.make_valid(gg), rect)
        return out


def render(task):
    z, x, y = task
    minx, miny, maxx, maxy = tile_bounds(z, x, y)
    px = (maxx - minx) / EXTENT
    buf = BUFFER_PX * px
    qbox = (minx - buf, miny - buf, maxx + buf, maxy + buf)
    layers = []
    water_geoms = None
    for name, lay in L.items():
        if z < lay.minzoom or lay.tree is None:
            continue
        idx = lay.tree.query(shapely.box(*qbox))
        if not len(idx):
            continue
        idx.sort()
        g = lay.geoms[idx]
        if not lay.points:
            if z < C.TILE_MAX_ZOOM:
                min_px = 4 if (name == "buildings" and z < 14) else 2
                keep = shapely.area(g) >= (min_px * px) ** 2
                idx, g = idx[keep], g[keep]
            g = clip(g, qbox)
            g = shapely.simplify(g, px * (0.5 if z >= 14 else 1.0), preserve_topology=False)
            g = shapely.make_valid(g)
            if name in ("water", "ocean_foundations"):
                # alinha à grade do tile: a gravação arredonda as coordenadas para essa
                # grade, o que invalidava (e descartava) as faixas finas de profundidade
                g = shapely.set_precision(g, px)
            good = ~shapely.is_empty(g) & np.isin(shapely.get_type_id(g), (3, 6, 7))
            if name not in ("water", "ocean_foundations"):
                good &= shapely.area(g) > 0
            idx, g = idx[good], g[good]
            # coleções → só as partes poligonais
            out = []
            for gi, gg in zip(idx, g):
                if shapely.get_type_id(gg) == 7:
                    parts = [p for p in shapely.get_parts(gg) if p.geom_type in ("Polygon", "MultiPolygon")]
                    if not parts:
                        continue
                    gg = shapely.union_all(parts)
                out.append((gi, gg))
        else:
            out = list(zip(idx, g))
        if not out:
            continue
        if name == "water":
            water_geoms = [gg for _, gg in out]
        feats = [{"geometry": gg, "properties": lay.props[gi]} for gi, gg in out]
        layers.append({"name": name, "features": feats})
    if water_geoms and "ocean_foundations" in L:
        fill_depth_gaps(layers, water_geoms, px)
    if not layers:
        return z, x, y, None
    data = mapbox_vector_tile.encode(layers, default_options={
        "quantize_bounds": (minx, miny, maxx, maxy), "extents": EXTENT,
        "on_invalid_geometry": mapbox_vector_tile.encoder.on_invalid_geometry_make_valid})
    return z, x, y, gzip.compress(data, compresslevel=6, mtime=0)


def run():
    C.OUT.mkdir(parents=True, exist_ok=True)
    log("preparando camadas do mapa...")
    prepare()
    tasks = [t for z in range(C.TILE_MIN_ZOOM, C.TILE_MAX_ZOOM + 1) for t in tiles_for_bbox(z)]
    # tiles com muitos prédios primeiro, para equilibrar os processos
    tasks.sort(key=lambda t: -t[0] if t[0] >= C.BUILDING_MIN_ZOOM else 0)
    mbt = C.WORK / f"{C.CODE}.mbtiles"
    mbt.unlink(missing_ok=True)
    db = sqlite3.connect(str(mbt))
    db.executescript("create table metadata (name text, value text);"
                     "create table tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob);"
                     "create unique index tile_index on tiles (zoom_level, tile_column, tile_row);")
    log(f"gerando {len(tasks)} tiles (zoom {C.TILE_MIN_ZOOM}–{C.TILE_MAX_ZOOM}) com {C.WORKERS} processos...")
    done = 0
    ctx = mp.get_context("fork")
    with ctx.Pool(C.WORKERS) as pool:
        for z, x, y, data in pool.imap_unordered(render, tasks, chunksize=4):
            done += 1
            if data:
                db.execute("insert into tiles values (?,?,?,?)", (z, x, (1 << z) - 1 - y, data))
            if done % 200 == 0:
                log(f"  {done}/{len(tasks)} tiles")
                db.commit()
    fields = {
        "water": {}, "ocean_foundations": {"depth_min": "Number"}, "parks": {"area": "Number"}, "airports": {},
        "landuse": {"kind": "String"}, "commercial": {"type": "String", "kind": "String", "area": "Number"},
        "buildings": {"id": "Number", "height": "Number"},
        "city_labels": {"label_type": "String", "name": "String", "place": "String"},
        "suburb_labels": {"label_type": "String", "name": "String", "place": "String"},
        "neighborhood_labels": {"label_type": "String", "name": "String", "place": "String"},
    }
    vl = [{"id": k, "fields": v, "minzoom": C.BUILDING_MIN_ZOOM if k == "buildings" else C.TILE_MIN_ZOOM,
           "maxzoom": C.TILE_MAX_ZOOM} for k, v in fields.items()]
    cx, cy = C.INITIAL_VIEW["longitude"], C.INITIAL_VIEW["latitude"]
    meta = {"name": C.NAME, "format": "pbf", "type": "baselayer",
            "bounds": ",".join(map(str, C.BBOX)), "center": f"{cx},{cy},11",
            "minzoom": str(C.TILE_MIN_ZOOM), "maxzoom": str(C.TILE_MAX_ZOOM),
            "json": json.dumps({"vector_layers": vl})}
    db.executemany("insert into metadata values (?,?)", list(meta.items()))
    db.commit()
    out = C.OUT / f"{C.CODE}.pmtiles"
    out.unlink(missing_ok=True)
    header = mbtiles_to_header_json(meta)[0]
    pm_meta = {k: v for k, v in meta.items() if k != "json"}
    pm_meta["vector_layers"] = vl
    ids = sorted((zxy_to_tileid(z, x, (1 << z) - 1 - ty), z, x, ty)
                 for z, x, ty in db.execute("select zoom_level, tile_column, tile_row from tiles"))
    with pm_write(str(out)) as w:
        for tid, z, x, ty in ids:
            data = db.execute("select tile_data from tiles where zoom_level=? and tile_column=? and tile_row=?",
                              (z, x, ty)).fetchone()[0]
            w.write_tile(tid, data)
        w.finalize(header, pm_meta)
    db.close()
    log(f"{out.name}: {len(ids)} tiles, {out.stat().st_size / 1e6:.0f} MB")
