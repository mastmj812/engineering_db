"""Flow-unit density arithmetic (box/sticks/flow_units.py). DB-free."""

from __future__ import annotations

import numpy as np
import pytest

from box.sticks import flow_units as fu


def row(n: int, s: float, x0: float = 0.0) -> np.ndarray:
    return x0 + s * np.arange(n)


def test_one_row_reads_its_spacing_whatever_the_count():
    assert fu.wps(row(6, 880.0)) == pytest.approx(6.0)
    assert fu.wps(row(4, 880.0)) == pytest.approx(6.0)
    assert fu.wps(row(8, 660.0)) == pytest.approx(8.0)


def test_vertical_stack_and_stagger_both_read_double():
    one = row(6, 880.0)
    assert fu.wps(np.r_[one, one]) == pytest.approx(12.0)             # two rows, no stagger: 6 slots, 12 laterals
    assert fu.wps(np.r_[one, one + 440.0]) == pytest.approx(12.0)     # wine rack: 12 slots at 440 ft


def test_not_a_density():
    assert np.isnan(fu.wps(row(2, 880.0)))                            # two slots
    assert np.isnan(fu.wps(row(3, 400.0)))                            # 1,200 ft developed: under half a section
    assert np.isnan(fu.wps(np.array([])))
    assert fu.n_slots(np.array([0.0, 100.0, 250.0, 900.0])) == 2      # chained inside 300 ft = one slot


def test_window_max_finds_the_tight_interval():
    x = np.r_[row(6, 880.0), row(6, 880.0, 440.0), row(4, 1320.0)]
    z = np.r_[np.full(6, 11000.0), np.full(6, 11200.0), np.full(4, 12000.0)]
    v, top, n = fu.window_max(x, z, 300.0)
    assert (v, top, n) == (pytest.approx(12.0), 11000.0, 12)
    v, top, n = fu.window_max(x, z, 150.0)
    assert v == pytest.approx(6.0) and n == 6                         # the two rows are 200 ft apart


def test_campaigns_anchor_on_the_first_well():
    lab = fu.campaigns(np.array([0.0, 300.0, 600.0, 366.0, np.nan]))
    assert lab.tolist() == [0, 0, 1, 1, -1]                           # 366 opens campaign 1; 600 is within 365 d of 366
    x = np.r_[row(4, 880.0), row(4, 880.0, 440.0)]
    lab = np.r_[np.zeros(4, int), np.ones(4, int)]
    assert fu.campaign_max_wps(x, lab) == pytest.approx(6.0)          # infill later: no campaign drilled 12
    assert fu.wps(x) == pytest.approx(12.0)


def test_axial_mean_and_offsets():
    assert fu.axial_mean_deg(np.array([179.0, 1.0])) == pytest.approx(0.0, abs=1e-9) or fu.axial_mean_deg(np.array([179.0, 1.0])) == pytest.approx(180.0)
    assert fu.axial_mean_deg(np.array([88.0, 92.0])) == pytest.approx(90.0)
    assert fu.axial_diff_deg(np.array([179.0]), 1.0)[0] == pytest.approx(2.0)
    # a north-south section (bearing 0): offset = easting difference
    assert fu.offsets_ft(np.array([100.0]), np.array([999.0]), 0.0, 0.0, 0.0, 1.0)[0] == pytest.approx(100.0)
    # an east-west section (bearing 90): offset = northing difference (sign arbitrary)
    assert abs(fu.offsets_ft(np.array([999.0]), np.array([100.0]), 0.0, 0.0, 90.0, 1.0)[0]) == pytest.approx(100.0)


def test_excess_and_ratio():
    assert fu.excess_laterals(12, 5280.0, 8.0) == pytest.approx(4.0)
    assert fu.excess_laterals(6, 5280.0, 8.0) == 0.0
    assert np.isnan(fu.excess_laterals(6, float("nan"), 8.0))
    assert fu.independence_ratio(12.0, 6.0, 6.0) == pytest.approx(1.0)
    assert fu.independence_ratio(6.0, 6.0, 6.0) == pytest.approx(0.5)


