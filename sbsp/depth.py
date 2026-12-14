"""Etapa 2c: profundidade do mar, rios e represas.

Não há batimetria aberta com detalhe para rios e represas, então a profundidade
é estimada pela distância até a margem:

    profundidade = MAX × (1 − e^(−distância / RAMPA))

Perto da margem a água é rasa e vai afundando aos poucos até MAX (15 m), sem
"degrau". Um rio de 50 m de largura fica com ~2,5 m no meio; o meio das
represas e o mar aberto chegam a 15 m.

Gera duas coisas, no mesmo formato das cidades oficiais:
  - ocean_depth_index.json: polígonos de profundidade numa grade (o jogo usa
    para saber onde o túnel passa por baixo d'água e a que profundidade);
  - depth_bands.pkl: faixas de profundidade que viram a camada
    `ocean_foundations` das tiles (o que aparece na tela).
"""
import json
import math
import pickle

import numpy as np
import shapely

import config as C
from .common import LocalProj, log
from .geo import load_buildings

CS = 0.0027  # tamanho da célula da grade em latitude (igual às cidades oficiais)


def water_lonlat(osm, buildings=None):
    """Toda a água do mapa (lon/lat): mar + polígonos do OSM + rios desenhados como linha.

    Os rios que são só uma linha no OSM viram uma faixa com a largura do rio; os
    prédios são recortados dessa faixa, para a água nunca aparecer sobre um prédio."""
    clipbox = shapely.box(*C.BBOX)
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)
    g = shapely.from_wkb(osm["water"]) if len(osm["water"]) else np.array([], dtype=object)
    g = shapely.intersection(shapely.make_valid(g), clipbox)
    water = list(g[~shapely.is_empty(g)])
    rivers = []
    for w in osm["waterways"]:
        width = w["width"] or (C.RIVER_DEFAULT_WIDTH_M if w["waterway"] == "river" else C.CANAL_DEFAULT_WIDTH_M)
        line = proj.geom_fwd(shapely.LineString(w["coords"]))
        rivers.append(proj.geom_inv(line.buffer(width / 2, cap_style="flat")).intersection(clipbox))
    if rivers:
        rivers = shapely.get_parts(shapely.union_all(shapely.make_valid(np.array(rivers, dtype=object))))
        if buildings is not None and len(buildings):
            tree = shapely.STRtree(buildings)
            ri, bi = tree.query(rivers, predicate="intersects")
            for i in np.unique(ri):
                rivers[i] = shapely.difference(rivers[i], shapely.union_all(buildings[bi[ri == i]]))
            log(f"  {len(bi)} prédios recortados das faixas de rio")
        water += list(rivers)
    sea_file = C.WORK / "sea.pkl"
    if sea_file.exists():
        with open(sea_file, "rb") as f:
            water.append(shapely.from_wkb(pickle.load(f)))
    else:
        log("AVISO: sem sea.pkl, o mapa vai sair sem mar (rode a etapa 'costa')")
    return shapely.union_all(shapely.make_valid(np.array(water, dtype=object)))


def depth_bands(water, proj):
    """Lista de (profundidade em m, polígono lon/lat), faixas de 1 m que não se sobrepõem."""
    # toda a água entra, até os lagos pequenos (eles ficam só na faixa de 1 m):
    # com a profundidade ligada, o jogo só desenha a água que tem faixa
    W = shapely.make_valid(shapely.simplify(proj.geom_fwd(water), 2.0))
    dmax, ramp = C.WATER_MAX_DEPTH_M, C.WATER_DEPTH_RAMP_M
    bands, outer = [], W
    for k in range(1, int(dmax) + 1):
        if k < dmax:
            r = -ramp * math.log(1 - k / dmax)  # distância da margem onde a profundidade chega a k
            inner = shapely.buffer(W, -r, quad_segs=3)
        else:
            inner = shapely.GeometryCollection()
        band = shapely.difference(outer, inner) if not inner.is_empty else outer
        band = shapely.make_valid(band)
        if not band.is_empty:
            bands.append((k, proj.geom_inv(band)))
        log(f"  {k:2d} m: {shapely.area(band) / 1e6:8.1f} km²")
        outer = inner
        if outer.is_empty:
            break
    return bands


