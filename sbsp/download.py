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

    for f in ("SP1.zip", "SP2_RM.zip"):
        download(C.CENSO2010_MICRODADOS_URL + f, C.RAW / "censo2010" / f, f"Censo 2010, amostra ({f})")
    download(C.INEP_ESCOLAR_URL, C.RAW / "inep" / C.INEP_ESCOLAR_ZIP, "Censo Escolar (INEP)")
    download(C.INEP_SUPERIOR_URL, C.RAW / "inep" / C.INEP_SUPERIOR_ZIP, "Censo da Educação Superior (INEP)")
    download(C.RAIS_ESTAB_URL, C.RAW / "rais" / C.RAIS_ESTAB_FILE, "RAIS, estabelecimentos")
    from . import landuse
    landuse.download()  # uso do solo das prefeituras que publicam em WFS
    from . import odmetro
    odmetro.download()  # Pesquisa OD 2023 do Metrô
    download(C.CNES_URL, C.RAW / "cnes" / C.CNES_FILE, "CNES, estabelecimentos de saúde (DATASUS)")
    amostra = C.RAW / "censo2022amostra"
    download(C.AREAS_COMPOSICAO_URL, amostra / "composicao_areas.xlsx", "setores de cada área de ponderação")
    download(C.AREAS_TABELAS_URL, amostra / "tabelas_xlsx.zip", "tabelas por área de ponderação (Censo 2022)")
    if not (amostra / "XLS" / "Tab10_1.xlsx").exists():
        import zipfile
        with zipfile.ZipFile(amostra / "tabelas_xlsx.zip") as z:
            z.extract(next(n for n in z.namelist() if n.endswith("Tab10_1.xlsx")), amostra)
    download(C.DEMOGRAFIA_URL, C.RAW / "demografia" / "Agregados_por_setores_demografia_BR.zip",
             "moradores por idade em cada setor (Censo 2022)")

    for path, url, what in ((C.RAW / "cempre_sp.json", C.CEMPRE_URL, "pessoal ocupado por município (IBGE/CEMPRE)"),
                            (C.RAW / "censo2022_trabalho_sp.json", C.TRABALHO_URL,
                             "ocupados por local de trabalho, por município (Censo 2022)")):
        if not path.exists():
            log(f"baixando {what}")
            req = urllib.request.Request(url, headers={"User-Agent": "saopaulo-subway-builder/1.1"})
            with urllib.request.urlopen(req, timeout=300) as r:
                path.write_bytes(r.read())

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
