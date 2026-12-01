"""Fault context (config v19, `faults:`) — Michael 2026-12-01, Snare: mapped fault traces against
planned sticks and cohort wells (crosses / near / clear) beside performance. Reported only. DB-free."""

import json

import pytest

pytest.importorskip("yaml")
pytest.importorskip("shapely")
pytest.importorskip("pyproj")

from shapely.geometry import LineString, Polygon

from dealintake import faults
from dealintake.config import load

CFG = load()
FCFG = {**faults.DEFAULTS, "near_ft": 1000.0}
# A small area near Snare. 0.001 deg of longitude is ~311 ft here, 0.001 deg of latitude ~364 ft.
LON, LAT = -103.50, 31.64


def _layer_file(tmp_path, feats, name="t.geojson"):
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": p, "geometry": {"type": "LineString", "coordinates": c}} for p, c in feats]}
    (tmp_path / name).write_text(json.dumps(fc), encoding="utf-8")
    return {**FCFG, "layers": [{"key": "t", "label": "test faults", "file": name, "note": "made up"}]}


def _layers(tmp_path):
    # one E-W trace along LAT, from LON to LON + 0.02
    cfg = _layer_file(tmp_path, [({"name": "F1", "strike_deg": 90.0, "confidence": "High"},
                                  [[LON, LAT], [LON + 0.02, LAT]])])
    layers, problems = faults.load(cfg, tmp_path)
    assert not problems and len(layers) == 1 and len(layers[0].traces) == 1
    return layers


def _ns(lon, lat0, lat1):
    return LineString([(lon, lat0), (lon, lat1)])


def test_config_v19_ships_both_layers_and_they_load():
    assert CFG.version >= 19
    fcfg = {**faults.DEFAULTS, **CFG.raw["faults"]}
    layers, problems = faults.load(fcfg)
    assert problems == []
    assert {ly.key: len(ly.traces) for ly in layers} == {"bsmt": 741, "snf": 421}


def test_missing_layer_is_a_stated_problem_not_a_crash(tmp_path):
    layers, problems = faults.load({**FCFG, "layers": [{"key": "x", "label": "gone", "file": "nope.geojson"}]}, tmp_path)
    assert layers == [] and len(problems) == 1 and "nope.geojson" in problems[0]
    assert faults.load({**FCFG, "enabled": False, "layers": [{"key": "x", "file": "nope.geojson"}]}, tmp_path) == ([], [])
    assert faults.unit_context([], Polygon(), [], FCFG) is None and faults.cohort_context([], [], {}, FCFG) is None


def test_crosses_near_clear_and_mapped_end(tmp_path):
    ly = _layers(tmp_path)[0]
    cross = faults.read(ly, faults.to_ft(_ns(LON + 0.01, LAT - 0.01, LAT + 0.01)), FCFG)
    assert cross["class"] == "crosses" and cross["crosses"] == ["F1"] and cross["nearest"]["dist_ft"] == 0
    # stops ~364 ft south of the trace, alongside its middle: near, not at an end
    near = faults.read(ly, faults.to_ft(_ns(LON + 0.01, LAT - 0.02, LAT - 0.001)), FCFG)
    assert near["class"] == "near" and near["crosses"] == [] and 300 < near["nearest"]["dist_ft"] < 430
    assert near["nearest"]["at_mapped_end"] is False
    # ~620 ft west of the trace's west END, crossing its line of strike: near, at the mapped end
    tip = faults.read(ly, faults.to_ft(_ns(LON - 0.002, LAT - 0.01, LAT + 0.01)), FCFG)
    assert tip["class"] == "near" and tip["nearest"]["at_mapped_end"] is True and 550 < tip["nearest"]["dist_ft"] < 700
    far = faults.read(ly, faults.to_ft(_ns(LON + 0.01, LAT - 0.03, LAT - 0.01)), FCFG)
    assert far["class"] == "clear" and far["nearest"]["dist_ft"] > 3000


