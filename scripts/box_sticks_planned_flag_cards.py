"""BOX sticks: review cards for producing wells that carry the Novi planned-survey flag and take a BOX stick out
(`curated.box_location_status`, status producing, match_basis planned). One card per well: the survey Novi serves today,
the survey of the side-by-side v4 copy (`raw_novi_v4`, loaded 2026-11-19/20, before the re-issue of 2026-11-22) where that
copy holds the well, the Enverus TVD, and the landings of the stick's DSU.

The question on each card: is the survey drawn in black an as-drilled survey or a pre-drill plan?

READ-ONLY: every query runs in a READ ONLY transaction that is rolled back. Outputs are PNG files, an index and two CSVs.
Unlike the tag cards, the planned-survey well IS drawn here: its flag is the thing under review.

    python -m scripts.box_sticks_planned_flag_cards --out docs/box_sticks/planned-flag-2026-11-23/cards
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely

from etl.db import get_connection

N_CARDS = 10
LATERAL_INC_DEG = 80.0          # stations at or above this inclination are the lateral
DEPTH_PAD_FT = 450.0
FT_PER_DEG_LAT = 364_567.2

_STICKS = """
SELECT s.location_id, s.matched_api10 AS api10, s.match_overlap, s.pad_id, s.formation_blueox AS bench, k.target_tvd_ft, k.tvd_rung, k.well_name AS stick_name,
       extensions.ST_AsText(k.legs_geom) AS wkt
FROM curated.box_location_status s JOIN box.location_stick k ON k.location_id = s.location_id AND k.set_id = s.set_id
WHERE s.status = 'producing' AND s.match_basis = 'planned'
"""
_BENCH = """
SELECT b.pad_id, b.formation_blueox AS bench, b.target_tvd_ft
FROM box.location_set_bench b JOIN box.location_set t USING (set_id)
WHERE t.is_record AND b.pad_id = ANY (%s) AND b.target_tvd_ft IS NOT NULL
"""
_WELLS = """
SELECT e.api10::text AS api10, e.well_name, e.current_operator AS operator, e.formation_blueox AS code, e.first_production_date AS fp, e.tvd_ft, sv.lat_tvd_p50_ft,
       n."DirectionalSurveyIsPlanned" AS live_planned, n."TVD" AS live_tvd,
       v."DirectionalSurveyIsPlanned" AS old_planned, v."TVD" AS old_tvd, v.ingested_at AS old_ingested
