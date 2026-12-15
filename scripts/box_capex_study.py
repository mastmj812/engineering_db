"""D&C capex first pass for BOX inventory sticks, from public data only (OFFLINE STUDY, READ ONLY).

    python -m scripts.box_capex_study [--out docs/box/capex-study-2026-12-01]

Not an app or warehouse feature: nothing is stored, no PV / IRR / breakeven is computed (scope rule). It reads the record BOX
stick set per basin (inventory sticks only), applies one cost equation, and writes a per-stick CSV, a map per basin and report.md.

Equation (per well, 2026 cost level):
    D   = k_basin x (F0 + d1 x target_tvd_ft + d2 x drilled_lateral_ft)
    C   = k_basin x (c1 x completed_lateral_ft)
    F   = flat (Michael, 2026-12-01)
    U-turn wells add UTURN_ADDER_USD to D (a PLACEHOLDER, Michael 2026-12-01: no U-turn cost data yet), on top of the turn arc,
    which is already in drilled_lateral_ft and not in completed_lateral_ft.
Where each number comes from (inputs/ holds the two source tables):
    d1        within-operator slope of AFE drilling cost on TVD (NM OCD pooling AFEs, operator fixed effects)
    F0        fixed D&C cost that does not depend on depth; set so that fixed cost at 10,000 ft TVD equals FIXED_AT_10K, the
              central reading of the public lateral-length sensitivities (range in report.md)
    d2, c1    solved so the Delaware reference well matches the public Delaware D&C $/ft, split by the AFE drilling share
    k_basin   1 for the Delaware; for the Midland the ratio that matches the public Midland D&C $/ft
When inputs/internal_drilling_costs.csv exists (Michael's drilling costs for a 10,000 ft lateral by area + formation, with the
median TVD of nearby same-bench wells), the DRILLING fixed cost and TVD slope are refitted on it per basin; the drilled-lateral
term and all of completion stay on the public basis. Without the file (or with --public-only) the script is the public-data
first pass. The internal costs stay OUT of git (Michael 2026-12-02): that input, report_internal.md, the per-stick CSV and the
page are git-ignored; only the public-data report.md is committed.

Steven's capex is read as he splits it (drilling, completion, facilities per location: box_econ.box_pud_econ_full); nothing is backed out.
His numbers stay local: the repo is public, so report.md never carries them. The same run writes the full comparison (model vs Steven,
Novi vs Steven) to the git-ignored report_steven.md, or report_internal.md when drilling is calibrated on internal costs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from etl.db import get_connection

FACILITIES_USD = 1_000_000.0        # flat, per well, for THIS MODEL only (Michael 2026-12-01)
UTURN_ADDER_USD = 300_000.0         # placeholder per U-turn well, on drilling, both basins, not scaled by k_basin (Michael 2026-12-01)
INTERNAL_LATERAL_FT = 10_000.0      # the lateral the internal drilling costs are quoted for ("2-mile")
FIXED_AT_10K = 3.0e6                # fixed D&C $ at 10,000 ft TVD; public sensitivities imply $1.3-3.9 MM
FIXED_RANGE = (1.3e6, 3.9e6)
REF_LATERAL = {"delaware": 10_900.0, "midland": 12_000.0}   # the lateral the public $/ft figures refer to (EIA 2025 Permian mean; FANG / HighPeak)
PAGE = Path(__file__).with_name("box_capex_page.html")      # Steven vs Novi map page; the study fills in its data
DECK = "wti70_hh3"
STEVEN_COLS = ("steven_capex_mm", "steven_drill_mm", "steven_compl_mm", "steven_fac_mm")

_STICKS_SQL = """
SELECT s.location_id, s.basin, s.formation_blueox, s.well_name, s.well_type, s.pad_id,
       s.completed_lateral_ft, s.drilled_lateral_ft, s.target_tvd_ft, st.status,
       extensions.ST_AsGeoJSON(extensions.ST_SimplifyPreserveTopology(s.legs_geom, 0.0002), 5),
       extensions.ST_AsGeoJSON(extensions.ST_SimplifyPreserveTopology(s.turn_geom, 0.00005), 5)   -- the U-turn arc; NULL for a single
