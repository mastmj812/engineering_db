import numpy as np
import pandas as pd
import pytest

from box import precedent_v2 as p2
from box import prox_cont as pc


def _row(**k):
    return pd.Series({"x": 0.0, "y": 0.0, "ll": 10000.0, "dz": 400.0, "side": "below", "fills": 1, "own": False, "share": 0.9, "F": 0.8, **k})


def _wells(rows):
    base = {"api10": "a", "x": 0.0, "y": 0.0, "ll": 10000.0, "dz": 400.0, "side": "below", "fills": 1, "own": False, "share": 0.9, "F": 0.8, "months": 24}
    return pd.DataFrame([{**base, "api10": str(i), **r} for i, r in enumerate(rows)])


def test_matches_each_condition():
    e = _wells([{}, {"dz": 501.0}, {"side": "above", "dz": -400.0}, {"ll": 14100.0}, {"x": 17000.0}, {"months": 5}, {"dz": 310.0, "x": 5000.0}])
    assert list(p2.matches(_row(), e).api10) == ["0", "6"]


def test_matches_caps_at_the_nearest_twenty():
    e = _wells([{"x": 100.0 * i} for i in range(30)])
    assert list(p2.matches(_row(), e).x) == [100.0 * i for i in range(20)]


def test_corrections_never_raise():
    r = _row(fills=2, own=True, F=0.6)
    e = _wells([{"fills": 1, "F": 0.8}, {"fills": 3, "own": True, "F": 0.5}, {"fills": 2, "own": False, "F": 0.5}])
    assert np.allclose(p2.corrections(r, e), [0.75, 1.0, 1.0])
    assert list(p2.less_crowded(r, e)) == [True, False, True]


def test_pads_chain_by_operator_time_and_distance():
    op = np.array(["A", "A", "B", "A"])
    assert p2.pads(op, np.array([0, 100, 100, 900]), np.array([0.0, 500, 500, 0]), np.zeros(4)) == 3


def test_strong():
    v = np.array([10, 10.5, 9.5, 11, 9])
    assert p2.is_strong(v, np.ones(5, bool), 2)
    assert not p2.is_strong(v, np.ones(5, bool), 1) and not p2.is_strong(v[:4], np.ones(4, bool), 2)
    assert not p2.is_strong(v, np.array([1, 1, 0, 0, 0], bool), 2) and not p2.is_strong(np.array([5, 6, 10, 16, 17]), np.ones(5, bool), 2)


def test_decide():
    assert np.isnan(p2.decide(50, 60, 100, 2, False)[0])
    assert p2.decide(43, 78, 100, 5, True) == (43, "far apart: lower view")       # card 6
    assert p2.decide(70, 80, 100, 8, True) == (70, "precedent alone")
    assert p2.decide(70, 80, 100, 5, False)[0] == pytest.approx(75)


def test_gamma_zero_is_the_haircut_of_today_and_fit_recovers_a_share_effect():
    rng = np.random.default_rng(0)
    n = 1500
    par = pd.DataFrame({"child": [str(i) for i in range(n)], "dh_ft": rng.uniform(0, 1200, n), "dz_ft": 400.0, "side": "below", "axis_side": "below", "overlap": rng.uniform(0.3, 1, n)})
    ids = [str(i) for i in range(n + 500)]
    P, s = p2.pad_share(par, ids)
    m = pc.Model(pc.Curve(0.6, 700.0, 3.0), 1.0, 1.0, level=1.05)
    assert np.allclose(p2.f_rule(P, s, m, "R2", 0.0), pc.rule_vector(pc.f_matrix(P, m), P, "R2"))
    y = np.log(1.05) + np.log(p2.f_rule(P, s, m, "R2", 1.5)) + rng.normal(0, 0.02, len(ids))
    _, g, rms = p2.fit(P, s, y, "R2", True)
    assert g == pytest.approx(1.5, abs=0.15) and rms < 0.021


def _scored(v2=1.0, today=1.3, hair=1.0, n=120):
    rng = np.random.default_rng(3)
    noise = np.exp(rng.normal(0, 0.1, 4 * n))
    d = pd.DataFrame({"basin": np.repeat(["delaware", "midland"], 2 * n), "set": np.tile(np.repeat(["test", "confirm"], n), 2), "x": rng.uniform(0, 1e5, 4 * n), "y": rng.uniform(0, 1e5, 4 * n),
                      "fills": rng.integers(1, 3, 4 * n), "own": rng.random(4 * n) < 0.3, "share": rng.uniform(0.3, 1, 4 * n)})
    return d.assign(r_v2=v2 * noise, r_today=today * noise, r_haircut=hair * noise)


def test_judge_passes_a_better_rule_and_fails_a_worse_one():
    assert all(v["ok"] for v in p2.judge(_scored()).values())
    bad = p2.judge(_scored(v2=1.4, today=1.0, hair=1.3))
    assert not any(bad[k]["ok"] for k in ("P1", "P2", "P3", "P4", "P5", "H1", "H2", "H3"))


def test_judge_ignores_refused_wells_in_the_precedent_marks():
    d = _scored()
    d.loc[::2, "r_v2"] = np.nan
    assert p2.judge(d)["P4"]["n"] == int((d.r_v2.notna() & (d.basin == "midland") & p2.boxed(d)).sum())


def test_stats():
    s = p2.stats(pd.Series([0.8, 1.0, 1.3]))
    assert s["bias"] == 0 and s["bullish"] == pytest.approx(1 / 3)


def _gate(refused, kept, n=200):
    rng = np.random.default_rng(5)
    k = np.arange(2 * n) % 2 == 0
    r = np.where(rng.random(2 * n) < np.where(k, kept, refused), 1.5, 0.98)
    return pd.DataFrame({"basin": "delaware", "code": np.repeat(["WCB_1", "WCB_2"], n), "x": rng.uniform(0, 2e5, 2 * n), "y": rng.uniform(0, 2e5, 2 * n), "r_today": r, "kept": k})


def test_judge_a():
    assert all(v["ok"] for v in p2.judge_a(_gate(0.40, 0.12)).values())
    bad = p2.judge_a(_gate(0.12, 0.20))
    assert not bad["A1"]["ok"] and not bad["A3"]["ok"]


def test_within_bench_ignores_a_gap_that_is_only_between_benches():
    d = pd.DataFrame({"code": ["A"] * 20 + ["B"] * 20, "kept": ([True] * 18 + [False] * 2) + ([True] * 2 + [False] * 18), "r_today": [1.0] * 20 + [1.5] * 20})
    assert p2.within_bench(d) == 0


def test_judge_b_needs_the_new_wells_to_agree():
    d = _scored(v2=1.0, today=1.4)
    m = d[d.basin == "midland"]
    assert all(v["ok"] for v in p2.judge_b(m.iloc[:42], m.iloc[42:]).values())
    worse = m.iloc[:42].assign(r_v2=1.6)
    r = p2.judge_b(worse, m.iloc[42:])
    assert not r["B1"]["ok"] and not r["B2"]["ok"] and not r["B3"]["ok"]


def test_judge_c():
    d = _scored(hair=1.02, today=1.10).assign(code="JM")
    assert all(v["ok"] for v in p2.judge_c(d).values())
    assert not any(v["ok"] for v in p2.judge_c(_scored(hair=1.3, today=1.1).assign(code="JM")).values())
