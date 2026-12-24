"""BOX refresh of December 2026, stage 4: a candidate stick set forecast on FILES (box/refresh26). Read-only on the live warehouse.

    python -m scripts.box_refresh26 record  --out <dir>                                  runs 36 / 38 per stick (terms, analogs), read once
    python -m scripts.box_refresh26 measure --build <dir> --out <dir> --runs <main checkout>/runs
    python -m scripts.box_refresh26 derive  --build <dir> --prox <dir> --out <dir>
    python -m scripts.box_refresh26 density --forecast <dir> --cache <stick pull cache> --out <dir>
    python -m scripts.box_refresh26 compare --forecast <dir> --record <dir> --out <dir>

The base build is scripts.box_pud_run / scripts.box_record23_midland with --calibrated --box-db rehearsal (cohort x lateral, no
haircut, the candidate set read from the rehearsal container). Then:

  measure  the proximity measure of the record chain (scripts.box_record23 delaware_outcomes / midland_outcomes, far-parent
           refusals forecast) run on the build file instead of a stored run, against live producers; plus the local precedent flag
  derive   per stick: forecast = cohort x lateral x proximity x calibration, or the stated reason it has none; each stick's analog
           wells, named parents and four terms are written beside its monthly volumes; the method block and the calibration block
           are written apart
  density  the density step (box/sticks/density_step) on those files: which bench rows give way, by oil EUR per ft and offset wells
  compare  EUR per ft by bench against the record runs, the four terms shown separately

Nothing here writes to a database. The survivors are stored live at stage 5, each store on its own go.
"""

from __future__ import annotations

import argparse
import json
import pickle
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from box import basin as bsn
from box import precedent_flag as pf
from box import production as pr
from box import refresh26 as r26

M_PER_FT = 0.3048
RECORD_RUNS = {bsn.DELAWARE: 36, bsn.MIDLAND: 38}
SUM_TOL = 1e-3  # monthly volumes vs the closed-form 50-year integral (rule 6: BOX months are exact per-month integrals)
NO_ANALOGS, FIT_FAILED = "no_analogs", "fit_failed"


def _load_build(build: Path) -> dict[str, Any]:
    with open(build / "run.pkl", "rb") as fh:
        return pickle.load(fh)


def _scope(A: dict[str, Any]) -> pd.DataFrame:
    """The universe rows this build answers for: every stick, or the pilot's list."""
    u = A["universe"]
    pilot = (A["run"].get("refresh") or {}).get("pilot")
    if pilot:
        ids = {int(x) for x in Path(pilot).read_text(encoding="utf-8").split()}
        u = u[u["stick_id"].isin(ids)]
    return u.reset_index(drop=True)


def _jd(o: Any) -> Any:
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


# ----------------------------------------------------------------------------
# record: runs 36 / 38 per stick (read-only)
# ----------------------------------------------------------------------------

_REC_SQL = """
SELECT pf.location_id, pf.formation_blueox, pf.coverage, pf.completed_lateral_ft, pf.n_analogs, pf.radius_mi, k.pad_id, k.well_name,
       s.stream, s.eur_raw, s.lateral_mult, s.eur_haircut, s.prox_factor, s.eur, x.outcome
FROM box.pud_forecast pf
LEFT JOIN box.location_stick k ON k.location_id = pf.location_id AND k.set_id = %(set)s
LEFT JOIN box.pud_forecast_stream s ON s.run_id = pf.run_id AND s.location_id = pf.location_id AND s.stream IN ('oil', 'gas')
LEFT JOIN box.pud_proximity x ON x.run_id = pf.run_id AND x.location_id = pf.location_id
WHERE pf.run_id = %(run)s
"""
_REC_ANALOG_SQL = "SELECT location_id, api10, rank, dist_ft FROM box.location_analog WHERE run_id = %(run)s"