FROM box.location_stick s
JOIN box.location_set ls ON ls.set_id = s.set_id AND ls.is_record
JOIN curated.box_location_status st ON st.location_id = s.location_id
WHERE st.counts_as_inventory
"""
_STEVEN_SQL = """
SELECT e.location_id, e.capex_mm, e.drill_capex_mm, e.completion_capex_mm, e.facility_capex_mm, e.run_id, e.pushed_at
FROM box_econ.box_pud_econ_full e JOIN box.forecast_run r USING (run_id)
WHERE r.is_record AND e.deck_id = %s AND e.capex_mm IS NOT NULL
"""
_NOVI_SQL = """
-- BENCHMARK ONLY (Novi Intelligence is comparison only): Novi's own cost on Novi's own planned sticks. Nothing is fitted to it.
SELECT l.basin, COALESCE(f.formation_blueox, '(unmapped)'), l.tvd, l.ll_ft, l.dc_cost, l.dcet_cost
FROM curated.intel_locations l LEFT JOIN curated.intel_formation_blueox f USING (stick_id)
WHERE l.category <> 'PDP' AND l.dc_cost IS NOT NULL AND l.ll_ft > 3000 AND l.tvd > 3000
"""


def fit(afe: pd.DataFrame, pub: pd.DataFrame, tvd_ref: dict[str, float]) -> dict:
    """The five numbers of the equation plus the evidence behind each."""
    d = afe[afe.use_d == 1]
    ops = pd.get_dummies(d.operator, dtype=float)
    co, *_ = np.linalg.lstsq(np.column_stack([ops.to_numpy(), d.tvd_ft.to_numpy()]), d.drilling_usd.to_numpy(), rcond=None)
    d1 = float(co[-1])
    own = {op: float(np.polyfit(g.tvd_ft, g.drilling_usd, 1)[0]) for op, g in d.groupby("operator") if g.tvd_ft.max() - g.tvd_ft.min() > 300}
    c = afe[afe.use_c == 1]
    opc = pd.get_dummies(c.operator, dtype=float)
    cc, *_ = np.linalg.lstsq(np.column_stack([opc.to_numpy(), c.tvd_ft.to_numpy()]), c.completion_usd.to_numpy(), rcond=None)
    share = c.assign(sh=c.drilling_usd / (c.drilling_usd + c.completion_usd)).groupby("operator").sh.mean()
    d_share = float(share.mean())                                      # operators weighted equally
    f0 = FIXED_AT_10K - d1 * 10_000.0
    level = pub[pub.use_for_level == 1].groupby("basin").usd_per_ft.median().to_dict()
    lr, tr = REF_LATERAL["delaware"], tvd_ref["delaware"]
    dc_ref = level["delaware"] * lr
    d2 = (d_share * dc_ref - f0 - d1 * tr) / lr
    c1 = (1.0 - d_share) * dc_ref / lr
    lm, tm = REF_LATERAL["midland"], tvd_ref["midland"]
    k_mid = level["midland"] * lm / (f0 + d1 * tm + (d2 + c1) * lm)
    return {"d1": d1, "d1_by_operator": own, "f0": f0, "d2": d2, "c1": c1, "k": {"delaware": 1.0, "midland": float(k_mid)},
            "d_share": d_share, "d_share_by_operator": share.round(3).to_dict(), "completion_tvd_slope": float(cc[-1]),
            "level": level, "tvd_ref": tvd_ref, "n_afe_d": len(d), "n_afe_c": len(c)}


def cost(p: dict, basin, tvd, drilled, completed) -> tuple[np.ndarray, np.ndarray]:
    k = np.asarray(pd.Series(basin).map(p["k"]), dtype=float) if not isinstance(basin, str) else p["k"][basin]
    comp = k * (p["c1"] * completed)
    if "drill" not in p:
        return k * (p["f0"] + p["d1"] * tvd + p["d2"] * drilled), comp
    if isinstance(basin, str):
        f0, d1, d2 = p["drill"][basin]
    else:
        f0, d1, d2 = np.array([p["drill"][b] for b in basin], dtype=float).T
    return f0 + d1 * tvd + d2 * drilled, comp


def calibrate_drilling(p: dict, internal: pd.DataFrame) -> tuple[dict, dict]:
    """Per-basin drilling (fixed, per ft TVD, per ft drilled lateral) from the internal 10,000 ft drilling costs at local TVD.

    The rows carry no lateral variation, so the per-ft-of-lateral term stays the public one and the fixed cost is whatever
    makes the line pass through the internal fit at 10,000 ft.
    """
    terms, ev = {}, {}
    for b, g in internal[internal.use == 1].groupby("basin"):
        slope, icpt = (float(v) for v in np.polyfit(g.tvd_local_ft, g.drill_usd, 1))
        d2 = p["k"][b] * p["d2"]
        terms[b] = (icpt - d2 * INTERNAL_LATERAL_FT, slope, d2)
        res = g.drill_usd - (icpt + slope * g.tvd_local_ft)
        ev[b] = {"n": len(g), "tvd_lo": float(g.tvd_local_ft.min()), "tvd_hi": float(g.tvd_local_ft.max()), "icpt": icpt, "slope": slope,
                 "rmse": float(np.sqrt((res ** 2).mean())), "r2": float(1 - (res ** 2).sum() / ((g.drill_usd - g.drill_usd.mean()) ** 2).sum()),
                 "worst": float((res / g.drill_usd).abs().max())}
    return terms, ev


def check_split(sv: pd.DataFrame) -> None:
    """Steven's three pieces must be there and add up to his capex on every priced location; otherwise no comparison is written."""
    gap = (sv.steven_drill_mm + sv.steven_compl_mm + sv.steven_fac_mm - sv.steven_capex_mm).abs()
    bad = int((~(gap <= 0.001)).sum())      # NaN (a missing piece) counts as bad
    if bad or sv.empty:
        raise SystemExit(f"Steven's capex split is incomplete: {bad:,} of {len(sv):,} priced locations do not sum to capex_mm")


