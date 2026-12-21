"""Etapa 5: demanda (demand_data.json).

- Viajantes (moradores que vão trabalhar): em cada município, os ocupados que
  trabalham fora de casa (Censo 2022, tabela 10329), repartidos entre os setores
  censitários pela população de 15 a 59 anos de cada setor (Censo 2022).
- Empregos: total por município do CEMPRE (IBGE), distribuído dentro do município
  pela área construída dos prédios do OSM que têm endereços não residenciais no
  CNEFE 2022 (IBGE).
- Viagens casa→trabalho: modelo gravitacional com tempo de carro real na malha
  viária do OSM, balanceado para fechar viajantes por zona, empregos por zona e a
  fração de cada município que trabalha no próprio município (Censo 2022), e
  calibrado para um tempo médio de viagem (config.TARGET_MEAN_COMMUTE_MIN).
- Aeroportos: pontos nos terminais do OSM, atraindo viagens de toda a região.
- Pontos de demanda: os viajantes de cada setor ficam nos domicílios do CNEFE 2022 do setor
  e os empregos nos endereços de trabalho; os dois são agrupados por município em células
  que se dividem onde há mais gente (cluster_sites), e cada ponto fica no centro dos
  domicílios e endereços do seu grupo.
"""
import csv
import io
import json
import math
import multiprocessing as mp
import pickle
import re
import zipfile
from collections import defaultdict

import numpy as np
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

import config as C
from .common import LocalProj, haversine_m, log, read_gpkg

ROUTING_TYPES = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
                 "secondary", "secondary_link", "tertiary", "tertiary_link"}
ACCESS_SPEED = 20 / 3.6  # m/s até a avenida mais próxima
DETOUR = 1.3


def _int(v):
    try:
        return int(float(str(v).replace(",", ".")))
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------- dados
def load_working_age():
    """Moradores de 15 a 59 anos e total de moradores de cada setor de SP (Censo 2022).

    Setores pequenos têm valores suprimidos pelo IBGE ("X"): ficam como None e
    recebem depois a proporção de 15–59 anos do município."""
    zpath = C.RAW / "demografia" / "Agregados_por_setores_demografia_BR.zip"
    wa, tot = {}, {}
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as fh:
            rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
            head = next(rd)
            ic = head.index("CD_setor")
            iwa = [head.index(c) for c in C.WORKING_AGE_COLS]
            itot = head.index("V01006")
            for r in rd:
                cd = r[ic]
                if not cd.startswith("35"):
                    continue
                vals = [r[i] for i in iwa]
                wa[cd] = None if any(not v.isdigit() for v in vals) else sum(int(v) for v in vals)
                tot[cd] = int(r[itot]) if r[itot].isdigit() else None
    return wa, tot


def load_work_location():
    """Por município (Censo 2022, tabela 10329): ocupados que trabalham fora de casa
    e quantos deles trabalham no próprio município."""
    data = json.loads((C.RAW / "censo2022_trabalho_sp.json").read_text())
    by = defaultdict(dict)
    for row in data[1:]:
        if row["V"].isdigit():
            by[int(row["D1C"])][row["D4C"]] = int(row["V"])
    out = {}
    for m, v in by.items():
        own, other = v.get("12169", 0), v.get("12188", 0)
        if own + other > 0:
            out[m] = (own + other, own / (own + other))  # (trabalham fora de casa, fração no próprio município)
    return out


def load_residents():
    """Setores do Censo 2022 dentro do mapa, com moradores e viajantes.

    Viajantes de cada setor = ocupados que trabalham fora de casa na área de ponderação
    do setor (Censo 2022, amostra, tabela 10.1) × participação do setor na população de
    15 a 59 anos da área. Sem dado da área, usa o município (tabela 10329)."""
    from . import areas
    cols = ["CD_SETOR", "CD_MUN", "NM_MUN", "NM_DIST", "NM_BAIRRO", "V0001"]
    rows, geoms, srs = read_gpkg(C.RAW / "SP_setores_CD2022.gpkg", cols, bbox=C.BBOX)
    pts = shapely.point_on_surface(geoms)
    xy = shapely.get_coordinates(pts)
    pop = np.array([_int(r["V0001"]) for r in rows], dtype=float)
    x0, y0, x1, y1 = C.BBOX
    keep = (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1) & (pop > 0)
    rows = [r for r, k in zip(rows, keep) if k]
    xy, pop = xy[keep], pop[keep]
    log(f"Censo 2022: {len(rows)} setores com moradores, {pop.sum():,.0f} pessoas dentro do mapa (SRS {srs})")

    wa, tot = load_working_age()
    work = load_work_location()
    ap_data = areas.load()
    setor_ap, ap_work = ap_data["setor"], ap_data["ap"]
    # proporção de 15–59 anos de cada município (para setores com idade suprimida)
    m_wa, m_tot_known = defaultdict(float), defaultdict(float)
    for cd, w in wa.items():
        if w is not None and tot[cd]:
            m_wa[int(cd[:7])] += w
            m_tot_known[int(cd[:7])] += tot[cd]
    share = {m: m_wa[m] / m_tot_known[m] for m in m_tot_known if m_tot_known[m] > 0}

    def wa_of(cd, total):
        w = wa.get(cd)
        return w if w is not None else (total or 0) * share.get(int(cd[:7]), 0.6)

    # 15–59 anos de cada área de ponderação e de cada município inteiros (inclusive fora do mapa)
    ap_wa, mun_wa = defaultdict(float), defaultdict(float)
    for cd in wa:
        w = wa_of(cd, tot[cd])
        mun_wa[int(cd[:7])] += w
        if cd in setor_ap:
            ap_wa[setor_ap[cd]] += w

    mun = np.array([int(r["CD_MUN"]) for r in rows], dtype=np.int64)
    ap = np.full(len(rows), -1, dtype=np.int64)
    w_age = np.empty(len(rows))
    commuters = np.empty(len(rows))
    suppressed = by_ap = 0.0
    for i, r in enumerate(rows):
        cd = str(r["CD_SETOR"])
        if wa.get(cd) is None:
            suppressed += pop[i]
        w_age[i] = wa_of(cd, pop[i])
        a = setor_ap.get(cd)
        if a in ap_work and ap_wa.get(a):
            ap[i] = a
            commuters[i] = ap_work[a][0] * w_age[i] / ap_wa[a]
            by_ap += pop[i]
        elif mun[i] in work and mun_wa.get(mun[i]):
            commuters[i] = work[mun[i]][0] * w_age[i] / mun_wa[mun[i]]
        else:
            commuters[i] = pop[i] * C.COMMUTE_RATE
    log(f"  15 a 59 anos: {w_age.sum():,.0f} pessoas ({suppressed / pop.sum():.1%} da população em setores "
        f"com idade suprimida, que usam a proporção do município)")
    log(f"  trabalham fora de casa (Censo 2022, amostra): {commuters.sum():,.0f} viajantes "
        f"({commuters.sum() / pop.sum():.1%} da população); {by_ap / pop.sum():.1%} da população com o dado "
        f"da área de ponderação ({len(set(ap[ap >= 0])):,} áreas), o resto pelo município")
    contain = {m: c for m, (_, c) in work.items()}
    contain_ap = {a: c for a, (_, c) in ap_work.items()}
    return rows, xy, pop, commuters, mun, ap, contain, contain_ap


NONRES = (2, 3, 4, 5, 6, 8)  # espécies do CNEFE que são locais de trabalho


def read_cnefe():
    """Todos os endereços do CNEFE dentro do mapa: lon, lat, espécie, município.
    Também devolve, por município, a fração dos endereços de trabalho que cai dentro do mapa."""
    x0, y0, x1, y1 = C.BBOX
    lon, lat, esp, mun, cep = [], [], [], [], []
    frac = {}
    for zf in sorted((C.RAW / "cnefe").glob("*.zip")):
        cd = int(zf.stem)
        n_all = n_in = 0
        with zipfile.ZipFile(zf) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            with z.open(name) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
                head = [h.strip().upper() for h in next(rd)]
                ie, ila, ilo, ic = (head.index(k) for k in ("COD_ESPECIE", "LATITUDE", "LONGITUDE", "CEP"))
                for r in rd:
                    e = _int(r[ie])
                    if e == 7 or e == 0:
                        continue
                    try:
                        la, lo = float(r[ila].replace(",", ".")), float(r[ilo].replace(",", "."))
                    except ValueError:
                        continue
                    inside = x0 <= lo <= x1 and y0 <= la <= y1
                    if e != 1:
                        n_all += 1
                        n_in += inside
                    if inside:
                        lon.append(lo); lat.append(la); esp.append(e); mun.append(cd)
                        cep.append(int(r[ic]) if r[ic].strip().isdigit() else 0)
        frac[cd] = n_in / n_all if n_all else 0.0
    return (np.array(lon), np.array(lat), np.array(esp, dtype=np.int8), np.array(mun, dtype=np.int64), frac,
            np.array(cep, dtype=np.int64))