def depth_index(bands):
    x0, y0, x1, y1 = C.BBOX
    sx = CS / math.cos(math.radians((y0 + y1) / 2))
    nx, ny = math.ceil((x1 - x0) / sx), math.ceil((y1 - y0) / CS)
    # as faixas são recortadas em blocos de CHUNK×CHUNK células; cada pedaço entra na
    # lista de todas as células que o retângulo dele toca (o formato permite isso)
    f = C.DEPTH_INDEX_CHUNK
    gx, gy = np.meshgrid(np.arange(math.ceil(nx / f)), np.arange(math.ceil(ny / f)), indexing="ij")
    gx, gy = gx.ravel(), gy.ravel()
    cells = shapely.box(x0 + gx * sx * f, y0 + gy * CS * f, x0 + (gx + 1) * sx * f, y0 + (gy + 1) * CS * f)
    tree = shapely.STRtree(cells)
    m2 = (111320 * math.cos(math.radians((y0 + y1) / 2))) * 110574  # m² por grau²

    items = []
    for k, band in bands:
        # o jogo só precisa saber a profundidade, não o contorno exato
        band = shapely.make_valid(shapely.simplify(band, C.DEPTH_INDEX_SIMPLIFY_M / 111000))
        polys = shapely.get_parts(shapely.get_parts(band))
        polys = polys[shapely.get_type_id(polys) == 3]
        polys = polys[shapely.area(polys) * m2 >= C.DEPTH_INDEX_MIN_M2]
        pi, ci = tree.query(polys, predicate="intersects")
        pieces = shapely.intersection(polys[pi], cells[ci])
        for piece in shapely.get_parts(pieces):
            if piece.geom_type != "Polygon" or piece.area < 1e-10:
                continue
            rings = [piece.exterior] + list(piece.interiors)
            p = [[[round(x, 5), round(y, 5)] for x, y in r.coords] for r in rings]
            bx0, by0, bx1, by1 = (round(v, 5) for v in piece.bounds)
            items.append({"b": [bx0, by0, bx1, by1], "d": -k, "p": p})

    index = {}
    for i, it in enumerate(items):
        bx0, by0, bx1, by1 = it["b"]
        for cx in range(max(0, math.floor((bx0 - x0) / sx)), min(nx - 1, math.floor((bx1 - x0) / sx)) + 1):
            for cy in range(max(0, math.floor((by0 - y0) / CS)), min(ny - 1, math.floor((by1 - y0) / CS)) + 1):
                index.setdefault((cx, cy), []).append(i)
    return {
        "cs": CS, "bbox": [x0, y0, x1, y1], "grid": [nx, ny],
        "cells": [[cx, cy, *ids] for (cx, cy), ids in index.items()],
        "depths": items,
        "stats": {"count": len(items), "minDepth": min((it["d"] for it in items), default=0), "maxDepth": 0},
    }


def run():
    with open(C.WORK / "osm.pkl", "rb") as f:
        osm = pickle.load(f)
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)
    log("juntando a água (mar, rios, represas)...")
    water = water_lonlat(osm, load_buildings()[3])
    del osm
    log(f"faixas de profundidade (máx. {C.WATER_MAX_DEPTH_M:.0f} m, rampa {C.WATER_DEPTH_RAMP_M:.0f} m):")
    bands = depth_bands(water, proj)
    with open(C.WORK / "depth_bands.pkl", "wb") as f:
        pickle.dump([(k, shapely.to_wkb(g)) for k, g in bands], f)
    write_index(bands)


def write_index(bands=None):
    """Só o ocean_depth_index.json, a partir das faixas já calculadas (depth_bands.pkl)."""
    if bands is None:
        with open(C.WORK / "depth_bands.pkl", "rb") as f:
            bands = [(k, shapely.from_wkb(g)) for k, g in pickle.load(f)]
    log("montando ocean_depth_index.json...")
    idx = depth_index(bands)
    C.OUT.mkdir(parents=True, exist_ok=True)
    out = C.OUT / "ocean_depth_index.json"
    out.write_text(json.dumps(idx, separators=(",", ":")))
    log(f"ocean_depth_index.json: {idx['stats']['count']} polígonos em {len(idx['cells'])} células, "
        f"{out.stat().st_size / 1e6:.0f} MB")