def novi_vs_steven(d: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Medians over the priced sticks, $MM per well; *_gap = median of the per-stick Novi / Steven - 1 (facilities: the difference, $MM)."""
    x = d[d.steven_capex_mm.notna()].assign(
        novi_fac_mm=lambda q: q.novi_implied_dcf_mm - q.novi_implied_dc_mm,
        dc_gap=lambda q: q.novi_implied_dc_mm / q.steven_dc_mm - 1, fac_gap=lambda q: q.novi_fac_mm - q.steven_fac_mm,
        all_gap=lambda q: q.novi_implied_dcf_mm / q.steven_capex_mm - 1)
    cols = ["steven_dc_mm", "novi_implied_dc_mm", "dc_gap", "steven_fac_mm", "novi_fac_mm", "fac_gap", "steven_capex_mm", "novi_implied_dcf_mm", "all_gap"]
    out = x.groupby(keys)[cols].median()
    out.insert(0, "n", x.groupby(keys).size())
    return out.reset_index()


def _fixed_sensitivity(pub_level: float, tvd: float, lat_ref: float, d1: float) -> pd.DataFrame:
    """D&C $/ft at four lateral lengths for the low / central / high fixed cost, each re-anchored on the same public level."""
    rows = []
    for name, fx in (("low", FIXED_RANGE[0]), ("central", FIXED_AT_10K), ("high", FIXED_RANGE[1])):
        fixed = fx + d1 * (tvd - 10_000.0)
        v = (pub_level * lat_ref - fixed) / lat_ref
        rows.append({"fixed cost case": f"{name} (${fx / 1e6:.1f} MM at 10,000 ft TVD)", **{f"{int(x):,} ft": round((fixed + v * x) / x) for x in (7_500, 10_000, 15_000, 20_000)}})
    return pd.DataFrame(rows)


def _parts(geo: str) -> list:
    g = json.loads(geo)
    return g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]


def state_of(basin: str, geo: str) -> str:
    """The Delaware state line is 32.0 N (a hair north of it on this datum); the Midland inventory is all Texas."""
    return "New Mexico" if basin == "delaware" and np.mean([pt[1] for leg in _parts(geo) for pt in leg]) > 32.0003 else "Texas"


def _share_page(d: pd.DataFrame, lines: list[dict], built: str) -> str:
    """One self-contained page to send: Steven's capex against Novi-implied capex, map and tables. This study's own model is not on it."""
    basins = {}
    for b, gb in d.groupby("basin"):
        benches = sorted(gb.formation_blueox.unique())
        feats = []
        for r in gb.itertuples():
            legs = _parts(r.geo)
            if isinstance(r.turn_geo, str):
                legs = [*legs, json.loads(r.turn_geo)["coordinates"]]      # draw the non-producing arc with the legs
            sv = [None] * 3 if pd.isna(r.steven_capex_mm) else [round(v, 4) for v in (r.steven_drill_mm, r.steven_compl_mm, r.steven_fac_mm)]
            feats.append([benches.index(r.formation_blueox), legs, *sv, round(r.novi_implied_dc_mm, 4), round(r.novi_implied_dcf_mm, 4),
                          r.well_name, int(r.completed_lateral_ft), int(r.target_tvd_ft), int(r.well_type == "uturn"), r.state])
        basins[b] = {"benches": benches, "f": feats}
    priced = d[d.steven_capex_mm.notna()]
    data = {"basins": basins, "lines": lines, "built": built[:10], "deck": DECK, "pushed": f"{priced.steven_pushed.max().tz_convert('America/Chicago'):%Y-%m-%d %H:%M} CT",
            "runs": " and ".join(str(int(x)) for x in sorted(priced.steven_run.unique()))}
    return PAGE.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"), 1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("docs") / "box" / "capex-study-2026-12-01")
    ap.add_argument("--public-only", action="store_true", help="ignore inputs/internal_drilling_costs.csv; writes the committed report.md")
    a = ap.parse_args(argv)
    afe = pd.read_csv(a.out / "inputs" / "nm_ocd_afes.csv")
    pub = pd.read_csv(a.out / "inputs" / "operator_costs.csv")
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(_STICKS_SQL)
        d = pd.DataFrame(cur.fetchall(), columns=["location_id", "basin", "formation_blueox", "well_name", "well_type", "pad_id",
                                                  "completed_lateral_ft", "drilled_lateral_ft", "target_tvd_ft", "status", "geo", "turn_geo"])
        cur.execute(_STEVEN_SQL, (DECK,))
        sv = pd.DataFrame(cur.fetchall(), columns=["location_id", *STEVEN_COLS, "steven_run", "steven_pushed"])
        cur.execute(_NOVI_SQL)
        nv = pd.DataFrame(cur.fetchall(), columns=["basin", "bench", "tvd", "ll_ft", "dc_cost", "dcet_cost"])
        conn.rollback()
    for c in STEVEN_COLS:
        sv[c] = pd.to_numeric(sv[c])
    check_split(sv)
    for c in ("completed_lateral_ft", "drilled_lateral_ft", "target_tvd_ft"):
        d[c] = pd.to_numeric(d[c])
    tvd_ref = d.groupby("basin").target_tvd_ft.median().to_dict()
    p = fit(afe, pub, tvd_ref)
    dr0, co0 = cost(p, d.basin, d.target_tvd_ft.to_numpy(), d.drilled_lateral_ft.to_numpy(), d.completed_lateral_ft.to_numpy())
    d["dc_public_mm"] = (dr0 + co0 + UTURN_ADDER_USD * (d.well_type == "uturn").to_numpy()) / 1e6   # the public-data first pass, kept for comparison
    internal_path = a.out / "inputs" / "internal_drilling_costs.csv"
    internal, cal = None, {}
    if internal_path.exists() and not a.public_only:
        internal = pd.read_csv(internal_path, dtype={"ref_api10": str})
        p["drill"], cal = calibrate_drilling(p, internal)

    dr, co = cost(p, d.basin, d.target_tvd_ft.to_numpy(), d.drilled_lateral_ft.to_numpy(), d.completed_lateral_ft.to_numpy())
    is_u = (d.well_type == "uturn").to_numpy()
    d["drill_mm"], d["compl_mm"] = (dr + UTURN_ADDER_USD * is_u) / 1e6, co / 1e6
    d["dc_mm"] = d.drill_mm + d.compl_mm
    d["dcf_mm"] = d.dc_mm + FACILITIES_USD / 1e6
    d["dc_ft"] = d.dc_mm * 1e6 / d.completed_lateral_ft
    d["dcf_ft"] = d.dcf_mm * 1e6 / d.completed_lateral_ft
    fit_rows = afe[afe.use_d == 1]
    lat_lo, lat_hi = 0.95 * fit_rows.lateral_ft.min(), 1.05 * fit_rows.lateral_ft.max()  # 5 % tolerance: AFE laterals are nominal
    tvd_lo, tvd_hi = 0.95 * fit_rows.tvd_ft.min(), 1.05 * fit_rows.tvd_ft.max()
    flag = pd.DataFrame({"U-turn: placeholder adder": d.well_type == "uturn",
                         f"lateral outside AFE range {lat_lo:,.0f}-{lat_hi:,.0f} ft": ~d.completed_lateral_ft.between(lat_lo, lat_hi),
                         f"TVD outside AFE range {tvd_lo:,.0f}-{tvd_hi:,.0f} ft": ~d.target_tvd_ft.between(tvd_lo, tvd_hi)})
    if cal:
        lo, hi = d.basin.map({b: 0.95 * e["tvd_lo"] for b, e in cal.items()}), d.basin.map({b: 1.05 * e["tvd_hi"] for b, e in cal.items()})
        flag["TVD outside the internal drilling-cost range"] = ~d.target_tvd_ft.between(lo, hi)
    d["basis_flags"] = [" | ".join(c for c, v in zip(flag.columns, row, strict=True) if v) for row in flag.to_numpy()]
    d = d.merge(sv, on="location_id", how="left")
    d["state"] = [state_of(b, g) for b, g in zip(d.basin, d.geo, strict=True)]
    d["steven_dc_mm"] = d.steven_drill_mm + d.steven_compl_mm      # NaN where Steven has not priced the stick
    # Novi-implied D&C on BOX sticks (BENCHMARK ONLY): Novi's planned-stick D&C read back as a line in lateral + TVD per basin,
    # evaluated at each BOX stick's completed lateral and TVD. A comparison column; the equation above never sees it.
    for c in ("tvd", "ll_ft", "dc_cost", "dcet_cost"):
        nv[c] = pd.to_numeric(nv[c], errors="coerce")
    nl, lines = {}, []
    for b, g in nv.groupby("basin"):
        for c in ("dc_cost", "dcet_cost"):
            h = g[g[c].notna()]
            nl[b, c], *_ = np.linalg.lstsq(np.column_stack([np.ones(len(h)), h.ll_ft.to_numpy(), h.tvd.to_numpy()]), h[c].to_numpy(), rcond=None)
        h = g[g.dc_cost.notna() & g.dcet_cost.notna()]
        X = np.column_stack([np.ones(len(h)), h.ll_ft.to_numpy(), h.tvd.to_numpy()])
        for what, y, k_ in (("Drill + complete", h.dc_cost, nl[b, "dc_cost"]), ("Facilities (equip + tie-in)", h.dcet_cost - h.dc_cost, nl[b, "dcet_cost"] - nl[b, "dc_cost"]),
                            ("Total", h.dcet_cost, nl[b, "dcet_cost"])):
            y = y.to_numpy(float)
            lines.append({"basin": b, "what": what, "fixed": k_[0] / 1e6, "ft": k_[1], "tvd": k_[2], "r2": 1 - (y - X @ k_).var() / y.var()})
    for c, out in (("dc_cost", "novi_implied_dc_mm"), ("dcet_cost", "novi_implied_dcf_mm")):     # D&C; D, C, equip + tie-in
        k_ = np.array([nl[b, c] for b in d.basin])
        d[out] = (k_[:, 0] + k_[:, 1] * d.completed_lateral_ft.to_numpy() + k_[:, 2] * d.target_tvd_ft.to_numpy()) / 1e6
    d["novi_implied_ft"] = d.novi_implied_dc_mm * 1e6 / d.completed_lateral_ft
    two = d.groupby(["basin", "formation_blueox"]).agg(n=("location_id", "size"), model=("dc_ft", "median"), novi=("novi_implied_ft", "median")).reset_index()
    two_tbl = "\n".join(f"| {r.basin} | {r.formation_blueox} | {r.n:,} | {r.model:,.0f} | {r.novi:,.0f} | {r.model / r.novi - 1:+.0%} |" for r in two.itertuples())
    two_basin = "\n".join(f"| {b} | {len(g):,} | {g.dc_ft.median():,.0f} | {g.novi_implied_ft.median():,.0f} | {(g.dc_mm / g.novi_implied_dc_mm - 1).median():+.1%} |"
                          for b, g in d.groupby("basin"))

    a.out.mkdir(parents=True, exist_ok=True)
    cols = ["location_id", "basin", "formation_blueox", "well_name", "well_type", "pad_id", "status", "completed_lateral_ft", "drilled_lateral_ft",
            "target_tvd_ft", "drill_mm", "compl_mm", "dc_mm", "dcf_mm", "dc_ft", "dcf_ft", "dc_public_mm", *STEVEN_COLS, "steven_dc_mm",
            "novi_implied_dc_mm", "novi_implied_dcf_mm", "basis_flags"]
    d[cols].round({c: 1 if c in ("dc_ft", "dcf_ft") else 3 for c in cols if c.endswith("_mm") or c in ("dc_ft", "dcf_ft")}).to_csv(a.out / "sticks_capex.csv", index=False)
    built = dt.datetime.now(tz=dt.UTC).astimezone().isoformat(timespec="minutes")

    # ---- report tables
    def q(s: pd.Series, x: float) -> float:
        return float(s.quantile(x))
    by_bench = d.groupby(["basin", "formation_blueox"]).agg(
        sticks=("location_id", "size"), tvd_med=("target_tvd_ft", "median"), lat_med=("completed_lateral_ft", "median"),
        dc_mm=("dc_mm", "median"), dc_ft=("dc_ft", "median"), dcf_ft=("dcf_ft", "median")).reset_index()
    bench_tbl = "\n".join(f"| {r.basin} | {r.formation_blueox} | {r.sticks:,} | {r.tvd_med:,.0f} | {r.dc_mm:.2f} | {r.dc_ft:,.0f} | {r.dcf_ft:,.0f} |"
                          for r in by_bench.itertuples())
    basin_tbl = "\n".join(
        f"| {b} | {len(g):,} | {q(g.dc_mm, .1):.2f} / {q(g.dc_mm, .5):.2f} / {q(g.dc_mm, .9):.2f} | {q(g.dc_ft, .1):,.0f} / {q(g.dc_ft, .5):,.0f} / {q(g.dc_ft, .9):,.0f} | "
        f"{q(g.dcf_ft, .1):,.0f} / {q(g.dcf_ft, .5):,.0f} / {q(g.dcf_ft, .9):,.0f} | {(g.basis_flags != '').mean():.0%} |" for b, g in d.groupby("basin"))
    # ---- Novi benchmark: our equation evaluated at Novi's own lateral and TVD, against Novi's own D&C
    for c in ("tvd", "ll_ft", "dc_cost", "dcet_cost"):
        nv[c] = pd.to_numeric(nv[c], errors="coerce")
    nd, nc = cost(p, nv.basin, nv.tvd.to_numpy(), nv.ll_ft.to_numpy(), nv.ll_ft.to_numpy())
    nv["model_ft"] = (nd + nc) / nv.ll_ft
    nv["novi_ft"] = nv.dc_cost / nv.ll_ft
    nv["et_mm"] = (nv.dcet_cost - nv.dc_cost) / 1e6
    novi_basin_tbl, novi_read = [], []
    for b, g in nv.groupby("basin"):
        novi_basin_tbl.append(f"| {b} | {len(g):,} | {g.ll_ft.median():,.0f} | {g.tvd.median():,.0f} | {g.novi_ft.median():,.0f} | {g.model_ft.median():,.0f} | "
                              f"{(g.model_ft / g.novi_ft - 1).median():+.1%} | {g.et_mm.median():.2f} |")
        X = np.column_stack([np.ones(len(g)), g.ll_ft.to_numpy(), g.tvd.to_numpy()])
        y = g.dc_cost.to_numpy()
        co_, *_ = np.linalg.lstsq(X, y, rcond=None)
        r2 = 1 - (y - X @ co_).var() / y.var()
        kb = p["k"][b]
        mf0, md1, md2 = p["drill"][b] if "drill" in p else (kb * p["f0"], kb * p["d1"], kb * p["d2"])
        novi_read.append(f"| {b} | ${co_[0] / 1e6:.2f} MM | ${co_[1]:,.0f} | ${co_[2]:,.0f} | {r2:.2f} | ${mf0 / 1e6:.2f} MM | ${md2 + kb * p['c1']:,.0f} | ${md1:,.0f} |")
    nb = nv.groupby(["basin", "bench"]).agg(n=("ll_ft", "size"), tvd=("tvd", "median"), novi=("novi_ft", "median"), model=("model_ft", "median")).reset_index()
    novi_bench_tbl = "\n".join(f"| {r.basin} | {r.bench} | {r.n:,} | {r.tvd:,.0f} | {r.novi:,.0f} | {r.model:,.0f} | {r.model / r.novi - 1:+.0%} |" for r in nb[nb.n >= 300].itertuples())
    novi_basin_tbl, novi_read = "\n".join(novi_basin_tbl), "\n".join(novi_read)
    ut = d[d.well_type == "uturn"].assign(turn_ft=lambda x: x.drilled_lateral_ft - x.completed_lateral_ft)
    ut_rows = []
    for b, g in ut.groupby("basin"):
        base = g.dc_mm * 1e6 - UTURN_ADDER_USD
        ut_rows.append(f"  | {b} | {len(g):,} | " + " | ".join(f"{((base + x) / g.completed_lateral_ft).median():,.0f}" for x in (0.0, UTURN_ADDER_USD, 1.0e6)) + " |")
    ut_tbl = "  | Basin | U-turn sticks | $0 (arc only) | $" + f"{UTURN_ADDER_USD / 1e6:.1f}" + " MM (used) | $1.0 MM |\n  |---|---|---|---|---|\n" + "\n".join(ut_rows)
    # ---- everything on Steven's numbers (local report only)
    priced = d[d.steven_capex_mm.notna()]
    # How his D&C behaves, measured on his numbers rather than stated: his method changed with the December 2026 capex.
    shape_rows = []
    for b, g in priced[priced.well_type == "single"].groupby("basin"):
        y = g.steven_dc_mm.to_numpy() * 1e6
        ll = g.completed_lateral_ft.to_numpy()
        r2s = []
        for X in (pd.get_dummies(g.formation_blueox).to_numpy(float) * ll[:, None], np.c_[np.ones(len(g)), ll, g.target_tvd_ft]):
            k_, *_ = np.linalg.lstsq(X, y, rcond=None)
            r2s.append(1 - (y - X @ k_).var() / y.var())
        shape_rows.append(f"| {b} | {len(g):,} | {r2s[0]:.2f} | {r2s[1]:.2f} | ${k_[1]:,.0f} | ${k_[2]:,.0f} |")
    shape_tbl = "\n".join(shape_rows)
    ut_ratio = priced.assign(sv_ft=priced.steven_capex_mm * 1e6 / priced.completed_lateral_ft).groupby(["basin", "formation_blueox", "well_type"]).sv_ft.median().unstack()
    ut_ratio = (ut_ratio["uturn"] / ut_ratio["single"]).dropna()
    ut_ratio_md = f"{ut_ratio.min():.2f}-{ut_ratio.max():.2f}"
    fac_rows = []
    for (b, stt), g in priced.groupby(["basin", "state"]):
        fac_rows.append(f"| {b} | {stt} | {len(g):,} | {q(g.steven_fac_mm, .1):.2f} / {q(g.steven_fac_mm, .5):.2f} / {q(g.steven_fac_mm, .9):.2f} | {g.steven_fac_mm.round(3).nunique()} |")
    fac_sv_tbl = "\n".join(fac_rows)
    parts_tbl = "\n".join(
        f"| {b} | {len(g):,} | " + " | ".join(f"{g[s].median():.2f} | {g[m].median():.2f} | {(g[m] / g[s] - 1).median():+.1%}" for s, m in
                                              (("steven_drill_mm", "drill_mm"), ("steven_compl_mm", "compl_mm"), ("steven_dc_mm", "dc_mm"), ("steven_capex_mm", "dcf_mm"))) + " |"
        for b, g in priced.groupby("basin"))

    def nvs(keys: list[str]) -> str:
        return "\n".join("| " + " | ".join(str(getattr(r, k_)) for k_ in keys) + f" | {r.n:,} | {r.steven_dc_mm:.2f} | {r.novi_implied_dc_mm:.2f} | {r.dc_gap:+.1%} | "
                         f"{r.steven_fac_mm:.2f} | {r.novi_fac_mm:.2f} | {r.fac_gap:+.2f} | {r.steven_capex_mm:.2f} | {r.novi_implied_dcf_mm:.2f} | {r.all_gap:+.1%} |"
                         for r in novi_vs_steven(d, keys).itertuples())
    model_bench = "\n".join(
        f"| {b} | {bn} | {len(g):,} | {(g.steven_dc_mm * 1e6 / g.completed_lateral_ft).median():,.0f} | {g.dc_ft.median():,.0f} | {(g.dc_mm / g.steven_dc_mm - 1).median():+.1%} |"
        for (b, bn), g in priced.groupby(["basin", "formation_blueox"]))
    nvs_head = "Priced sticks | Steven D&C | Novi D&C | Novi vs Steven | Steven facilities | Novi equip + tie-in | Difference $MM | Steven total | Novi total | Novi vs Steven |"
    steven_md = f"""
## Novi vs Steven (LOCAL ONLY: Steven's numbers, never committed)

$MM per well, medians over the sticks Steven has priced, default deck. Steven = his own split (drilling, completion, facilities); the
pieces sum to his `capex_mm` on every priced stick. Novi = a straight line in lateral and TVD read back from Novi's own planned wells,
one for D&C and one for D, C, equip + tie-in, evaluated at each stick. Comparison only. The gaps are medians of the per-stick gap, so
they do not equal the ratio of the medians beside them, and medians do not add across. Whether Novi's equip + tie-in covers the same
scope as Steven's facilities is not confirmed.

| Basin | {nvs_head}
|---|---|---|---|---|---|---|---|---|---|---|
{nvs(["basin"])}

| Basin | Bench | {nvs_head}
|---|---|---|---|---|---|---|---|---|---|---|---|
{nvs(["basin", "formation_blueox"])}

## Steven's facilities

| Basin | State | Priced sticks | $MM per well, P10 / P50 / P90 (P10 low) | Distinct values |
|---|---|---|---|---|
{fac_sv_tbl}

## This model vs Steven

$MM per well, medians over the priced sticks. The model's facilities are its own flat ${FACILITIES_USD / 1e6:.2f} MM, so the total also carries that difference.

| Basin | Priced sticks | Steven drilling | Model | Gap | Steven completion | Model | Gap | Steven D&C | Model | Gap | Steven total | Model | Gap |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
{parts_tbl}

| Basin | Bench | Priced sticks | Steven D&C $/ft | Model D&C $/ft | Gap (median per stick) |
|---|---|---|---|---|---|
{model_bench}

What his D&C follows, single-lateral wells: the share of its variation (R2) that one $/ft rate per bench explains, against a straight
line in completed lateral and TVD. The slopes describe his numbers; they are not his inputs and nothing here is fitted to them.

| Basin | Priced single-lateral sticks | R2, $/ft rate per bench | R2, lateral + TVD | $ per lateral ft | $ per ft of TVD |
|---|---|---|---|---|---|
{shape_tbl}

His median U-turn capex $/ft is {ut_ratio_md} x his single-well figure, depending on the bench (not matched on lateral or TVD).
"""
    chk = afe[afe.use_c == 1].copy()
    cd, cc_ = cost(p, "delaware", chk.tvd_ft.to_numpy(), chk.lateral_ft.to_numpy(), chk.lateral_ft.to_numpy())
    chk["ratio"] = (chk.drilling_usd + chk.completion_usd) / (cd + cc_)
    chk["afe_ft"] = (chk.drilling_usd + chk.completion_usd) / chk.lateral_ft
    afe_tbl = "\n".join(f"| {op} | {len(g)} | {g.lateral_ft.mean():,.0f} | {g.tvd_ft.min():,.0f}-{g.tvd_ft.max():,.0f} | {g.afe_ft.mean():,.0f} | {g.ratio.mean() - 1:+.0%} |"
                        for op, g in chk.groupby("operator"))
    fac = afe[afe.family == "separate"].assign(fe=lambda x: x.facilities_usd.fillna(0) + x.equip_usd.fillna(0)).groupby("operator").agg(
        facilities=("facilities_usd", "mean"), equip=("equip_usd", "mean"), both=("fe", "mean"))
    fac_tbl = "\n".join(f"| {op} | {r.facilities / 1e6:.2f} | " + (f"{r.equip / 1e6:.2f}" if pd.notna(r.equip) else "in other columns") + f" | {r.both / 1e6:.2f} |" for op, r in fac.iterrows())
    sens = _fixed_sensitivity(p["level"]["delaware"], tvd_ref["delaware"], REF_LATERAL["delaware"], p["d1"])
    sens_tbl = "| " + " | ".join(sens.columns) + " |\n|" + "---|" * len(sens.columns) + "\n" + "\n".join("| " + " | ".join(str(v) for v in row) + " |" for row in sens.to_numpy())
    long_d, long_c = cost(p, "delaware", tvd_ref["delaware"], np.array([11_000.0, 21_000.0]), np.array([11_000.0, 21_000.0]))
    long_ft = (long_d + long_c + FACILITIES_USD) / np.array([11_000.0, 21_000.0])
    wcd_d, _ = cost(p, "midland", 10_200.0, 12_000.0, 12_000.0)
    pub_tbl = "\n".join(f"| {r.operator} | {r.basin} | {r.period} | {r.usd_per_ft:,.0f} | {'' if pd.isna(r.lateral_ft) else format(r.lateral_ft, ',.0f')} | {r.scope} | {r.read} | {'yes' if r.use_for_level else 'no'} |"
                        for r in pub.itertuples())
    k = p["k"]["midland"]
    eq = p["drill"] if cal else {b: (kb_ * p["f0"], kb_ * p["d1"], kb_ * p["d2"]) for b, kb_ in p["k"].items()}
    src_fix = "internal drilling costs at local TVD (10,000 ft lateral), per basin" if cal else "public lateral-length sensitivities (weak; see below)"
    src_tvd = "internal drilling costs at local TVD, per basin" if cal else "NM pooling AFEs, within-operator"
    internal_md = ""
    if cal:
        it = internal.copy()
        it["model"] = [cost(p, r.basin, r.tvd_local_ft, INTERNAL_LATERAL_FT, INTERNAL_LATERAL_FT)[0] if r.use == 1 else np.nan for r in it.itertuples()]
        fit_tbl = "\n".join(
            f"| {b} | {e['n']} | {e['tvd_lo']:,.0f}-{e['tvd_hi']:,.0f} | ${e['icpt'] / 1e6:.2f} MM + ${e['slope']:,.0f} x TVD | {e['r2']:.2f} | ${e['rmse'] / 1e6:.2f} MM | {e['worst']:.0%} | "
            f"${p['k'][b] * p['d1']:,.0f} | {(d[d.basin == b].dc_public_mm * 1e6 / d[d.basin == b].completed_lateral_ft).median():,.0f} ->{d[d.basin == b].dc_ft.median():,.0f} | "
            f"{(d[d.basin == b].dc_mm / d[d.basin == b].dc_public_mm - 1).median():+.1%} |" for b, e in cal.items())
        row_tbl = "\n".join(
            f"| {r.basin} | {r.area} | {r.formation} | {'' if pd.isna(r.benches) else r.benches} | {'' if pd.isna(r.ref_api10) else r.ref_api10} | "
            f"{'' if pd.isna(r.tvd_typed_ft) else format(r.tvd_typed_ft, ',.0f')} | {'' if pd.isna(r.tvd_local_ft) else format(r.tvd_local_ft, ',.0f')} | "
            f"{r.n_wells if r.n_wells else ''} | {'' if pd.isna(r.radius_mi) else format(r.radius_mi, '.0f')} | {r.drill_usd / 1e6:.2f} | "
            f"{'' if pd.isna(r.model) else format(r.model / 1e6, '.2f')} | {'' if pd.isna(r.model) else format(r.model / r.drill_usd - 1, '+.0%')} | {'' if pd.isna(r.flag) else r.flag} |"
            for r in it.itertuples())
        internal_md = f"""
## Drilling calibrated on the internal drilling costs

The drilling fixed cost and TVD slope come from `inputs/internal_drilling_costs.csv`: the drilling costs in the current cost model
(the basis of Steven's capex) for a {INTERNAL_LATERAL_FT:,.0f} ft lateral on a 4-well pad, by drilling area and formation (3-string in the
Delaware, open loop in the Midland). Those costs carry no depth, so each row was given a local TVD: the median TVD of horizontal
wells on the row's bench within 3 mi of a reference well you named for the area (5 mi, then 10 mi, when fewer than 3 wells; planned
surveys and permit-round depths left out). One straight line per basin is fitted through the rows.

