"""Pesquisa Origem e Destino 2023 do Metrô de São Paulo (Região Metropolitana de São Paulo).

Os microdados trazem, para cada pessoa entrevistada, a coordenada do domicílio e do local
do primeiro trabalho, se o trabalho é em casa, se a pessoa só faz home office, e o fator de
expansão (quantas pessoas reais aquela entrevista representa). Daqui sai a matriz
casa → trabalho medida, que o modelo usa para corrigir o gravitacional dentro da RMSP
(veja demand.zone_flows) e para atualizar os pares de municípios da RMSP.

É a única pesquisa OD com microdados públicos na área do mapa: a nova pesquisa do Estado
(STM/Seade) começou por Jundiaí em 2026 e ainda não tem resultados; as de Campinas (2011)
e da Baixada Santista (2012) não têm banco de dados publicado.

Coordenadas: Córrego Alegre / UTM 23S. A conversão abaixo ignora a diferença de datum para
o SIRGAS (dezenas de metros), irrelevante para zonas de 2,5 km.
"""
import hashlib
import math
import struct
import zipfile

import numpy as np

import config as C
from .common import download as _download, log

DBF = "Site_190225/Banco2023_divulgacao_190225.dbf"
FIELDS = ("ID_PESS", "F_PESS", "FE_PESS", "CO_DOM_X", "CO_DOM_Y", "CO_TR1_X", "CO_TR1_Y",
          "TRAB1_RE", "CD_PRES_H2", "SETOR1")


def path():
    return C.RAW / "od_metro" / C.OD_METRO_FILE


def download():
    """Baixa do Portal da Transparência do Metrô; se estiver fora do ar, da cópia do
    Internet Archive (o hash confere que é o mesmo arquivo)."""
    dest = path()
    if dest.exists() and dest.stat().st_size > 0:
        log(f"já baixado: {dest.name}")
        return
    for url in (C.OD_METRO_URL, C.OD_METRO_ARCHIVE_URL):
        try:
            _download(url, dest, "Pesquisa OD 2023 (Metrô)")
            break
        except Exception as e:  # noqa: BLE001 — tenta a próxima fonte
            log(f"  falhou ({e}); tentando a próxima fonte")
    h = hashlib.sha256(dest.read_bytes()).hexdigest()
    if h != C.OD_METRO_SHA256:
        log(f"AVISO: o arquivo da Pesquisa OD não confere (sha256 {h[:12]}…)")


def _read_dbf(raw, fields):
    """Leitor simples de DBF (dBase III): só as colunas pedidas, como texto."""
    nrec, hlen, rlen = struct.unpack_from("<IHH", raw, 4)
    cols, off, pos = {}, 1, 32
    while raw[pos] != 0x0D:
        name = raw[pos:pos + 11].split(b"\0")[0].decode("latin-1").strip()
        size = raw[pos + 16]
        cols[name.upper()] = (off, size)
        off += size
        pos += 32
    want = [(f, *cols[f.upper()]) for f in fields]
    out = {f: [] for f in fields}
    for i in range(nrec):
        base = hlen + i * rlen
        if raw[base] == 0x2A:  # registro apagado
            continue
        for f, o, s in want:
            out[f].append(raw[base + o:base + o + s].decode("latin-1").strip())
    return out


def utm23s_to_lonlat(x, y):
    """UTM zona 23 Sul, elipsoide Internacional 1924 (Córrego Alegre) → lon/lat em graus."""
    a, f = 6378388.0, 1 / 297.0
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    k0, lon0 = 0.9996, math.radians(-45.0)
    x = np.asarray(x, float) - 500000.0
    y = np.asarray(y, float) - 10000000.0
    m = y / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * np.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * np.sin(4 * mu)
          + (151 * e1 ** 3 / 96) * np.sin(6 * mu) + (1097 * e1 ** 4 / 512) * np.sin(8 * mu))
    s, c, t = np.sin(p1), np.cos(p1), np.tan(p1)
    n1 = a / np.sqrt(1 - e2 * s ** 2)
    r1 = a * (1 - e2) / (1 - e2 * s ** 2) ** 1.5
    c1, t1 = ep2 * c ** 2, t ** 2
    d = x / (n1 * k0)
    lat = p1 - (n1 * t / r1) * (d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24
                                + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = lon0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120) / c
    return np.degrees(lon), np.degrees(lat)


def workers():
    """Trabalhadores que saem de casa para trabalhar, um por pessoa entrevistada:
    {"home": (n, 2) lon/lat, "work": (n, 2) lon/lat, "weight": pessoas reais}.
    Fica de fora quem trabalha em casa, quem não tem endereço fixo de trabalho e quem só
    faz home office; o híbrido conta pela fração de dias presenciais não informada (peso 1)."""
    cache = C.WORK / "od2023_workers.npz"
    if cache.exists():
        d = np.load(cache)
        return {k: d[k] for k in d.files}
    with zipfile.ZipFile(path()) as z:
        raw = z.read(DBF)
    t = _read_dbf(raw, FIELDS)
    del raw

    def num(col):
        return np.array([float(v) if v not in ("", "-") else np.nan for v in t[col]])

    first = num("F_PESS") == 1
    fe, hx, hy, wx, wy = num("FE_PESS"), num("CO_DOM_X"), num("CO_DOM_Y"), num("CO_TR1_X"), num("CO_TR1_Y")
    # no DBF os nomes vêm cortados em 10 letras: CD_PRES_HI é da escola, CD_PRES_H2 do 1º trabalho
    re_, hib = num("TRAB1_RE"), num("CD_PRES_H2")
    keep = first & (re_ == 2) & (hib != 2) & np.isfinite(wx) & (wx > 0) & np.isfinite(hx) & (hx > 0) & (fe > 0)
    n_all = int((first & np.isfinite(wx) & (wx > 0)).sum())
    hl = np.column_stack(utm23s_to_lonlat(hx[keep], hy[keep]))
    wl = np.column_stack(utm23s_to_lonlat(wx[keep], wy[keep]))
    out = {"home": hl, "work": wl, "weight": fe[keep]}
    np.savez(cache, **out)
    log(f"Pesquisa OD 2023 (Metrô): {int(keep.sum()):,} trabalhadores que saem de casa para trabalhar "
        f"(de {n_all:,} com local de trabalho), representando {fe[keep].sum():,.0f} pessoas")
    return out
