"""deal-intake screen water on measured-water analogs (dealintake/water.py; BOX D107 / D110, Option A) — pure pieces."""

import datetime as dt
from pathlib import Path

import pandas as pd
import yaml
from shapely.geometry import Point

from box import water11 as w
from box.dev_factor_report import _xy
from dealintake import config as di_config
from dealintake import handoff, water

ROOT = Path(__file__).resolve().parents[1]


def test_tier_is_bench_and_basin():
    v = ["WCA_1", "WCA_2", "BS2_S"]
    assert water.tier("WCA_1", "delaware", v) == "validated"
    assert water.tier("BS2_S", "Delaware", v) == "validated"
    assert water.tier("WCB_1", "delaware", v) == "provisional"
    assert water.tier("WCA_1", "midland", v) == "provisional"  # BOX never tested Midland
    assert water.tier("WCA_1", None, v) == "provisional"


def test_flags_name_fallback_thin_and_reach():
    assert "calculated" in water.flags({"source": "calculated_fallback"})[0]
    assert "Arps" in water.flags({"source": "none"})[0]
    f = water.flags({"source": "measured", "thin": True, "api10s": ["1"] * 4, "radius_mi": 40.0})
    assert len(f) == 2 and "40 mi" in f[1]
    assert water.flags({"source": "measured", "thin": False, "api10s": ["1"] * 12, "radius_mi": 7.5}) == []


def test_summary_keeps_the_ratio_fields():
    s = water.summary({"mode": "ratio", "alpha": 1.0, "beta": 0.0, "eur_per_unit": 1.0, "smoothed_rate": [1.0],
                       "ratio_cohort": {"n_wells": 8, "n_requested": 10}})
    assert s["ratio_cohort"] == {"n_wells": 8, "n_requested": 10} and "smoothed_rate" not in s
    assert water.summary(None) is None


def test_handoff_saves_ratio_water_only_when_switched_on():
    G = {"water_cohort": {"api10s": ["4230100001", "4230100002", "4230100003"], "tier": "validated", "source": "measured",
                          "radius_mi": 5.0, "thin": True, "nm_share": 0.0, "n_eligible": 3, "method": "m"},
         "tc_preview_water_ratio": {"eur_per_unit": 1.0}}
    assert handoff.water_save({"water_save_ratio": False}, G) is None  # config v12 default: off until ledger §14
    w = handoff.water_save({"water_save_ratio": True}, G)
    assert w["api10s"] == G["water_cohort"]["api10s"] and w["record"]["tier"] == "validated" and w["record"]["n_wells"] == 3
    assert handoff.water_save({"water_save_ratio": True}, {**G, "tc_preview_water_ratio": None}) is None  # preview failed


def _pool(over: set[int], label: str = "measured") -> pd.DataFrame:
    """14 same-bench wells within ~2 mi of (-103.5, 31.5); the wells in `over` are above the water / oil cap."""
    n = 14
    lon = [-103.5 + 0.004 * (i - n / 2) for i in range(n)]
    x, y = _xy(lon, [31.5] * n)
    return pd.DataFrame({"api10": [f"42301{i:05d}" for i in range(n)], "state_code": "42", "first_production_date": dt.date(2020, 1, 1),
                         "x": x, "y": y, "lateral": 10000.0, "spacing": 880.0, "months": 48, "label": label,
                         "over_cap": [i in over for i in range(n)]})


def _cohort(pf: pd.DataFrame, cap: float | None = 15.0) -> dict:
    return water.cohort_from_pool(pf, di_config.load(), Point(-103.5, 31.5), "WCA_1", "delaware", 10000.0, 880.0, ["WCA_1"], cap)


def test_wells_over_the_water_oil_cap_are_left_out_of_the_measured_cohort():
    base = _cohort(_pool(set()))
    assert base["source"] == "measured" and base["pool_over_cap"] == 0 and len(base["api10s"]) >= 10
    assert not any("total water / total oil" in f for f in water.flags(base))
    hot = {"4230100003", "4230100007"}
    assert hot <= set(base["api10s"])  # without the cap they are analogs
    wc = _cohort(_pool({3, 7}))
    assert wc["source"] == "measured" and not hot & set(wc["api10s"]) and len(wc["api10s"]) >= 10
    assert wc["pool_wells"] == 14 and wc["pool_over_cap"] == 2 and wc["pool_over_cap_measured"] == 2 and wc["wor_cap"] == 15.0
    assert wc["pool_measured"] == 12  # the measured wells that can be analogs
    assert wc["cap_removed"] == sorted(hot)
    f = water.flags(wc)
    assert "2 well(s) the selection would have used" in f[0] and "above 15 total water / total oil" in f[0]
    far = _pool({3, 7})
    far.loc[[3, 7], "x"] += 60 * 1609.344  # over the cap but 60 mi away: never an analog, so counted and not flagged
    wf = _cohort(far)
    assert wf["pool_over_cap"] == 2 and wf["cap_removed"] == [] and water.flags(wf) == []


def test_the_cap_also_holds_in_the_calculated_fallback():
    wc = _cohort(_pool({3, 7}, label="calculated"))
    assert wc["source"] == "calculated_fallback" and wc["api10s"] and not {"4230100003", "4230100007"} & set(wc["api10s"])
    assert wc["pool_over_cap"] == 2 and wc["pool_over_cap_measured"] == 0 and len(wc["cap_removed"]) == 2


def test_a_pool_wholly_over_the_cap_gives_no_water_cohort():
    wc = _cohort(_pool(set(range(14))))
    assert wc["source"] == "none" and wc["api10s"] == [] and wc["pool_wells"] == 14 and wc["pool_over_cap"] == 14
    assert len(wc["cap_removed"]) >= 10
    f = water.flags(wc)
    assert len(f) == 2 and "Arps" in f[1]


def test_the_screens_cap_is_the_box_cap():
    cfg = yaml.safe_load((ROOT / ".claude" / "skills" / "deal-intake" / "config" / "thresholds.yaml").read_text(encoding="utf-8"))
    assert cfg["config_version"] >= 22 and float(cfg["water"]["wor_cap"]) == w.WOR_CAP == 15.0