def cmd_record(a: argparse.Namespace) -> int:
    from box.tc_curve_report import _read
    from etl.db import get_connection

    a.out.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        for basin, run in RECORD_RUNS.items():
            ok = _read(conn, "SELECT is_record, basin, data_through FROM box.forecast_run WHERE run_id = %(run)s", {"run": run})
            if not ok or not ok[0][0] or ok[0][1] != basin:
                raise SystemExit(f"run {run} is not the {basin} record: {ok}")
            sid = _read(conn, "SELECT set_id FROM box.location_set WHERE is_record AND basin = %(b)s", {"b": basin})[0][0]
            d = pd.DataFrame(_read(conn, _REC_SQL, {"run": run, "set": sid}),
                             columns=["stick_id", "formation_blueox", "coverage", "lateral_ft", "n_analogs", "radius_mi", "pad_id", "well_name", "stream",
                                      "eur_raw", "lateral_mult", "eur_haircut", "prox_factor", "eur", "outcome"])
            an = pd.DataFrame(_read(conn, _REC_ANALOG_SQL, {"run": run}), columns=["stick_id", "api10", "rank", "dist_ft"])
            for c in ("lateral_ft", "radius_mi", "eur_raw", "lateral_mult", "eur_haircut", "prox_factor", "eur", "dist_ft"):
                if c in d:
                    d[c] = pd.to_numeric(d[c], errors="coerce")
            d.to_pickle(a.out / f"record_{basin}.pkl")
            an.to_pickle(a.out / f"record_analogs_{basin}.pkl")
            print(f"{basin}: run {run} (through {ok[0][2]}), stick set {sid}: {d['stick_id'].nunique():,} sticks, {len(an):,} analog rows", flush=True)
    return 0


# ----------------------------------------------------------------------------
# measure: proximity + the precedent flag, from the build file
# ----------------------------------------------------------------------------


def stick_frame(A: dict[str, Any]) -> pd.DataFrame:
    """The fitted sticks of a build as the frame the proximity measure reads from a stored run (scripts.box_record23._SRC_SQL)."""
    u = _scope(A).set_index("stick_id")
    rows = []
    for x, r in zip(A["locs"], A["results"], strict=True):
        st = r.get("streams", {})
        if "oil" not in st:
            continue
        w = u.loc[x["stick_id"]]
        rows.append({"location_id": int(x["stick_id"]), "stick_id": int(x["stick_id"]), "formation_blueox": w["formation_blueox"], "bench": w["bench"],
                     "coverage": w["coverage"], "recon_status": w["recon_status"], "wkt": w["legs_wkt"], "oil_eur": st["oil"]["eur_raw"], "prox_factor": 1.0,
                     "gas_eur": st["gas"]["eur_raw"] if "gas" in st else np.nan, "water_eur": np.nan, "tvd_ft": float(w["target_tvd_ft"]),
                     "deplet_t": None, "operator": None})
    return pd.DataFrame(rows)


def well_setups(u: pd.DataFrame, links: pd.DataFrame, through: Any) -> pd.DataFrame:
    """Drilled wells in a zone, in the shape box/precedent_flag.flag reads: today's tag, midpoint, lateral, months known, setup."""
    import shapely

    ids = sorted(set(links["child"].astype(str)) & set(u["api10"].astype(str)))
    w = u.set_index(u["api10"].astype(str)).loc[ids]
    mid = shapely.line_interpolate_point(w["geom"].to_numpy(), 0.5, normalized=True)
    fp = pd.to_datetime(w["fp"])
    t = pd.Timestamp(through)
    out = pd.DataFrame({"api10": ids, "code": w["bench"].to_numpy(), "x": shapely.get_x(mid) * M_PER_FT, "y": shapely.get_y(mid) * M_PER_FT,
                        "ll": w["lat_ft"].to_numpy(float), "months": ((t.year - fp.dt.year) * 12 + (t.month - fp.dt.month)).to_numpy()}, index=ids)
    return out.join(pf.setups(links, ids))