| Basin | Rows in the fit | Local TVD ft | Drilling at {INTERNAL_LATERAL_FT:,.0f} ft lateral | R2 | Fit error (rmse) | Worst row | Public TVD slope it replaces | Median D&C $/ft, public -> calibrated | D&C change (median per stick) |
|---|---|---|---|---|---|---|---|---|---|
{fit_tbl}

- The rows hold one lateral length, so the cost per ft of drilled lateral is still the public one, and all of completion is unchanged.
- The cost model is steps (one cost across the Bone Spring in an area, a jump at the Wolfcamp, a casing change); the line smooths them.
- Because drilling now sits on the same cost basis as Steven's capex, the Steven comparison below no longer checks the drilling level
  independently. What it shows is the effect of depth, which his area + formation costs do not carry, plus the completion difference.
- Barnett and Mississippian rows are out of the fit (a different well design, and no BOX bench).

| Basin | Area | Formation | Benches matched | Reference well | TVD typed | TVD local | Wells | Radius mi | Drilling $MM | Line $MM | Line vs row | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
{row_tbl}
"""
    own = ", ".join(f"{op} ${v:,.0f}" for op, v in p["d1_by_operator"].items())
    report = f"""# BOX D&C capex: {"drilling on internal costs, the rest from public data" if cal else "first pass from public data"}