def _pool(rows: dict[str, tuple[int, float, float, float]]):
    """bench -> (laterals, spacing ft, first offset ft, tvd ft); all inventory sticks."""
    code = np.concatenate([np.full(n, c) for c, (n, *_) in rows.items()])
    x = np.concatenate([row(n, s, x0) for n, s, x0, _ in rows.values()])
    z = np.concatenate([np.full(n, t) for n, _, _, t in rows.values()])
    return code, x, z, np.ones(len(code), bool)


def test_rule_drops_the_whole_row_of_the_weaker_bench():
    code, x, z, stick = _pool({"BS2_C": (6, 880.0, 0.0, 11000.0), "BS2_S": (6, 880.0, 440.0, 11180.0)})
    flags, unjudged, left = fu.screen_dsu(code, x, z, stick, lambda s: 8.0, {"BS2_C": 11, "BS2_S": 40})
    assert [f["bench"] for f in flags] == ["BS2_C"] and unjudged == 0
    assert flags[0]["wps"] == pytest.approx(12.0) and flags[0]["excess"] == pytest.approx(4.0)
    assert left is None                                                # one bench left in the window: never judged alone


def test_rule_leaves_benches_alone_within_cap_far_apart_or_without_precedent():
    code, x, z, stick = _pool({"BS2_C": (6, 880.0, 0.0, 11000.0), "BS2_S": (6, 880.0, 440.0, 11180.0)})
    assert fu.screen_dsu(code, x, z, stick, lambda s: 12.0, {})[0] == []                      # precedent covers it
    assert fu.screen_dsu(code, x, z + np.where(code == "BS2_S", 400.0, 0.0), stick, lambda s: 8.0, {})[0] == []   # 580 ft apart
    flags, unjudged, _ = fu.screen_dsu(code, x, z, stick, lambda s: None, {})
    assert flags == [] and unjudged >= 1
    one = _pool({"WCA_1": (12, 440.0, 0.0, 12700.0)})
    assert fu.screen_dsu(*one, lambda s: 6.0, {})[0] == []                                    # one bench: the generator's call


def test_rule_never_flags_producers_and_can_take_two_rows():
    code, x, z, stick = _pool({"BS3_S": (4, 1320.0, 0.0, 12528.0), "WCXY": (6, 880.0, 200.0, 12603.0), "WCA_1": (7, 750.0, 100.0, 12764.0)})
    stick = stick & (code != "WCA_1")                                  # WCA_1 is drilled
    flags, _, _ = fu.screen_dsu(code, x, z, stick, lambda s: 8.0, {"BS3_S": 30, "WCXY": 5, "WCA_1": 90})
    assert [f["bench"] for f in flags] == ["WCXY", "BS3_S"][: len(flags)] and "WCA_1" not in [f["bench"] for f in flags]


def test_second_highest():
    assert fu.second_highest([9.0, 14.0, 8.0, 7.0, 10.0, float("nan")]) == 10.0
    assert fu.second_highest([9.0, 14.0, 8.0, 7.0]) is None


# ---- flow_unit_2: substitute benches as one target (BARS2.md) ----


def test_substitute_pairs_are_the_criterion_applied_to_the_step1_table():
    import csv
    from pathlib import Path

    f = Path(__file__).resolve().parents[1] / "docs" / "box_sticks" / "flow-units-2026-12-08" / "pair_summary.csv"
    with f.open(encoding="utf-8") as fh:
        got = fu.substitute_pairs(r for r in csv.DictReader(fh) if r["dz_p50_ft"])
    assert got == {b: tuple(sorted(v + fu.SUBSTITUTE_HELD.get(b, ()))) for b, v in fu.SUBSTITUTES.items()}


def test_targets_chain_pairs_that_share_a_bench():
    t = fu.targets(fu.SUBSTITUTES["delaware"])
    assert t["BS3_S"] == t["WCXY"] == frozenset({"BS3_S", "WCXY"})
    assert t["WCB_1"] == t["WCC"] == frozenset({"WCB_1", "WCB_2", "WCC"})
    assert "WCA_1" not in t