def cmd_measure(a: argparse.Namespace) -> int:
    import shapely

    from box import edge_gap as eg
    from box import prox_study_report as psr
    from etl.db import get_connection
    from scripts import box_record23 as rec

    t0 = time.time()
    A = _load_build(a.build)
    run = A["run"]
    basin, through = run["basin"], run["data_through"]
    a.out.mkdir(parents=True, exist_ok=True)
    p = stick_frame(A)
    p["geom"] = eg.to_ft([shapely.from_wkt(w) for w in p["wkt"]])
    with get_connection() as conn:
        u = psr.pull_universe(conn, basin)
    print(f"{basin}, data through {through}: {len(p):,} fitted sticks, producers {len(u):,} ({time.time() - t0:.0f} s)", flush=True)
    if basin == bsn.DELAWARE:
        d, L = rec.delaware_outcomes(p, u, through, a.runs / "prox", True, True)
        drilled = a.runs / "prox" / "links.pkl"
    else:
        d, L, _ = rec.midland_outcomes(p, u, through, a.runs / "step21b" / "prox.pkl", True, True)
        drilled = a.runs / "step21a" / "links.pkl"
    with open(a.out / "pud_links.pkl", "wb") as f:
        pickle.dump(L, f)
    d = d.reset_index()
    # local precedent: a flag only
    ids = [str(x) for x in d["key"]]
    cen = shapely.centroid(p.set_index(p["location_id"].astype(str)).loc[ids, "geom"].to_numpy())  # a U-turn stick: between its legs
    lat = {int(x["stick_id"]): float(x["lateral_ft"]) for x in A["locs"]}
    s = pd.DataFrame({"code": d["formation_blueox"].to_numpy(), "x": shapely.get_x(cen) * M_PER_FT, "y": shapely.get_y(cen) * M_PER_FT,
                      "ll": [lat[int(k)] for k in ids]}, index=ids).join(pf.setups(L, ids))
    wells = well_setups(u, pd.read_pickle(drilled), through)
    fl = pf.flag(s, wells)
    d = d.join(s[["fills", "side", "dz", "own", "share"]].add_prefix("zone_").set_axis(d.index)).join(fl.set_axis(d.index))
    d.to_csv(a.out / "outcomes.csv.gz", index=False, compression="gzip")
    summ = {"basin": basin, "data_through": str(through), "sticks": len(d), "links": len(L), "outcomes": d["outcome"].value_counts().to_dict(),
            "far_parents_only_forecast": int(d.get("far_parents_only", pd.Series(dtype=bool)).sum()),
            "precedent": d["precedent"].value_counts().to_dict(), "zone_wells_drilled": int((wells["fills"] > 0).sum()),
            "drilled_links": str(drilled), "seconds": round(time.time() - t0)}
    (a.out / "summary.json").write_text(json.dumps(summ, indent=1, default=_jd), encoding="utf-8")
    print(json.dumps(summ, indent=1, default=_jd))
    return 0


# ----------------------------------------------------------------------------
# derive: forecast = cohort x lateral x proximity x calibration, with what it came from
# ----------------------------------------------------------------------------


def closed_form_eur(params: dict[str, Any], years: float = pr.N_MONTHS / 12.0) -> float:
    """The 50-year integral of one fit, per 1,000 ft (the integral BOX stores, D39)."""
    from boxfit.ramp_arps import model_cum_at_t

    return float(model_cum_at_t(qo=float(params["qo"]), peak_index_months=int(params["peak_index_months"]), qi=float(params["qi"]),
                                Di=float(params["Di_nominal"]), b=float(params["b"]), Df=float(params["Df"]), t_years=years))


