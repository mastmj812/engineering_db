"""dealintake: config, decline conversions, unit geometry (DB-free)."""

import copy
import math

import pytest

pytest.importorskip("shapely")
pytest.importorskip("yaml")

from dealintake import config as cfgmod
from dealintake.decline import (
    effective_from_nominal,
    fmt_di,
    nominal_from_effective,
)
from dealintake.geo import (
    axial_diff,
    fold_azimuth,
    long_axis_azimuth,
    planned_lateral,
    stick_inside,
    stick_relation,
)
from tests._dealintake_fixtures import line_ft, rect_ft


def test_config_loads_v2():
    cfg = cfgmod.load()
    assert cfg.version >= 2
    assert cfg.lateral_tolerance("Delaware") == 0.25
    assert cfg.lateral_tolerance("MIDLAND") == 0.40
    assert cfg.lateral_tolerance(None) == 0.25


def test_config_rejects_codev_drift_from_sql46():
    raw = copy.deepcopy(cfgmod.load().raw)
    raw["codev"]["window_days"] = 90
    with pytest.raises(cfgmod.ConfigError, match="sql/47"):
        cfgmod.validate(raw)


def test_config_rejects_bad_tier_order():
    raw = copy.deepcopy(cfgmod.load().raw)
    raw["codev"]["tier_order_default"] = ["codev", "codev", "stack_standalone"]
    with pytest.raises(cfgmod.ConfigError):
        cfgmod.validate(raw)


@pytest.mark.parametrize("di,b,de", [(2.33, 1.0, 0.6997), (1.0, 1.0, 0.5), (3.0, 1.0, 0.75)])
def test_effective_matches_house_table(di, b, de):
    assert effective_from_nominal(di, b) == pytest.approx(de, abs=5e-4)


@pytest.mark.parametrize("b", [0.0, 0.9, 1.0, 1.2])
def test_nominal_effective_round_trip(b):
    for de in (0.5, 0.65, 0.75):
        assert effective_from_nominal(nominal_from_effective(de, b), b) == pytest.approx(de)


def test_exponential_limit():
    assert effective_from_nominal(0.5, 0.0) == pytest.approx(1 - math.exp(-0.5))


def test_fmt_di_states_both_conventions():
    s = fmt_di(2.33, 1.0)
    assert "/yr nom" in s and "% eff" in s


def test_axial_helpers():
    assert fold_azimuth(190) == pytest.approx(10)
    assert axial_diff(179, 1) == pytest.approx(2)


def test_planned_lateral_perfect_two_mile_dsu_is_9900():
    # 1 mi E-W x 2 mi N-S, N-S development, uniform 330-ft setback.
    unit = rect_ft(0, 0, 5280, 10560)
    assert axial_diff(long_axis_azimuth(unit), 0) < 0.5
    pl = planned_lateral(unit, 0.0, setback_ft=330)
    assert pl.median_ft == pytest.approx(9900, abs=10)
    assert pl.min_ft == pytest.approx(9900, abs=10)  # mitre joins: no rounded-corner shortening


def test_planned_lateral_follows_azimuth_not_long_axis():
    unit = rect_ft(0, 0, 10560, 5280)  # E-W long axis
    assert axial_diff(long_axis_azimuth(unit), 90) < 0.5
    assert planned_lateral(unit, 90.0).median_ft == pytest.approx(9900, abs=10)
    assert planned_lateral(unit, 0.0).median_ft == pytest.approx(5280 - 660, abs=10)


def test_planned_lateral_empty_when_unit_smaller_than_setbacks():
    assert planned_lateral(rect_ft(0, 0, 500, 500), 0.0).n_chords == 0


def test_stick_inside_tolerance():
    unit = rect_ft(0, 0, 5280, 10560)
    assert stick_inside(line_ft((2000, 100), (2000, 10460)), unit, 50)
    assert stick_inside(line_ft((2000, -40), (2000, 10460)), unit, 50)  # 40 ft out: slack
    assert not stick_inside(line_ft((2000, -200), (2000, 10460)), unit, 50)  # crosses: generate


def test_stick_relation_three_way():
    unit = rect_ft(0, 0, 5280, 10560)
    assert stick_relation(line_ft((2000, 100), (2000, 10460)), unit) == "inside"
    assert stick_relation(line_ft((2000, -3000), (2000, 5000)), unit) == "crossing"
    assert stick_relation(line_ft((6000, 100), (6000, 10460)), unit) == "outside"  # next DSU east
    # a neighbour's lease-line stick: 10 ft outside the east line, 0 % inside (Summit MVDR 12978).
    # The 50-ft tolerance forgives noise on a stick that is in the unit; it does not adopt this one.
    assert stick_relation(line_ft((5290, 100), (5290, 10460)), unit) == "outside"
    # the same stick 10 ft INSIDE the line belongs to the unit
    assert stick_relation(line_ft((5270, 100), (5270, 10460)), unit) == "inside"
    # mostly inside with a toe poking 40 ft past the end: still inside (digitizing slack)
    assert stick_relation(line_ft((2000, -40), (2000, 10460)), unit) == "inside"
    # Was "inside" (20 ft out: slack) until 2026-12-07. A stick running its whole length
    # outside the line has 0 % in the unit: narvi (>= 30 % overlap) never adopts it, so the
    # dossier must not count it either.
    assert stick_relation(line_ft((5300, 100), (5300, 10460)), unit) == "outside"
    assert stick_relation(line_ft((5310, -9000), (5310, 20000)), unit) == "outside"  # grazes only