Built {built} by `python -m scripts.box_capex_study`. Offline study, read-only. Nothing is stored in the warehouse or shown in an app.
This is a cost ASSUMPTION for review. {"Drilling is calibrated on the internal drilling costs; no AFE of ours is in it yet." if cal else "No AFE of ours is in it yet."}

## The equation (per well, 2026 cost level)

| Term | Delaware | Midland | Source |
|---|---|---|---|
| Drilling, fixed | ${eq['delaware'][0] / 1e6:.2f} MM | ${eq['midland'][0] / 1e6:.2f} MM | {src_fix} |
| Drilling, per ft of target TVD | ${eq['delaware'][1]:,.0f}/ft | ${eq['midland'][1]:,.0f}/ft | {src_tvd} |
| Drilling, per ft of drilled lateral | ${eq['delaware'][2]:,.0f}/ft | ${eq['midland'][2]:,.0f}/ft | level from operator $/ft; D share from AFEs |
| Completion, per ft of completed lateral | ${p['c1']:,.0f}/ft | ${k * p['c1']:,.0f}/ft | level from operator $/ft; C share from AFEs |
| Drilling, U-turn adder per well | ${UTURN_ADDER_USD / 1e6:.2f} MM | ${UTURN_ADDER_USD / 1e6:.2f} MM | PLACEHOLDER (your call, 2026-12-01); no U-turn cost data |
| Facilities | ${FACILITIES_USD / 1e6:.2f} MM flat | ${FACILITIES_USD / 1e6:.2f} MM flat | flat assumption (your call, 2026-12-01) |