def cmd_derive(a: argparse.Namespace) -> int:
    t0 = time.time()
    A = _load_build(a.build)
    run = A["run"]
    basin = run["basin"]
    if not run.get("refresh"):
        raise SystemExit(f"{a.build}: not a --calibrated build")
    cal = r26.calibration(a.calibration)
    u = _scope(A)
    oc = pd.read_csv(a.prox / "outcomes.csv.gz").set_index("stick_id")
    with open(a.prox / "pud_links.pkl", "rb") as f:
        links = pickle.load(f)
    fit = {int(x["stick_id"]): (x, r) for x, r in zip(A["locs"], A["results"], strict=True)}
    rows, analogs, ids, months = [], [], [], {s: [] for s in r26.STREAMS}
    worst = 0.0
    for w in u.itertuples():
        sid = int(w.stick_id)
        row: dict[str, Any] = {"stick_id": sid, "basin": basin, "pad_id": int(w.pad_id), "well_name": w.well_name, "formation_blueox": w.formation_blueox,
                               "group": w.prod_bench, "n_legs": int(w.n_legs), "lateral_ft": float(w.ll_ft), "spacing_ft": float(w.spacing_ft),
                               "target_tvd_ft": float(w.target_tvd_ft), "status": w.recon_status, "forecast": False, "reason": None}
        if w.coverage not in pr.COVERED:
            rows.append(row | {"reason": w.coverage})
            continue
        if sid not in fit:
            raise SystemExit(f"stick {sid} is a covered candidate but the build did not fit it")
        x, r = fit[sid]
        row |= {"n_analogs": int(r["n_analogs"]), "radius_mi": float(r["radius_mi"]), "search_mode": r["search_mode"], "flags": " | ".join(r["flags"])}
        if "oil" not in r.get("streams", {}):
            rows.append(row | {"reason": NO_ANALOGS if r["n_analogs"] < 3 else FIT_FAILED})
            continue
        for q in r["analogs"]:
            analogs.append({"stick_id": sid, **q})
        o = oc.loc[sid]
        row |= {"outcome": o["outcome"], "incumbent_outcome": o["incumbent_outcome"], "far_parents_only": bool(o.get("far_parents_only", False)),
                "n_parents": int(o["n_parents_d150"]), "pattern": o["pattern_d150"], "F_rule": float(o["F_rule"]),
                "precedent": o["precedent"], "precedent_wells": int(o["precedent_wells"]), "zone_parents": int(o["zone_fills"]), "zone_side": o["zone_side"]}
        if not bool(o["keep"]):
            rows.append(row | {"reason": o["outcome"]})
            continue
        prox = r26.proximity(basin, float(o["F_rule"]))
        ids.append(sid)
        for s in r26.STREAMS:
            st = r["streams"].get(s)
            if st is None:  # a gas P50 that could not be fitted: oil stands, gas is stated missing
                months[s].append(np.full(pr.N_MONTHS, np.nan))
                row[f"{s}_eur"] = np.nan
                continue
            c = r26.factor(cal, basin, w.formation_blueox, s)
            m = r26.apply(st["months_raw"], prox[s], c)
            t = r26.terms(float(np.sum(st["months_raw"])), r["lateral_mult"], x["lateral_ft"], prox[s], c)
            exact = closed_form_eur(st["params"]) * r["lateral_mult"] * prox[s] * c
            worst = max(worst, abs(float(m.sum()) / exact - 1.0))
            months[s].append(m)
            pp = st["params"]
            row |= {f"{s}_eur_raw": float(np.sum(st["months_raw"])), f"{s}_cohort_per_kft": t["cohort_per_kft"], f"{s}_lateral": t["lateral"],
                    f"{s}_translation": t["translation"], f"{s}_proximity": t["proximity"], f"{s}_calibration": t["calibration"], f"{s}_eur": float(m.sum()),
                    f"{s}_cum12": float(m[:12].sum()), f"{s}_cum24": float(m[:24].sum()), f"{s}_qi": pp["qi"], f"{s}_Di_nominal": pp["Di_nominal"],
                    f"{s}_Di_eff_1yr": pp["Di_eff_1yr"], f"{s}_b": pp["b"]}
            if abs(t["eur"] / float(m.sum()) - 1.0) > 1e-9:
                raise SystemExit(f"stick {sid} {s}: the four terms do not multiply to the EUR")
        rows.append(row | {"forecast": True})
    d = pd.DataFrame(rows)
    bad = d[~d["forecast"] & d["reason"].isna()]
    if len(bad) or d["stick_id"].duplicated().any() or len(d) != len(u):
        raise SystemExit(f"{len(bad)} sticks with neither a forecast nor a reason; rows {len(d)} vs universe {len(u)}")
    if worst > SUM_TOL:
        raise SystemExit(f"monthly volumes differ from the closed-form 50-year integral by {worst:.3%} (> {SUM_TOL:.1%})")
    a.out.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out / "sticks.csv.gz", index=False, compression="gzip")
    pd.DataFrame(analogs).to_csv(a.out / "analogs.csv.gz", index=False, compression="gzip")
    par = links[(links["rel"] == "parent") & links["child"].astype(str).isin({str(i) for i in d["stick_id"]})]
    par.drop(columns=[c for c in ("geom",) if c in par]).to_csv(a.out / "parents.csv.gz", index=False, compression="gzip")
    np.savez_compressed(a.out / "months.npz", stick_id=np.array(ids, dtype=np.int64), **{s: np.array(months[s]) for s in r26.STREAMS})
    A["analog_meta"].to_csv(a.out / "analog_wells.csv.gz", index=False, compression="gzip")
    fc = d[d["forecast"]]
    by = fc.groupby("formation_blueox").agg(sticks=("stick_id", "size"), lateral_ft=("lateral_ft", "sum"), oil=("oil_eur", "sum"), gas=("gas_eur", "sum"))
    summ = {"name": r26.NAME, "basin": basin, "built": run["built_at"], "code_sha": run["code_sha"], "data_through": str(run["data_through"]),
            "location_set_id": run.get("location_set_id"), "pilot": run["refresh"].get("pilot"), "sticks": len(d), "forecast": int(d["forecast"].sum()),
            "no_forecast_by_reason": d.loc[~d["forecast"], "reason"].value_counts().to_dict(),
            "far_parent_refusals_forecast": int(fc["far_parents_only"].sum()), "precedent_flag": fc["precedent"].value_counts().to_dict(),
            "months_vs_closed_form_worst": worst, "oil_mmbbl": float(fc["oil_eur"].sum() / 1e6), "gas_bcf": float(fc["gas_eur"].sum() / 1e6),
            "by_bench": {b: {"sticks": int(r.sticks), "oil_bbl_per_ft": float(r.oil / r.lateral_ft), "gas_mcf_per_ft": float(r.gas / r.lateral_ft)}
                         for b, r in by.iterrows()},
            "calendar_factor": {g: {s: {"F12": v["calendar_factor"][s]["F"][11], "F24": v["calendar_factor"][s]["F"][23],
                                        "wells_12": v["calendar_factor"][s]["n_wells"][11], "wells_24": v["calendar_factor"][s]["n_wells"][23]}
                                    for s in r26.STREAMS} for g, v in run["by_bench"].items()},
            "method": r26.method_block(basin), "calibration_26": r26.calibration_block(basin, cal, None if a.calibration is None else str(a.calibration)),
            "departs_from_21d": r26.diff_vs_21d() if basin == bsn.MIDLAND else None, "seconds": round(time.time() - t0)}
    (a.out / "summary.json").write_text(json.dumps(summ, indent=1, default=_jd), encoding="utf-8")
    print(json.dumps({k: v for k, v in summ.items() if k not in ("method", "calibration_26", "calendar_factor", "departs_from_21d")}, indent=1, default=_jd))
    return 0


