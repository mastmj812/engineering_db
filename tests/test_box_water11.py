"""BOX step 11 water — pure pieces (labels as of a date, the amended NM rule, fallback choice, ratio water)."""

import datetime as dt

import numpy as np
import pandas as pd

from box import tc_curve as tc
from box import water11 as w


def test_sql41_label_order():
    assert w.sql41_label(5, 1.0, 0.5) == "insufficient"
    assert w.sql41_label(12, 0.95, 0.0) == "measured"  # operator share first
    assert w.sql41_label(12, 0.0, 0.01) == "calculated"
    assert w.sql41_label(12, 0.0, 0.2) == "measured"
    assert w.sql41_label(12, 0.0, 0.1) == "indeterminate"
    assert w.sql41_label(12, 0.5, 0.01) == "indeterminate"  # not public enough to call calculated


def test_amended_nm_rule_and_vdr():
    # NM: anything but insufficient is measured (amendment 2026-10-19); TX keeps sql/41
    assert w.water_label("30", 12, 0.0, 0.03) == "measured"
    assert w.water_label("30", 12, 0.0, 0.10) == "measured"
    assert w.water_label("30", 4, 0.0, 0.40) == "insufficient"
    assert w.water_label("42", 12, 0.0, 0.03) == "calculated"
    assert w.water_label("42", 12, 0.0, 0.10) == "indeterminate"
    assert w.water_label("42", 12, 0.0, 0.03, vdr_months=6) == "measured"
    assert w.water_label("42", 12, 0.0, 0.03, vdr_months=5) == "calculated"


