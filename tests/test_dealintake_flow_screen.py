"""The BOX flow-unit screen at gate 2 (config v20, `flow_screen:`). DB-free."""
from __future__ import annotations

import inspect
from pathlib import Path

import yaml

from dealintake import flow_screen as fs
from dealintake import warehouse as wh

ROOT = Path(__file__).resolve().parent.parent
REASON = "WCXY row flagged (6 sticks): the BS3_S + WCA_1 + WCXY window plans 17 laterals = 13.6 per section; the most drilled nearby is 9.7 (3.7 laterals over)."


def _stick(i, bench, relation="inside", choice=None, alt=None, over=None):
    return {"stick_id": i, "formation_blueox": bench, "relation": relation, "flow_choice": choice, "flow_alternates": alt,
            "flow_laterals_over": over, "flow_reason": REASON if choice else None, "flow_rule": "flow_unit_3" if choice else None}


def _unit():
    """David / Goliath in small: WCXY and BS2_C flagged whole, WCA_1 not flagged, WCB_2 flagged in part."""
    return ([_stick(i, "WCXY", choice="row", over=3.74) for i in range(1, 7)] + [_stick(i, "BS2_C", choice="row", over=2.9) for i in range(7, 13)]
            + [_stick(i, "WCA_1") for i in range(13, 20)] + [_stick(20, "WCB_2", choice="either", alt=["WCC"], over=2.4), _stick(21, "WCB_2")]
            + [_stick(22, "BS3_S", relation="outside", choice="row", over=9.0)])


def test_bench_flags_count_only_sticks_in_the_unit():
    f = fs.bench_flags(_unit())
    assert set(f) == {"WCXY", "BS2_C", "WCB_2"}                      # WCA_1 has no flag; the BS3_S stick is outside the unit
    assert (f["WCXY"]["flagged"], f["WCXY"]["box_sticks"], f["WCXY"]["laterals_over"]) == (6, 6, 3.74)
    assert (f["WCB_2"]["flagged"], f["WCB_2"]["box_sticks"], f["WCB_2"]["alternates"]) == (1, 2, ["WCC"])
    assert f["WCXY"]["stick_ids"] == [1, 2, 3, 4, 5, 6] and f["WCXY"]["rule"] == "flow_unit_3"


def test_a_unit_across_two_dsus_reports_the_worse_window():
    f = fs.bench_flags([_stick(1, "JM", choice="row", over=2.2), _stick(2, "JM", choice="either", alt=["LSSH"], over=3.5)])["JM"]
    assert (f["laterals_over"], f["choice"], f["alternates"]) == (3.5, "either", ["LSSH"])


def test_first_propose_seeds_a_wholly_flagged_bench_off_and_notes_a_partial_one():
    seed = {b: {"evaluate": True, "why": f"local median, {b}"} for b in ("WCXY", "BS2_C", "WCA_1", "WCB_2")}
    seed["BS2_C"] = {"evaluate": False, "why": "thin control"}        # already off: left alone
    off = fs.apply_to_seed(seed, fs.bench_flags(_unit()))
    assert off == ["WCXY"]
    assert seed["WCXY"]["evaluate"] is False and seed["WCXY"]["why"].startswith(fs.WHY_PREFIX + ": all 6 BOX stick(s) flagged")
    assert "3.7 laterals over" in seed["WCXY"]["why"] and "(seed: local median, WCXY)" in seed["WCXY"]["why"]
    assert seed["BS2_C"] == {"evaluate": False, "why": "thin control"}
    assert seed["WCA_1"] == {"evaluate": True, "why": "local median, WCA_1"}
    assert seed["WCB_2"]["evaluate"] is True and "1 of 2 BOX stick(s) flagged" in seed["WCB_2"]["why"] and "flag only" in seed["WCB_2"]["why"]
    assert "either/or with WCC" in seed["WCB_2"]["why"]


def test_reviewer_pair_is_named_as_a_choice_not_an_answer():
    f = fs.bench_flags([_stick(1, "WCXY", choice="reviewer", alt=["BS3_S"], over=4.6)])
    assert "WCXY or BS3_S: reviewer's choice" in fs.describe("WCXY", f["WCXY"])


def test_override_is_a_bench_on_against_a_whole_flag():
    f = fs.bench_flags(_unit())
    assert fs.overrides(["WCXY", "WCA_1", "WCB_2"], f) == ["WCXY"]    # WCB_2 is only flagged in part


def test_seed_off_share_is_the_config_knob():
    cfg = yaml.safe_load((ROOT / ".claude" / "skills" / "deal-intake" / "config" / "thresholds.yaml").read_text(encoding="utf-8"))
    # v21: off since the December 2026 refresh (density runs before the record; no screen on the record sets)
    assert cfg["config_version"] >= 21 and cfg["flow_screen"] == {"enabled": False, "seed_off_share": 1.0}
    seed = {"WCB_2": {"evaluate": True, "why": "x"}}
    assert fs.apply_to_seed(seed, fs.bench_flags(_unit()), seed_off_share=0.5) == ["WCB_2"]


def test_the_stick_read_carries_the_flag_and_still_filters_on_inventory_only():
    sql = inspect.getsource(wh.box_sticks)
    assert "LEFT JOIN box.stick_screen_record fs ON fs.set_id = s.set_id AND fs.location_id = s.location_id" in sql
    for c in ("flow_choice", "flow_alternates", "flow_laterals_over", "flow_reason", "flow_rule"):
        assert c in sql
    where = sql[sql.index("WHERE"):]
    assert "counts_as_inventory" in where and "fs." not in where       # a flagged stick is still a location


def test_pipeline_touches_the_seed_on_a_first_propose_only():
    from dealintake import pipeline

    src = inspect.getsource(pipeline.propose)
    assert 'if flow and (not reviewed or reviewed.get(pc["label"]) is None):' in src
    assert src.index("flow_screen.apply_to_seed") < src.index("gun = preview_and_seed(")     # the preview is drawn without the bench
