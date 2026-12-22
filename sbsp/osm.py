"""Etapa 2: lê o OpenStreetMap (uma passada) e salva só o que interessa dentro do mapa."""
import pickle
import re

import osmium

import config as C
from .common import log

ROAD_TYPES = set(C.ROAD_SPEEDS_KMH)
PARK_LEISURE = {"park", "garden", "golf_course", "recreation_ground", "dog_park"}
PARK_LANDUSE = {"forest", "grass", "meadow", "cemetery", "recreation_ground", "village_green", "orchard"}
PARK_NATURAL = {"wood", "scrub", "wetland", "grassland", "heath"}
WATER_LANDUSE = {"reservoir", "basin"}
# Áreas protegidas onde mora gente não são parque: a APA Jundiaí cobre a cidade inteira
# de Jundiaí, a APA Sistema Cantareira cobre Mairiporã, Atibaia e Bragança. Ficam de fora
# as de uso sustentável (categorias 5 e 6 da IUCN: APA, reserva de desenvolvimento
# sustentável) e as zonas de amortecimento e tombamentos; as florestas nacionais ficam.
LIVED_IN = re.compile(r"prote[çc][ãa]o ambiental|preserva[çc][ãa]o ambiental|\bapa\b|amortecimento|tombamento|"
                      r"prote[çc][ãa]o especial|desenvolvimento sustent|extrativista|centro hist", re.I)
PLACE_TYPES = {"city", "town", "suburb", "neighbourhood", "quarter"}
KEYS = ("highway", "building", "aeroway", "landuse", "leisure", "natural", "waterway",
        "water", "amenity", "place", "boundary")

_num = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def _float(v):
    if not v:
        return None
    m = _num.search(v)
    return float(m.group().replace(",", ".")) if m else None


def buried(tags):
    """Rio/lago enterrado ou coberto (canalizado sob rua ou prédio): não aparece no mapa."""
    if tags.get("tunnel", "no") not in ("no", ""):
        return True
    if tags.get("covered") == "yes" or tags.get("location") in ("underground", "indoor"):
        return True
    layer = _float(tags.get("layer"))
    return layer is not None and layer < 0


def building_height(tags):
    h = _float(tags.get("height"))
    if h and 0 < h < 600:
        return h
    lv = _float(tags.get("building:levels"))
    if lv and 0 < lv < 200:
        return lv * 3.2 + 1.0
    return None


def protected_park(tags):
    """Reserva ou área protegida que deve aparecer como parque (ver LIVED_IN)."""
    title = f'{tags.get("protection_title", "")} {tags.get("name", "")}'
    if LIVED_IN.search(title):
        return False
    return tags.get("protect_class") not in ("5", "6") or "floresta" in title.lower()


