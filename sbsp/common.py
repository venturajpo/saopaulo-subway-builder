"""Funções compartilhadas: geometria, GeoPackage, downloads, log."""
import math
import sqlite3
import ssl
import struct
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import shapely

R_EARTH = 6378137.0


def log(*msg):
    print(time.strftime("[%H:%M:%S]"), *msg, flush=True)


# --------------------------------------------------------------------------- geo
def lonlat_to_merc(lon, lat):
    lon = np.asarray(lon, dtype=float)
    lat = np.clip(np.asarray(lat, dtype=float), -85.05112878, 85.05112878)
    x = np.radians(lon) * R_EARTH
    y = np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) * R_EARTH
    return x, y


def geom_to_merc(geom):
    return shapely.transform(geom, lambda c: np.column_stack(lonlat_to_merc(c[:, 0], c[:, 1])))


def haversine_m(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000.0 * np.arcsin(np.sqrt(a))


class LocalProj:
    """Projeção plana simples (metros) centrada no mapa — boa o bastante para 60 km."""

    def __init__(self, lon0, lat0):
        self.lon0, self.lat0 = lon0, lat0
        self.kx = math.cos(math.radians(lat0)) * 111320.0
        self.ky = 110574.0

    def fwd(self, lon, lat):
        return (np.asarray(lon) - self.lon0) * self.kx, (np.asarray(lat) - self.lat0) * self.ky

    def inv(self, x, y):
        return np.asarray(x) / self.kx + self.lon0, np.asarray(y) / self.ky + self.lat0

    def geom_fwd(self, g):
        return shapely.transform(g, lambda c: np.column_stack(self.fwd(c[:, 0], c[:, 1])))

    def geom_inv(self, g):
        return shapely.transform(g, lambda c: np.column_stack(self.inv(c[:, 0], c[:, 1])))


# ----------------------------------------------------------------------- geopackage
_ENV_SIZES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def gpkg_blob_to_wkb(blob):
    if blob is None or blob[:2] != b"GP":
        return None
    flags = blob[3]
    env = _ENV_SIZES.get((flags >> 1) & 0x07, 0)
    return bytes(blob[8 + env:])


def read_gpkg(path, columns, bbox=None):
    """Lê uma tabela de GeoPackage. Retorna (lista de dicts, array de geometrias)."""
    con = sqlite3.connect(str(path))
    table, geom_col, srs = con.execute(
        "select table_name, column_name, srs_id from gpkg_geometry_columns").fetchone()
    cols = ", ".join(f'"{c}"' for c in columns)
    rows, geoms = [], []
    q = f'select {cols}, "{geom_col}" from "{table}"'
    rtree = f"rtree_{table}_{geom_col}"
    has_rtree = con.execute("select count(*) from sqlite_master where name=?", (rtree,)).fetchone()[0]
    params = ()
    if bbox and has_rtree:
        pk = con.execute(f'select name from pragma_table_info("{table}") where pk=1').fetchone()[0]
        q += f' where "{pk}" in (select id from "{rtree}" where maxx>=? and minx<=? and maxy>=? and miny<=?)'
        params = (bbox[0], bbox[2], bbox[1], bbox[3])
    for r in con.execute(q, params):
        rows.append(dict(zip(columns, r[:-1])))
        geoms.append(gpkg_blob_to_wkb(r[-1]))
    con.close()
    return rows, shapely.from_wkb(geoms), srs


# -------------------------------------------------------------------------- download
def _ssl_context(url):
    """O servidor do INEP não envia o certificado intermediário (RNP ICPEdu, emitido pela
    GlobalSign); ele vai junto do código em sbsp/certs. A verificação continua ligada."""
    if "inep.gov.br" not in url:
        return None
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(Path(__file__).parent / "certs" / "rnp_icpedu_gr46_ov_tls_ca_2025.pem"))
    return ctx


def download(url, dest: Path, desc=None):
    """Baixa com retomada (Range) e barra de progresso. Pula se já completo."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    ctx = _ssl_context(url)
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "saopaulo-subway-builder/1.0"})
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        total = int(r.headers.get("Content-Length") or 0)
    have = dest.stat().st_size if dest.exists() else 0
    if (total and have == total) or (not total and have > 0):  # FTP não informa o tamanho
        log(f"já baixado: {dest.name}")
        return dest
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "saopaulo-subway-builder/1.0"}
    if have:
        headers["Range"] = f"bytes={have}-"
    log(f"baixando {desc or dest.name} ({total / 1e6:.0f} MB) de {url}")
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r, open(part, "ab" if have else "wb") as f:
        if have and r.status != 206:
            f.truncate(0)
            have = 0
        done, t0, last = have, time.time(), 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if time.time() - last > 2:
                last = time.time()
                pct = f"{100 * done / total:5.1f}%" if total else ""
                speed = (done - have) / max(time.time() - t0, 1e-6) / 1e6
                sys.stdout.write(f"\r   {done / 1e6:8.0f} MB {pct}  {speed:5.1f} MB/s")
                sys.stdout.flush()
    sys.stdout.write("\n")
    if total and part.stat().st_size != total:
        raise RuntimeError(f"download incompleto de {url}; rode de novo para continuar")
    part.rename(dest)
    return dest


def list_http_dir(url):
    import re
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "saopaulo-subway-builder/1.0"}),
                                timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    return sorted(set(re.findall(r'href="([^"?/][^"]*)"', html)))


def struct_pack_into(fmt, buf, off, *vals):
    struct.pack_into(fmt, buf, off, *vals)