# ----------------------------------------------------------------------------
# density: the loader around box/sticks/density_step
# ----------------------------------------------------------------------------


def dsu_inputs(lat: pd.DataFrame, forecast: pd.DataFrame, pads: set[int] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the laterals the step reads, oil EUR per ft by DSU and bench). Only sticks that carry a forecast take part (a row the
    precedent check refused cannot push out one that would be forecast); producers always do. `pads` cuts to a pilot's units."""
    fc = forecast[forecast["forecast"]]
    keep = set(fc["stick_id"].astype(str))
    z = lat[lat["in_section"] & np.isfinite(lat["z_ft"]) & ((lat["kind"] == "well") | lat["id"].astype(str).isin(keep))]
    if pads is not None:
        z = z[z["pad_id"].isin(pads)]
    g = fc.groupby(["pad_id", "formation_blueox"])
    row = pd.DataFrame({"ft": g["lateral_ft"].sum(), "oil": g["oil_eur"].sum(), "sticks": g.size()})
    row["eur_ft"] = row["oil"] / row["ft"]
    return z, row


def density_dsus(P: dict[str, Any], lat: pd.DataFrame, forecast: pd.DataFrame, basin: str, pads: set[int] | None = None) -> list[Any]:
    """The cross-sections the density step reads, one box/sticks/density_step.Dsu per DSU holding a forecast stick. `P`: the
    flow-unit pull (scripts.box_sticks_flow_units.pull), `lat`: its laterals of the basin, `forecast`: the derive's sticks frame."""
    from box.sticks import density_step as ds
    from box.sticks import flow_units as fu
    from scripts import box_sticks_flow_screen as sc

    z, row = dsu_inputs(lat, forecast, pads)
    cfg = ds.CFG
    prec, weak = sc.Precedent(lat, P["pads"], cfg["precedent_ft"], cfg["rank"]), sc.weakness_fn(P["u"])
    tg = fu.targets(cfg["substitutes"].get(basin, {}))
    out = []
    for (_, pad), q in z.groupby(["basin", "pad_id"], sort=True):
        stick = (q["kind"] == "stick").to_numpy()
        if not stick.any():
            continue
        cx, cy = float(q["cx"].iloc[0]), float(q["cy"].iloc[0])
        code = q["code"].to_numpy()
        benches = set(code) | {m for c in set(code) for m in tg.get(c, ())}
        eur = {c: float(row["eur_ft"].get((pad, c), np.nan)) for c in set(code[stick])}
        out.append(ds.Dsu(basin, int(pad), code, q["x_ft"].to_numpy(float), q["z_ft"].to_numpy(float), stick, prec.cap_fn(basin, cx, cy), eur,
                          weak(basin, cx, cy, benches), tg))
    return out