def load_dwellings():
    """Domicílios do CNEFE 2022 dentro do mapa (espécie 1 = particular, 2 = coletivo), juntados
    por coordenada dentro de cada setor: {"setor": código, "lon", "lat", "n": domicílios}.
    Um prédio de apartamentos aparece uma vez por unidade, então n já mede a densidade."""
    cache = C.WORK / "cnefe_domicilios.npz"
    if cache.exists():
        d = np.load(cache)
        return {k: d[k] for k in d.files}
    x0, y0, x1, y1 = C.BBOX
    cnt = defaultdict(int)
    for zf in sorted((C.RAW / "cnefe").glob("*.zip")):
        with zipfile.ZipFile(zf) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            with z.open(name) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
                head = [h.strip().upper() for h in next(rd)]
                ie, ila, ilo, ist = (head.index(k) for k in ("COD_ESPECIE", "LATITUDE", "LONGITUDE", "COD_SETOR"))
                for r in rd:
                    if r[ie] not in ("1", "2"):
                        continue
                    try:
                        la, lo = float(r[ila].replace(",", ".")), float(r[ilo].replace(",", "."))
                    except ValueError:
                        continue
                    if x0 <= lo <= x1 and y0 <= la <= y1:
                        cnt[(r[ist].strip(), round(lo, 5), round(la, 5))] += 1
    keys = list(cnt)
    out = {"setor": np.array([k[0] for k in keys]), "lon": np.array([k[1] for k in keys]),
           "lat": np.array([k[2] for k in keys]), "n": np.array([cnt[k] for k in keys], dtype=np.int32)}
    np.savez(cache, **out)
    log(f"CNEFE 2022: {out['n'].sum():,} domicílios em {len(keys):,} coordenadas dentro do mapa")
    return out


def dwelling_tracts(dw, setores):
    """Setor (índice em setores) de cada coordenada de domicílio, pelo polígono em que ela cai.
    O código de setor do CNEFE é da malha preliminar: só 75% batem com a malha final do Censo."""
    rows, geoms, _ = read_gpkg(C.RAW / "SP_setores_CD2022.gpkg", ["CD_SETOR"], bbox=C.BBOX)
    sidx = {str(r["CD_SETOR"]): i for i, r in enumerate(setores)}
    g_set = np.array([sidx.get(str(r["CD_SETOR"]), -1) for r in rows])
    pi, gi = shapely.STRtree(geoms).query(shapely.points(dw["lon"], dw["lat"]), predicate="within")
    out = np.array([sidx.get(c[:15], -1) for c in dw["setor"]])  # fora de todo polígono: pelo código
    out[pi] = g_set[gi]
    return out


def _wkmeans(X, w, k, rng, iters=30):
    """k-means ponderado (k-means++ para começar). Devolve o grupo de cada linha de X."""
    n = len(X)
    if k >= n:
        return np.arange(n)
    if k <= 1:
        return np.zeros(n, dtype=np.int64)
    p = w / w.sum()
    cent = [int(rng.choice(n, p=p))]
    d2 = ((X - X[cent[0]]) ** 2).sum(1)
    for _ in range(k - 1):
        q = w * d2
        if q.sum() <= 0:
            break
        c = int(rng.choice(n, p=q / q.sum()))
        cent.append(c)
        d2 = np.minimum(d2, ((X - X[c]) ** 2).sum(1))
    Cm = X[cent].astype(float)
    lab = np.zeros(n, dtype=np.int64)
    for it in range(iters):
        new = cKDTree(Cm).query(X)[1]
        if it and np.array_equal(new, lab):
            break
        lab = new
        W = np.bincount(lab, weights=w, minlength=len(Cm))
        ok = W > 0
        for d in range(2):
            Cm[ok, d] = np.bincount(lab, weights=w * X[:, d], minlength=len(Cm))[ok] / W[ok]
    return np.unique(lab, return_inverse=True)[1]


def cluster_group(X, w, target, rng):
    """Agrupa os locais de um município ou área de ponderação em pontos de demanda: k-means
    ponderado com cerca de `target` pessoas por ponto, e depois divide em dois os grupos
    espalhados demais (raio médio acima de POINT_MAX_RADIUS_M), como povoados separados.
    Os locais são setores e pedaços de setor, que seguem as quadras: o resultado não forma grade."""
    k = max(1, int(round(w.sum() / target)))
    lab = _wkmeans(X, w, k, rng)
    out = np.empty(len(X), dtype=np.int64)
    stack = [np.nonzero(lab == g)[0] for g in range(int(lab.max()) + 1)]
    nl = 0
    while stack:
        idx = stack.pop()
        ww = w[idx]
        c = (X[idx] * ww[:, None]).sum(0) / max(ww.sum(), 1e-9)
        rad = np.sqrt((((X[idx] - c) ** 2).sum(1) * ww).sum() / max(ww.sum(), 1e-9))
        if len(idx) > 1 and rad > C.POINT_MAX_RADIUS_M and ww.sum() > C.POINT_SPLIT_MIN_PEOPLE:
            sub = _wkmeans(X[idx], ww + 1e-9, 2, rng)
            stack += [idx[sub == 0], idx[sub == 1]]
            continue
        out[idx] = nl
        nl += 1
    return out


def cluster_sites(xy, w, group, target, rng):
    """cluster_group em cada grupo; devolve um rótulo global (0..n-1) para cada local."""
    lab = np.empty(len(w), dtype=np.int64)
    order = np.argsort(group, kind="stable")
    g_sorted = group[order]
    cuts = np.flatnonzero(np.diff(g_sorted)) + 1
    nl = 0
    for idx in np.split(order, cuts):
        sub = cluster_group(xy[idx], w[idx], target, rng)
        lab[idx] = nl + sub
        nl += int(sub.max()) + 1
    return lab


def aggregate(keys, cols):
    """Soma as colunas por chave; devolve (chaves únicas, índice de cada linha, somas)."""
    uk, inv = np.unique(keys, return_inverse=True)
    return uk, inv, [np.bincount(inv, weights=c, minlength=len(uk)) for c in cols]


def load_cempre():
    """Pessoal ocupado total por município (IBGE/CEMPRE, tabela SIDRA 6450)."""
    data = json.loads((C.RAW / "cempre_sp.json").read_text())
    out = {}
    for row in data[1:]:
        try:
            out[int(row["D1C"])] = float(row["V"])
        except (ValueError, KeyError):
            pass
    return out


# tipo de prédio pela etiqueta do OSM
OSM_TYPE = {}
for _t, _tags in (
        ("escritorio", "office commercial bank public government civic townhall police fire_station courthouse"),
        ("comercio", "retail supermarket kiosk shop restaurant fast_food pharmacy mall hotel cafe bar marketplace "
                     "fuel car_wash cinema theatre"),
        ("industria", "industrial manufacture factory"),
        ("deposito", "warehouse storage_tank hangar shed transportation train_station"),
        ("ensino", "school university college kindergarten"),
        ("saude", "hospital clinic healthcare doctors dentist"),
        ("religioso", "church place_of_worship temple mosque chapel cathedral synagogue"),
        ("residencial", "house apartments residential detached terrace semidetached_house bungalow dormitory"),
        ("agro", "farm barn farm_auxiliary greenhouse stable")):
    for _x in _tags.split():
        OSM_TYPE[_x] = _t
SPECIES_TYPE = {3: "agro", 4: "ensino", 5: "saude", 8: "religioso"}
# afinidade grupo de atividade × tipo de prédio (pesos genéricos, não calibrados para SP)
NEAR = {("deposito", "industria"), ("industria", "deposito"), ("comercio", "escritorio"),
        ("escritorio", "comercio"), ("saude", "escritorio"), ("ensino", "escritorio")}


def affinity(group, btype):
    if not btype:
        return 1.0
    if btype == group:
        return 4.0
    if (group, btype) in NEAR:
        return 1.5
    if btype == "residencial":
        return 0.2
    return 0.3


