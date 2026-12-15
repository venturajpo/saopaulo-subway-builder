"""Demanda especial: escolas técnicas e universidades.

- Escolas técnicas (ETEC, IF, CEFET, SENAI, SENAC e outras): Censo Escolar do INEP,
  matrículas de educação profissional de cada escola (QT_MAT_PROF).
- Universidades e faculdades: Censo da Educação Superior do INEP, matrículas
  presenciais de cada instituição em cada município.

O INEP não publica coordenadas. A localização vem do CNEFE 2022 (IBGE), que tem
as coordenadas de cada endereço e o nome dos estabelecimentos de ensino:
  1. endereço de ensino (espécie 4) no mesmo CEP e número;
  2. endereço de ensino no mesmo CEP;
  3. qualquer endereço no mesmo CEP (média).
Para universidades com vários campi no mesmo município, as matrículas são
repartidas entre os endereços de ensino do CNEFE cujo nome traz a sigla ou o nome
da instituição.
"""
import csv
import io
import pickle
import re
import unicodedata
import zipfile
from collections import defaultdict

import numpy as np

import config as C
from .common import log


def _plain(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]+", " ", s).strip()


def _num(s):
    m = re.match(r"\d+", (s or "").strip())
    return int(m.group()) if m else None


def cep_index():
    """Índice do CNEFE por CEP: coordenada média de todos os endereços e a lista dos
    endereços de ensino (nome, número, coordenada). Em cache em data/work."""
    path = C.WORK / "cnefe_cep.pkl"
    if path.exists():
        with open(path, "rb") as f:
            return pickle.load(f)
    acc = defaultdict(lambda: [0.0, 0.0, 0])
    dist = defaultdict(lambda: [0.0, 0.0, 0])
    edu = defaultdict(list)
    for zf in sorted((C.RAW / "cnefe").glob("*.zip")):
        with zipfile.ZipFile(zf) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            with z.open(name) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter=";")
                head = [h.strip().upper() for h in next(rd)]
                ic, inum, ila, ilo, ie, iname, imun, idist = (head.index(k) for k in (
                    "CEP", "NUM_ENDERECO", "LATITUDE", "LONGITUDE", "COD_ESPECIE",
                    "DSC_ESTABELECIMENTO", "COD_MUNICIPIO", "COD_DISTRITO"))
                for r in rd:
                    try:
                        la, lo = float(r[ila].replace(",", ".")), float(r[ilo].replace(",", "."))
                    except ValueError:
                        continue
                    cep = r[ic].strip()
                    a = acc[cep]
                    a[0] += lo; a[1] += la; a[2] += 1
                    d = dist[int(r[idist])]
                    d[0] += lo; d[1] += la; d[2] += 1
                    if r[ie].strip() == "4":
                        edu[cep].append((_plain(r[iname]), _num(r[inum]), lo, la, int(r[imun]), int(r[idist])))
    acc5 = defaultdict(lambda: [0.0, 0.0, 0])
    for c, a in acc.items():
        b = acc5[c[:5]]
        b[0] += a[0]; b[1] += a[1]; b[2] += a[2]
    idx = {"cep": {c: (a[0] / a[2], a[1] / a[2]) for c, a in acc.items()}, "edu": dict(edu),
           "cep5": {c: (a[0] / a[2], a[1] / a[2]) for c, a in acc5.items()},
           "distrito": {c: (a[0] / a[2], a[1] / a[2]) for c, a in dist.items()}}
    with open(path, "wb") as f:
        pickle.dump(idx, f)
    log(f"CNEFE por CEP: {len(idx['cep']):,} CEPs, {sum(len(v) for v in edu.values()):,} endereços de ensino")
    return idx


def geocode(idx, cep, number):
    """(lon, lat, como) para um CEP e número; None se o CEP não existe no CNEFE."""
    cep = re.sub(r"\D", "", str(cep or "")).zfill(8)
    edu = idx["edu"].get(cep, [])
    same = [e for e in edu if number is not None and e[1] == number]
    if same:
        return same[0][2], same[0][3], "ensino, mesmo número"
    if edu:
        return float(np.mean([e[2] for e in edu])), float(np.mean([e[3] for e in edu])), "ensino, mesmo CEP"
    if cep in idx["cep"]:
        lo, la = idx["cep"][cep]
        return lo, la, "CEP"
    if cep[:5] in idx["cep5"]:  # CEP novo ou de grande usuário: região do CEP (5 dígitos)
        lo, la = idx["cep5"][cep[:5]]
        return lo, la, "região do CEP"
    return None


def inside(lon, lat):
    x0, y0, x1, y1 = C.BBOX
    return x0 <= lon <= x1 and y0 <= lat <= y1