def test_labels_asof_reads_only_through_asof():
    d0 = dt.date(2020, 1, 1)
    rows = []
    for i in range(12):
        d = dt.date(2020 + (i // 12), 1 + i % 12, 1)
        rows.append({"api10": "A", "prod_date": d, "oil": 1000.0, "water": 2000.0 if i < 6 else 2000.0 * (1 + 0.5 * (i % 2)), "prop": False})
    r = pd.DataFrame(rows)
    wells = pd.DataFrame({"api10": ["A", "B"], "state_code": ["42", "42"]})
    early = w.labels_asof(wells, r, dt.date(2020, 6, 1))
    late = w.labels_asof(wells, r, None)
    assert early["A"] == "calculated"  # six flat months as of June
    assert late["A"] == "measured"  # the later variance is not visible at the June cutoff
    assert early["B"] == "insufficient"
    assert d0 < dt.date(2020, 6, 1)


def test_choose_fallback():
    m = w.choose(([1, 2, 3, 4], 50.0, 4), lambda: ([9] * 12, 5.0, 12))
    assert m["source"] == "measured" and m["thin"]
    f = w.choose(([1, 2], 50.0, 2), lambda: (list(range(12)), 5.0, 12))
    assert f["source"] == "calculated_fallback" and not f["thin"] and f["n_measured_at_cap"] == 2


def test_ratio_water_scales_with_lateral():
    oil = np.array([10_000.0, 8_000.0, 6_000.0])
    r = {"alpha": np.log(2.0), "beta": 0.0}
    np.testing.assert_allclose(w.ratio_water(oil, 10_000.0, r), 2 * oil)
    # with beta the ratio reads cumulative oil PER 1,000 ft: a longer lateral with the same per-ft oil gives the same WOR path
    r2 = {"alpha": 0.0, "beta": 1e-4}
    a = w.ratio_water(oil, 10_000.0, r2) / oil
    b = w.ratio_water(oil * 2, 20_000.0, r2) / (oil * 2)
    np.testing.assert_allclose(a, b)
    np.testing.assert_allclose(a, tc.ratio_monthly_volumes(oil / 10.0, 0.0, 1e-4) / (oil / 10.0))


def test_group_of():
    assert w.group_of("WCA", "WCXY") == "WCXY_WCA1"
    assert w.group_of("WCA", "WCA_2") == "WCA"
    assert w.group_of("BS3_S", "BS3_S") == "BS3_S"


def test_water12a_tier_rule():
    import pandas as pd

    from box import water12a as wa

    tun = pd.DataFrame({"group": ["G"] * 3, "method": ["ratio"] * 3, "horizon": [12, 24, 36], "verdict": ["PASS", "PASS", "not judged"]})
    hold = pd.DataFrame({"group": ["G"] * 3, "horizon": [12, 24, 36], "consistency": ["INSIDE", "INSIDE", "not judged"]})
    assert wa.tier("G", True, tun, hold)["water_tier"] == "validated"
    assert wa.tier("G", False, tun, hold)["water_tier"] == "provisional"  # never above its oil
    assert wa.tier("G", True, tun, hold.assign(consistency=["INSIDE", "OUTSIDE", "not judged"]))["water_tier"] == "provisional"
    assert wa.tier("G", True, tun, hold.assign(consistency="not judged"))["water_tier"] == "provisional"  # needs one judged cell
    assert wa.tier("G", True, tun.assign(verdict=["PASS", "FAIL", "PASS"]), hold)["water_tier"] == "provisional"
    assert wa.tier("G", True, tun, None)["water_tier"] == "provisional"


def test_water12a_identity():
    import pandas as pd

    from box import water12a as wa

    a = pd.DataFrame({"group": ["G", "G"], "horizon": [12, 24], "method": ["ratio"] * 2, "pkg_n_packages": [40, 35], "pkg_bias": [0.01, 0.02],
                      "pkg_band": [1.0, 1.1], "bench_bias": [0.0, 0.0], "bench_band": [0.9, 0.9]})
    assert wa.identity(a, a)["identical"].all()
    assert not wa.identity(a, a.assign(pkg_bias=[0.01, 0.0201]))["identical"].all()


def test_water_production_tier_and_row():
    from box import water_production as wp

    assert wp.water_tier("WCA", "covered") == "validated"
    assert wp.water_tier("BS2_S", "covered") == "validated"
    assert wp.water_tier("WCA", "covered_provisional") == "provisional"  # never above the location's coverage
    assert wp.water_tier("WCC", "covered") == "provisional"
    oil = np.full(600, 1000.0)
    m = wp.water_months(oil, 10_000.0, {"alpha": np.log(1.5), "beta": 0.0})
    r = wp.stream_row(m, 10_000.0, 10.0)
    assert r["eur"] == r["eur_raw"] == float(np.sum(m)) and r["eur_haircut"] == 1.0
    np.testing.assert_allclose(r["cum12"], 1.5 * 12_000.0)
    np.testing.assert_allclose(r["eur_per_kft"], r["eur"] / 10.0)
    try:
        wp.water_months(oil[:48], 10_000.0, {"alpha": 0.0, "beta": 0.0})
        raise AssertionError("48 months accepted")
    except ValueError:
        pass
    sel = {"source": "calculated_fallback", "thin": True, "radius_mi": 30.0, "api10s": ["1"] * 4, "n_eligible": 4, "nm_share": float("nan")}
    assert len(wp.flags(sel)) == 3 and wp.params({"alpha": 0.1, "beta": 0.0}, sel)["nm_share"] is None


def test_sql41_label_gas_tied_v2():
    # sql/41 v2: public water that is a fixed multiple of gas is calculated, tested after the oil test and before the variance test
    assert w.sql41_label(12, 0.0, 0.40, n_wgr=12, wgr_cv=0.0005) == "calculated"  # the WOR moves with the GOR; the water / gas does not
    assert w.sql41_label(12, 0.0, 0.40, n_wgr=5, wgr_cv=0.0005) == "measured"  # too few gas months to say
    assert w.sql41_label(12, 0.0, 0.40, n_wgr=12, wgr_cv=0.01) == "measured"  # at the cut is not below it
    assert w.sql41_label(12, 0.0, 0.10, n_wgr=12, wgr_cv=0.0005) == "calculated"  # indeterminate before v2
    assert w.sql41_label(12, 0.95, 0.40, n_wgr=12, wgr_cv=0.0005) == "measured"  # operator-share water stays measured
    assert w.sql41_label(12, 0.5, 0.40, n_wgr=12, wgr_cv=0.0005) == "measured"  # not public enough to call calculated
    assert w.sql41_label(5, 0.0, 0.40, n_wgr=12, wgr_cv=0.0005) == "insufficient"  # the months test comes first
    assert w.sql41_label(12, 0.0, 0.40) == "measured"  # no gas statistics = the rule before v2


def test_water_label_gas_tied_beats_seller_water_in_texas():
    tied = {"n_wgr": 12, "wgr_cv": 0.0005}
    assert w.water_label("42", 12, 0.0, 0.40, **tied) == "calculated"
    assert w.water_label("42", 12, 0.0, 0.40, vdr_months=12, **tied) == "calculated"  # the fit reads warehouse water, not the seller's
    assert w.water_label("42", 12, 0.0, 0.40, vdr_months=12) == "measured"
    assert w.water_label("42", 12, 0.0, 0.03, vdr_months=12) == "measured"  # tied to oil + seller water: unchanged by v2
    assert w.water_label("30", 12, 0.0, 0.40, **tied) == "measured"  # New Mexico: measured unless insufficient (reported by the build)
    assert w.water_label("30", 12, 0.0, 0.40, vdr_months=12, **tied) == "measured"


def _gas_rows():
    rows = []
    for i in range(12):
        d = dt.date(2021, 1 + i, 1)
        gas = 20_000.0 + 3_000.0 * i
        # T: water = 0.970 x gas, oil falling faster than gas, so the water / oil ratio moves every month
        rows.append({"api10": "T", "prod_date": d, "oil": 9_000.0 / (1 + 0.3 * i), "water": 0.970 * gas, "prop": False, "gas": gas})
        # M: measured-looking water against both streams
        rows.append({"api10": "M", "prod_date": d, "oil": 9_000.0 / (1 + 0.3 * i), "water": 5_000.0 * (1 + 0.4 * (i % 3)), "prop": False, "gas": gas})
    # G: gas months only (no oil): gas-tied water, but no water / oil months
    rows += [{"api10": "G", "prod_date": dt.date(2021, 1 + i, 1), "oil": 0.0, "water": 2.0 * (1_000.0 + 50 * i), "prop": False, "gas": 1_000.0 + 50 * i}
             for i in range(8)]
    # L: gas below 500 mcf never counts
    rows += [{"api10": "L", "prod_date": dt.date(2021, 1 + i, 1), "oil": 500.0 + 40 * (i % 4) * i, "water": 0.5 * 400.0, "prop": False, "gas": 400.0}
             for i in range(8)]
    return pd.DataFrame(rows)


def test_wor_stats_gas_statistics():
    s = w.wor_stats(_gas_rows(), None).set_index("api10")
    assert s.loc["T", "n_wor_months"] == 12 and s.loc["T", "n_wgr_months"] == 12
    assert s.loc["T", "wgr_cv"] < 1e-9 and abs(s.loc["T", "wgr_mean"] - 0.970) < 1e-12 and s.loc["T", "wor_cv"] > 0.15
    assert s.loc["M", "wgr_cv"] > 0.01
    assert s.loc["G", "n_wor_months"] == 0 and s.loc["G", "n_wgr_months"] == 8  # oil = 0 rows count for gas only
    assert s.loc["L", "n_wgr_months"] == 0 and s.loc["L", "n_wor_months"] == 8
    old = w.wor_stats(_gas_rows().drop(columns="gas"), None).set_index("api10")  # rows without gas: no gas statistics
    assert (old["n_wgr_months"] == 0).all() and "G" not in old.index
    np.testing.assert_allclose(old.loc[["T", "M", "L"], "wor_cv"], s.loc[["T", "M", "L"], "wor_cv"])


def test_labels_asof_gas_tied():
    r = _gas_rows()
    wells = pd.DataFrame({"api10": ["T", "M", "G", "L", "N"], "state_code": ["42", "42", "42", "42", "30"]})
    lab = w.labels_asof(wells, r, None, {"T": 12})
    assert lab["T"] == "calculated" and lab["M"] == "measured" and lab["G"] == "insufficient" and lab["N"] == "insufficient"
    assert w.labels_asof(wells, r, dt.date(2021, 5, 1), {"T": 12})["T"] == "measured"  # five gas months as of May: too few to call it tied, so seller water still counts
    assert w.labels_asof(wells, r.drop(columns="gas"), None)["T"] == "measured"  # the rule before v2, which is the defect
    gt = w.gas_tied_asof(wells, r, None)
    assert list(gt["api10"]) == ["T"] and set(gt["state_code"]) == {"42"}  # G has no water / oil months, so no public share to test (insufficient anyway)


def test_python_rule_matches_sql41():
    from pathlib import Path

    sql = " ".join((Path(__file__).resolve().parent.parent / "sql" / "41_water_data_quality.sql").read_text(encoding="utf-8").split())
    assert f"gas_per_month_mcf >= {w.GAS_MIN_MCF:.0f}" in sql
    assert f"s.n_wgr_months >= {w.GAS_MIN_MONTHS}" in sql and f"< {w.GAS_CV_MAX}" in sql
    for f in ("scripts/box_water11.py", "dealintake/water.py"):  # both row queries feed the gas months, with the same floor
        q = " ".join((Path(__file__).resolve().parent.parent / f).read_text(encoding="utf-8").split())
        assert "(oil_per_month_bbl > 0 OR gas_per_month_mcf >= 500)" in q and "months_on_production BETWEEN 1 AND 24 AND water_per_month_bbl > 0" in q


def _cap_rows():
    rows = []
    for i in range(12):
        d = dt.date(2021, 1 + i, 1)
        rows.append({"api10": "OK", "prod_date": d, "oil": 10_000.0, "water": 30_000.0 * (1 + 0.3 * (i % 2)), "prop": False, "gas": 20_000.0})
        # HOT: a normal well's water and very little oil; one oil-free month does not count toward the ratio
        rows.append({"api10": "HOT", "prod_date": d, "oil": 0.0 if i == 0 else 1_000.0, "water": 40_000.0, "prop": False, "gas": 5_000.0})
        rows.append({"api10": "EDGE", "prod_date": d, "oil": 1_000.0, "water": 15_000.0, "prop": True, "gas": 0.0})
    return pd.DataFrame(rows)


def test_over_cap_asof():
    r = _cap_rows()
    wells = pd.DataFrame({"api10": ["OK", "HOT", "EDGE", "NONE"], "state_code": ["42", "30", "42", "42"]})
    st = w.wor_stats(r, None).set_index("api10")
    assert abs(st.loc["HOT", "wor_total"] - 40.0) < 1e-12 and st.loc["HOT", "n_wor_months"] == 11
    assert abs(st.loc["OK", "wor_total"] - 3.45) < 1e-12
    oc = w.over_cap_asof(wells, r, None)
    assert list(oc["api10"]) == ["HOT"] and oc["state_code"].iloc[0] == "30"  # any state, any label; exactly at the cap stays
    assert w.labels_asof(wells, r, None)["HOT"] == "measured"  # the label does not change: the cap is a pool rule
    assert sorted(w.over_cap_asof(wells, r, None, cap=10.0)["api10"]) == ["EDGE", "HOT"]
    assert w.WOR_CAP == 15.0


def test_pool_asof_exclude():
    from scripts import box_water11 as bw

    wells = pd.DataFrame({"api10": ["A", "B", "C"], "x": [0.0, 1.0, 2.0], "y": [0.0, 0.0, 0.0], "first_month": [dt.date(2020, 1, 1)] * 3,
                          "first_production_date": [dt.date(2020, 1, 15)] * 3, "lateral": [10_000.0] * 3, "spacing": [880.0] * 3, "state_code": ["42"] * 3})
    labels = pd.Series({"A": "measured", "B": "measured", "C": "calculated"})
    pm, pa, pf = bw.pool_asof(wells, labels, dt.date(2021, 1, 1), None)
    assert list(pm["api10"]) == ["A", "B"] and list(pa["api10"]) == ["A", "B", "C"]
    pm, pa, pf = bw.pool_asof(wells, labels, dt.date(2021, 1, 1), None, exclude=["B", "C"])
    assert list(pm["api10"]) == ["A"] and list(pa["api10"]) == ["A"] and list(pf["api10"]) == ["A"]  # out of the fallback pool too