`D = fixed + a x TVD + b x drilled lateral`; `C = c x completed lateral`; `D&C = D + C`; `DC&F = D&C + {FACILITIES_USD / 1e6:.2f}`.
{"The two per-ft-of-lateral terms in the Midland column are the Delaware ones" if cal else "The Midland column is the Delaware column"} times {k:.3f} (one basin factor{"" if cal else " on all of D&C"}); the U-turn adder is not scaled.
A U-turn pays for its turn arc as drilled footage (not completed footage) plus the adder.
{"The drilling fixed cost is the value at zero lateral and zero depth of a line fitted at 10,000 ft lateral; it is not a cost on its own." if cal else ""}
{internal_md}
Reference wells the public level is tied to{" (completion and the per-ft-of-lateral drilling term; drilling level no longer)" if cal else ""}:
- Delaware: {REF_LATERAL['delaware']:,.0f} ft lateral at {tvd_ref['delaware']:,.0f} ft TVD (inventory median) = ${p['level']['delaware']:,.0f}/ft D&C, the median of the latest verified figure from each of Permian Resources, EOG, APA and Matador.
- Midland: {REF_LATERAL['midland']:,.0f} ft lateral at {tvd_ref['midland']:,.0f} ft TVD (inventory median) = ${p['level']['midland']:,.0f}/ft, the median of Diamondback, APA, Ovintiv and HighPeak.