def building_types(polys, btag, floor_area, heights, share, osm, bld, esp):
    """Tipo de cada prédio: etiqueta do OSM; senão a espécie do CNEFE dentro dele (ensino,
    saúde, templo); senão área industrial/comercial do OSM; senão o porte (galpão grande e
    baixo = indústria; torre com maioria de endereços não residenciais = escritório)."""
    t = np.array([OSM_TYPE.get(b, "") for b in btag], dtype=object)
    for e, name in SPECIES_TYPE.items():
        hit = np.unique(bld[(bld >= 0) & (esp == e)])
        empty = hit[t[hit] == ""]
        t[empty] = name
    cent = shapely.centroid(polys)
    for key, name in (("industrial", "industria"), ("commercial", "comercio")):
        areas = osm[key] if key == "industrial" else [g for k, g in osm[key] if k == "commercial"]
        if not len(areas):
            continue
        a = shapely.make_valid(shapely.from_wkb(areas))
        bi, _ = shapely.STRtree(a).query(cent, predicate="within")
        bi = np.unique(bi)
        t[bi[t[bi] == ""]] = name
    footprint = floor_area / np.maximum(1, np.round(heights / 3.2))
    big_low = (t == "") & (footprint >= 2500) & (heights <= 15)
    t[big_low] = "industria"
    tower = (t == "") & (heights >= 30) & (share >= 0.5)
    t[tower] = "escritorio"
    return t


LU_G = {}


def apply_landuse(lon, lat, w, atype):
    """Uso do solo das prefeituras (sbsp/landuse.py) em cada endereço de trabalho.

    Devolve o peso de cada endereço e a matriz de afinidade endereço × grupo de atividade.
    - Quadras de São Paulo (área construída não residencial do IPTU por quadra): o peso dos
      endereços de trabalho da quadra passa a somar a área não residencial da quadra
      (dividida entre eles pelo peso do prédio de cada um), mais 10% do peso antigo para não
      zerar quem trabalha em quadra só residencial.
    - Tipo de atividade: onde o prédio não tem tipo conhecido, a afinidade vem da mistura de
      usos da quadra (São Paulo) ou da categoria do polígono (Santo André)."""
    from . import landuse
    LU_G.update(landuse.G)
    types = sorted(set(atype.tolist()))
    tab = np.array([[affinity(g, t) for g in landuse.GROUPS] for t in types])
    aff = tab[np.searchsorted(types, atype)]
    lu = landuse.load()
    if not len(lu["geoms"]):
        return w, aff
    ai, qi = shapely.STRtree(lu["geoms"]).query(shapely.points(lon, lat), predicate="within")
    ai, first = np.unique(ai, return_index=True)
    qi = qi[first]
    sh, resid, nonres = lu["shares"][qi], lu["residencial"][qi], lu["nonres_m2"][qi]
    # afinidade pela mistura de usos, só onde o prédio não tem tipo próprio
    near = np.zeros((len(landuse.GROUPS), len(landuse.GROUPS)))
    for a, b in NEAR:
        near[landuse.G[a], landuse.G[b]] = 1.0
    free = atype[ai] == ""
    mix = 0.3 + 3.7 * sh + 1.2 * sh @ near.T
    use = free & (sh.sum(1) > 0)
    aff[ai[use]] = mix[use]
    aff[ai[free & resid]] = 0.2
    # peso pela área construída não residencial da quadra (São Paulo)
    m = np.isfinite(nonres)
    old = w.copy()
    sumw = np.bincount(qi[m], weights=old[ai[m]], minlength=len(lu["geoms"]))
    w = w.copy()
    w[ai[m]] = nonres[m] * old[ai[m]] / np.maximum(sumw[qi[m]], 1e-9) + 0.1 * old[ai[m]]
    log(f"  uso do solo das prefeituras: {len(ai):,} endereços de trabalho dentro de um polígono; "
        f"{m.sum():,} com área não residencial do IPTU (São Paulo), tipo de atividade novo para {use.sum():,}")
    return w, aff


def load_jobs():
    """Empregos por endereço de trabalho do CNEFE 2022.

    Devolve, para cada ponto: empregos formais da RAIS (absolutos) e um peso de forma para
    o resto (normalizado em cada município). O total de cada município é decidido depois,
    pelos fluxos do Censo.

    - RAIS: os vínculos de cada CEP e grupo de atividade vão para os endereços de trabalho do
      CNEFE com aquele CEP, pesados pela área construída do prédio × afinidade entre a
      atividade e o tipo do prédio. CEP sem endereço de trabalho: centro do CEP.
    - Resto (sem carteira, terceirizados no cliente, sedes muito grandes): pela área
      construída dos prédios com endereços não residenciais, como nas versões anteriores.
    """
    from . import rais, special
    from .geo import load_buildings
    lon, lat, esp, mun, frac, cep = read_cnefe()
    log(f"CNEFE 2022: {len(lon):,} endereços dentro do mapa, {np.isin(esp, NONRES).sum():,} de trabalho")
    _, heights, _, polys, btag = load_buildings(with_type=True)
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)
    floors = np.maximum(1, np.round(heights / 3.2))
    floor_area = shapely.area(proj.geom_fwd(polys)) * floors
    # o IBGE põe o ponto do endereço na calçada, então liga cada endereço ao prédio
    # mais próximo até ~30 m (distância em graus; 0,00028° ≈ 30 m aqui)
    tree = shapely.STRtree(polys)
    bld = np.full(len(lon), -1)
    step = 2_000_000
    for s in range(0, len(lon), step):
        pts = shapely.points(lon[s:s + step], lat[s:s + step])
        pi, bi = tree.query_nearest(pts, max_distance=0.00028, all_matches=False)
        bld[s + pi] = bi
    del tree
    work = np.isin(esp, NONRES)
    inb = bld >= 0
    n_work = np.bincount(bld[inb & work], minlength=len(polys))
    n_home = np.bincount(bld[inb & ~work], minlength=len(polys))
    share = np.divide(n_work, n_work + n_home, out=np.zeros(len(polys)), where=(n_work + n_home) > 0)
    per_addr = np.divide(floor_area * share, n_work, out=np.zeros(len(polys)), where=n_work > 0)
    fallback = np.array([C.FALLBACK_JOB_AREA_M2.get(int(e), 150.0) for e in range(9)])
    w = np.where(inb, per_addr[np.maximum(bld, 0)], fallback[esp])
    with open(C.WORK / "osm.pkl", "rb") as f:
        osm = pickle.load(f)
    btype = building_types(polys, btag, floor_area, heights, share, osm, bld, esp)
    del osm
    atype = np.where(inb, btype[np.maximum(bld, 0)], np.array([SPECIES_TYPE.get(int(e), "") for e in range(9)],
                                                              dtype=object)[esp])
    keep = work & (w > 0)
    lon, lat, mun, w, cep, atype = lon[keep], lat[keep], mun[keep], w[keep], cep[keep], atype[keep]
    log(f"  {inb[work].mean():.0%} dos endereços de trabalho caem dentro de um prédio do OSM; tipo conhecido "
        f"para {(atype != '').mean():.0%} deles")
    w, aff = apply_landuse(lon, lat, w, atype)

    # ---- RAIS por CEP e atividade
    rjobs, pool = rais.load(sorted(set(mun.tolist())))
    order = np.argsort(cep, kind="stable")
    ceps_sorted = cep[order]
    jr = np.zeros(len(lon))
    extra = defaultdict(float)  # (lon, lat, mun) → empregos de CEPs sem endereço de trabalho
    idx = special.cep_index()
    placed = {"endereços do CEP": 0.0, "centro do CEP": 0.0, "região do CEP": 0.0, "bolo do município": 0.0}
    for (c8, m, g), v in rjobs.items():
        c = int(c8)
        a, b = np.searchsorted(ceps_sorted, c), np.searchsorted(ceps_sorted, c, side="right")
        if b > a:
            sel = order[a:b]
            wt = w[sel] * aff[sel, LU_G[g]]
            jr[sel] += v * wt / wt.sum()
            placed["endereços do CEP"] += v
            continue
        if c8 in idx["cep"]:
            lo_, la_ = idx["cep"][c8]
            extra[(round(lo_, 5), round(la_, 5), m)] += v
            placed["centro do CEP"] += v
        elif c8[:5] in idx["cep5"]:
            lo_, la_ = idx["cep5"][c8[:5]]
            extra[(round(lo_, 5), round(la_, 5), m)] += v
            placed["região do CEP"] += v
        else:
            pool[m] += v
            placed["bolo do município"] += v
    tot = sum(placed.values())
    log("  RAIS por CEP: " + ", ".join(f"{k} {v / tot:.0%}" for k, v in placed.items()))
    x0, y0, x1, y1 = C.BBOX
    ex = [(k, v) for k, v in extra.items() if x0 <= k[0] <= x1 and y0 <= k[1] <= y1]
    lon = np.concatenate([lon, [k[0] for k, _ in ex]])
    lat = np.concatenate([lat, [k[1] for k, _ in ex]])
    mun = np.concatenate([mun, np.array([k[2] for k, _ in ex], dtype=np.int64)])
    jr = np.concatenate([jr, [v for _, v in ex]])
    w = np.concatenate([w, np.zeros(len(ex))])
    # peso de forma do resto, normalizado em cada município
    wsum = defaultdict(float)
    for m, x in zip(mun, w):
        wsum[m] += x
    jc = np.array([x / wsum[m] if wsum[m] > 0 else 0.0 for m, x in zip(mun, w)])
    rais_m = defaultdict(float)
    for m, x in zip(mun, jr):
        rais_m[m] += x
    return np.column_stack([lon, lat]), jr, jc, mun, dict(pool), dict(rais_m)


