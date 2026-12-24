"""BOX refresh 2026-12 (box/refresh26, scripts/box_refresh26): the calibration, the four terms, the method blocks. DB-free."""

import numpy as np
import pandas as pd
import pytest

from box import record23 as rc
from box import refresh26 as r26
from box import step21 as st21
from scripts import box_pud_run as pud
from scripts import box_refresh26 as br

DELAWARE = ["AVA_0", "AVA_1", "AVA_2", "BS1_S", "BS2_C", "BS2_S", "BS3_C", "BS3_S", "WCXY", "WCA_1", "WCA_2", "WCB_1", "WCB_2", "WCC"]
MIDLAND = ["MS", "JM", "LSSH", "DEAN", "WCA_1", "WCB_1", "WCB_2", "WCC", "WCD"]


def test_the_table_is_the_approved_one_and_covers_every_bench():
    c = r26.calibration()
    assert {(b, x) for b, x, _ in c} == {("delaware", x) for x in DELAWARE} | {("midland", x) for x in MIDLAND}
    raw = pd.read_csv(r26.ROOT / r26.CAL_FILE).set_index(["basin", "bench", "stream"])
    for (b, x, s), v in c.items():
        assert v["factor"] == pytest.approx(raw.at[(b, x, s), "C" if s == "oil" else "C24"], rel=1e-12)   # oil through 36 months, gas held at 24
    assert c[("delaware", "BS1_S", "gas")]["factor"] != raw.at[("delaware", "BS1_S", "gas"), "C"]
    assert max(v["factor"] for v in c.values()) > 1.0                               # no cap


def test_a_changed_table_is_refused(monkeypatch):
    monkeypatch.setattr(r26, "CAL_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="not the one approved"):
        r26.calibration()


def test_a_bench_without_a_factor_is_refused_not_defaulted():
    with pytest.raises(ValueError, match="no oil calibration for delaware WDFD"):
        r26.factor(r26.calibration(), "delaware", "WDFD", "oil")


def test_gas_proximity_is_half_the_oil_exponent_in_the_delaware_and_none_in_the_midland():
    assert r26.proximity("delaware", 0.81) == {"oil": 0.81, "gas": pytest.approx(0.9)}
    assert r26.proximity("midland", 0.81) == {"oil": 0.81, "gas": 1.0}
    with pytest.raises(ValueError):
        r26.proximity("delaware", 1.05)                                              # the D150 level is not a proximity term any more


def test_the_calibration_is_one_flat_factor_so_the_cumulative_factor_is_held():
    raw = np.linspace(900.0, 5.0, 600)
    m = r26.apply(raw, 0.9, 0.95)
    assert np.allclose(np.cumsum(m) / np.cumsum(raw), 0.855) and np.allclose(m / raw, 0.855)


def test_the_four_terms_multiply_to_the_eur():
    t = r26.terms(eur_raw=600_000.0, lateral_mult=9.2, lateral_ft=10_000.0, prox=0.93, cal=0.97)
    assert t["eur"] == pytest.approx(600_000.0 * 0.93 * 0.97)
    assert t["cohort_per_kft"] * t["lateral"] * t["proximity"] * t["calibration"] == pytest.approx(t["eur"])
    assert t["translation"] == pytest.approx(0.92)


def test_the_calibration_sits_in_its_own_block():
    m, c = r26.method_block("midland"), r26.calibration_block("midland")
    assert "factors" not in m and "calibration" not in m and m["haircut"] == "none"
    assert set(c["factors"]) == set(MIDLAND) and c["factors"]["WCA_1"]["oil"]["factor"] == pytest.approx(0.97853, abs=1e-5)
    assert c["table_sha256"] == r26.CAL_SHA256 and len(c["replaces"]) == 4
    assert m["proximity"]["curve"]["level"] == 1.0 and m["proximity"]["curve"]["level_d150_not_applied"] == pytest.approx(1.0674, abs=1e-4)
    assert r26.method_block("delaware")["proximity"]["gas_exponent"] == 0.5
    assert m["base"]["analog_lists"] == "docs/box/pool-live-midland-2026-12-19" and st21.POOL_DIR.as_posix() == "docs/box/pool-midland-2026-10-31"


def test_departures_from_the_2028_test_are_exactly_these():
    """The record of step 23 still matches the frozen 21d method; a record built by this refresh departs on the level, the WCA_1
    haircut, the tiers and the streams shipped, and on nothing else (same base definition, same D150 curve geometry)."""
    assert rc.check_method(rc.method_block()) == []
    fields = sorted({x.split(":")[0] for x in r26.diff_vs_21d()})
    assert fields == sorted(["proximity.curve.level", "haircut groups", "haircut.MID_WCA_1.stream", "streams_shipped",
                             *[f"tier.{g}" for g in st21.GROUPS], *[x.split(":")[0] for x in r26.diff_vs_21d() if x.startswith("haircut.MID_WCA_1 horizons")]])
    assert not any(x.startswith(("base.", "proximity.digest", "proximity.frozen_sha", "proximity.curve.f_min", "proximity.curve.d50_ft", "extent.", "basin"))
                   for x in r26.diff_vs_21d())


def test_pilot_ids_file(tmp_path):
    f = tmp_path / "ids.txt"
    f.write_text("10000005\n10000009\n", encoding="utf-8")
    assert pud.only_ids(f) == {10000005, 10000009} and pud.only_ids(None) is None


def _sticks():
    return pd.DataFrame({"stick_id": [1, 2, 3], "pad_id": [7, 7, 7], "formation_blueox": ["JM", "JM", "LSSH"], "forecast": [True, False, True],
                         "lateral_ft": [10_000.0, 10_000.0, 8_000.0], "oil_eur": [450_000.0, np.nan, 320_000.0]})


def test_only_sticks_with_a_forecast_take_part_in_the_density_step():
    lat = pd.DataFrame({"kind": ["stick", "stick", "stick", "well", "stick"], "id": ["1", "2", "3", "4212300001", "9"], "pad_id": [7, 7, 7, 7, 8],
                        "in_section": True, "z_ft": [8900.0, 8900.0, 9100.0, 9100.0, 9000.0]})
    z, row = br.dsu_inputs(lat, _sticks())
    assert list(z["id"]) == ["1", "3", "4212300001"]                                # the refused stick and a stick outside the forecast file are out
    assert row.at[(7, "JM"), "eur_ft"] == pytest.approx(45.0) and row.at[(7, "LSSH"), "eur_ft"] == pytest.approx(40.0)
    assert len(br.dsu_inputs(lat, _sticks(), pads={8})[0]) == 0


def test_bench_terms_multiply_to_the_eur_per_ft():
    d = pd.DataFrame({"formation_blueox": ["JM", "JM"], "lateral_ft": [10_000.0, 7_500.0], "oil_eur_raw": [500_000.0, 400_000.0], "oil_lateral": [9.0, 7.5],
                      "oil_proximity": [0.9, 1.0], "oil_calibration": [0.965, 0.965]})
    d["oil_eur"] = d["oil_eur_raw"] * d["oil_proximity"] * d["oil_calibration"]
    t = br.bench_terms(d, "oil").loc["JM"]
    assert t["cohort_per_ft"] * t["translation"] * t["proximity"] * t["calibration"] == pytest.approx(t["per_ft"])
    assert t["per_ft"] == pytest.approx(d["oil_eur"].sum() / 17_500.0) and t["calibration"] == pytest.approx(0.965)