def test_unit_context_classes_every_stick(tmp_path):
    layers = _layers(tmp_path)
    unit = Polygon([(LON, LAT - 0.02), (LON + 0.02, LAT - 0.02), (LON + 0.02, LAT + 0.02), (LON, LAT + 0.02)])
    locs = [{"id": "a", "wkt": _ns(LON + 0.005, LAT - 0.015, LAT + 0.015).wkt},      # crosses
            {"id": "b", "wkt": _ns(LON + 0.010, LAT - 0.015, LAT - 0.001).wkt},      # near
            {"id": "c", "wkt": _ns(LON + 0.015, LAT - 0.019, LAT - 0.012).wkt}]      # clear
    u = faults.unit_context(layers, unit, locs, FCFG)["t"]
    assert (u["n_sticks"], u["n_crosses"], u["n_near"], u["n_clear"]) == (3, 1, 1, 1)
    assert u["traces_through_unit"] == ["F1"] and u["nearest"]["dist_ft"] == 0
    assert [s["class"] for s in u["sticks"]] == ["crosses", "near", "clear"]
    fl = faults.flags(None, {"u1": {"t": u}}, FCFG)
    assert len(fl) == 1 and "1 of 3 planned stick(s) cross F1" in fl[0]


def _cohort():
    perf = {"x1": 30000.0, "x2": 34000.0, "x3": 36000.0, "n1": 62000.0, "c1": 64000.0, "c2": 90000.0}
    wkt = {"x1": _ns(LON + 0.004, LAT - 0.01, LAT + 0.01), "x2": _ns(LON + 0.008, LAT - 0.01, LAT + 0.01),
           "x3": _ns(LON + 0.012, LAT - 0.01, LAT + 0.01), "n1": _ns(LON + 0.010, LAT - 0.02, LAT - 0.001),
           "c1": _ns(LON + 0.010, LAT - 0.04, LAT - 0.02), "c2": _ns(LON + 0.016, LAT - 0.04, LAT - 0.02)}
    cohort = [{"api10": k, "well_name": k.upper(), "bench": "WCB_2", "tvd_ft": 11800.0, "dist_ft": 100.0 * i,
               "anduin_oil_eur_per_1000ft": v} for i, (k, v) in enumerate(perf.items())]
    cohort.append({"api10": "nogeom", "well_name": "NOGEOM", "anduin_oil_eur_per_1000ft": 50000.0})
    return cohort, {k: g.wkt for k, g in wkt.items()}


def test_cohort_split_medians_and_flag(tmp_path):
    layers = _layers(tmp_path)
    cohort, wkt = _cohort()
    g = faults.cohort_context(layers, cohort, wkt, FCFG)
    ly = g["layers"]["t"]
    assert g["perf_metric"] == "anduin oil EUR/1,000 ft"
    assert (ly["n"], ly["no_geometry"], ly["n_crosses"], ly["n_near"], ly["n_clear"]) == (6, 1, 3, 1, 2)
    assert ly["median_crosses"] == 34000.0 and ly["median_not_crossing"] == 64000.0 and ly["median_near"] == 62000.0
    fl = faults.flags(g, {}, FCFG)
    assert len(fl) == 1 and "3 of 6 cohort wells cross" in fl[0] and "34,000 vs 64,000" in fl[0] and "0.53x" in fl[0]
    # too few on one side, or no material difference: no flag
    assert faults.flags(g, {}, {**FCFG, "split_min_wells": 4}) == []
    assert faults.flags(g, {}, {**FCFG, "split_flag_ratio": 0.5}) == []


def test_dossier_rows(tmp_path):
    layers = _layers(tmp_path)
    cohort, wkt = _cohort()
    g = faults.cohort_context(layers, cohort, wkt, FCFG)
    split = faults.split_rows(g)
    assert [r[1][:7] for r in split] == ["crosses", "near (<", "clear", "all not"] and [r[2] for r in split] == [3, 1, 2, 3]
    headers, rows = faults.well_rows(g)
    assert headers[-1] == "test faults" and len(rows) == 6
    assert [r[-1].split()[0] for r in rows] == ["crosses", "crosses", "crosses", "near", "clear", "clear"]
    # a layer nobody is near has no well table
    quiet = faults.cohort_context(layers, [c for c in cohort if c["api10"] in ("c1", "c2")], wkt, FCFG)
    assert faults.well_rows(quiet) == ([], [])


def test_stick_beside_a_mapped_end_is_flagged(tmp_path):
    layers = _layers(tmp_path)
    unit = Polygon([(LON - 0.01, LAT - 0.02), (LON - 0.001, LAT - 0.02), (LON - 0.001, LAT + 0.02), (LON - 0.01, LAT + 0.02)])
    u = faults.unit_context(layers, unit, [{"id": "a", "wkt": _ns(LON - 0.002, LAT - 0.01, LAT + 0.01).wkt}], FCFG)
    fl = faults.flags(None, {"u1": u}, FCFG)
    assert len(fl) == 1 and "no stick crosses a trace" in fl[0] and "MAPPED END" in fl[0]