# --------------------------------------------------------------------------- malha viária
_G = None  # grafo compartilhado com os processos filhos (fork)


def _dijkstra_job(args):
    srcs, targets = args
    d = dijkstra(_G, directed=True, indices=srcs, limit=6 * 3600)
    return [d[k, t] for k, t in enumerate(targets)]


class Roads:
    """Malha viária (avenidas e acima) reduzida aos cruzamentos, para Dijkstra rápido."""

    def __init__(self, osm, proj):
        ways = [r for r in osm["roads"] if r["highway"] in ROUTING_TYPES]
        use = defaultdict(int)
        for r in ways:
            for ref in r["refs"]:
                use[ref] += 1
            use[r["refs"][0]] += 2
            use[r["refs"][-1]] += 2
        ids, lon, lat = {}, [], []
        ea, eb, et = [], [], []
        for r in ways:
            v = C.ROAD_SPEEDS_KMH[r["highway"]] / 3.6
            co = np.array(r["coords"])
            seg = haversine_m(co[:-1, 0], co[:-1, 1], co[1:, 0], co[1:, 1]) / v
            cum = np.concatenate(([0.0], np.cumsum(seg)))
            cut = [k for k, ref in enumerate(r["refs"]) if use[ref] >= 2]
            for k in cut:
                ref = r["refs"][k]
                if ref not in ids:
                    ids[ref] = len(lon)
                    lon.append(co[k, 0]); lat.append(co[k, 1])
            for k0, k1 in zip(cut[:-1], cut[1:]):
                a, b, t = ids[r["refs"][k0]], ids[r["refs"][k1]], cum[k1] - cum[k0]
                if r["reverse"]:
                    a, b = b, a
                ea.append(a); eb.append(b); et.append(t)
                if not (r["oneway"] or r["reverse"]):
                    ea.append(b); eb.append(a); et.append(t)
        a, b, t = np.array(ea), np.array(eb), np.array(et)
        n = len(lon)
        g = csr_matrix((np.maximum(t, 0.01), (a, b)), shape=(n, n))
        _, lab = connected_components(g, directed=True, connection="strong")
        main = np.bincount(lab).argmax()
        keep = np.nonzero(lab == main)[0]
        remap = -np.ones(n, dtype=np.int64)
        remap[keep] = np.arange(len(keep))
        g = g[keep][:, keep]
        self.graph = g.tocsr()
        self.lon, self.lat = np.array(lon)[keep], np.array(lat)[keep]
        self.xy = np.column_stack(proj.fwd(self.lon, self.lat))
        self.tree = cKDTree(self.xy)
        log(f"malha viária para tempos de carro: {len(keep):,} nós, {self.graph.nnz:,} trechos")

    def snap(self, xy):
        d, i = self.tree.query(xy)
        return i, d * DETOUR / ACCESS_SPEED

    def times(self, srcs, targets, batch=16):
        """Para cada origem srcs[k], tempos até os nós targets[k] (em paralelo)."""
        global _G
        _G = self.graph
        jobs = [(srcs[s:s + batch], targets[s:s + batch]) for s in range(0, len(srcs), batch)]
        out = []
        with mp.get_context("fork").Pool(C.WORKERS) as pool:
            for k, res in enumerate(pool.imap(_dijkstra_job, jobs)):
                out.extend(res)
                if k % 50 == 0:
                    log(f"    rotas: {min((k + 1) * batch, len(srcs))}/{len(srcs)} origens")
        return out


# --------------------------------------------------------------------------- aeroportos
def airport_terminals(osm):
    out = []
    terms = [(t["name"], shapely.from_wkb(t["wkb"])) for t in osm["terminals"]]
    for ap in C.AIRPORTS:
        aero = [a for a in osm["aerodromes"]
                if a["icao"] == ap["icao"] or (ap["iata"] and a["iata"] == ap["iata"])]
        if not aero:
            log(f"AVISO: aeroporto {ap['iata']} não encontrado no OSM")
            continue
        poly = shapely.from_wkb(aero[0]["wkb"])
        # só terminais de passageiros com nome (sem cargas, píeres, aviação geral, heliportos)
        skip = ("carga", "cargo", "teca", "executiv", "aviação geral", "autoridade", "heli", "pier", "píer")
        mine = [(n, g) for n, g in terms if n and poly.contains(g.centroid)
                and not any(k in n.lower() for k in skip)]
        jobs = ap["pax_millions"] * C.AIRPORT_JOBS_PER_MILLION_PAX
        if not mine:
            c = poly.centroid
            out.append({"id": f"AIR_{ap['iata']}_T1", "lon": c.x, "lat": c.y, "jobs": jobs, "name": ap["name"]})
            continue
        areas = np.array([g.area for _, g in mine])
        mine = sorted(zip(mine, areas), key=lambda m: m[0][0])
        used = set()
        for k, ((n, g), a) in enumerate(mine, 1):
            c = g.centroid
            num = re.search(r"\d+", n)
            tag = f"T{num.group()}" if num and f"T{num.group()}" not in used else f"T{k}"
            if tag in used:
                tag = f"T{k}_{len(used)}"
            used.add(tag)
            out.append({"id": f"AIR_{ap['iata']}_{tag}", "lon": c.x, "lat": c.y,
                        "jobs": jobs * a / areas.sum(), "name": f"{ap['name']} {n}".strip()})
    for t in out:
        log(f"  aeroporto {t['id']} ({t['name']}): ~{t['jobs']:,.0f} viagens/dia")
    return out


# --------------------------------------------------------------------------- modelo
def furness(O, D, F, iters=300, tol=1e-4):
    """Balanceamento duplo: linhas somam O (viajantes) e colunas somam D (empregos)."""
    a = np.ones(len(O))
    b = np.ones(len(D))
    for _ in range(iters):
        a = np.where(O > 0, O / np.maximum(F @ b, 1e-300), 0)
        b = np.where(D > 0, D / np.maximum(F.T @ a, 1e-300), 0)
        if np.abs(a * (F @ b) - O).sum() / O.sum() < tol:
            break
    return (a[:, None] * F) * b[None, :]


def calibrate_beta(O, D, T, target_s):
    """Decaimento com o tempo de carro que dá o tempo médio desejado (gravitacional simples)."""
    Tn = T - T.min(axis=1, keepdims=True)  # evita underflow; não muda o resultado balanceado
    lo, hi = 1e-6, 5e-2
    for _ in range(20):
        beta = math.sqrt(lo * hi)
        M = furness(O, D, np.exp(-beta * Tn), iters=80, tol=1e-3)
        if (M * T).sum() / M.sum() > target_s:
            lo = beta
        else:
            hi = beta
    return beta


def area_quotas(R, home, prior, gravity_seed, contain):
    """Viagens de cada área de ponderação (origem) para cada município (destino), só com
    dados do Censo.

    Para cada área: os viajantes de hoje (R, Censo 2022); a fração que trabalha no próprio
    município (Censo 2022, tabela 10.1 da área); e, para os que saem, a divisão entre os
    municípios de destino da amostra do Censo 2010 (do município da área). Uma semente
    gravitacional pequena (2%) cobre pares que a amostra de 2010 não registrou."""
    na, nm = gravity_seed.shape
    Q = np.zeros((na, nm))
    for a in range(na):
        m = home[a]
        if R[a] <= 0 or m < 0:
            continue
        if not np.isnan(contain[a]):
            c = contain[a]
        elif prior[m].sum() > 0:
            c = prior[m, m] / prior[m].sum()
        else:
            c = 0.8
        off = prior[m].copy()
        off[m] = 0
        g = gravity_seed[a].copy()
        g[m] = 0
        g = g / g.sum() if g.sum() > 0 else np.zeros(nm)
        shares = 0.98 * off / off.sum() + 0.02 * g if off.sum() > 0 else g
        if shares.sum() <= 0:
            c = 1.0
        Q[a, m] = R[a] * c
        Q[a] += R[a] * (1 - c) * shares
    return Q