def cmd_density(a: argparse.Namespace) -> int:
    from box import tag_scoreboard as sb
    from box.sticks import density_step as ds
    from scripts import box_rehearsal as reh
    from scripts import box_sticks_flow_units as s1

    t0 = time.time()
    a.out.mkdir(parents=True, exist_ok=True)
    f = pd.read_csv(a.forecast / "sticks.csv.gz")
    basin = str(f["basin"].iloc[0])
    work = a.out / "pull"
    if not work.exists():
        shutil.copytree(a.cache, work)
        (work / "fu_box.pkl").unlink(missing_ok=True)
    if not (work / "fu_box.pkl").exists():  # the CANDIDATE set = the record set of the rehearsal container
        box = reh._box_conn()
        try:
            b = sb._read(box, s1._BOX_SQL, {})
        finally:
            box.close()
        for c in ("target_tvd_ft", "spacing_ft", "completed_lateral_ft"):
            b[c] = pd.to_numeric(b[c], errors="coerce")
        b.to_pickle(work / "fu_box.pkl")
    P = s1.pull(work)
    missing = set(f["stick_id"]) - set(P["box"]["location_id"].astype(int))
    if missing:
        raise SystemExit(f"{len(missing)} forecast sticks are not in the candidate set the container holds")
    lat = s1.laterals(P)
    lat = lat[lat["basin"] == basin]
    pilot = json.loads((a.forecast / "summary.json").read_text(encoding="utf-8")).get("pilot")
    log, n_dsu = [], 0
    for d in density_dsus(P, lat, f, basin, set(f["pad_id"]) if pilot else None):
        n_dsu += 1
        log += ds.step(d)
    L = pd.DataFrame(log)
    gone = set() if not len(L) else {(int(r.pad_id), r.bench) for r in L[~L["put_back"]].itertuples()}
    f["density_dropped"] = [bool(k) and (int(p), b) in gone for k, p, b in zip(f["forecast"], f["pad_id"], f["formation_blueox"], strict=True)]
    L.to_csv(a.out / "density_log.csv", index=False)
    f.to_csv(a.out / "sticks_after_density.csv.gz", index=False, compression="gzip")
    dr = f[f["density_dropped"]]
    by = dr.groupby("formation_blueox").agg(sticks=("stick_id", "size"), lateral_ft=("lateral_ft", "sum"), oil_mmbbl=("oil_eur", lambda s: s.sum() / 1e6))
    summ = {"version": ds.VERSION, "basin": basin, "dsus_with_forecast_sticks": n_dsu, "dsus_with_a_drop": len({p for p, _ in gone}),
            "rows_given_way": len(gone), "rows_put_back": int(L["put_back"].sum()) if len(L) else 0, "why": {} if not len(L) else L[~L["put_back"]]["why"].value_counts().to_dict(),
            "forecast_sticks": int(f["forecast"].sum()), "sticks_dropped": len(dr), "survivors": int(f["forecast"].sum()) - len(dr),
            "oil_dropped_mmbbl": float(dr["oil_eur"].sum() / 1e6), "by_bench": by.reset_index().to_dict("records"), "seconds": round(time.time() - t0)}
    (a.out / "density_summary.json").write_text(json.dumps(summ, indent=1, default=_jd), encoding="utf-8")
    print(json.dumps(summ, indent=1, default=_jd))
    return 0


