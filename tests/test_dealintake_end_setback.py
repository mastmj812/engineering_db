"""Reviewer heel/toe setback (benches.yaml unit `end_setback_ft`) — Michael 2026-12-01, Snare:
100 ft at the lateral ends, 330 ft off the side lines. DB-free."""

import pytest

pytest.importorskip("yaml")
pytest.importorskip("shapely")

from dealintake import unit_benches
from dealintake.geo import narvi_setbacks


def test_no_end_setback_keeps_narvi_uniform():
    assert narvi_setbacks(40.8, 330.0, None) == {}
    assert narvi_setbacks(40.8, 330.0, 330.0) == {}


@pytest.mark.parametrize("az", [0.0, 40.8, 44.9, 135.1, 162.0, 180.0, 220.8])
def test_ns_ish_lateral_ends_are_narvi_ns_edges(az):
    # the end lines of an N-S-ish lateral run E-W-ish: narvi's "N/S-facing" edges
    assert narvi_setbacks(az, 330.0, 100.0) == {"setback_ns_ft": 100.0, "setback_ew_ft": 330.0}


@pytest.mark.parametrize("az", [45.0, 57.0, 90.0, 135.0, 270.0])
def test_ew_ish_lateral_ends_are_narvi_ew_edges(az):
    assert narvi_setbacks(az, 330.0, 100.0) == {"setback_ns_ft": 330.0, "setback_ew_ft": 100.0}


def test_unit_end_setback_parses_and_rejects():
    assert unit_benches.unit_end_setback({}, "u") is None
    assert unit_benches.unit_end_setback({"end_setback_ft": 100}, "u") == 100.0
    assert unit_benches.unit_end_setback({"end_setback_ft": 0}, "u") == 0.0
    for bad in (-5, "100", True):
        with pytest.raises(ValueError, match="end_setback_ft"):
            unit_benches.unit_end_setback({"end_setback_ft": bad}, "u")


def test_reviewed_benches_carries_it(tmp_path):
    (tmp_path / unit_benches.FILENAME).write_text(
        "units:\n  u1:\n    end_setback_ft: 100\n    benches:\n      WCB_1: {evaluate: true}\n", encoding="utf-8")
    rv = unit_benches.reviewed_benches(tmp_path)
    assert rv["u1"]["end_setback_ft"] == 100.0 and rv["u1"]["benches"] == ["WCB_1"]
