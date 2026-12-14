"""box.tag_neighbor_screen — pure core on a synthetic stack (no DB, no grids)."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from box import tag_neighbor_screen as ns
from box import tag_scoreboard as sb

TODAY = dt.date(2026, 12, 9)
MI = sb.M_PER_MI


def _well(api: int, tag: str | None, depth: float, x_mi: float, y_mi: float = 0.0, **kw) -> dict:
    x, y = x_mi * MI, y_mi * MI
    return {"api10": f"{api:010d}", "basin": "delaware", "state_code": "TX", "county": "REEVES", "operator": "OP", "well_name": f"W{api}",
            "live": tag, "pre_sql23": tag, "vendor": tag, "vendor_raw": tag, "live_source": "enverus", "sql23_corrected": False,
            "planned": False, "tvd_ft": depth + 7, "lat_tvd_p50_ft": depth, "first_production_date": dt.date(2020, 1, 1),
            "lateral_length_ft": 10_000.0, "midpoint_lon": -103.5, "midpoint_lat": 31.5,
            "pts": [(x, y - 800.0), (x, y), (x, y + 800.0)], **kw}


def _stack() -> list[dict]:
    """Five WCA_1 at ~10,600, five WCB_2 at ~11,100, five WCC at ~11,500, all within half a mile."""
    rows, api = [], 1
    for tag, depth in (("WCA_1", 10_600), ("WCB_2", 11_100), ("WCC", 11_500)):
        for k in range(5):
            rows.append(_well(api, tag, depth + 10 * k, 0.1 * k))
            api += 1
    return rows


def _run(rows: list[dict], exclusions: pd.DataFrame | None = None):
    wells = pd.DataFrame(rows)
    vendors = wells[["api10", "basin"]].assign(novi_raw=None, env_raw=None, novi_code=None, env_code=None)
    extents = pd.DataFrame({"extent_id": [1], "basin": ["delaware"], "bench": ["WCC"], "area_sqmi": [1.0],
                            "wkt": [f"POLYGON((0 -{MI}, {MI} -{MI}, {MI} {MI}, 0 {MI}, 0 -{MI}))"]})
    ex = exclusions if exclusions is not None else pd.DataFrame({"api10": [], "depth_ft": [], "depth_source": []})
    w = ns.prepare(wells, vendors, extents, ex, TODAY)
    d = ns.judged(w)
    p = ns.DEFAULT
    pairs = {r: sb.neighbour_pairs(d, r * MI) for r in (p.radius_mi, *p.sens_mi)}
    return w, ns.screen(d, pairs, p), pairs, extents


def test_other_well_in_a_tagged_band_is_flagged_and_queued():
    rows = _stack() + [_well(100, "OTHER", 10_615, 0.25), _well(101, None, 11_110, 0.3)]
    _, s, pairs, _ = _run(rows)
    f = s.set_index("api10")
    assert f.loc["0000000100", ["cons_status", "cons_suggest", "flag_group"]].tolist() == ["flag", "WCA_1", "no_bench_at_tagged_depth"]
    assert f.loc["0000000101", ["tag", "cons_suggest"]].tolist() == [ns.UNMAPPED, "WCB_2"]
    assert f.loc["0000000100", "precheck"] == "pass" and f.loc["0000000100", "cons_suggest_n"] == 5
    assert (f.loc[[f"{k:010d}" for k in range(1, 16)], "cons_status"] == "agree").all()
    q, held = ns.review_queue(s, pairs[ns.DEFAULT.radius_mi], "no_bench_at_tagged_depth")
    assert sorted(q["api10"]) == ["0000000100", "0000000101"] and held.empty
    row = q.set_index("api10").loc["0000000100"]
    assert row["proposed"] == "WCA_1" and row["band_med_ft"] == 10_620 and "0000000001" in row["neighbour_api10s"]


def test_planned_round100_and_excluded_wells_are_set_aside_not_witnesses():
    rows = _stack()
    # three more "WCC" wells at WCA depth would build a second, wrong picture if they counted
    rows += [_well(200, "WCC", 10_600, 0.2, planned=True),
             _well(201, "WCC", 10_600, 0.2, tvd_ft=10_600.0, lat_tvd_p50_ft=np.nan),
             _well(202, "WCC", 10_603, 0.2),
             _well(203, "OTHER", 10_610, 0.2, first_production_date=dt.date(2026, 11, 1))]
    ex = pd.DataFrame({"api10": ["0000000202"], "depth_ft": [10_603.0], "depth_source": ["survey"]})
    w, s, _, _ = _run(rows, ex)
    aside = w.set_index("api10")["set_aside"]
    assert aside.loc[["0000000200", "0000000201", "0000000202"]].tolist() == ["planned", "round100_no_survey", "depth_excluded"]
    assert len(s) + aside.notna().sum() == len(w)                       # judged + set aside = everything
    assert not set(s["api10"]) & {"0000000200", "0000000201", "0000000202"}
    f = s.set_index("api10")
    assert not f.loc["0000000203", "witness"] and f.loc["0000000203", "cons_suggest"] == "WCA_1"   # young: judged, not evidence
    assert (f.loc[[f"{k:010d}" for k in range(1, 6)], "cons_status"] == "agree").all()             # WCA_1 band untouched


def test_wcc_at_wcb2_depth_is_flagged_and_lone_far_from_other_wcc():
    rows = [r for r in _stack() if r["live"] != "WCC"]
    rows += [_well(300, "WCC", 11_120, 0.2)]                       # WCC tag in the WCB_2 band, no WCC anywhere near
    rows += [_well(400 + k, "WCC", 11_500, 10 + 0.1 * k) for k in range(4)]   # the real WCC, 10 mi away
    _, s, pairs, extents = _run(rows)
    f = s.set_index("api10").loc["0000000300"]
    assert f["cons_status"] == "flag" and f["cons_suggest"] == "WCB_2" and f["flag_group"] == "delaware_wcc_wcb2"
    assert f["lone_tag"] and f["same_code_nearest_mi"] > 9
    b = ns.wcc_block(s, pairs[ns.DEFAULT.radius_mi], extents).set_index("api10")
    assert abs(b.loc["0000000300", "below_wca_ft"] - 500) < 1 and b.loc["0000000300", "in_wcc_extent"]
    assert not b.loc["0000000400", "in_wcc_extent"] and b.loc["0000000400", "wcc_extent_mi"] > 8
    assert b.loc["0000000300", "local_read"] == "flag -> WCB_2"



def test_delaware_wcb2_to_wcc_is_a_rejected_class_and_never_queued():
    assert ns.flag_group("delaware", "WCC", "WCB_2") == "delaware_wcc_wcb2"
    assert ns.flag_group("delaware", "WCB_2", "WCC") == ns.REJECTED_GROUP      # Michael 2026-12-14: right on 7 of 35
    assert ns.flag_group("midland", "WCB_2", "WCC") == "cross_bench"           # the decision is Delaware only
    rows = [r for r in _stack() if r["live"] != "WCB_2"]
    rows += [_well(300, "WCB_2", 11_480, 0.2)]                     # WCB_2 tag in the WCC band
    _, s, pairs, _ = _run(rows)
    f = s.set_index("api10").loc["0000000300"]
    assert f["cons_status"] == "flag" and f["cons_suggest"] == "WCC" and f["flag_group"] == ns.REJECTED_GROUP
    q, held = ns.review_queue(s, pairs[ns.DEFAULT.radius_mi], "delaware_wcc_wcb2")
    assert "0000000300" not in set(q["api10"]) | set(held["api10"])

def test_precheck_holds_back_a_flag_the_wider_radius_does_not_repeat():
    rows = _stack() + [_well(500, "OTHER", 10_615, 0.25)]
    # six wells 1.7 mi away carry BS3_S at the same depth: inside 2 mi the larger band takes the suggestion
    rows += [_well(600 + k, "BS3_S", 10_612, 1.95 + 0.02 * k) for k in range(6)]
    _, s, pairs, _ = _run(rows)
    f = s.set_index("api10").loc["0000000500"]
    assert f["cons_status"] == "flag" and f["precheck"].startswith("not the same at 2.0 mi")
    q, held = ns.review_queue(s, pairs[ns.DEFAULT.radius_mi], "no_bench_at_tagged_depth")
    assert "0000000500" in set(held["api10"]) and "0000000500" not in set(q["api10"])


def test_tables_count_every_judged_well_once():
    rows = _stack() + [_well(100, "OTHER", 10_615, 0.25)]
    w, s, _, _ = _run(rows)
    t = ns.status_table(s, ["basin"])
    assert int(t["wells"].sum()) == len(s) and int(t["flag"].sum()) == 1 and int(t["agree"].sum()) == 15
    c = ns.class_table(s)
    assert c["flag_class"].tolist() == ["delaware OTHER->WCA_1"] and c["wells"].tolist() == [1]
    assert ns.set_aside_table(w).set_index("set_aside")["wells"].to_dict() == {"judged": 16}


def test_a_cluster_of_other_wells_at_a_bench_depth_does_not_vouch_for_itself():
    rows = _stack() + [_well(700 + k, "OTHER", 10_610 + 3 * k, 0.15 + 0.05 * k) for k in range(4)]
    _, s, _, _ = _run(rows)
    f = s.set_index("api10").loc[[f"{700 + k:010d}" for k in range(4)]]
    assert (f["cons_status"] == "flag").all() and (f["cons_suggest"] == "WCA_1").all()
    assert (s.set_index("api10").loc[[f"{k:010d}" for k in range(1, 6)], "cons_status"] == "agree").all()   # the WCA_1 wells keep their own band