def test_parse_depth_and_proposal():
    from dealintake.benches import declared_window, parse_depth, propose

    assert parse_depth("9,515'") == 9515.0
    assert parse_depth("Surface") == 0.0
    assert parse_depth("10000 ft TVD") == 10000.0
    assert parse_depth("Base of Wolfcamp") is None
    lo, hi, raw = declared_window({"MIN_DEPTH": "Surface", "max_depth": "9,515'"})
    assert (lo, hi) == (0.0, 9515.0) and raw["Max_Depth"] == "9,515'"
    stats = [
        {"formation": "WCA_1", "median_tvd_ft": 9900.0, "wells": 12},
        {"formation": "BS3_S", "median_tvd_ft": 9400.0, "wells": 8},
        {"formation": "BS2_S", "median_tvd_ft": 8500.0, "wells": 5},
    ]
    rows = {r["bench"]: r["status"] for r in propose(stats, (0.0, 9515.0), 200)}
    assert rows == {"BS2_S": "in_window", "BS3_S": "edge", "WCA_1": "out"}
    assert all(r["status"] == "no_window" for r in propose(stats, None, 200))


def test_stick_azimuth():
    from dealintake.geo import mean_axial_azimuth, stick_azimuth

    ns = [line_ft((x, 0), (x, 9900)) for x in (1000, 1660, 2320, 2980)]   # N-S sticks, 660 ft apart
    assert stick_azimuth(ns[0]) == pytest.approx(0.0, abs=0.5)
    assert stick_azimuth(line_ft((0, 0), (9900, 0))) == pytest.approx(90.0, abs=0.5)
    assert stick_azimuth(line_ft((0, 9900), (0, 0))) == pytest.approx(0.0, abs=0.5)      # axial: S->N == N->S
    assert mean_axial_azimuth([178.0, 2.0]) == pytest.approx(0.0, abs=0.5)               # wraps, not 90


def test_gate2_orientation_and_length_rule():
    from dealintake.pipeline import gate2_decision

    kw = {"planned_azimuth_deg": 72.0, "planned_lateral_ft": 9900.0, "azimuth_tol_deg": 20.0, "lateral_tol": 0.25}
    ok = {"box_inside": 4, "box_crossing": 0, "box_azimuth_deg": 75.0, "box_leg_ft": 9600.0}
    assert gate2_decision(ok, **kw)["source"] == "box"
    # a stick set laid out the other way with short legs (a U-turn of two ~4,000 ft legs) -> generate
    wrong = {"box_inside": 4, "box_crossing": 0, "box_uturn": 4, "box_azimuth_deg": 162.0, "box_leg_ft": 4000.0}
    d = gate2_decision(wrong, **kw)
    assert d["source"] == "generate" and "90° off" in d["reason"] and "leg 4,000 ft" in d["reason"]
    assert gate2_decision({"box_inside": 2, "box_crossing": 1, "box_azimuth_deg": 72.0, "box_leg_ft": 9900.0}, **kw)["source"] == "generate"
    # U-turns whose LEGS fit the plan are kept as they are, and the reason says so
    kept_u = gate2_decision({"box_inside": 2, "box_crossing": 0, "box_uturn": 2, "box_azimuth_deg": 72.0, "box_leg_ft": 9800.0}, **kw)
    assert kept_u["source"] == "box" and "2 U-turn" in kept_u["reason"]
    assert gate2_decision({"box_inside": 0, "box_crossing": 0}, **kw)["reason"] == "no BOX stick inside"


def test_a_uturn_stick_is_judged_leg_by_leg():
    """A BOX U-turn is a two-part MultiLineString. Relation covers every leg; azimuth and length are per LEG (first to
    last vertex across both legs is a diagonal, not a bearing)."""
    from shapely.geometry import MultiLineString

    from dealintake.geo import stick_azimuth, stick_legs, stick_length_ft

    unit = rect_ft(0, 0, 5280, 10560)
    u = MultiLineString([line_ft((1000, 300), (1000, 5300)), line_ft((2200, 300), (2200, 5300))])
    assert stick_relation(u, unit) == "inside"
    half_out = MultiLineString([line_ft((1000, 300), (1000, 5300)), line_ft((6500, 300), (6500, 5300))])
    assert stick_relation(half_out, unit) == "crossing"            # one leg in the next unit
    legs = stick_legs(u)
    assert len(legs) == 2 and len(stick_legs(legs[0])) == 1
    assert all(abs(stick_azimuth(leg) % 180.0) < 1.0 or abs(stick_azimuth(leg) - 180.0) < 1.0 for leg in legs)
    assert all(abs(stick_length_ft(leg) - 5000.0) < 5.0 for leg in legs)
    with pytest.raises(NotImplementedError):                       # a multi-part stick has no single bearing
        stick_azimuth(u)