def test_pooled_target_gives_up_the_row_nearest_the_other_target_and_names_the_alternate():
    code, x, z, stick = _pool({"BS3_S": (4, 1320.0, 0.0, 12528.0), "WCXY": (6, 880.0, 200.0, 12603.0), "WCA_1": (7, 750.0, 100.0, 12764.0)})
    t = fu.targets([("BS3_S", "WCXY")])
    weak = {"BS3_S": 34, "WCXY": 37, "WCA_1": 90}
    flags, _, _ = fu.screen_dsu(code, x, z, stick, lambda s: 12.0, weak, tol=2.0, target_of=t)
    assert flags[0]["bench"] == "WCXY" and flags[0]["alternate"] == "BS3_S" and flags[0]["drilled_nearby"] == 71
    # unpooled, the 34-vs-37 near tie takes BS3_S (flow_unit_1's behaviour)
    assert fu.screen_dsu(code, x, z, stick, lambda s: 12.0, weak, tol=2.0)[0][0]["bench"] == "BS3_S"


def test_pooled_pair_alone_in_the_window_gives_up_the_smaller_row():
    code, x, z, stick = _pool({"BS3_S": (4, 1320.0, 0.0, 12528.0), "WCXY": (6, 880.0, 200.0, 12603.0)})
    flags, _, _ = fu.screen_dsu(code, x, z, stick, lambda s: 6.0, {}, tol=2.0, target_of=fu.targets([("BS3_S", "WCXY")]))
    assert [f["bench"] for f in flags] == ["BS3_S"] and flags[0]["alternate"] == "WCXY" and flags[0]["alternate_clears"] is True


def test_rule_versions():
    assert fu.RULES["flow_unit_1"] == {"tol": fu.RULE_TOL_LATERALS, "rank": 2, "targets": False}
    assert fu.RULES["flow_unit_2"] == {"tol": 2.0, "rank": 1, "targets": True}


# ---- flow_unit_3: WCXY yields, alternates only inside the window (BARS3.md) ----


def test_flow_unit_3_wcxy_yields_to_wca_1_whatever_the_well_counts():
    r = fu.RULES["flow_unit_3"]
    code, x, z, stick = _pool({"BS3_S": (4, 1320.0, 0.0, 12528.0), "WCXY": (6, 880.0, 200.0, 12603.0), "WCA_1": (7, 750.0, 100.0, 12764.0)})
    weak = {"BS3_S": 34, "WCXY": 300, "WCA_1": 20}                     # WCA_1 is the weakest on wells: WCXY still goes
    flags, _, _ = fu.screen_dsu(code, x, z, stick, lambda s: 12.0, weak, tol=r["tol"], target_of=fu.targets(r["substitutes"]["delaware"]),
                                yields=r["yields"]["delaware"], alternates=r["alternates"]["delaware"])
    assert flags[0]["bench"] == "WCXY" and flags[0]["yields_to"] == "BS3_S+WCA_1" and flags[0]["alternate"] == "BS3_S"
    assert "WCA_1" not in [f["bench"] for f in flags[:1]]


def test_flow_unit_3_names_no_alternate_outside_the_window():
    r = fu.RULES["flow_unit_3"]
    # the window that is over is WCXY + WCA_1; BS3_S sits 400 ft above and is not in it
    code, x, z, stick = _pool({"BS3_S": (4, 1320.0, 0.0, 12200.0), "WCXY": (6, 880.0, 200.0, 12603.0), "WCA_1": (7, 750.0, 100.0, 12764.0)})
    flags, _, _ = fu.screen_dsu(code, x, z, stick, lambda s: 9.0, {}, tol=r["tol"], yields=r["yields"]["delaware"], alternates=r["alternates"]["delaware"])
    assert flags[0]["bench"] == "WCXY" and flags[0]["alternate"] == "" and flags[0]["yields_to"] == "WCA_1"


def test_flow_unit_3_no_longer_pools_bs3_s_with_wcxy():
    t = fu.targets(fu.RULES["flow_unit_3"]["substitutes"]["delaware"])
    assert "BS3_S" not in t and "WCXY" not in t and t["WCB_2"] == frozenset({"WCB_1", "WCB_2", "WCC"})
    assert fu.RULES["flow_unit_3"]["precedent_ft"] == 350.0