## Result on the inventory sticks

P10 / P50 / P90 here are the 10th / 50th / 90th percentile (P10 low), not SPE.

| Basin | Sticks | D&C $MM | D&C $/completed ft | DC&F $/completed ft | Flagged |
|---|---|---|---|---|---|
{basin_tbl}

| Basin | Bench | Sticks | Median TVD ft | Median D&C $MM | D&C $/ft | DC&F $/ft |
|---|---|---|---|---|---|---|
{bench_tbl}

All medians.
@@STEVEN@@
## Benchmark against Novi Intelligence (comparison only)

Novi ships its own cost per well (`curated.intel_locations.dc_cost`, `dcet_cost`): total D&C and D, C, equip + tie-in. No drilling vs
completion split and no stated method. Nothing in the equation is fitted to it. The comparison is on Novi's own planned sticks
(PUD + RES, current vintage per basin): Novi's D&C against this equation evaluated at Novi's lateral and TVD.

| Basin | Novi planned sticks | Median lateral ft | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi (median per stick) | Novi equip + tie-in $MM |
|---|---|---|---|---|---|---|---|
{novi_basin_tbl}

Novi's D&C read back as a straight line in lateral and TVD (a description of their numbers, not an input), beside this model:

| Basin | Novi fixed | Novi per ft lateral | Novi per ft TVD | R2 | Model fixed | Model per ft lateral | Model per ft TVD |
|---|---|---|---|---|---|---|---|
{novi_read}

The shape agrees (same TVD slope in the Delaware, similar fixed cost); Novi's level is higher. Novi's equip + tie-in is above the
${FACILITIES_USD / 1e6:.2f} MM flat facilities and grows with lateral.

### On the BOX sticks

The Novi line above evaluated at each BOX inventory stick's completed lateral and TVD ("Novi-implied": a read-back of their numbers,
not their figure for that location; it carries no proppant term). D&C $/completed ft, medians.
Columns `novi_implied_dc_mm` (D&C) and `novi_implied_dcf_mm` (D, C, equip + tie-in) in the CSV.

| Basin | BOX sticks | This model | Novi-implied | Model vs Novi-implied (median per stick) |
|---|---|---|---|---|
{two_basin}