def test_long_lateral_pool_tolerance():
    cfg = cfgmod.load()
    assert cfg.lateral_tolerance("delaware") == 0.25
    assert cfg.lateral_tolerance("delaware", 9900.0) == 0.25
    assert cfg.lateral_tolerance("delaware", 15144.0) == 0.40      # long class: widened for the TC pool
    assert cfg.lateral_tolerance("midland", 15144.0) == 0.40       # never narrower than the basin band


def test_utm_grid_convergence_round_trip():
    from dealintake.geo import grid_convergence_deg, grid_to_true, true_to_grid

    lon, lat = -103.3, 31.65                                   # VaULt: east of the -105 central meridian
    conv = grid_convergence_deg(lon, lat)
    assert 0.8 < conv < 1.0                                    # the ~0.9 deg drift seen on the generated sticks
    assert true_to_grid(72.2, lon, lat) == pytest.approx(72.2 - conv, abs=1e-6)
    assert grid_to_true(true_to_grid(162.05, lon, lat), lon, lat) == pytest.approx(162.05, abs=1e-6)
    assert grid_to_true(179.5, lon, lat) < 1.0                 # folds through 180


def test_shared_offsets_are_not_exclusive():
    from dealintake.pipeline import shared_offsets
    from tests._dealintake_fixtures import point_lonlat_ft

    north, south = rect_ft(0, 2640, 10560, 5280), rect_ft(0, 0, 10560, 2640)
    lon, lat = point_lonlat_ft(5000, -1000)                    # 1,000 ft south of the south unit
    pool = [{"api10": "a", "lon": lon, "lat": lat}]
    out = shared_offsets(pool, {"n": north, "s": south}, 5280.0)
    assert out == {"n": 1, "s": 1}                             # 3,640 ft from north: within 1 mi of both


def test_gunbarrel_frame_convention():
    from dealintake.geo import gunbarrel_frame

    unit = rect_ft(-2640, -5280, 2640, 5280)                   # 1 mi x 2 mi, N-S long axis
    project, (c_lo, c_hi), (a_lo, a_hi) = gunbarrel_frame(unit, 0.0)
    assert (round(c_lo), round(c_hi)) == (-2640, 2640) and (round(a_lo), round(a_hi)) == (-5280, 5280)
    off, along = project(line_ft((1000, -4000), (1000, 4000)))  # an N-S lateral 1,000 ft EAST of centre
    assert off == pytest.approx(1000, abs=2) and along == pytest.approx(0, abs=2)   # +offset = east (rule 16)
    lo_a, hi_a = project.along_span(line_ft((1000, -4000), (1000, 4000)))
    assert (round(lo_a), round(hi_a)) == (-4000, 4000)
    project90, _, _ = gunbarrel_frame(unit, 90.0)
    off, _ = project90(line_ft((-4000, -1000), (4000, -1000)))  # E-W lateral 1,000 ft SOUTH
    assert off == pytest.approx(-1000, abs=2)                   # rule v2: E-W units read S -> N


# THE golden table (lateral azimuth -> compass bearing of +offset), gunbarrel
# sign rule v2 — byte-identical to narvi tests/test_gunbarrel_convention.py,
# anduin test_blueox_export.py and erebor test_gunbarrel_axis.py.
GOLDEN_PLUS_BEARING = [
    (0.0, 90.0), (0.3, 90.3), (40.2, 130.2), (45.0, 135.0), (45.04, 135.04),
    (45.06, 315.06), (45.1, 315.1), (55.3, 325.3), (71.3, 341.3), (89.0, 359.0),
    (90.0, 0.0), (128.8, 38.8), (161.3, 71.3), (179.5, 89.5), (179.96, 89.96),
    (180.0, 90.0), (200.0, 110.0), (-18.7, 71.3),
]


def test_positive_offset_bearing_golden_table():
    from dealintake.geo import near_seam, positive_offset_bearing

    for az, want in GOLDEN_PLUS_BEARING:
        got = positive_offset_bearing(az)
        assert abs((got - want + 180.0) % 360.0 - 180.0) < 1e-6, (az, got, want)
    assert near_seam(43.0) and near_seam(47.9) and not near_seam(40.2) and not near_seam(135.0)