FROM curated.wells_enriched e
LEFT JOIN curated.well_lateral_survey sv ON sv.api10 = e.api10
LEFT JOIN raw_novi."Wells" n ON n."API10" = e.api10::text
LEFT JOIN raw_novi_v4."Wells" v ON v."API10" = e.api10::text
WHERE e.api10::text = ANY (%s)
"""
_STATIONS = """
SELECT "API10" AS api10, "Path" AS seq, "MD" AS md, "Inclination" AS inc, "Azimuth" AS azi, "TVD" AS tvd, "Latitude" AS lat, "Longitude" AS lon, ingested_at
FROM {schema}."DirectionalSurveys" WHERE "API10" = ANY (%s) AND "DeletedAt" IS NULL ORDER BY 1, 2
"""
_ENVERUS = """
SELECT left(api_uwi_14_unformatted, 10) AS api10, max(tvd_ft) AS env_tvd_ft FROM raw_enverus.wells
WHERE left(api_uwi_14_unformatted, 5) = ANY (%s) AND left(api_uwi_14_unformatted, 10) = ANY (%s) GROUP BY 1
"""


def _ro(sql: str, params: tuple = ()) -> pd.DataFrame:
    with get_connection() as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = '600s'")
            cur.execute(sql, params)
            df = pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])
        conn.rollback()
    return df


def shape(st: pd.DataFrame) -> dict:
    """How plan-like a survey is, measured on its lateral stations. A pre-drill plan is typically written on even 100 ft
    measured-depth steps with the inclination and azimuth held constant; an as-drilled survey wanders on both."""
    lat = st[st["inc"] >= LATERAL_INC_DEG]
    if len(lat) < 5:
        return {"stations": len(st), "lateral_stations": len(lat), "step100_share": None, "inc_values": None, "inc_sd_deg": None, "azi_sd_deg": None,
                "lat_tvd_p50_ft": None, "md_max_ft": float(st["md"].max()) if len(st) else None}
    step = np.diff(lat["md"].to_numpy(dtype=float))
    return {"stations": len(st), "lateral_stations": len(lat), "step100_share": round(float(np.mean(step == 100.0)), 3),
            "inc_values": int(lat["inc"].round(2).nunique()), "inc_sd_deg": round(float(lat["inc"].std()), 3), "azi_sd_deg": round(float(lat["azi"].std()), 3),
            "lat_tvd_p50_ft": round(float(lat["tvd"].median()), 1), "md_max_ft": float(st["md"].max())}


def local_xy(lon: np.ndarray, lat: np.ndarray, lon0: float, lat0: float) -> tuple[np.ndarray, np.ndarray]:
    """Feet east and north of a reference point (equirectangular; fine over a few miles)."""
    return (lon - lon0) * FT_PER_DEG_LAT * np.cos(np.radians(lat0)), (lat - lat0) * FT_PER_DEG_LAT


def render(n: int, r: pd.Series, live: pd.DataFrame, old: pd.DataFrame, bench: pd.DataFrame, out: Path) -> str:
    target = float(r["target_tvd_ft"])
    fig, (ax, pl) = plt.subplots(1, 2, figsize=(15, 7.4), gridspec_kw={"width_ratios": [1.5, 1]})

    # ---- depth along the well
    ax.axhspan(target - 150, target + 150, color="#facc15", alpha=0.22, lw=0)
    ax.axhline(target, color="#ca8a04", lw=1.6)
    depths = [target]
    for name, st, colr, lw in (("11-19 copy", old, "#2563eb", 1.6), ("today", live, "#111827", 1.8)):
        lat = st[st["inc"] >= LATERAL_INC_DEG]
        if len(lat):
            ax.plot(lat["md"], lat["tvd"], color=colr, lw=lw, marker="o", ms=3.2, label=f"survey {name}: {len(lat)} lateral stations, median {lat['tvd'].median():,.0f} ft")
            depths += [float(lat["tvd"].min()), float(lat["tvd"].max())]
    if pd.notna(r["env_tvd_ft"]):
        ax.axhline(float(r["env_tvd_ft"]), color="#16a34a", lw=1.4, ls="-.", label=f"Enverus TVD {float(r['env_tvd_ft']):,.0f} ft")
        depths.append(float(r["env_tvd_ft"]))
    lo, hi = min(depths) - DEPTH_PAD_FT, max(depths) + DEPTH_PAD_FT
    x0, x1 = ax.get_xlim()
    for b in bench.itertuples():
        z = float(b.target_tvd_ft)
        if lo < z < hi and b.bench != r["bench"]:
            ax.axhline(z, color="#9ca3af", lw=0.9, ls="--")
            ax.text(x1, z - 8, f"{b.bench} landing {z:,.0f}", ha="right", va="bottom", fontsize=7.5, color="#6b7280")
    ax.text(x1, target - 8, f"the stick: {r['bench']} at {target:,.0f} ft (band = 150 ft either side)", ha="right", va="bottom", fontsize=8, color="#854d0e", weight="bold")
    ax.set_xlim(x0, x1)
    ax.set_ylim(hi, lo)
    ax.set_xlabel("measured depth along the lateral, ft")
    ax.set_ylabel("TVD, ft")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="lower left", framealpha=0.92)
    ax.set_title("Depth along the lateral (stations at 80 degrees or more)", fontsize=10, loc="left")

    # ---- plan view
    stick = shapely.from_wkt(r["wkt"])
    c = stick.centroid
    for leg in getattr(stick, "geoms", [stick]):
        xy = np.array(leg.coords)
        x, y = local_xy(xy[:, 0], xy[:, 1], c.x, c.y)
        pl.plot(x, y, color="#facc15", lw=5, solid_capstyle="butt", zorder=1)
    for st, colr, lw in ((old, "#2563eb", 1.6), (live, "#111827", 1.6)):
        s2 = st.dropna(subset=["lat", "lon"])
        if len(s2):
            x, y = local_xy(s2["lon"].to_numpy(dtype=float), s2["lat"].to_numpy(dtype=float), c.x, c.y)
            pl.plot(x, y, color=colr, lw=lw, marker="o", ms=2.2, zorder=3)
    pl.set_aspect("equal", adjustable="datalim")
    pl.grid(alpha=0.25)
    pl.set_xlabel("ft east of the stick's centre")
    pl.set_ylabel("ft north")
    pl.set_title("Plan view, north up (yellow = stick)", fontsize=10, loc="left")

    def _s(d: dict) -> str:
        if d.get("step100_share") is None:
            return "no lateral stations"
        return (f"{d['lateral_stations']} lateral stations, {d['step100_share'] * 100:.0f} % on even 100 ft steps, {d['inc_values']} distinct inclinations "
                f"(sd {d['inc_sd_deg']:.2f} deg), azimuth sd {d['azi_sd_deg']:.2f} deg")

    flag = lambda v: "no flag read" if v is None or pd.isna(v) else ("PLANNED" if v else "not planned")
    fig.suptitle(
        f"Card {n:02d}  |  well {r['api10']}  {r['well_name']} ({r['operator']})  |  first production {str(r['fp'])[:10]}  |  tagged {r['code']}\n"
        f"Takes out stick {int(r['location_id'])} ({r['bench']} at {target:,.0f} ft, DSU {int(r['pad_id'])}, overlap {float(r['match_overlap']):.2f})  |  "
        f"Novi flag: 11-19 copy {flag(r['old_planned'])}  ->  today {flag(r['live_planned'])}  |  Novi header TVD: {r['old_tvd'] if pd.notna(r['old_tvd']) else 'none'} -> {r['live_tvd']} ft\n"
        f"Survey today: {_s(r['live_shape'])}\n"
        f"Survey 11-19: {_s(r['old_shape']) if r['old_shape']['stations'] else 'not held in the copy'}",
        fontsize=10, x=0.01, ha="left")
    fig.subplots_adjust(left=0.06, right=0.99, top=0.82, bottom=0.08, wspace=0.14)
    f = out / f"card_{n:02d}.png"
    fig.savefig(f, dpi=110)
    plt.close(fig)
    return f.name


def choose(t: pd.DataFrame) -> pd.DataFrame:
    """Every well whose pre-re-issue survey survives in the 11-19 copy (the before/after cases), then the wells whose survey
    median today is furthest from the Enverus TVD, to N_CARDS. One card per well (its first stick by location id)."""
    t = t.sort_values("location_id").drop_duplicates("api10")
    has_old = t[t["old_stations"] > 0].sort_values("api10")
    rest = t[t["old_stations"] == 0].sort_values("abs_vs_enverus_ft", ascending=False, na_position="last")
    return pd.concat([has_old, rest]).head(N_CARDS).reset_index(drop=True)


def run(out: Path) -> pd.DataFrame:
    out.mkdir(parents=True, exist_ok=True)
    S = _ro(_STICKS)
    apis = sorted(set(S["api10"]))
    W = _ro(_WELLS, (apis,))
    E = _ro(_ENVERUS, (sorted({a[:5] for a in apis}), apis))
    live_all = _ro(_STATIONS.format(schema="raw_novi"), (apis,))
    old_all = _ro(_STATIONS.format(schema="raw_novi_v4"), (apis,))
    B = _ro(_BENCH, ([int(p) for p in sorted(set(S["pad_id"]))],))
    t = S.merge(W, on="api10", how="left").merge(E, on="api10", how="left")
    for c in ("target_tvd_ft", "match_overlap", "env_tvd_ft", "tvd_ft", "lat_tvd_p50_ft"):
        t[c] = pd.to_numeric(t[c], errors="coerce")
    live = {a: g for a, g in live_all.groupby("api10")}
    old = {a: g for a, g in old_all.groupby("api10")}
    empty = live_all.iloc[0:0]
    t["live_shape"] = [shape(live.get(a, empty)) for a in t["api10"]]
    t["old_shape"] = [shape(old.get(a, empty)) for a in t["api10"]]
    t["old_stations"] = [d["stations"] for d in t["old_shape"]]
    t["live_lat_tvd_ft"] = [d["lat_tvd_p50_ft"] for d in t["live_shape"]]
    t["old_lat_tvd_ft"] = [d["lat_tvd_p50_ft"] for d in t["old_shape"]]
    t["live_step100_share"] = [d["step100_share"] for d in t["live_shape"]]
    t["old_step100_share"] = [d["step100_share"] for d in t["old_shape"]]
    t["live_inc_values"] = [d["inc_values"] for d in t["live_shape"]]
    t["live_ingested"] = [str(live[a]["ingested_at"].max())[:10] if a in live else None for a in t["api10"]]
    t["abs_vs_enverus_ft"] = (t["live_lat_tvd_ft"] - t["env_tvd_ft"]).abs()
    t["live_vs_stick_ft"] = t["live_lat_tvd_ft"] - t["target_tvd_ft"]
    keep = ["location_id", "api10", "well_name", "operator", "fp", "code", "bench", "pad_id", "target_tvd_ft", "match_overlap", "old_planned", "live_planned",
            "old_tvd", "live_tvd", "env_tvd_ft", "old_stations", "old_lat_tvd_ft", "live_lat_tvd_ft", "live_vs_stick_ft", "abs_vs_enverus_ft",
            "old_step100_share", "live_step100_share", "live_inc_values", "live_ingested"]
    t[keep].sort_values(["api10", "location_id"]).to_csv(out / "wells_all.csv", index=False)

    pick = choose(t)
    rows = []
    for i, r in pick.iterrows():
        f = render(i + 1, r, live.get(r["api10"], empty), old.get(r["api10"], empty), B[B["pad_id"] == r["pad_id"]], out)
        rows.append({"card": i + 1, "file": f, **{k: r[k] for k in keep}})
    idx = pd.DataFrame(rows)
    idx.to_csv(out / "cards.csv", index=False)
    body = "".join(
        f"<section id='c{r['card']}'><h2>Card {r['card']:02d} &middot; {html.escape(str(r['api10']))} {html.escape(str(r['well_name']))} &middot; "
        f"stick {html.escape(str(r['bench']))}</h2><img src='{r['file']}' alt='card {r['card']}'></section>" for r in rows)
    (out / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Planned-flag cards</title><style>body{font:14px system-ui;margin:16px;max-width:1700px}"
        "img{width:100%;border:1px solid #d1d5db}h2{font-size:15px;margin:22px 0 6px}</style>"
        "<h1>Producing New Mexico wells flagged as planned surveys that take a BOX stick out</h1>"
        "<p>For each card: is the survey drawn in <b>black</b> (what Novi serves today) an as-drilled survey or a pre-drill plan? "
        "<b>REAL</b> = as-drilled, the flag is wrong. <b>PLAN</b> = a plan, the flag is right. <b>?</b> = cannot tell. "
        "Blue = the survey held in the side-by-side copy of 2026-11-19, before the re-issue, where that copy has the well.</p>" + body, encoding="utf-8")
    return t


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t = run(a.out).drop_duplicates("api10")
    print(f"{len(t)} wells; flag 11-19 -> today:\n{t.groupby(['old_planned', 'live_planned'], dropna=False).size().to_string()}", flush=True)
    print(f"survey today on even 100 ft steps (share of lateral steps), wells by band:\n"
          f"{pd.cut(t['live_step100_share'].astype(float), [-0.01, 0.2, 0.8, 1.0]).value_counts().sort_index().to_string()}", flush=True)
    print(f"11-19 copy holds a survey for {int((t['old_stations'] > 0).sum())} wells", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