def furness_blocks(O, D, F, zo, zd, Q, iters=300, tol=1e-4):
    """Balanceamento das zonas com três restrições: viajantes por zona (O), empregos por
    zona (D) e o total de cada bloco origem × destino (Q, de `area_quotas`); `zo` e `zd`
    dizem o bloco de origem (área de ponderação) e de destino (município) de cada zona."""
    no, nd = Q.shape
    Zo = np.zeros((len(O), no))
    Zo[np.arange(len(O)), zo] = 1.0
    Zd = np.zeros((len(O), nd))
    Zd[np.arange(len(O)), zd] = 1.0
    H = np.ones((no, nd))
    a, b = np.ones(len(O)), np.ones(len(D))
    for _ in range(iters):
        K = F * H[zo[:, None], zd[None, :]]
        a = np.where(O > 0, O / np.maximum(K @ b, 1e-300), 0)
        b = np.where(D > 0, D / np.maximum(K.T @ a, 1e-300), 0)
        M = (a[:, None] * K) * b[None, :]
        B = Zo.T @ M @ Zd
        H *= np.divide(Q, B, out=np.ones_like(Q), where=B > 0)
        err = np.abs(M.sum(1) - O).sum() / O.sum() + np.abs(B - Q).sum() / Q.sum()
        if err < tol:
            break
    return M


def onehot(idx, n):
    Z = np.zeros((len(idx), n))
    Z[np.arange(len(idx)), idx] = 1.0
    return Z


def od_zones(od_workers, proj, zxy, regular):
    """Zona de casa e de trabalho de cada trabalhador da Pesquisa OD (zona comum mais perto,
    até 2 km). Devolve (zona casa, zona trabalho, peso)."""
    from scipy.spatial import cKDTree
    idx = np.nonzero(regular)[0]
    tree = cKDTree(zxy[idx])
    hx, hy = proj.fwd(od_workers["home"][:, 0], od_workers["home"][:, 1])
    wx, wy = proj.fwd(od_workers["work"][:, 0], od_workers["work"][:, 1])
    dh, ih = tree.query(np.column_stack([hx, hy]), distance_upper_bound=2000)
    dw, iw = tree.query(np.column_stack([wx, wy]), distance_upper_bound=2000)
    ok = np.isfinite(dh) & np.isfinite(dw)
    log(f"Pesquisa OD 2023: {ok.sum():,} de {len(ok):,} trabalhadores com casa e trabalho dentro do mapa")
    return idx[ih[ok]], idx[iw[ok]], od_workers["weight"][ok]


def od_municipal_prior(prior, od, zm):
    """Pares de municípios: para quem mora na RMSP, a divisão de quem sai do município passa a
    vir da Pesquisa OD 2023 (mais recente que a amostra do Censo 2010), misturada com 2010
    conforme o tamanho da amostra de cada município."""
    zh, zw, wt = od
    nm = prior.shape[0]
    mo, md = zm[zh], zm[zw]
    S = np.zeros((nm, nm))
    np.add.at(S, (mo, md), wt)
    n = np.zeros((nm, nm))
    np.add.at(n, (mo, md), 1)
    out = prior.copy()
    changed = 0
    for o in range(nm - 1):
        off_od = S[o].copy(); off_od[o] = 0
        n_off = n[o].sum() - n[o, o]
        off10 = prior[o].copy(); off10[o] = 0
        if n_off < 5 or off10.sum() <= 0:
            continue
        lam = n_off / (n_off + 30.0)
        share = lam * off_od / off_od.sum() + (1 - lam) * off10 / off10.sum()
        out[o] = share * off10.sum()
        out[o, o] = prior[o, o]
        changed += 1
    log(f"  pares de municípios: {changed} municípios de origem com a divisão de quem sai vinda da Pesquisa OD 2023")
    return out


def od_adjust(M, F, O, D, za, zm, Q, od, zxy, T):
    """Corrige o gravitacional dentro da RMSP com a Pesquisa OD 2023.

    A matriz da pesquisa (trabalhadores casa → trabalho) e a do modelo são suavizadas com o
    mesmo núcleo gaussiano (a amostra é esparsa por par de zonas). Onde a pesquisa mostra
    mais (ou menos) viagens que o modelo entre duas regiões, a propensão daquele par é
    multiplicada por essa razão (limitada em OD_RATIO_CLIP) e o balanceamento é refeito com
    as mesmas restrições do Censo (viajantes, empregos e blocos área × município)."""
    from scipy.sparse import coo_matrix, csr_matrix
    from scipy.spatial import cKDTree
    zh, zw, wt = od
    nz = len(O)
    # zonas da RMSP = municípios de moradia da pesquisa
    rm_mun = set(np.unique(zm[zh]).tolist())
    rm = np.array([m in rm_mun for m in zm]) & (O + D > 0)
    idx = np.nonzero(rm)[0]
    sig = C.OD_SMOOTH_KM * 1000
    tree = cKDTree(zxy[idx])
    pairs = tree.sparse_distance_matrix(tree, 3 * sig, output_type="coo_matrix")
    kv = np.exp(-0.5 * (pairs.data / sig) ** 2)
    K = coo_matrix((np.concatenate([kv, np.ones(len(idx))]),
                    (np.concatenate([idx[pairs.row], idx]), np.concatenate([idx[pairs.col], idx]))),
                   shape=(nz, nz)).tocsr()
    K.sum_duplicates()
    colsum = np.asarray(K.sum(0)).ravel()
    K = csr_matrix(K.multiply(1 / np.maximum(colsum, 1e-12)[None, :]))
    S = coo_matrix((wt, (zh, zw)), shape=(nz, nz)).toarray()
    mask = np.outer(rm, rm)
    S = np.where(mask, S, 0.0)
    M0 = np.where(mask, M, 0.0)
    S *= M0.sum() / max(S.sum(), 1e-9)
    Ss = np.asarray(K @ (K @ S).T).T
    Ms = np.asarray(K @ (K @ M0).T).T
    kappa = 0.5 * np.median(Ms[mask & (Ms > 0)])
    R = np.ones_like(F)
    M2 = M
    for _ in range(C.OD_ITERATIONS):  # cada rodada corrige o que a anterior não alcançou
        Ms = np.asarray(K @ (K @ np.where(mask, M2, 0.0)).T).T
        R = np.where(mask, np.clip(R * (Ss + kappa) / (Ms + kappa), *C.OD_RATIO_CLIP), 1.0)
        M2 = furness_blocks(O, D, F * R, za, zm, Q)

    d = np.hypot(zxy[:, 0][:, None] - zxy[:, 0][None, :], zxy[:, 1][:, None] - zxy[:, 1][None, :]) / 1000

    def bands(X):
        h = [X[mask & (d >= lo) & (d < hi)].sum() for lo, hi in ((0, 5), (5, 10), (10, 20), (20, 999))]
        return [x / sum(h) for x in h]
    b_s, b_0, b_2 = bands(S), bands(M0), bands(np.where(mask, M2, 0))
    log(f"  Pesquisa OD na RMSP: razão pesquisa/modelo entre {R[mask].min():.2f} e {R[mask].max():.2f} "
        f"(mediana {np.median(R[mask & (Ms > 0)]):.2f}); tempo médio de carro "
        f"{(M * T).sum() / M.sum() / 60:.1f} → {(M2 * T).sum() / M2.sum() / 60:.1f} min")
    log("  viagens por distância na RMSP (0–5 / 5–10 / 10–20 / 20+ km): pesquisa "
        + " / ".join(f"{x:.0%}" for x in b_s) + "; gravitacional " + " / ".join(f"{x:.0%}" for x in b_0)
        + "; corrigido " + " / ".join(f"{x:.0%}" for x in b_2))
    return M2


def area_blocks(O, D0, T, zm, mun_list, za, ap_home, contain_ap, od=None):
    """Etapa 1 das viagens: de cada área de ponderação para cada município, só com dados do
    Censo (viajantes e fração que fica no município, por área, 2022; matriz de municípios do
    Censo 2010 para quem sai). `D0` (empregos iniciais por zona) só serve para calibrar o
    decaimento e a semente gravitacional."""
    from . import od2010
    nm, na = len(mun_list) + 1, len(ap_home) + 1  # + índice extra (aeroportos, escolas, zonas sem moradores)
    home = np.append(ap_home, -1)
    Zd, Zo = onehot(zm, nm), onehot(za, na)
    D0 = D0 / D0.sum() * O.sum()
    beta = calibrate_beta(O, D0, T, C.TARGET_MEAN_COMMUTE_MIN * 60)
    R = Zo.T @ O
    W = np.outer(O, D0)
    den = Zo.T @ W @ Zd
    Tm = np.divide(Zo.T @ (W * T) @ Zd, den, out=np.full((na, nm), np.nan), where=den > 0)
    Tm = np.where(np.isnan(Tm), np.nanmax(Tm), Tm)
    grav_seed = np.outer(R, Zd.T @ D0) * np.exp(-beta * (Tm - Tm.min()))
    idx = {m: i for i, m in enumerate(mun_list)}
    prior = np.zeros((nm, nm))
    for (o, d), w in od2010.load().items():
        if o in idx and d in idx:
            prior[idx[o], idx[d]] += w
    if od is not None:
        prior = od_municipal_prior(prior, od, zm)
    Q = area_quotas(R, home, prior, grav_seed, np.append(contain_ap, np.nan))
    stay = sum(Q[a, home[a]] for a in range(na) if home[a] >= 0) / Q.sum()
    log(f"blocos área de ponderação × município: {na - 1:,} áreas, {int((prior > 0).sum()):,} pares de municípios "
        f"em 2010; {stay:.1%} ficam no próprio município")
    return Q, beta, prior, home


