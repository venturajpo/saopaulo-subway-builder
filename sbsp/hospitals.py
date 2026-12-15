"""Hospitais como demanda especial: CNES (Cadastro Nacional de Estabelecimentos de Saúde,
Ministério da Saúde / DATASUS), base completa do mês.

- Hospitais: tipo de unidade 05 (hospital geral), 07 (hospital especializado), 15 (unidade
  mista) e 62 (hospital-dia), com coordenadas do próprio CNES; sem coordenada, ou com
  coordenada fora do município do estabelecimento, pelo CEP e número via CNEFE.
- Tamanho: leitos existentes do estabelecimento (tabela de leitos do CNES).
- Viagens: HOSPITAL_TRIPS_PER_BED chegadas por leito por dia (pacientes de ambulatório e de
  pronto-socorro, visitas e acompanhantes). Os funcionários já estão nos empregos (RAIS).
"""
import csv
import io
import zipfile

import numpy as np

import config as C
from .common import log

HOSPITAL_TYPES = {"05", "07", "15", "62"}


def path():
    return C.RAW / "cnes" / C.CNES_FILE


def _rows(z, prefix):
    name = next(n for n in z.namelist() if n.split("/")[-1].lower().startswith(prefix.lower()))
    with z.open(name) as fh:
        rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
        head = [h.strip().strip('"').upper() for h in next(rd)]
        col = {h: i for i, h in enumerate(head)}
        for r in rd:
            yield col, r


def _f(v):
    try:
        return float(v.replace(",", "."))
    except (ValueError, AttributeError):
        return np.nan


def load():
    """[{id, name, lon, lat, beds}] dos hospitais dentro do mapa."""
    import shapely
    from .common import read_gpkg
    from .special import cep_index, geocode, inside
    idx = cep_index()
    # para conferir a coordenada do CNES: tem que cair no município do estabelecimento
    srows, sg, _ = read_gpkg(C.RAW / "SP_setores_CD2022.gpkg", ["CD_MUN"], bbox=C.BBOX)
    stree = shapely.STRtree(sg)

    def mun_at(lon, lat):
        hit = stree.query(shapely.Point(lon, lat), predicate="within")
        return str(srows[hit[0]]["CD_MUN"])[:6] if len(hit) else None
    with zipfile.ZipFile(path()) as z:
        beds = {}
        for col, r in _rows(z, "rlEstabComplementar"):
            u = r[col["CO_UNIDADE"]]
            q = _f(r[col["QT_EXIST"]])
            if u.startswith("35") and np.isfinite(q):  # CO_UNIDADE começa pelo código do município
                beds[u] = beds.get(u, 0) + int(q)
        hosp = []
        n_coord = n_cep = 0
        for col, r in _rows(z, "tbEstabelecimento"):
            if r[col["CO_ESTADO_GESTOR"]].strip() != "35" or r[col["TP_UNIDADE"]].strip().zfill(2) not in HOSPITAL_TYPES:
                continue
            u = r[col["CO_UNIDADE"]]
            b = beds.get(u, 0)
            if b <= 0:
                continue
            lat, lon = _f(r[col["NU_LATITUDE"]]), _f(r[col["NU_LONGITUDE"]])
            ok = np.isfinite(lat) and np.isfinite(lon) and inside(lon, lat)
            ok = ok and mun_at(lon, lat) == r[col["CO_MUNICIPIO_GESTOR"]].strip()
            if ok:
                n_coord += 1
            else:
                cep = "".join(ch for ch in r[col["CO_CEP"]] if ch.isdigit()).zfill(8)
                g = geocode(idx, cep, r[col.get("NU_ENDERECO", col["CO_CEP"])])
                if g is None:
                    continue
                lon, lat = g[0], g[1]
                if not inside(lon, lat):
                    continue
                n_cep += 1
            name = (r[col["NO_FANTASIA"]] or r[col.get("NO_RAZAO_SOCIAL", col["NO_FANTASIA"])]).strip()
            hosp.append({"id": f"HOS_{r[col['CO_CNES']].strip()}", "name": name.title()[:120],
                         "lon": float(lon), "lat": float(lat), "beds": b})
    log(f"hospitais no mapa (CNES {C.CNES_FILE[-10:-4]}): {len(hosp)} com leitos, {sum(h['beds'] for h in hosp):,} leitos "
        f"(coordenada do CNES: {n_coord}, pelo CEP: {n_cep})")
    return hosp