# ----------------------------------------------------------------------------
# compare: EUR per ft by bench against the record run, the four terms apart
# ----------------------------------------------------------------------------


def bench_terms(d: pd.DataFrame, stream: str) -> pd.DataFrame:
    """Per bench, lateral-weighted: EUR per ft = cohort per ft x translation x proximity x calibration (the product is exact).
    `d`: lateral_ft, <stream>_eur_raw, _lateral, _proximity, _calibration, _eur per forecast stick."""
    s = stream
    x = d[np.isfinite(d[f"{s}_eur"])].copy()
    x["_coh"] = x[f"{s}_eur_raw"] / x[f"{s}_lateral"] * x["lateral_ft"] / 1000.0      # cohort per 1,000 ft x the stick's length
    x["_rp"] = x[f"{s}_eur_raw"] * x[f"{s}_proximity"]
    g = x.groupby("formation_blueox")
    t = pd.DataFrame({"sticks": g.size(), "lateral_ft": g["lateral_ft"].sum(), "coh": g["_coh"].sum(), "raw": g[f"{s}_eur_raw"].sum(), "rp": g["_rp"].sum(),
                      "eur": g[f"{s}_eur"].sum()})
    return pd.DataFrame({"sticks": t["sticks"], "per_ft": t["eur"] / t["lateral_ft"], "cohort_per_ft": t["coh"] / t["lateral_ft"], "translation": t["raw"] / t["coh"],
                         "proximity": t["rp"] / t["raw"], "calibration": t["eur"] / t["rp"], "eur": t["eur"]})


def record_frame(rec: pd.DataFrame) -> pd.DataFrame:
    """Runs 36 / 38 in the same columns: proximity = the stored factor (level x F on oil), calibration = the stored haircut."""
    keep = rec[rec["coverage"].isin(pr.COVERED) & rec["stream"].notna()]
    out = keep.drop_duplicates("stick_id")[["stick_id", "formation_blueox", "pad_id", "lateral_ft"]].set_index("stick_id")
    for s in r26.STREAMS:
        q = keep[keep["stream"] == s].set_index("stick_id")
        out[f"{s}_eur_raw"], out[f"{s}_lateral"] = q["eur_raw"], q["lateral_mult"]
        out[f"{s}_proximity"], out[f"{s}_calibration"], out[f"{s}_eur"] = q["prox_factor"].fillna(1.0), q["eur_haircut"].fillna(1.0), q["eur"]
    return out.reset_index()