STOP = {"ESCOLA", "DE", "DA", "DO", "DAS", "DOS", "E", "EM", "CENTRO", "UNIDADE", "COLEGIO", "CAMPUS",
        "AVANCADO", "SAO", "PAULO",
        "TECNICA", "TECNICO", "ESTADUAL", "MUNICIPAL", "PROFESSOR", "PROFESSORA", "PROF", "DR"}


NETWORKS = {"ETEC", "SENAI", "SENAC", "SESI", "FATEC", "IFSP", "CEFET", "ITB", "SEST", "SENAT", "SENAR"}


def _tokens(name):
    return {t for t in _plain(name).split() if t not in STOP and t not in NETWORKS}


def _score(school, cand):
    """Fração das palavras distintivas do nome do INEP que aparecem no nome do CNEFE
    (que costuma vir abreviado: uma inicial conta como acerto)."""
    if not school:
        return 0.0
    hit = 0
    for t in school:
        if t in cand or any(len(u) == 1 and t.startswith(u) for u in cand) \
                or (len(t) == 1 and any(u.startswith(t) for u in cand)):
            hit += 1
    return hit / len(school)


def _by_district(idx):
    out = defaultdict(list)
    for entries in idx["edu"].values():
        for e in entries:
            out[e[5]].append(e)
    return out


def _inep_csv(zname, member, encoding="latin-1"):
    z = zipfile.ZipFile(C.RAW / "inep" / zname)
    name = next(n for n in z.namelist() if n.endswith(member))
    fh = io.TextIOWrapper(z.open(name), encoding=encoding, newline="")
    rd = csv.reader(fh, delimiter=";")
    head = [h.strip().lstrip("﻿").lstrip("ï»¿") for h in next(rd)]
    return rd, head