def municipal_job_factors(S2, mun_list, rais_m, pool, jm, jc):
    """Fatores que transformam RAIS e forma em empregos, por município. O total de cada
    município é o número de viajantes que o Censo diz que chegam lá (S2); dentro dele, a RAIS
    (por CEP) e o resto (forma pelos endereços do CNEFE) dividem esse total."""
    nm = len(mun_list) + 1
    idx = {m: i for i, m in enumerate(mun_list)}
    Rr = np.array([rais_m.get(m, 0.0) for m in mun_list] + [0.0])
    pool_arr = np.array([pool.get(m, 0.0) for m in mun_list] + [0.0])
    Dc_m = np.bincount([idx.get(m, nm - 1) for m in jm], weights=jc, minlength=nm)
    k = np.where(Rr + pool_arr >= S2, np.divide(S2, Rr + pool_arr, out=np.zeros(nm), where=Rr + pool_arr > 0), 1.0)
    rest = np.where(Rr + pool_arr >= S2, k * pool_arr, S2 - Rr)
    fb = np.divide(rest, Dc_m, out=np.zeros(nm), where=Dc_m > 0)
    formal = np.minimum(Rr + pool_arr, S2).sum() / S2.sum()
    log(f"empregos: {S2.sum():,.0f} pelo Censo; {formal:.0%} cobertos pela RAIS, o resto pelos endereços do CNEFE")
    for code in (3550308, 3509502, 3549904, 3552205, 3518800, 3552809):
        if code in idx:
            i = idx[code]
            log(f"  {code}: RAIS {Rr[i] + pool_arr[i]:,.0f} → pelo Censo {S2[i]:,.0f}")
    return k, fb


def zone_flows(O, D, T, za, zm, Q, beta, prior, home, mun_list, od=None, zxy=None):
    """Etapa 2: dentro de cada bloco área × município, gravitacional pelo tempo de carro entre
    zonas, balanceado para viajantes e empregos por zona e o total de cada bloco."""
    nm, na = len(mun_list) + 1, Q.shape[0]
    Zd, Zo = onehot(zm, nm), onehot(za, na)
    idx = {m: i for i, m in enumerate(mun_list)}
    Tn = T - T.min(axis=1, keepdims=True)
    target_s = C.TARGET_MEAN_COMMUTE_MIN * 60
    lo, hi = beta / 20, beta * 3
    for _ in range(12):
        beta = math.sqrt(lo * hi)
        M = furness_blocks(O, D, np.exp(-beta * Tn), za, zm, Q, iters=60, tol=1e-3)
        if (M * T).sum() / M.sum() > target_s:
            lo = beta
        else:
            hi = beta
    F = np.exp(-beta * Tn)
    M = furness_blocks(O, D, F, za, zm, Q)
    if od is not None:
        M = od_adjust(M, F, O, D, za, zm, Q, od, zxy, T)
    B = Zo.T @ M @ Zd
    log(f"modelo de viagens: beta={beta * 60:.4f}/min, tempo médio de carro {(M * T).sum() / M.sum() / 60:.1f} min, "
        f"erro nas zonas {np.abs(M.sum(1) - O).sum() / O.sum():.2%}, erro nos blocos {np.abs(B - Q).sum() / Q.sum():.2%}")
    Bm = onehot(np.where(home >= 0, home, nm - 1), nm).T @ B  # município × município
    for o, d in ((3518800, 3550308), (3525904, 3550308), (3525904, 3509502), (3552205, 3550308), (3549904, 3550308)):
        if o in idx and d in idx:
            i, j = idx[o], idx[d]
            share10 = prior[i, j] / max(prior[i].sum() - prior[i, i], 1e-9)
            share = Bm[i, j] / max(Bm[i].sum() - Bm[i, i], 1e-9)
            log(f"  {o}→{d}: {Bm[i, j]:,.0f} viagens, {share:.0%} de quem sai de {o} (pares de entrada: {share10:.0%})")
    return M


def allocate(n, weights, rng):
    """Distribui n inteiros proporcionalmente aos pesos (maiores restos)."""
    if n <= 0:
        return np.zeros(len(weights), dtype=int)
    exp = n * weights / weights.sum()
    base = np.floor(exp).astype(int)
    rest = n - base.sum()
    if rest:
        frac = exp - base + rng.random(len(exp)) * 1e-6
        base[np.argsort(-frac)[:rest]] += 1
    return base