def cmd_compare(a: argparse.Namespace) -> int:
    f = pd.read_csv(a.forecast / "sticks.csv.gz")
    basin = str(f["basin"].iloc[0])
    new = f[f["forecast"]]
    rec = record_frame(pd.read_pickle(a.record / f"record_{basin}.pkl"))
    pilot = json.loads((a.forecast / "summary.json").read_text(encoding="utf-8")).get("pilot")
    scope = rec[rec["pad_id"].isin(set(f["pad_id"]))] if pilot else rec
    a.out.mkdir(parents=True, exist_ok=True)
    out = []
    for s in r26.STREAMS:
        n, o = bench_terms(new, s), bench_terms(scope, s)
        t = n.join(o, lsuffix="_new", rsuffix="_rec", how="outer")
        for c in ("per_ft", "cohort_per_ft", "translation", "proximity", "calibration"):
            t[f"{c}_chg"] = t[f"{c}_new"] / t[f"{c}_rec"] - 1.0
        t.insert(0, "stream", s)
        out.append(t.reset_index())
    t = pd.concat(out, ignore_index=True)
    t.insert(0, "basin", basin)
    t.to_csv(a.out / f"compare_{basin}.csv", index=False, float_format="%.6g")
    # the same sticks in both (ids carried by the stick set's crosswalk): the sticks term taken out
    m = new.merge(scope, on="stick_id", suffixes=("", "_rec"))
    same = m.groupby("formation_blueox").apply(lambda q: pd.Series({"sticks": len(q), "oil_chg": q["oil_eur"].sum() / q["oil_eur_rec"].sum() - 1,
                                                                    "gas_chg": q["gas_eur"].sum() / q["gas_eur_rec"].sum() - 1}), include_groups=False)
    same.to_csv(a.out / f"same_sticks_{basin}.csv", float_format="%.6g")
    pd.set_option("display.width", 250)
    for s in r26.STREAMS:
        x = t[t["stream"] == s].set_index("formation_blueox")
        print(f"\n{basin} {s}: EUR per ft, new vs record run {RECORD_RUNS[basin]} ({'the pilot units' if pilot else 'all units'})")
        print(x[["sticks_new", "sticks_rec", "per_ft_new", "per_ft_rec", "per_ft_chg", "cohort_per_ft_chg", "translation_chg", "proximity_new", "proximity_rec",
                 "calibration_new", "calibration_rec"]].round(3).to_string())
    print(f"\nsame sticks in both ({len(m):,}):\n{same.round(3).to_string()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("record", "measure", "derive", "density", "compare"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
        if name in ("measure", "derive"):
            p.add_argument("--build", type=Path, required=True, help="the --calibrated base build (run.pkl)")
        if name == "measure":
            p.add_argument("--runs", type=Path, required=True, help="the runs folder holding prox/, step21a/, step21b/ (the drilled-side precedent caches)")
        if name == "derive":
            p.add_argument("--prox", type=Path, required=True, help="the measure's folder")
            p.add_argument("--calibration", type=Path, default=None, help="a re-measured table (default: the one approved 2026-12-22)")
        if name in ("density", "compare"):
            p.add_argument("--forecast", type=Path, required=True, help="the derive folder")
        if name == "density":
            p.add_argument("--cache", type=Path, required=True, help="the stick generation's pull cache (runs/sticks_<date>/cache)")
        if name == "compare":
            p.add_argument("--record", type=Path, required=True, help="the `record` folder")
    a = ap.parse_args(argv)
    return {"record": cmd_record, "measure": cmd_measure, "derive": cmd_derive, "density": cmd_density, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
