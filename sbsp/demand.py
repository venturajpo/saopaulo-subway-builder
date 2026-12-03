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

    Viajantes de cada setor = ocupados do município que trabalham fora de casa
    (Censo 2022) × participação do setor na população de 15 a 59 anos do município."""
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
    # 15–59 anos e moradores de cada município inteiro (inclusive a parte fora do mapa)
    m_wa, m_tot_known, m_tot = defaultdict(float), defaultdict(float), defaultdict(float)
    for cd, w in wa.items():
        m = int(cd[:7])
        if tot[cd]:
            m_tot[m] += tot[cd]
            if w is not None:
                m_wa[m] += w
                m_tot_known[m] += tot[cd]
    share = {m: m_wa[m] / m_tot_known[m] for m in m_tot_known if m_tot_known[m] > 0}
    m_wa_full = {m: m_wa[m] + share.get(m, 0.6) * (m_tot[m] - m_tot_known[m]) for m in m_tot}

    mun = np.array([int(r["CD_MUN"]) for r in rows], dtype=np.int64)
    w_age = np.empty(len(rows))
    suppressed = 0
    for i, r in enumerate(rows):
        w = wa.get(str(r["CD_SETOR"]))
        if w is None:
            suppressed += pop[i]
            w = pop[i] * share.get(mun[i], 0.6)
        w_age[i] = w
    rate = np.array([work[m][0] / m_wa_full[m] if m in work and m_wa_full.get(m) else np.nan for m in mun])
    missing = np.isnan(rate)
    commuters = np.where(missing, pop * C.COMMUTE_RATE, w_age * np.nan_to_num(rate))
    log(f"  15 a 59 anos: {w_age.sum():,.0f} pessoas ({suppressed / pop.sum():.1%} da população em setores "
        f"com idade suprimida, que usam a proporção do município)")
    log(f"  trabalham fora de casa (Censo 2022, por município): {commuters.sum():,.0f} viajantes "
        f"({commuters.sum() / pop.sum():.1%} da população)"
        + (f"; {pop[missing].sum():,.0f} pessoas sem dado do município usam {C.COMMUTE_RATE:.0%}" if missing.any() else ""))
    contain = {m: c for m, (_, c) in work.items()}
    return rows, xy, pop, commuters, mun, contain


NONRES = (2, 3, 4, 5, 6, 8)  # espécies do CNEFE que são locais de trabalho


def read_cnefe():
    """Todos os endereços do CNEFE dentro do mapa: lon, lat, espécie, município.
    Também devolve, por município, a fração dos endereços de trabalho que cai dentro do mapa."""
    x0, y0, x1, y1 = C.BBOX
    lon, lat, esp, mun = [], [], [], []
    frac = {}
    for zf in sorted((C.RAW / "cnefe").glob("*.zip")):
        cd = int(zf.stem)
        n_all = n_in = 0
        with zipfile.ZipFile(zf) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            with z.open(name) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
                head = [h.strip().upper() for h in next(rd)]
                ie, ila, ilo = (head.index(k) for k in ("COD_ESPECIE", "LATITUDE", "LONGITUDE"))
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
        frac[cd] = n_in / n_all if n_all else 0.0
    return (np.array(lon), np.array(lat), np.array(esp, dtype=np.int8), np.array(mun, dtype=np.int64), frac)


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


def load_jobs():
    """Empregos por endereço.

    1. Total de cada município = pessoal ocupado do CEMPRE (IBGE) × fração do município no mapa.
    2. Dentro do município, cada prédio do OSM recebe empregos proporcionais à sua área
       construída (projeção × andares) vezes a fração de endereços não residenciais do
       CNEFE dentro dele. Endereços fora de prédios mapeados usam uma área padrão.
    """
    from .geo import load_buildings
    lon, lat, esp, mun, frac = read_cnefe()
    log(f"CNEFE 2022: {len(lon):,} endereços dentro do mapa, {np.isin(esp, NONRES).sum():,} de trabalho")
    _, heights, _, polys = load_buildings()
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
    keep = work & (w > 0)
    lon, lat, mun, w = lon[keep], lat[keep], mun[keep], w[keep]
    log(f"  {inb[work].mean():.0%} dos endereços de trabalho caem dentro de um prédio do OSM")

    cempre = load_cempre()
    wsum = defaultdict(float)
    for m, x in zip(mun, w):
        wsum[m] += x
    ratio = {m: cempre[m] * frac.get(m, 1.0) / s for m, s in wsum.items() if m in cempre and s > 0}
    avg = np.median(list(ratio.values())) if ratio else 1.0
    scale = np.array([ratio.get(m, avg) for m in mun])
    w = w * scale
    tot = sum(cempre[m] * frac.get(m, 1.0) for m in wsum if m in cempre)
    log(f"CEMPRE: {tot:,.0f} pessoas ocupadas nos municípios do mapa ({len(ratio)} municípios com dado)")
    return np.column_stack([lon, lat]), w, mun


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


def municipal_quotas(R, prior, gravity_seed, contain):
    """Viagens entre municípios (origem × destino), só com dados do Censo.

    Para cada município de origem: os viajantes de hoje (R, Censo 2022); a fração que
    trabalha no próprio município (Censo 2022); e, para os que saem, a divisão entre os
    municípios de destino da amostra do Censo 2010. Uma semente gravitacional pequena
    (2%) cobre pares que a amostra de 2010 não registrou."""
    nm = len(R)
    off = prior.copy()
    np.fill_diagonal(off, 0)
    grav = gravity_seed.copy()
    np.fill_diagonal(grav, 0)
    Q = np.zeros((nm, nm))
    for i in range(nm):
        if R[i] <= 0:
            continue
        if not np.isnan(contain[i]):
            c = contain[i]
        elif prior[i].sum() > 0:
            c = prior[i, i] / prior[i].sum()
        else:
            c = 0.8
        g = grav[i] / grav[i].sum() if grav[i].sum() > 0 else np.zeros(nm)
        shares = 0.98 * off[i] / off[i].sum() + 0.02 * g if off[i].sum() > 0 else g
        if shares.sum() <= 0:
            c = 1.0
        Q[i, i] = R[i] * c
        Q[i] += R[i] * (1 - c) * shares
    return Q


def furness_blocks(O, D, F, zm, Q, iters=300, tol=1e-4):
    """Balanceamento das zonas com três restrições: viajantes por zona (O), empregos por
    zona (D) e o total de cada par de municípios (Q, de `municipal_quotas`)."""
    nm = Q.shape[0]
    Z = np.zeros((len(O), nm))
    Z[np.arange(len(O)), zm] = 1.0
    H = np.ones((nm, nm))
    a, b = np.ones(len(O)), np.ones(len(D))
    for _ in range(iters):
        K = F * H[zm[:, None], zm[None, :]]
        a = np.where(O > 0, O / np.maximum(K @ b, 1e-300), 0)
        b = np.where(D > 0, D / np.maximum(K.T @ a, 1e-300), 0)
        M = (a[:, None] * K) * b[None, :]
        B = Z.T @ M @ Z
        H *= np.divide(Q, B, out=np.ones_like(Q), where=B > 0)
        err = np.abs(M.sum(1) - O).sum() / O.sum() + np.abs(B - Q).sum() / Q.sum()
        if err < tol:
            break
    return M


def flows_by_municipality(O, D, T, zm, mun_list, contain):
    """Viagens entre zonas em duas etapas:
    1. entre municípios: matriz do Censo 2010 reescalada para os totais de 2022;
    2. dentro de cada par de municípios: gravitacional pelo tempo de carro entre zonas."""
    from . import od2010
    beta = calibrate_beta(O, D, T, C.TARGET_MEAN_COMMUTE_MIN * 60)
    nm = len(mun_list) + 1  # + índice extra para as zonas dos aeroportos
    Z = np.zeros((len(O), nm))
    Z[np.arange(len(O)), zm] = 1.0
    R, S = Z.T @ O, Z.T @ D
    W = np.outer(O, D)
    Tm = np.divide(Z.T @ (W * T) @ Z, Z.T @ W @ Z, out=np.full((nm, nm), np.nan), where=(Z.T @ W @ Z) > 0)
    Tm = np.where(np.isnan(Tm), np.nanmax(Tm), Tm)
    grav_seed = np.outer(R, S) * np.exp(-beta * (Tm - Tm.min()))

    idx = {m: i for i, m in enumerate(mun_list)}
    prior = np.zeros((nm, nm))
    for (o, d), w in od2010.load().items():
        if o in idx and d in idx:
            prior[idx[o], idx[d]] += w
    Q = municipal_quotas(R, prior, grav_seed, contain)
    # os empregos de cada município passam a ser os que o Censo diz que chegam lá; o
    # CEMPRE/CNEFE continua decidindo onde eles ficam dentro do município (o CEMPRE
    # conta no endereço registrado da empresa, o que infla a capital com as sedes)
    S2 = Q.sum(0)
    fix = np.divide(S2, S, out=np.zeros(nm), where=S > 0)
    D = D * fix[zm]
    orphan = (S <= 0) & (S2 > 0)  # município sem empregos registrados: espalha pelos moradores
    for m in np.nonzero(orphan)[0]:
        zs = zm == m
        D[zs] = S2[m] * O[zs] / max(O[zs].sum(), 1e-9)
    for code in (3550308, 3509502, 3549904, 3552205, 3518800, 3548500):
        if code in idx:
            i = idx[code]
            log(f"  empregos em {code}: CEMPRE {S[i]:,.0f} → pelo Censo {S2[i]:,.0f} ({S2[i] / max(S[i], 1) - 1:+.0%})")
    stay = np.trace(Q) / Q.sum()
    log(f"pares de municípios (Censo 2010 → 2022): {int((prior > 0).sum()):,} pares com registro em 2010; "
        f"{stay:.1%} ficam no próprio município (Censo 2022: "
        f"{np.nansum(contain[:-1] * R[:-1]) / R[~np.isnan(contain)].sum():.1%})")

    # o decaimento só decide a distribuição dentro de cada par de municípios;
    # calibrado de novo aqui para o tempo médio desejado
    Tn = T - T.min(axis=1, keepdims=True)
    target_s = C.TARGET_MEAN_COMMUTE_MIN * 60
    lo, hi = beta / 20, beta * 3
    for _ in range(12):
        beta = math.sqrt(lo * hi)
        M = furness_blocks(O, D, np.exp(-beta * Tn), zm, Q, iters=60, tol=1e-3)
        if (M * T).sum() / M.sum() > target_s:
            lo = beta
        else:
            hi = beta
    M = furness_blocks(O, D, np.exp(-beta * Tn), zm, Q)
    B = Z.T @ M @ Z
    log(f"modelo de viagens: beta={beta * 60:.4f}/min, tempo médio de carro {(M * T).sum() / M.sum() / 60:.1f} min, "
        f"erro nas zonas {np.abs(M.sum(1) - O).sum() / O.sum():.2%}, "
        f"erro nos pares de municípios {np.abs(B - Q).sum() / Q.sum():.2%}")
    for o, d in ((3518800, 3550308), (3525904, 3550308), (3525904, 3509502), (3552205, 3550308), (3549904, 3550308)):
        if o in idx and d in idx:
            i, j = idx[o], idx[d]
            share10 = prior[i, j] / max(prior[i].sum() - prior[i, i], 1e-9)
            share = B[i, j] / max(B[i].sum() - B[i, i], 1e-9)
            log(f"  {o}→{d}: {B[i, j]:,.0f} viagens, {share:.0%} de quem sai de {o} (2010: {share10:.0%})")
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

    setores, sxy, spop, scom, smun, contain = load_residents()
    jxy, jw, jmun = load_jobs()
    airports = airport_terminals(osm)

    total_pop = spop.sum()
    N = scom.sum()
    air_jobs = sum(a["jobs"] for a in airports)
    log(f"viagens diárias: {N:,.0f} ({N / total_pop:.0%} de {total_pop:,.0f}); aeroportos {air_jobs:,.0f}")

    # ---- pontos de demanda: grade de POINT_GRID_M metros
    def cell(xy, size):
        x, y = proj.fwd(xy[:, 0], xy[:, 1])
        return np.floor(x / size).astype(np.int64), np.floor(y / size).astype(np.int64)

    acc = defaultdict(lambda: np.zeros(5))  # res, jobs, sum(w*lon), sum(w*lat), sum(w)
    cmun = defaultdict(lambda: defaultdict(float))  # peso de cada município na célula
    rcx, rcy = cell(sxy, C.POINT_GRID_M)
    jcx, jcy = cell(jxy, C.POINT_GRID_M)
    rshare = scom / scom.sum()
    jshare = jw / jw.sum()
    for cx, cy, (lo, la), p, s, m in zip(rcx, rcy, sxy, scom, rshare, smun):
        a = acc[(cx, cy)]; a[0] += p; a[2] += s * lo; a[3] += s * la; a[4] += s
        cmun[(cx, cy)][m] += s
    for cx, cy, (lo, la), w, s, m in zip(jcx, jcy, jxy, jw, jshare, jmun):
        a = acc[(cx, cy)]; a[1] += w; a[2] += s * lo; a[3] += s * la; a[4] += s
        cmun[(cx, cy)][m] += s
    keys = list(acc)
    arr = np.array([acc[k] for k in keys])
    P_mun = [max(cmun[k].items(), key=lambda kv: kv[1])[0] for k in keys]
    P_res, P_job = arr[:, 0], arr[:, 1]
    P_lon, P_lat = arr[:, 2] / arr[:, 4], arr[:, 3] / arr[:, 4]
    P_id = [f"{C.CODE}_{k[0]}_{k[1]}" for k in keys]
    # aeroportos entram como pontos próprios
    n_regular = len(keys)
    for a in airports:
        P_id.append(a["id"]); P_res = np.append(P_res, 0); P_job = np.append(P_job, 0); P_mun.append(-1)
        P_lon = np.append(P_lon, a["lon"]); P_lat = np.append(P_lat, a["lat"])
    is_air = np.arange(len(P_id)) >= n_regular
    air_jobs_arr = np.array([0.0] * n_regular + [a["jobs"] for a in airports])
    # escolas técnicas e universidades: alunos a mais, além dos trabalhadores
    from . import special
    spec = special.load()
    for sp in spec:
        P_id.append(sp["id"]); P_res = np.append(P_res, 0); P_job = np.append(P_job, 0); P_mun.append(-1)
        P_lon = np.append(P_lon, sp["lon"]); P_lat = np.append(P_lat, sp["lat"])
    is_air = np.append(is_air, np.zeros(len(spec), dtype=bool))
    is_spec = np.arange(len(P_id)) >= n_regular + len(airports)
    spec_arr = np.concatenate([np.zeros(n_regular + len(airports)), [sp["trips"] for sp in spec]])
    air_jobs_arr = np.concatenate([air_jobs_arr, np.zeros(len(spec))])
    log(f"demanda especial: {len(spec)} escolas técnicas e universidades, {spec_arr.sum():,.0f} viagens de alunos/dia")
    # escala: moradores → viajantes; peso de emprego → empregos
    P_res = P_res / P_res.sum() * N
    P_job = np.where(is_air, air_jobs_arr, np.where(is_spec, spec_arr, P_job / P_job.sum() * (N - air_jobs)))
    log(f"{len(P_id)} pontos de demanda (células de {C.POINT_GRID_M} m)")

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
    nz = len(zones)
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
    target = np.array([contain.get(m, np.nan) for m in mun_list] + [np.nan])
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
    D = Z_job.copy(); D[air_z] = 0; D[spec_z] = 0
    D = D / D.sum() * O.sum()
    F += flows_by_municipality(O, D, T, zm, mun_list, target)
    # alunos: saem de onde as pessoas moram, com decaimento pelo tempo de carro; são
    # viagens a mais, não tiram trabalhadores de lugar nenhum
    for z in spec_z:
        w = Z_res * np.exp(-T[:, z] / (C.STUDENT_DECAY_MIN * 60))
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