def run():
    rng = np.random.default_rng(C.RANDOM_SEED)
    proj = LocalProj((C.BBOX[0] + C.BBOX[2]) / 2, (C.BBOX[1] + C.BBOX[3]) / 2)
    with open(C.WORK / "osm.pkl", "rb") as f:
        osm = pickle.load(f)

    setores, sxy, spop, scom, smun, sap, contain, contain_ap = load_residents()
    jxy, jr, jc, jmun, pool, rais_m = load_jobs()
    airports = airport_terminals(osm)

    total_pop = spop.sum()
    N = scom.sum()
    air_jobs = sum(a["jobs"] for a in airports)
    log(f"viagens diárias: {N:,.0f} ({N / total_pop:.0%} de {total_pop:,.0f}); aeroportos {air_jobs:,.0f}")

    # ---- pontos de demanda: moradores nos domicílios do CNEFE, empregos nos endereços de
    # trabalho, agrupados por município numa quadtree (cluster_sites)
    dw = load_dwellings()
    d_set = dwelling_tracts(dw, setores)
    ok = d_set >= 0
    d_set, d_n = d_set[ok], dw["n"][ok].astype(float)
    d_xy = np.column_stack([dw["lon"][ok], dw["lat"][ok]])
    n_dw = np.bincount(d_set, weights=d_n, minlength=len(setores))
    no_dw = np.nonzero(n_dw == 0)[0]  # setor sem domicílio no CNEFE: fica no ponto do setor
    r_set = np.concatenate([d_set, no_dw])
    r_xy = np.vstack([d_xy, sxy[no_dw]])
    r_w = np.concatenate([d_n / n_dw[d_set], np.ones(len(no_dw))])
    r_com = scom[r_set] * r_w
    log(f"moradores: {d_n.sum():,.0f} domicílios do CNEFE em {len(setores) - len(no_dw):,} setores; "
        f"{len(no_dw):,} setores sem domicílio ({scom[no_dw].sum() / scom.sum():.2%} dos viajantes) "
        f"ficam no ponto do setor")
    j_people = jr + jc * np.array([pool.get(m, 0.0) for m in jmun])
    r_ap = np.where(sap[r_set] >= 0, sap[r_set], -smun[r_set])  # sem área: o município
    # moradores: pedaços de setor (setor × célula de POINT_SAMPLE_M), agrupados em cada área
    # de ponderação; empregos: endereços (município × célula menor), agrupados em cada município
    rxm = np.column_stack(proj.fwd(r_xy[:, 0], r_xy[:, 1]))
    cx = np.floor(rxm[:, 0] / C.POINT_SAMPLE_M).astype(np.int64) + (1 << 15)
    cy = np.floor(rxm[:, 1] / C.POINT_SAMPLE_M).astype(np.int64) + (1 << 15)
    _, rinv, (rw, rx, ry, rlo, rla) = aggregate((r_set.astype(np.int64) << 34) | (cx << 17) | cy,
                                                [r_com, r_com * rxm[:, 0], r_com * rxm[:, 1],
                                                 r_com * r_xy[:, 0], r_com * r_xy[:, 1]])
    keep_r = rw > 0
    s_ap = np.zeros(len(rw), dtype=np.int64); s_ap[rinv] = r_ap
    s_mun = np.zeros(len(rw), dtype=np.int64); s_mun[rinv] = smun[r_set]
    rw, s_ap, s_mun = rw[keep_r], s_ap[keep_r], s_mun[keep_r]
    rX = np.column_stack([rx[keep_r], ry[keep_r]]) / rw[:, None]
    rL = np.column_stack([rlo[keep_r], rla[keep_r]]) / rw[:, None]
    rlab = cluster_sites(rX, rw, s_ap, C.POINT_RES_TARGET, rng)
    nres = int(rlab.max()) + 1
    jxm = np.column_stack(proj.fwd(jxy[:, 0], jxy[:, 1]))
    cx = np.floor(jxm[:, 0] / C.POINT_JOB_SAMPLE_M).astype(np.int64) + (1 << 15)
    cy = np.floor(jxm[:, 1] / C.POINT_JOB_SAMPLE_M).astype(np.int64) + (1 << 15)
    jw0 = j_people + 1e-9
    jkeys = (jmun.astype(np.int64) << 34) | (cx << 17) | cy
    _, jinv, (jw, jx_, jy_, jlo, jla, jrs, jcs) = aggregate(jkeys, [jw0, jw0 * jxm[:, 0], jw0 * jxm[:, 1],
                                                                  jw0 * jxy[:, 0], jw0 * jxy[:, 1], jr, jc])
    j_mun = np.zeros(len(jw), dtype=np.int64); j_mun[jinv] = jmun
    jX = np.column_stack([jx_, jy_]) / jw[:, None]
    jL = np.column_stack([jlo, jla]) / jw[:, None]
    jlab = cluster_sites(jX, jw, j_mun, C.POINT_JOB_TARGET, rng)
    njob = int(jlab.max()) + 1
    nk = nres + njob
    log(f"pontos: {nres:,} de moradores (de {len(rw):,} pedaços de setor), {njob:,} de empregos "
        f"(de {len(jw):,} células de endereços)")
    P_res = np.concatenate([np.bincount(rlab, weights=rw, minlength=nres), np.zeros(njob)])
    P_lon = np.concatenate([np.bincount(rlab, weights=rw * rL[:, 0], minlength=nres),
                            np.bincount(jlab, weights=jw * jL[:, 0], minlength=njob)])
    P_lat = np.concatenate([np.bincount(rlab, weights=rw * rL[:, 1], minlength=nres),
                            np.bincount(jlab, weights=jw * jL[:, 1], minlength=njob)])
    wsum = np.concatenate([np.bincount(rlab, weights=rw, minlength=nres), np.bincount(jlab, weights=jw, minlength=njob)])
    P_lon, P_lat = P_lon / wsum, P_lat / wsum
    P_mun = [0] * nk
    for k_, m in zip(rlab, s_mun):
        P_mun[k_] = int(m)
    for k_, m in zip(jlab, j_mun):
        P_mun[nres + k_] = int(m)
    P_ap = [0] * nk
    for k_, a in zip(rlab, s_ap):
        P_ap[k_] = int(a)
    # pares (ponto, município, RAIS, forma): cada ponto de emprego tem um município só
    jp = np.arange(nres, nk)
    jm = np.array(P_mun[nres:], dtype=np.int64)
    jr_p = np.bincount(jlab, weights=jrs, minlength=njob)
    jc_p = np.bincount(jlab, weights=jcs, minlength=njob)
    P_job = np.zeros(nk)
    P_job[nres:] = jr_p + jc_p * np.array([pool.get(m, 0.0) for m in jm])
    P_id = [f"{C.CODE}_{k_}" for k_ in range(nk)]
    keys = P_id
    # aeroportos entram como pontos próprios
    n_regular = len(keys)
    for a in airports:
        P_id.append(a["id"]); P_res = np.append(P_res, 0); P_job = np.append(P_job, 0); P_mun.append(-1)
        P_ap.append(0)
        P_lon = np.append(P_lon, a["lon"]); P_lat = np.append(P_lat, a["lat"])
    is_air = np.arange(len(P_id)) >= n_regular
    air_jobs_arr = np.array([0.0] * n_regular + [a["jobs"] for a in airports])
    # escolas técnicas e universidades: alunos a mais, além dos trabalhadores
    from . import special
    spec = special.load()
    for sp in spec:
        P_id.append(sp["id"]); P_res = np.append(P_res, 0); P_job = np.append(P_job, 0); P_mun.append(-1)
        P_ap.append(0)
        P_lon = np.append(P_lon, sp["lon"]); P_lat = np.append(P_lat, sp["lat"])
    is_air = np.append(is_air, np.zeros(len(spec), dtype=bool))
    is_spec = np.arange(len(P_id)) >= n_regular + len(airports)
    spec_arr = np.concatenate([np.zeros(n_regular + len(airports)), [sp["trips"] for sp in spec]])
    air_jobs_arr = np.concatenate([air_jobs_arr, np.zeros(len(spec))])
    by_kind = defaultdict(lambda: [0, 0.0])
    for sp in spec:
        by_kind[sp["kind"]][0] += 1
        by_kind[sp["kind"]][1] += sp["trips"]
    log("demanda especial: " + "; ".join(f"{n} {k} ({t:,.0f} viagens/dia)" for k, (n, t) in by_kind.items()))
    # escala: moradores → viajantes; peso de emprego → empregos
    P_res = P_res / P_res.sum() * N
    P_job = np.where(is_air, air_jobs_arr, np.where(is_spec, spec_arr, P_job / P_job.sum() * (N - air_jobs)))
    log(f"{len(P_id)} pontos de demanda ({n_regular} de moradores/empregos)")

    # ---- malha viária e zonas
    roads = Roads(osm, proj)
    pxy = np.column_stack(proj.fwd(P_lon, P_lat))
    P_node, P_acc = roads.snap(pxy)
    zx, zy = np.floor(pxy[:, 0] / C.ZONE_GRID_M).astype(int), np.floor(pxy[:, 1] / C.ZONE_GRID_M).astype(int)
    zkey = list(zip(zx, zy))
    zones = {k: i for i, k in enumerate(dict.fromkeys(zkey))}
    P_zone = np.array([zones[k] for k in zkey])
    for i in np.nonzero(is_air | is_spec)[0]:  # cada terminal/escola vira sua própria zona
        P_zone[i] = len(zones); zones[("own", i)] = len(zones)
    # zonas que ficaram só com terminais/escolas/hospitais (que ganharam zona própria) somem
    _, P_zone = np.unique(P_zone, return_inverse=True)
    nz = int(P_zone.max()) + 1
    Z_res = np.bincount(P_zone, weights=P_res, minlength=nz)
    Z_job = np.bincount(P_zone, weights=P_job, minlength=nz)
    wsum = np.bincount(P_zone, weights=P_res + P_job + 1e-9, minlength=nz)
    Z_x = np.bincount(P_zone, weights=pxy[:, 0] * (P_res + P_job + 1e-9), minlength=nz) / wsum
    Z_y = np.bincount(P_zone, weights=pxy[:, 1] * (P_res + P_job + 1e-9), minlength=nz) / wsum
    Z_node, Z_acc = roads.snap(np.column_stack([Z_x, Z_y]))
    # município de cada zona = o que tem mais viajantes + empregos nela
    mun_list = sorted({m for m in P_mun if m != -1})
    mun_idx = {m: i for i, m in enumerate(mun_list)}
    zw = defaultdict(lambda: defaultdict(float))
    for z, m, wgt in zip(P_zone, P_mun, P_res + P_job):
        if m != -1:
            zw[z][m] += wgt
    zm = np.full(nz, len(mun_list))  # índice extra = sem município (aeroportos)
    for z, d in zw.items():
        zm[z] = mun_idx[max(d.items(), key=lambda kv: kv[1])[0]]
    # área de ponderação de cada zona = a que tem mais viajantes nela (origem das viagens)
    zap = defaultdict(lambda: defaultdict(float))
    for z, ap, r_ in zip(P_zone, P_ap, P_res):
        if r_ > 0:
            zap[z][ap] += r_
    ap_list = sorted({max(d.items(), key=lambda kv: kv[1])[0] for d in zap.values()})
    ap_idx = {a: i for i, a in enumerate(ap_list)}
    za = np.full(nz, len(ap_list))
    for z, d in zap.items():
        za[z] = ap_idx[max(d.items(), key=lambda kv: kv[1])[0]]
    ap_mun = [a // 1000 if a > 0 else -a for a in ap_list]
    ap_home = np.array([mun_idx.get(m, -1) for m in ap_mun])
    ap_contain = np.array([contain_ap.get(a, contain.get(m, np.nan)) if a > 0 else contain.get(m, np.nan)
                           for a, m in zip(ap_list, ap_mun)])
    log(f"{nz} zonas de {C.ZONE_GRID_M} m; calculando tempos de carro entre zonas...")
    rows = roads.times(list(Z_node), [Z_node] * nz)
    T = np.array(rows) + Z_acc[:, None] + Z_acc[None, :]
    intra = 0.6 * C.ZONE_GRID_M * DETOUR / ACCESS_SPEED
    np.fill_diagonal(T, intra)
    T = np.where(np.isfinite(T), T, np.nanmax(T[np.isfinite(T)]) * 1.5) + C.PARKING_OVERHEAD_S

    # ---- fluxos: aeroportos primeiro (decaimento fraco), depois gravitacional
    air_z = np.unique(P_zone[is_air])
    F = np.zeros((nz, nz))
    for z in air_z:
        w = Z_res * np.exp(-T[:, z] / (C.AIRPORT_DECAY_MIN * 60))
        F[:, z] = Z_job[z] * w / w.sum()
    O = np.maximum(Z_res - F.sum(axis=1), 0)
    spec_z = np.unique(P_zone[is_spec])
    reg = ~(is_air | is_spec)
    D0 = np.bincount(P_zone, weights=np.where(reg, P_job, 0.0), minlength=nz)
    from . import odmetro
    zxy = np.column_stack([Z_x, Z_y])
    regular_z = np.bincount(P_zone, weights=reg.astype(float), minlength=nz) > 0
    od = od_zones(odmetro.workers(), proj, zxy, regular_z)
    Q, beta, prior, home = area_blocks(O, D0, T, zm, mun_list, za, ap_home, ap_contain, od=od)
    # empregos de cada ponto: RAIS × fator do município + forma × fator do município
    fa, fb = municipal_job_factors(Q.sum(0), mun_list, rais_m, pool, jm, jc_p)
    mi = np.array([mun_idx.get(m, len(mun_list)) for m in jm])
    P_job = np.where(reg, 0.0, P_job)
    P_job[:n_regular] = np.bincount(jp, weights=jr_p * fa[mi] + jc_p * fb[mi], minlength=n_regular)
    S2 = Q.sum(0)
    Zd = onehot(zm, len(mun_list) + 1)
    pm = np.array([mun_idx.get(m, len(mun_list)) for m in P_mun])
    got = np.bincount(pm[:n_regular], weights=P_job[:n_regular], minlength=len(mun_list) + 1)
    for m in np.nonzero((got < 0.5 * S2) & (S2 > 0))[0]:  # município sem endereço de trabalho
        sel = np.nonzero(reg & (pm == m))[0]
        if len(sel) and P_res[sel].sum() > 0:
            P_job[sel] += (S2[m] - got[m]) * P_res[sel] / P_res[sel].sum()
    # zonas na divisa: o total de cada bloco de destino (município da zona) tem que bater com o
    # Censo para o balanceamento fechar; o ajuste é pequeno e vale para todos os pontos da zona
    D = np.bincount(P_zone, weights=np.where(reg, P_job, 0.0), minlength=nz)
    Dm = Zd.T @ D
    adj = np.divide(S2, Dm, out=np.ones_like(S2), where=Dm > 0)
    log(f"  ajuste das zonas na divisa: mediana {np.median(adj[Dm > 0]):.3f}, "
        f"faixa {adj[Dm > 0].min():.2f}–{adj[Dm > 0].max():.2f}")
    P_job = np.where(reg, P_job * adj[zm[P_zone]], P_job)
    D = D * adj[zm]
    M = zone_flows(O, D, T, za, zm, Q, beta, prior, home, mun_list, od=od, zxy=zxy)
    F += M
    # alunos e hospitais: saem de onde as pessoas moram, com decaimento pelo tempo de carro;
    # são viagens a mais, não tiram trabalhadores de lugar nenhum
    first_spec = n_regular + len(airports)
    spec_decay = {P_zone[first_spec + k]: sp.get("decay", C.STUDENT_DECAY_MIN) for k, sp in enumerate(spec)}
    for z in spec_z:
        w = Z_res * np.exp(-T[:, z] / (spec_decay.get(z, C.STUDENT_DECAY_MIN) * 60))
        F[:, z] += Z_job[z] * w / w.sum()

    # ---- pops de POP_SIZE pessoas
    expected = F / C.POP_SIZE
    npops = np.floor(expected).astype(int)
    npops += (rng.random(expected.shape) < (expected - npops)).astype(int)
    oz, dz = np.nonzero(npops)
    counts = npops[oz, dz]
    pop_o = np.repeat(oz, counts)
    pop_d = np.repeat(dz, counts)
    log(f"{len(pop_o):,} pops de {C.POP_SIZE} pessoas")
    pts_in_zone = defaultdict(list)
    for i, z in enumerate(P_zone):
        pts_in_zone[z].append(i)
    res_pt = np.empty(len(pop_o), dtype=int)
    job_pt = np.empty(len(pop_o), dtype=int)
    for z, members in pts_in_zone.items():
        members = np.array(members)
        sel = np.nonzero(pop_o == z)[0]
        if len(sel) and P_res[members].sum() > 0:
            pool = np.repeat(members, allocate(len(sel), P_res[members], rng))
            res_pt[sel] = rng.permutation(pool)
        sel = np.nonzero(pop_d == z)[0]
        if len(sel):
            wts = P_job[members] if P_job[members].sum() > 0 else np.ones(len(members))
            pool = np.repeat(members, allocate(len(sel), wts, rng))
            job_pt[sel] = rng.permutation(pool)

    # ---- tempo e distância de carro de cada pop (Dijkstra a partir do ponto de moradia)
    log("calculando tempo de carro de cada pop...")
    secs = np.empty(len(pop_o))
    order = np.argsort(P_node[res_pt], kind="stable")
    src_nodes = P_node[res_pt][order]
    uniq, start = np.unique(src_nodes, return_index=True)
    bounds = list(start) + [len(order)]
    groups = [order[bounds[k]:bounds[k + 1]] for k in range(len(uniq))]
    res = roads.times(list(uniq), [P_node[job_pt[g]] for g in groups])
    for g, r in zip(groups, res):
        secs[g] = r
    straight = haversine_m(P_lon[res_pt], P_lat[res_pt], P_lon[job_pt], P_lat[job_pt])
    fallback = straight * DETOUR / (25 / 3.6)
    secs = np.where(np.isfinite(secs), secs, fallback)
    secs = secs + P_acc[res_pt] + P_acc[job_pt] + C.PARKING_OVERHEAD_S
    same = res_pt == job_pt
    secs[same] = C.PARKING_OVERHEAD_S + 120
    dist = np.maximum(straight * DETOUR, 300)

    # ---- monta o JSON
    pop_ids = defaultdict(list)
    pops = []
    for k in range(len(pop_o)):
        pid = str(k)
        r, j = int(res_pt[k]), int(job_pt[k])
        pop_ids[r].append(pid)
        if j != r:
            pop_ids[j].append(pid)
        pops.append({"id": pid, "size": C.POP_SIZE, "residenceId": P_id[r], "jobId": P_id[j],
                     "drivingSeconds": int(round(secs[k])), "drivingDistance": int(round(dist[k]))})
    n_res = np.bincount(res_pt, minlength=len(P_id)) * C.POP_SIZE
    n_job = np.bincount(job_pt, minlength=len(P_id)) * C.POP_SIZE
    points = []
    for i in range(len(P_id)):
        if n_res[i] == 0 and n_job[i] == 0:
            continue
        points.append({"id": P_id[i], "location": [round(float(P_lon[i]), 6), round(float(P_lat[i]), 6)],
                       "jobs": int(n_job[i]), "residents": int(n_res[i]), "popIds": pop_ids[i]})
    with open(C.OUT / "demand_data.json", "w") as f:
        json.dump({"points": points, "pops": pops}, f, separators=(",", ":"))
    log(f"demand_data.json: {len(points)} pontos, {len(pops)} pops, "
        f"{n_res.sum():,} viajantes, tempo médio {secs.mean() / 60:.1f} min, "
        f"distância média {dist.mean() / 1000:.1f} km")

    report(setores, spop, P_lon, P_lat, n_res, n_job, is_air, P_id, total_pop)
    meta = {"population": int(round(total_pop)), "commuters": int(n_res.sum())}
    with open(C.WORK / "demand_meta.json", "w") as f:
        json.dump(meta, f)


def report(setores, spop, P_lon, P_lat, n_res, n_job, is_air, P_id, total_pop):
    """CSV com população do Censo por município e distrito, e o que entrou no jogo."""
    by = defaultdict(float)
    for r, p in zip(setores, spop):
        by[(r["NM_MUN"], r["NM_DIST"] or "")] += p
    path = C.OUT.parent / f"{C.CODE}_populacao_por_distrito.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["municipio", "distrito", "populacao_censo_2022"])
        for (m, d), p in sorted(by.items(), key=lambda kv: -kv[1]):
            w.writerow([m, d, int(p)])
    top = np.argsort(-n_job)[:15]
    log("maiores polos de emprego no jogo:")
    for i in top:
        log(f"   {P_id[i]:>16}  {n_job[i]:>7,} empregos  ({P_lat[i]:.4f}, {P_lon[i]:.4f})")
    log(f"relatório: {path.name} (população total do Censo no mapa: {total_pop:,.0f})")
