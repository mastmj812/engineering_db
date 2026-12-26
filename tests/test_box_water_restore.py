"""scripts.box_water_restore: the pure parts (no database)."""

import pandas as pd
import pytest

from scripts import box_water_restore as rs


def _rec(eur, analogs, source="measured", failed=False):
    r = {"row": {"eur": eur}, "sel": {"source": source}, "analogs": [{"api10": a, "water_label": lab} for a, lab in analogs]}
    return r | ({"failed": "x"} if failed else {})


XW = pd.DataFrame({"candidate_id": [1, 2, 3, 4], "location_id": [101, 2, 103, 104]})
FC = {101: "WCA_1", 2: "WCA_1", 103: "WCB_2"}


def test_candidates_by_crosswalk():
    assert rs.candidates(FC, XW) == {101: 1, 2: 2, 103: 3}  # a stick the run does not forecast (104) is not carried
    with pytest.raises(SystemExit):
        rs.candidates(FC | {999: "WCA_1"}, XW)
    with pytest.raises(SystemExit):
        rs.candidates(FC, pd.DataFrame({"candidate_id": [1, 1], "location_id": [101, 2]}))


def test_check_water_refuses_missing_or_failed():
    cand = rs.candidates(FC, XW)
    ok = {1: _rec(10.0, []), 2: _rec(20.0, []), 3: _rec(30.0, [])}
    rs.check_water(ok, cand, "new")
    with pytest.raises(SystemExit):
        rs.check_water({k: v for k, v in ok.items() if k != 2}, cand, "new")
    with pytest.raises(SystemExit):
        rs.check_water(ok | {3: _rec(30.0, [], failed=True)}, cand, "new")


def test_by_bench_changed_and_labels():
    cand = rs.candidates(FC, XW)
    old = {1: _rec(10.0, [("A", "measured"), ("B", "measured")]), 2: _rec(20.0, [("A", "measured")]), 3: _rec(30.0, [("C", "measured")])}
    new = {1: _rec(4.0, [("A", "measured"), ("D", "measured")]), 2: _rec(20.0, [("A", "measured")]),
           3: _rec(30.0, [("C", "calculated")], source="calculated_fallback"), 4: _rec(99.0, [])}
    assert rs.by_bench(new, cand, FC) == {"WCA_1": {"sticks": 2, "water_eur_bbl": 24.0}, "WCB_2": {"sticks": 1, "water_eur_bbl": 30.0}}
    assert rs.changed(old, new, cand) == 1
    assert rs.unmeasured_analogs(new, cand) == 0  # the calculated fallback may hold any label
    assert rs.unmeasured_analogs(new | {2: _rec(20.0, [("A", "calculated")])}, cand) == 1


def test_month_block_and_identity_sql():
    import numpy as np

    b = rs.month_block(7, 101, np.array([1.5, 0.25])).decode()
    assert b == "7\t101\twater\t1\t1.5\n7\t101\twater\t2\t0.25\n"
    assert "stream <> 'water'" in rs._OILGAS and "prox_factor, calibration" in rs._OILGAS and "sum(volume::numeric)" in rs._OILGAS_MONTHS


def test_capped_analogs():
    cand = rs.candidates(FC, XW)
    new = {1: _rec(4.0, [("A", "measured"), ("D", "measured")]) | {"group": "G1"}, 2: _rec(20.0, [("A", "measured")]) | {"group": "G1"},
           3: _rec(30.0, [("D", "measured")]) | {"group": "G2"}}
    cap = {"cap": 15.0, "rule": "r", "by_group": {"G1": {"dropped": 1, "api10": ["Z"]}, "G2": {"dropped": 0, "api10": []}}}
    assert rs.capped_analogs(new, cand, cap) == 0
    cap["by_group"]["G1"]["api10"] = ["D"]  # left out of G1's pools; G2 may still use the same well (its own pool, its own test)
    assert rs.capped_analogs(new, cand, cap) == 1
