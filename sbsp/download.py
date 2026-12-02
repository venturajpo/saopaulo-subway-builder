"""Etapa 1: baixa OpenStreetMap, setores do Censo 2022 e endereços do CNEFE 2022."""
import urllib.parse
import urllib.request

import config as C
from .common import download, list_http_dir, log, read_gpkg


def municipios_no_mapa():
    rows, _, _ = read_gpkg(C.RAW / "SP_setores_CD2022.gpkg", ["CD_MUN", "NM_MUN"], bbox=C.BBOX)
    return sorted({(r["CD_MUN"], r["NM_MUN"]) for r in rows})


def run():
    download(C.OSM_URL, C.RAW / "sudeste-latest.osm.pbf", "OpenStreetMap Sudeste")
    download(C.SETORES_URL, C.RAW / "SP_setores_CD2022.gpkg", "setores censitários SP (Censo 2022)")

    cempre = C.RAW / "cempre_sp.json"
    if not cempre.exists():
        log("baixando pessoal ocupado por município (IBGE/CEMPRE)")
        req = urllib.request.Request(C.CEMPRE_URL, headers={"User-Agent": "saopaulo-subway-builder/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            cempre.write_bytes(r.read())

    muns = municipios_no_mapa()
    log(f"{len(muns)} municípios dentro do mapa: " + ", ".join(n for _, n in muns))
    files = list_http_dir(C.CNEFE_DIR_URL)
    (C.RAW / "cnefe").mkdir(parents=True, exist_ok=True)
    for cd, nm in muns:
        match = [f for f in files if f.startswith(str(cd)) and f.lower().endswith(".zip")]
        if not match:
            log(f"AVISO: CNEFE não encontrado para {nm} ({cd})")
            continue

        download(C.CNEFE_DIR_URL + match[0], C.RAW / "cnefe" / f"{cd}.zip", f"CNEFE {nm}")
    log("downloads concluídos")
