"""Uso do solo das prefeituras, para saber que tipo de trabalho existe em cada quadra.

Só entram prefeituras que publicam o uso do solo em serviço aberto (WFS), que o gerador
consegue baixar sozinho:

- São Paulo (GeoSampa): "Uso do Solo Predominante 2021" por quadra fiscal, com a área
  construída total da quadra e a porcentagem de cada tipo de uso (Uso H do cadastro do
  IPTU): comércio e serviço horizontal e vertical, indústria, armazém, escola, usos
  especiais (hotel, hospital…), usos coletivos (cinema, templo…), garagem e residencial.
  Dá a área construída NÃO residencial de cada quadra, por tipo de atividade.
- Santo André (SIGA): "Uso do Solo da Macrozona Urbana 2020", polígonos com a categoria
  (residencial, comércio/serviços, industrial, institucional, misto, infraestrutura).
  Dá só o tipo, sem área construída.

As outras prefeituras do mapa não publicam o uso do solo em formato aberto (ou exigem
login, como Santos e o cadastro de Campinas); lá continua valendo o tipo de prédio do OSM
e do CNEFE.
"""
import json
import pickle
import urllib.request

import numpy as np
import shapely

import config as C
from .common import log

GROUPS = ["agro", "industria", "escritorio", "comercio", "deposito", "ensino", "saude", "religioso", "domestico"]
G = {g: i for i, g in enumerate(GROUPS)}

# Uso H (GeoSampa) → grupos de atividade da RAIS (frações)
USO_H = {
    "06": {"comercio": 0.8, "escritorio": 0.2},   # comércio e serviço horizontal
    "07": {"escritorio": 0.8, "comercio": 0.2},   # comércio e serviço vertical
    "08": {"industria": 1.0},                     # indústrias
    "09": {"deposito": 1.0},                      # armazéns e depósitos
    "10": {"saude": 0.5, "comercio": 0.3, "escritorio": 0.2},  # usos especiais: hotel, hospital, cartório
    "11": {"ensino": 1.0},                        # escolas
    "12": {"comercio": 0.5, "religioso": 0.5},    # usos coletivos: cinema, teatro, clube, templo
    "15": {"deposito": 1.0},                      # garagens
    "99": {"escritorio": 0.5, "comercio": 0.5},   # outros usos
}
RESIDENCIAL_H = ("01", "02", "03", "04", "05", "14")

# categoria do SIGA (Santo André) → grupo de atividade ("residencial" pesa pouco para todos)
SIGA = {"Comércio/Serviços": "comercio", "Misto": "comercio", "Industrial": "industria",
        "Infraestrutura": "deposito", "Institucional": "escritorio", "Residencial": "residencial"}

SOURCES = {
    "sp_quadras": ("https://geoserver.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/ows",
                   "geoportal:uso_predominante_solo_2021_simples"),
    "santo_andre": ("https://siga.santoandre.sp.gov.br/geoserver/ows", "siga:SIGA_PLA_USO_SOLO_MZU_2020"),
}


def _wfs_all(url, layer, page=10000):
    feats, start = [], 0
    while True:
        q = (f"{url}?service=WFS&version=2.0.0&request=GetFeature&typeNames={layer}"
             f"&outputFormat=application/json&srsName=EPSG:4326&count={page}")
        if start:  # alguns servidores recusam startIndex=0
            q += f"&startIndex={start}"
        req = urllib.request.Request(q, headers={"User-Agent": "saopaulo-subway-builder/1.3"})
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
        feats += d["features"]
        if len(d["features"]) < page:
            return feats
        start += page


def download():
    out = C.RAW / "uso_solo"
    out.mkdir(parents=True, exist_ok=True)
    for name, (url, layer) in SOURCES.items():
        f = out / f"{name}.geojson"
        if f.exists():
            log(f"já baixado: {f.name}")
            continue
        log(f"baixando uso do solo: {name} ({layer})")
        feats = _wfs_all(url, layer)
        f.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
        log(f"  {len(feats):,} polígonos")


def _geom(f):
    g = shapely.geometry.shape(f["geometry"]) if f.get("geometry") else None
    if g is None or g.is_empty:
        return None
    # o GeoServer às vezes devolve lat/lon em vez de lon/lat
    x, y = g.representative_point().coords[0]
    if -30 < x < -15 and -60 < y < -40:
        g = shapely.transform(g, lambda c: c[:, ::-1])
    return shapely.make_valid(g)


def load():
    """Polígonos de uso do solo dentro do mapa:
    {"geoms": array, "shares": (n, grupos) frações da área não residencial por grupo,
     "nonres_m2": área construída não residencial (nan se a fonte não informa),
     "residencial": True onde a fonte diz que é área residencial (sem área construída)}"""
    cache = C.WORK / "uso_solo.pkl"
    if cache.exists():
        with open(cache, "rb") as f:
            return pickle.load(f)
    clip = shapely.box(*C.BBOX)
    geoms, shares, nonres, resid = [], [], [], []
    src = C.RAW / "uso_solo"
    if (src / "sp_quadras.geojson").exists():
        n0 = len(geoms)
        for f in json.loads((src / "sp_quadras.geojson").read_text())["features"]:
            p = f["properties"]
            g = _geom(f)
            built = p.get("qt_area_construida_quadra_metro") or 0
            if g is None or not g.intersects(clip) or built <= 0:
                continue
            s = np.zeros(len(GROUPS))
            pct_nonres = 0.0
            for h, mix in USO_H.items():
                v = (p.get(f"vl_porcentagem_h{h}_quadra") or 0) / 100
                pct_nonres += v
                for grp, frac in mix.items():
                    s[G[grp]] += v * frac
            geoms.append(g); nonres.append(built * pct_nonres)
            shares.append(s / s.sum() if s.sum() > 0 else s); resid.append(pct_nonres < 0.05)
        log(f"uso do solo São Paulo (GeoSampa 2021): {len(geoms) - n0:,} quadras, "
            f"{sum(nonres[n0:]) / 1e6:,.0f} milhões de m² construídos não residenciais")
    if (src / "santo_andre.geojson").exists():
        n0 = len(geoms)
        for f in json.loads((src / "santo_andre.geojson").read_text())["features"]:
            grp = SIGA.get(f["properties"].get("CATEGORIA"))
            g = _geom(f)
            if grp is None or g is None:
                continue
            s = np.zeros(len(GROUPS))
            if grp != "residencial":
                s[G[grp]] = 1.0
            geoms.append(g); shares.append(s); nonres.append(np.nan); resid.append(grp == "residencial")
        log(f"uso do solo Santo André (SIGA 2020): {len(geoms) - n0:,} polígonos")
    data = {"geoms": np.array(geoms, dtype=object), "shares": np.array(shares).reshape(-1, len(GROUPS)),
            "nonres_m2": np.array(nonres, dtype=float), "residencial": np.array(resid, dtype=bool)}
    with open(cache, "wb") as f:
        pickle.dump(data, f)
    return data