def tech_schools(idx):
    """Escolas com educação profissional presencial (Censo Escolar). O INEP não publica o
    endereço: a escola é achada pelo nome entre os endereços de ensino do CNEFE do mesmo
    distrito (ou do município); sem nome parecido, fica no centro do distrito."""
    x0, y0, x1, y1 = C.BBOX
    rd, head = _inep_csv(C.INEP_ESCOLAR_ZIP, "Tabela_Matricula_2025_V2.csv")
    ie, ip, iead = head.index("CO_ENTIDADE"), head.index("QT_MAT_PROF"), head.index("QT_MAT_PROF_EAD")
    mat = {}
    for r in rd:
        p = _num(r[ip]) or 0
        p -= _num(r[iead]) or 0
        if p > 0:
            mat[r[ie]] = p
    rd, head = _inep_csv(C.INEP_ESCOLAR_ZIP, "Tabela_Escola_2025_V2.csv")
    ie, iname, imun, idist, iuf, isit = (head.index(k) for k in (
        "CO_ENTIDADE", "NO_ENTIDADE", "CO_MUNICIPIO", "CO_DISTRITO", "CO_UF", "TP_SITUACAO_FUNCIONAMENTO"))
    by_dist = _by_district(idx)
    by_mun = defaultdict(list)
    for d, es in by_dist.items():
        by_mun[d // 100].extend(es)
    out, how = [], defaultdict(int)
    for r in rd:
        if r[iuf] != "35" or r[ie] not in mat or r[isit] != "1":
            continue
        dist = int(r[idist]) if r[idist].isdigit() else None
        if dist is None or dist not in idx["distrito"]:
            continue
        name = r[iname]
        tk = _tokens(name)
        nets = set(_plain(name).split()) & NETWORKS
        best, score = None, 0.0
        # no distrito basta parecer (a rede ajuda); no município inteiro o nome tem que bater
        for pool, net_bonus, need in ((by_dist.get(dist, []), 0.3, 0.6), (by_mun.get(int(r[imun]), []), 0.0, 0.8)):
            for e in pool:
                sc = _score(tk, _tokens(e[0])) + (net_bonus if nets & set(e[0].split()) else 0.0)
                if sc >= need and sc > score:
                    best, score = e, sc
            if best is not None:
                score = max(score, 0.6)
                break
        if score < 0.6 and nets:
            # só a rede bate (ex.: "ESCOLA SENAI"): vale se for a única dessa rede no distrito
            same_net = [e for e in by_dist.get(dist, []) if set(e[0].split()) & nets]
            if len({(e[2], e[3]) for e in same_net}) == 1:
                best, score = same_net[0], 0.6
        if best is not None and score >= 0.6:
            lo, la, h = best[2], best[3], "nome no CNEFE"
        else:
            (lo, la), h = idx["distrito"][dist], "centro do distrito"
        if not (x0 <= lo <= x1 and y0 <= la <= y1):
            continue
        how[h] += 1
        out.append({"id": f"TEC_{r[ie]}", "name": name, "lon": lo, "lat": la, "students": mat[r[ie]]})
    log(f"escolas técnicas no mapa: {len(out)} ({dict(how)}), {sum(o['students'] for o in out):,} matrículas presenciais")
    return out


def universities(idx):
    """Matrículas presenciais de graduação por local de oferta (campus), Censo da Educação
    Superior; o campus é localizado pelo CEP e número do endereço."""
    x0, y0, x1, y1 = C.BBOX
    rd, head = _inep_csv(C.INEP_SUPERIOR_ZIP, "ces2025_microdados_tabela_curso.csv", "utf-8-sig")
    iuf, ilo, imod, imat, iies, isg, inies, imun = (head.index(k) for k in (
        "CO_UF_LO", "CO_LOCAL_OFERTA", "TP_MODALIDADE_ENSINO", "QT_MATRICULA_TOTAL", "CO_IES", "SG_IES", "NO_IES",
        "CO_MUNICIPIO_LO"))
    in_map = {int(z.stem) for z in (C.RAW / "cnefe").glob("*.zip")}
    mat, ies = defaultdict(int), {}
    for r in rd:
        if r[iuf] != "35" or r[imod] != "1" or not r[ilo] or not r[imun].isdigit() or int(r[imun]) not in in_map:
            continue
        mat[r[ilo]] += _num(r[imat]) or 0
        ies[r[ilo]] = (r[isg] or r[inies]).strip()
    rd, head = _inep_csv(C.INEP_SUPERIOR_ZIP, "ces2025_microdados_tabela_local_oferta.csv", "utf-8-sig")
    ilo, icep, inum, iname = (head.index(k) for k in ("CO_LOCAL_OFERTA", "NU_CEP_LO", "DS_NUMERO_ENDERECO_LO", "NO_LOCAL_OFERTA"))
    seen = {}
    for r in rd:
        lo_id = r[ilo]
        if lo_id in mat and lo_id not in seen:
            seen[lo_id] = (r[icep], _num(r[inum]), r[iname])
    sites, how = defaultdict(lambda: {"students": 0, "names": set()}), defaultdict(int)
    for lo_id, n in mat.items():
        if n <= 0 or lo_id not in seen:
            continue
        cep, num, lname = seen[lo_id]
        g = geocode(idx, cep, num)
        if g is None:
            how["sem CEP no CNEFE"] += n
            continue
        lo, la, h = g
        if not (x0 <= lo <= x1 and y0 <= la <= y1):
            continue
        how[h] += n
        key = (round(lo, 4), round(la, 4))  # cursos do mesmo endereço viram um ponto só
        sites[key]["students"] += n
        sites[key]["names"].add(f"{ies[lo_id]} {lname}".strip())
        sites[key]["id"] = sites[key].get("id", f"UNI_{lo_id}")
    out = [{"id": s["id"], "name": "; ".join(sorted(s["names"]))[:120], "lon": k[0], "lat": k[1],
            "students": s["students"]} for k, s in sites.items()]
    log(f"universidades/faculdades no mapa: {len(out)} endereços, {sum(o['students'] for o in out):,} matrículas "
        f"presenciais (localização por {', '.join(f'{k}: {v:,}' for k, v in how.items())})")
    return out


def load():
    """Pontos de demanda especial: [{id, name, lon, lat, trips, kind}]."""
    idx = cep_index()
    pts = []
    for kind, items, share in (("escola técnica", tech_schools(idx), C.TECH_SCHOOL_DAILY_SHARE),
                               ("universidade", universities(idx), C.UNIVERSITY_DAILY_SHARE)):
        for it in items:
            trips = it["students"] * share
            if trips >= C.SPECIAL_MIN_TRIPS:
                pts.append({**it, "trips": trips, "kind": kind, "decay": C.STUDENT_DECAY_MIN})
    from . import hospitals
    if hospitals.path().exists():
        for it in hospitals.load():
            trips = it["beds"] * C.HOSPITAL_TRIPS_PER_BED
            if trips >= C.SPECIAL_MIN_TRIPS:
                pts.append({**it, "trips": trips, "kind": "hospital", "decay": C.HOSPITAL_DECAY_MIN})
    for code, name, lon, lat, boardings, _src in C.BUS_TERMINALS:
        if inside(lon, lat):
            pts.append({"id": f"BUS_{code}", "name": name, "lon": lon, "lat": lat, "kind": "rodoviária",
                        "trips": boardings * C.BUS_TERMINAL_RESIDENT_SHARE, "decay": C.BUS_TERMINAL_DECAY_MIN})
    return pts