def run():
    bx0, by0, bx1, by1 = C.BBOX
    # margem de ~1 km para não cortar polígonos e ruas na borda
    m = 0.01
    x0, y0, x1, y1 = bx0 - m, by0 - m, bx1 + m, by1 + m

    def inside(lon, lat):
        return x0 <= lon <= x1 and y0 <= lat <= y1

    wkb = osmium.geom.WKBFactory()
    roads, aeroways, waterways, places = [], [], [], []
    buildings, water, parks, commercial, aerodromes, terminals, industrial = [], [], [], [], [], [], []
    counts = {"ways": 0, "areas": 0}

    idx_file = C.WORK / "node_locations.idx"
    C.WORK.mkdir(parents=True, exist_ok=True)
    fp = (osmium.FileProcessor(str(C.RAW / "sudeste-latest.osm.pbf"))
          .with_locations(f"sparse_file_array,{idx_file}")
          .with_areas()
          .with_filter(osmium.filter.KeyFilter(*KEYS)))

    log("lendo OpenStreetMap (Sudeste inteiro; leva alguns minutos)...")
    for obj in fp:
        if obj.is_node():
            t = obj.tags
            if t.get("place") in PLACE_TYPES and "name" in t and obj.location.valid() \
                    and inside(obj.location.lon, obj.location.lat):
                places.append({"name": t["name"], "place": t["place"],
                               "lon": obj.location.lon, "lat": obj.location.lat,
                               "population": _float(t.get("population"))})
            continue

        if obj.is_way():
            t = obj.tags
            hw, aw, ww = t.get("highway"), t.get("aeroway"), t.get("waterway")
            if not (hw in ROAD_TYPES or aw in ("runway", "taxiway") or ww in ("river", "canal")):
                continue
            nodes = obj.nodes
            if len(nodes) < 2:
                continue
            try:
                n0, nm = nodes[0].location, nodes[len(nodes) // 2].location
                if not (inside(n0.lon, n0.lat) or inside(nm.lon, nm.lat)):
                    continue
                coords = [(n.location.lon, n.location.lat) for n in nodes]
                refs = [n.ref for n in nodes]
            except osmium.InvalidLocationError:
                continue
            counts["ways"] += 1
            if hw in ROAD_TYPES:
                if t.get("area") == "yes" or t.get("access") in ("private", "no"):
                    continue
                roads.append({"id": obj.id, "highway": hw, "name": t.get("name", ""),
                              "bridge": t.get("bridge", "no") not in ("no", ""),
                              "tunnel": t.get("tunnel", "no") not in ("no", ""),
                              "oneway": t.get("oneway") in ("yes", "1", "true") or t.get("junction") == "roundabout",
                              "reverse": t.get("oneway") == "-1",
                              "refs": refs, "coords": coords})
            elif aw in ("runway", "taxiway") and not obj.is_closed():
                aeroways.append({"id": obj.id, "aeroway": aw, "width": _float(t.get("width")),
                                 "coords": coords})
            elif ww in ("river", "canal"):
                if buried(t):
                    continue
                waterways.append({"waterway": ww, "name": t.get("name", ""),
                                  "width": _float(t.get("width")), "coords": coords})
            continue

        if obj.is_area():
            t = obj.tags
            b = t.get("building")
            aw = t.get("aeroway")
            kind = None
            if b and b != "no":
                kind = "building"
            elif t.get("natural") == "water" or "water" in t or t.get("landuse") in WATER_LANDUSE \
                    or t.get("waterway") in ("riverbank", "dock"):
                kind = "water"
            elif aw == "aerodrome":
                kind = "aerodrome"
            elif aw == "terminal":
                kind = "terminal"
            elif aw in ("runway", "taxiway"):
                kind = "aeroway"
            elif t.get("leisure") in PARK_LEISURE or t.get("landuse") in PARK_LANDUSE \
                    or t.get("natural") in PARK_NATURAL \
                    or ((t.get("leisure") == "nature_reserve" or t.get("boundary") in ("national_park", "protected_area"))
                        and protected_park(t)):
                kind = "park"
            elif t.get("landuse") in ("commercial", "retail"):
                kind = "commercial"
            elif t.get("amenity") in ("university", "college") or t.get("landuse") == "education":
                kind = "college"
            elif t.get("landuse") == "industrial":
                kind = "industrial"
            if kind is None or (kind == "water" and buried(t)):
                continue
            try:
                ring = next(iter(obj.outer_rings()))
                loc = ring[0].location
                if not inside(loc.lon, loc.lat):
                    continue
                g = wkb.create_multipolygon(obj)
            except Exception:
                continue
            counts["areas"] += 1
            oid = obj.orig_id()
            if aw == "terminal":  # terminais quase sempre também são building=yes
                terminals.append({"name": t.get("name", ""), "wkb": g})
            if kind == "building":
                buildings.append((oid, building_height(t), _float(t.get("building:levels:underground")), g,
                                  b if b != "yes" else (t.get("amenity") or t.get("shop") and "retail" or "")))
            elif kind == "water":
                water.append(g)
            elif kind == "park":
                parks.append(g)
            elif kind in ("commercial", "college"):
                commercial.append((kind, g))
            elif kind == "industrial":
                industrial.append(g)
            elif kind == "aerodrome":
                aerodromes.append({"icao": t.get("icao", ""), "iata": t.get("iata", ""),
                                   "name": t.get("name", ""), "wkb": g})
            elif kind == "aeroway":
                aeroways.append({"id": oid, "aeroway": aw, "wkb": g})

    log(f"OSM: {len(roads)} ruas, {len(buildings)} prédios, {len(parks)} parques, {len(water)} água, "
        f"{len(commercial)} áreas comerciais/universidades, {len(aerodromes)} aeródromos, "
        f"{len(terminals)} terminais, {len(aeroways)} pistas/taxiways, {len(places)} nomes de lugares")
    data = dict(roads=roads, aeroways=aeroways, waterways=waterways, places=places, water=water,
                parks=parks, commercial=commercial, aerodromes=aerodromes, terminals=terminals,
                industrial=industrial)
    with open(C.WORK / "osm.pkl", "wb") as f:
        pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
    with open(C.WORK / "osm_buildings.pkl", "wb") as f:
        pickle.dump(buildings, f, protocol=pickle.HIGHEST_PROTOCOL)
    try:
        idx_file.unlink()
    except FileNotFoundError:
        pass
