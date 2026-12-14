"""Neighbour-consistency screen on today's formation_blueox tags (read-only).

    python -m scripts.tag_neighbor_screen --out docs/formation_tag_review/<date> [--cache <dir>] [--queue <flag group>]

Pulls the producing horizontals of both basins (box.tag_rule_inputs, every query under SET TRANSACTION READ ONLY),
runs box.tag_neighbor_screen and writes tables, the flag list, the Delaware WCC block, the first review queue
(OTHER / unmapped wells at a tagged depth) and a flag map. Nothing is written to the warehouse and no tag changes.
--cache keeps the pulled frames so a re-render does not re-pull.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from box import tag_neighbor_screen as ns
from box import tag_rule_inputs as tri
from box import tag_scoreboard as sb

BASELINE = sb.ROOT / "docs" / "formation_tag_redesign" / "baseline-2026-11-05"
# Decision of record 2026-09-10: Delaware WCB_2 lands 400-700 ft below the local WCA offsets. Reported, never applied.
WCB2_BELOW_WCA_FT = (400.0, 700.0)
EXCLUSIONS_SQL = "SELECT api10, depth_ft, depth_source FROM ref.formation_tag_depth_exclusions"
FLAG_COLS = ["api10", "well_name", "operator", "basin", "state_code", "county", "tag", "live_source", "vendor_raw", "novi_code", "env_code",
             "depth_ft", "depth_source", "tvd_ft", "first_production_date", "flag_group", "flag_class", "cons_suggest", "cons_suggest_n",
             "cons_suggest_med", "cons_nearest_delta", "cons_own_med", "cons_own_n", "cons_own_delta", "cons_runner", "cons_runner_delta",
             "margin_ft", "same_code_nearest_mi", "lone_tag", "in_box_extents", "precheck", "midpoint_lon", "midpoint_lat"]
GROUP_COLOURS = {"no_bench_at_tagged_depth": "#d62728", "delaware_wcc_wcb2": "#9467bd", "cross_bench": "#ff7f0e", "sub_bench": "#1f77b4",
                 "thin_wca_split": "#7f7f7f", "rejected_class": "#c7c7c7"}


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def pull(cache: Path | None) -> dict[str, pd.DataFrame]:
    names = ("wells", "vendors", "extents", "exclusions")
    if cache and all((cache / f"{n}.pkl").exists() for n in names):
        return {n: pd.read_pickle(cache / f"{n}.pkl") for n in names}
    from etl.db import get_connection

    with get_connection() as conn:
        p = tri.pull(conn, stations=False)
        p["exclusions"] = tri._read(conn, EXCLUSIONS_SQL, {})
    p["exclusions"]["api10"] = p["exclusions"]["api10"].astype(str)
    p["exclusions"]["depth_ft"] = pd.to_numeric(p["exclusions"]["depth_ft"])
    ident = tri.check_identity(p["wells"], p["identity"])
    assert ident["only_vendor_frame"] == ident["only_enriched_frame"] == 0, f"frame is not today's producing-horizontal frame: {ident}"
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        for n in names:
            p[n].to_pickle(cache / f"{n}.pkl")
    return {n: p[n] for n in names}


def grid_columns(b: pd.DataFrame) -> pd.DataFrame:
    """Independent reference for the WCC block (Delaware V5 grids): depth below the WCB_2 naming top (B1 + 214 ft),
    height above the C top, and distance to the nearest B1 pick. NaN columns when the grid folder is not reachable."""
    out = b.assign(below_wcb2_naming_ft=np.nan, above_c_top_ft=np.nan, b1_control_ft=np.nan)
    try:
        from box import extent_package as pkg
        from box import tops_qc as tq
        from box import tops_qc_report as rep

        x, y = rep._to_geology(b["midpoint_lon"].to_numpy(float), b["midpoint_lat"].to_numpy(float))
        xy = np.column_stack([x, y])
        surf = (tq.WCB2_NAMING, "WOLFCAMP-C")
        z = tq.sample_stack(tq.load_stack(pkg.GRID_DIR, surf), xy, surf)
        out["below_wcb2_naming_ft"] = b["depth_ft"].to_numpy(float) - z[:, 0]
        out["above_c_top_ft"] = z[:, 1] - b["depth_ft"].to_numpy(float)
        out["b1_control_ft"] = pkg.dist_to_control("WOLFCAMP-B1", xy)
    except Exception as e:  # noqa: BLE001 - the grids live on a synced share; the screen never depends on them
        print(f"[grids] skipped: {type(e).__name__}: {e}", flush=True)
    return out


def flag_map(s: pd.DataFrame, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(18, 10))
    for ax, basin in zip(axes, sb.BASINS, strict=True):
        d = s[s["basin"] == basin]
        ax.scatter(d["midpoint_lon"], d["midpoint_lat"], s=1, c="#d9d9d9", linewidths=0, rasterized=True)
        for g, col in GROUP_COLOURS.items():
            f = d[d["flag_group"] == g]
            ax.scatter(f["midpoint_lon"], f["midpoint_lat"], s=9, c=col, linewidths=0, label=f"{g} ({len(f):,})")
        ax.set_title(f"{basin}: consensus flags on today's tags ({int((d['cons_status'] == 'flag').sum()):,} of {len(d):,} judged)")
        ax.set_aspect(1.17)
        ax.legend(loc="lower left", fontsize=8, markerscale=2)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def run(out: Path, cache: Path | None, today: dt.date, p: ns.Params = ns.DEFAULT, queues: tuple[str, ...] = (),
        class_queues: tuple[str, ...] = ()) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    f = pull(cache)
    w = ns.prepare(f["wells"], f["vendors"], f["extents"], f["exclusions"], today, p)
    d = ns.judged(w)
    radii = sorted({p.radius_mi, *p.sens_mi, sb.DEFAULT.radius_mi})
    pairs = {r: sb.neighbour_pairs(d, r * sb.M_PER_MI) for r in radii}
    s = ns.screen(d, pairs, p)
    print(f"judged {len(s):,}; flags {int((s['cons_status'] == 'flag').sum()):,}", flush=True)

    # set-aside + identity
    ns.set_aside_table(w).to_csv(out / "set_aside.csv", index=False)
    assert len(s) + int(w["set_aside"].notna().sum()) == len(w)

    # consensus tables at the radius of record
    for name, by in (("basin", ["basin"]), ("bench", ["basin", "tag"]), ("county", ["basin", "county"]), ("source", ["basin", "live_source"]),
                     ("bench_source", ["basin", "tag", "live_source"])):
        t = ns.status_table(s, by)
        (t[t["wells"] >= 100] if name in ("county", "bench_source") else t).to_csv(out / f"consensus_by_{name}.csv", index=False)
    ns.class_table(s).to_csv(out / "flag_classes.csv", index=False)
    s[s["cons_status"] == "flag"][FLAG_COLS].sort_values(["flag_group", "flag_class", "county", "api10"]).to_csv(out / "flags.csv", index=False)
    sens = {str(r): ns.status_table(s.assign(cons_status=s[f"status_r{r}"]), ["basin"]).set_index("basin")[["testable", "flag", "flag_pct"]].round(2).to_dict("index")
            for r in p.sens_mi}

    # the 2026-11-05 measures on today's tags (same code, same parameters), beside the committed baseline
    res = sb.score_candidate(s[[c for c in s.columns if c not in ("band_status", "closer_bench", "own_band_med", "closer_by_ft")]],
                             "tag", pairs[sb.DEFAULT.radius_mi], pairs[sb.DEFAULT.radius_mi], sb.bench_order(), sb.labelled_set(), sb.DEFAULT)
    bt = sb.band_table(res["frame"], ["basin"])
    bb = sb.band_table(res["frame"], ["basin", "tag"]).query("wells >= 100")
    base_b = pd.read_csv(BASELINE / "best_live_band_by_basin.csv")
    base_bench = pd.read_csv(BASELINE / "best_live_band_by_bench.csv").rename(columns={"live": "tag"})
    bt.merge(base_b, on="basin", suffixes=("", "_20261105")).to_csv(out / "band_by_basin_vs_baseline.csv", index=False)
    bb.merge(base_bench, on=["basin", "tag"], how="outer", suffixes=("", "_20261105")).to_csv(out / "band_by_bench_vs_baseline.csv", index=False)
    sb.inversion_table(res["inversions"]).merge(pd.read_csv(BASELINE / "best_live_inversions.csv"), on=["basin", "span"],
                                                suffixes=("", "_20261105")).to_csv(out / "inversions_vs_baseline.csv", index=False)
    res["separation"].merge(pd.read_csv(BASELINE / "best_live_band_separation.csv"), on=["basin", "upper", "lower"], how="outer",
                            suffixes=("", "_20261105")).to_csv(out / "band_separation_vs_baseline.csv", index=False)

    # Delaware WCC block
    wb = grid_columns(ns.wcc_block(s, pairs[p.radius_mi], f["extents"], p))
    wcols = ["api10", "well_name", "operator", "county", "tag", "live_source", "vendor_raw", "novi_code", "env_code", "depth_ft", "depth_source",
             "local_read", "cons_status", "cons_suggest", "wcb_2_band_med", "wcb_2_band_n", "wcc_band_med", "wcc_band_n", "wca_med", "wca_n",
             "below_wca_ft", "in_wcc_extent", "wcc_extent_mi", "same_code_nearest_mi", "lone_tag", "below_wcb2_naming_ft", "above_c_top_ft",
             "b1_control_ft", "midpoint_lon", "midpoint_lat"]
    wb[wcols].sort_values(["tag", "county", "api10"]).to_csv(out / "delaware_wcc_block.csv", index=False)
    wcc = wb[wb["tag"] == "WCC"]
    lo, hi = WCB2_BELOW_WCA_FT
    at_b2 = wcc["below_wca_ft"].between(lo, hi)

    # first review queue
    q, held = ns.review_queue(s, pairs[p.radius_mi], "no_bench_at_tagged_depth", p)
    q.insert(0, "item", range(1, len(q) + 1))
    q.to_csv(out / "review_queue.csv", index=False)
    held.to_csv(out / "review_queue_held_back.csv", index=False)
    extra = {}
    for g in queues:  # later batches, one file per flag group (anduin Tag review reads the same layout)
        gq, gheld = ns.review_queue(s, pairs[p.radius_mi], g, p)
        gq.insert(0, "item", range(1, len(gq) + 1))
        gq.to_csv(out / f"review_queue_{g}.csv", index=False)
        gheld.to_csv(out / f"review_queue_{g}_held_back.csv", index=False)
        extra[g] = {"queued": len(gq), "held_back": len(gheld)}
    for c in class_queues:  # one flag class, e.g. "delaware WCC->WCD" (a slice of a flag group)
        name = re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_")
        one = s.assign(flag_group=s["flag_group"].where(s["flag_class"] == c).map(lambda v: "one_class" if isinstance(v, str) else None))
        gq, gheld = ns.review_queue(one, pairs[p.radius_mi], "one_class", p)
        gq.insert(0, "item", range(1, len(gq) + 1))
        gq.to_csv(out / f"review_queue_{name}.csv", index=False)
        gheld.to_csv(out / f"review_queue_{name}_held_back.csv", index=False)
        extra[c] = {"queued": len(gq), "held_back": len(gheld)}
    nb = s[s["tag"].isin(ns.NO_BENCH)]
    nb[["api10", "well_name", "operator", "basin", "county", "tag", "vendor_raw", "novi_code", "env_code", "depth_ft", "depth_source", "cons_status",
        "cons_nearest", "cons_nearest_delta", "cons_runner", "cons_runner_delta", "cons_suggest", "precheck", "in_box_extents"]].to_csv(
        out / "no_bench_wells.csv", index=False)
    nb.groupby(["basin", "vendor_raw", "cons_status"]).size().rename("wells").reset_index().sort_values(["basin", "wells"], ascending=[True, False]).to_csv(
        out / "no_bench_by_vendor_string.csv", index=False)

    flag_map(s, out / "map.png")

    fl = s[s["cons_status"] == "flag"]
    summary = {
        "built_at": dt.datetime.now(tz=dt.UTC).astimezone().isoformat(timespec="seconds"), "git_sha": _git_sha(), "today": str(today),
        "params": {"radius_mi": p.radius_mi, "sens_mi": p.sens_mi, "lone_mi": p.lone_mi, "seasoning_days": p.seasoning_days, **p.cons.__dict__},
        "producing_horizontals": len(w), "judged": len(s), "set_aside": w["set_aside"].value_counts().to_dict(),
        "witnesses": int(s["witness"].sum()), "depth_source": s.groupby(["basin", "depth_source"]).size().rename("n").reset_index().to_dict("records"),
        "consensus": ns.status_table(s, ["basin"]).round(2).to_dict("records"), "consensus_sensitivity": sens,
        "flags_by_group": fl.groupby(["basin", "flag_group"]).size().rename("n").reset_index().to_dict("records"),
        "flags_precheck_pass": int((fl["precheck"] == "pass").sum()), "flags_on_human_calls": int((fl["live_source"] == "ratified_override").sum()),
        "human_calls_judged": int((s["live_source"] == "ratified_override").sum()),
        "no_bench_near_band": {b: {k: int(((nb["basin"] == b) & nb["cons_nearest_delta"].between(lo_, hi_, inclusive="right")).sum())
                                   for k, (lo_, hi_) in {"<=120 ft": (-1, 120), "120-300 ft": (120, 300), "300-600 ft": (300, 600), ">600 ft": (600, 1e9)}.items()}
                               for b in sb.BASINS},
        "no_bench": {b: {"judged": int(((s["basin"] == b) & s["tag"].isin(ns.NO_BENCH)).sum()),
                         "by_status": s[(s["basin"] == b) & s["tag"].isin(ns.NO_BENCH)].groupby(["tag", "cons_status"]).size().rename("n").reset_index().to_dict("records")}
                     for b in sb.BASINS},
        "band_test_vs_20261105": bt.merge(base_b, on="basin", suffixes=("", "_20261105")).round(2).to_dict("records"),
        "wcc": {"judged": len(wcc), "local_read": wcc["local_read"].value_counts().to_dict(), "in_wcc_extent": int(wcc["in_wcc_extent"].sum()),
                "lone": int(wcc["lone_tag"].sum()), "wca_reference": int(wcc["below_wca_ft"].notna().sum()),
                "at_wcb2_depth_below_wca": {"band_ft": [lo, hi], "wells": int(at_b2.sum()), "outside_wcc_extent": int((at_b2 & ~wcc["in_wcc_extent"]).sum()),
                                            "local_read": wcc.loc[at_b2, "local_read"].value_counts().to_dict(),
                                            "by_county": wcc.loc[at_b2, "county"].value_counts().to_dict(),
                                            "by_source": wcc.loc[at_b2, "live_source"].value_counts().to_dict()},
                "outside_wcc_extent": {"wells": int((~wcc["in_wcc_extent"]).sum()), "by_county": wcc.loc[~wcc["in_wcc_extent"], "county"].value_counts().to_dict(),
                                       "median_extent_mi": float(wcc.loc[~wcc["in_wcc_extent"], "wcc_extent_mi"].median())},
                "grid": {"sampled": int(wcc["below_wcb2_naming_ft"].notna().sum()), "b1_pick_within_1mi": int((wcc["b1_control_ft"] <= 5280).sum()),
                         "below_wcb2_naming_ft_quartiles": {t: wb.loc[(wb["tag"] == t) & (wb["b1_control_ft"] <= 5280), "below_wcb2_naming_ft"]
                                                            .quantile([0.1, 0.25, 0.5, 0.75, 0.9]).round(0).to_dict() for t in ("WCB_2", "WCC")}},
                "below_wca_ft_quartiles": {t: wb.loc[wb["tag"] == t, "below_wca_ft"].quantile([0.1, 0.25, 0.5, 0.75, 0.9]).round(0).to_dict() for t in ("WCB_2", "WCC")}},
        "review_queue": {"queued": len(q), "held_back": len(held)},
        "extra_queues": extra,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--queue", action="append", default=[], metavar="FLAG_GROUP",
                    help="also write review_queue_<group>.csv for this flag group (repeatable), e.g. delaware_wcc_wcb2")
    ap.add_argument("--queue-class", action="append", default=[], metavar="FLAG_CLASS",
                    help='also write a review queue for one flag class (repeatable), e.g. "delaware WCC->WCD"')
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.datetime.now(tz=dt.UTC).astimezone().date())
    a = ap.parse_args(argv)
    s = run(a.out, a.cache, a.today, queues=tuple(a.queue), class_queues=tuple(a.queue_class))
    print(json.dumps({k: s[k] for k in ("producing_horizontals", "judged", "set_aside", "consensus", "review_queue", "extra_queues")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