| Basin | Bench | BOX sticks | This model | Novi-implied | Model vs Novi-implied |
|---|---|---|---|---|---|
{two_tbl}

### On Novi's own sticks

| Basin | Bench | Novi planned sticks | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi |
|---|---|---|---|---|---|---|
{novi_bench_tbl}

Medians; benches with at least 300 Novi sticks. Novi sticks are not BOX sticks, so this is not on the maps or in the per-stick CSV.

## What the data supports, and what it does not

**Depth in drilling: supported.** Drilling cost rises ${p['d1']:,.0f} per ft of TVD inside one operator's AFE set
({p['n_afe_d']} AFEs; operator's own slope: {own}).

**Depth in completion: small.** The same test on completion gives ${p['completion_tvd_slope']:,.0f} per ft of TVD, nearly all of it from one
operator (about 5 % of completion cost from Avalon to Wolfcamp B). It is left out. Your assumption holds to first order.

**Basin: needed.** TVD alone explains about ${p['d1'] * (tvd_ref['delaware'] - tvd_ref['midland']) / REF_LATERAL['midland']:,.0f}/ft of the Delaware-Midland gap. Operators that report both
basins show $155 to $330/ft. The model carries the rest as one Midland factor of {k:.3f}.

**Bench (formation_blueox): not testable yet.** No public source gives cost by bench. Two AFE sets show a step in drilling cost
at one depth (a casing-design change), which a TVD line smooths over. Our own AFEs would settle it.

**Lateral length: the weakest part.** No operator's AFE set here varies lateral, so the split between fixed and per-ft cost rests on
four public statements that imply fixed D&C of $1.3 to $3.9 MM. The model uses $3.0 MM at 10,000 ft TVD. The effect of that choice
on Delaware D&C $/ft:

{sens_tbl}

**Drilling vs completion split.** Drilling is {p['d_share']:.0%} of D&C in the AFEs with a clean split (by operator: {p['d_share_by_operator']}).

**Facilities.** ${FACILITIES_USD / 1e6:.2f} MM flat, against the AFEs that list facilities separately ($MM per well):

| Operator | Facilities | Tubing / lift / flowback | Both |
|---|---|---|---|
{fac_tbl}

Facilities on an AFE are a share of a pad battery, so they fall with wells per pad. Still worth a look before the flat number is used.

## Checks

AFE D&C against the Delaware equation at each AFE's own lateral and TVD (pooling AFEs are estimates, dated mid-2024 to 2026):

| Operator | AFEs | Lateral ft | TVD ft | AFE D&C $/ft | AFE vs model |
|---|---|---|---|---|---|
{afe_tbl}

- Long laterals: the model gives DC&F ${long_ft[0]:,.0f}/ft at 11,000 ft and ${long_ft[1]:,.0f}/ft at 21,000 ft (Delaware, median TVD), a drop of {1 - long_ft[1] / long_ft[0]:.0%}.
  Devon's 2027 outlook (analyst reading, all-in) is $765 falling to $630 for four-mile wells, a drop of 18 %.
- Midland deep zone: the model's drilling cost for a 12,000 ft Wolfcamp D lateral at 10,200 ft TVD is ${float(wcd_d) / 12_000:,.0f}/ft of lateral.
  Diamondback's 2026 drilling-only budget for Wolfcamp D is $350 to $360/ft. The model is low for deep Midland zones.

## Limits

- All AFEs are Delaware Basin, New Mexico. The Midland rests on four operator $/ft figures and one factor.
- The level is the average of large, efficient operators. A smaller program would run higher.
- U-turns ({(d.well_type == 'uturn').mean():.0%} of sticks; median turn arc {ut.turn_ft.median():,.0f} ft on {ut.completed_lateral_ft.median():,.0f} ft completed) are dashed on the maps.
  The ${UTURN_ADDER_USD / 1e6:.1f} MM adder is a placeholder. Median U-turn D&C $/completed ft by adder:

{ut_tbl}

  The one public increment found is $0.16 MM (DJ Basin).
- {(d.basis_flags != '').mean():.0%} of sticks carry at least one flag (U-turn, or lateral / TVD outside the AFE range (5 % tolerance) {lat_lo:,.0f}-{lat_hi:,.0f} ft and {tvd_lo:,.0f}-{tvd_hi:,.0f} ft).
- Operator figures differ in what they include (D&C, DC&E, undefined "well cost") and in the denominator (lateral vs completed lateral).
- Several AFE reads came from scanned PDFs; rows with a doubtful read are in the input table but out of the fit (`use_d` / `use_c` = 0).

## Operator figures

| Operator | Basin | Period | $/ft | Lateral ft | Scope | Read on | Sets the level |
|---|---|---|---|---|---|---|---|
{pub_tbl}

Sources (URLs) are in `inputs/operator_costs.csv`. AFE rows and OCD case numbers are in `inputs/nm_ocd_afes.csv`;
packets are at `https://ocdimage.emnrd.nm.gov/Imaging/FileStore/santafe/cf/...` under the case number.

## Files

Written beside this report by a run; git-ignored.

- `sticks_capex.csv`: one row per inventory stick.
- `box_capex_steven_vs_novi.html`: one page to send. Map and tables of the econ capex against Novi-implied capex, by component and bench. This
  model is not on it. No external library or tiles: it opens anywhere.
"""
    # Steven's numbers and the internal cost rows go to git-ignored files only; the committed report.md carries neither.
    public, full = report.replace("@@STEVEN@@\n", ""), report.replace("@@STEVEN@@", steven_md)
    if cal:
        (a.out / "report_internal.md").write_text(full, encoding="utf-8")
    else:
        if "Steven" in public:
            raise SystemExit("report.md would carry Steven's numbers; nothing written")
        (a.out / "report.md").write_text(public, encoding="utf-8")
        (a.out / "report_steven.md").write_text(full, encoding="utf-8")
    print(json.dumps({k_: v for k_, v in p.items()}, indent=1, default=float))
    print(basin_tbl, afe_tbl, sep="\n")
    share = a.out / "box_capex_steven_vs_novi.html"
    share.write_text(_share_page(d, lines, built), encoding="utf-8")
    print(f"{share} {share.stat().st_size / 1e6:.1f} MB")
    print(d[["dc_mm", "dc_ft", "dcf_ft"]].describe(percentiles=[.05, .25, .5, .75, .95]).round(1).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
