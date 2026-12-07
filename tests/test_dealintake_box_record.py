"""REPORT-ONLY: the BOX record forecast read on a deal's kept BOX sticks (dealintake/box_record). DB-free: a fake
connection replays the three reads."""

import datetime as dt

import pytest

from dealintake import box_record as br
from dealintake.render.tables import (
    BOX_RECORD_HEADERS,
    BOX_RECORD_STICK_HEADERS,
    box_record_caption,
    box_record_rows,
)

F = [0.6, 0.8, 0.9]                                    # a 3-month published F(k), held at 0.9 after month 3


def _row(loc, coverage="covered", eur=100_000.0, lat=10_000.0, bench="BS1_S", form="BS1_S", prox=1.046, parents=0):
    fc = coverage in br.FORECAST
    return (loc, 36, "delaware", dt.date(2026, 9, 1), "uptime_free", bench, form, coverage, lat, 880.0, 20, 5.0,
            eur if fc else None, eur if fc else None, (eur / lat * 1000.0) if fc else None, prox if fc else None,
            "level_unexposed" if fc else coverage, parents)


class _Cur:
    def __init__(self, conn):
        self.conn, self.out = conn, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.conn.sql.append(sql)
        if "pud_forecast_month" in sql:
            self.out = [(i, k, v) for i, ms in self.conn.months.items() if i in params["ids"]
                        for k, v in enumerate(ms, start=1) if k <= params["k"]]
        elif "calendar_factor" in sql:
            self.out = [(36, self.conn.cf)]
        else:
            self.out = [r for r in self.conn.rows if r[0] in params["ids"]]

    def fetchall(self):
        return self.out


class _Conn:
    def __init__(self, rows, months, cf=None):
        self.rows, self.months, self.sql = rows, months, []
        self.cf = {"by_bench": {"BS1_S": {"oil": {"F": F}}, "WCXY_WCA1": {"oil": {"F": F}}}} if cf is None else cf

    def cursor(self):
        return _Cur(self)


def test_calendar_eur_holds_the_last_factor_on_the_tail():
    # months 10 / 20 / 30 of a 100-unit EUR: 10*0.6 + 20*0.8 + 30*0.9 + (100 - 60)*0.9
    assert br.calendar_eur(100.0, [10.0, 20.0, 30.0], F) == pytest.approx(6 + 16 + 27 + 36)
    assert br.calendar_eur(100.0, [], F) == 100.0                       # no F months read -> unchanged


def test_factor_key_per_basin():
    d = {"WCA": 1, "BS1_S": 1, "WCXY_WCA1": 1}
    assert br.factor_key({"bench": "BS1_S", "formation_blueox": "BS1_S"}, d) == "BS1_S"
    assert br.factor_key({"bench": "WCA", "formation_blueox": "WCXY"}, d) == "WCXY_WCA1"     # WCXY rides its own group
    assert br.factor_key({"bench": "WCA", "formation_blueox": "WCA_2"}, d) == "WCA"
    assert br.factor_key({"bench": "LSSH", "formation_blueox": "LSSH"}, {"MID_LSSH": 1}) == "MID_LSSH"
    assert br.factor_key({"bench": "WDFD", "formation_blueox": "WDFD"}, d) is None


def test_fetch_reads_only_and_builds_the_calendar_reading():
    conn = _Conn([_row(1), _row(2, coverage="not_covered_no_precedent")], {1: [10_000.0, 20_000.0, 30_000.0]})
    rows = br.fetch(conn, [1, 2, 3])
    assert set(rows) == {1, 2}                                           # 3 has no record row
    assert rows[1]["eur_calendar"] == pytest.approx(6_000 + 16_000 + 27_000 + 40_000 * 0.9)
    assert rows[1]["calendar_group"] == "BS1_S"
    assert rows[2]["eur"] is None and rows[2]["eur_calendar"] is None
    assert all(s.lstrip().upper().startswith("SELECT") for s in conn.sql)   # never a write to box.*
    assert br.fetch(conn, []) == {}


def test_fetch_without_a_published_factor_leaves_calendar_blank():
    rows = br.fetch(_Conn([_row(1)], {1: [1.0, 2.0, 3.0]}, cf={"by_bench": {}}), [1])
    assert rows[1]["eur"] == 100_000.0 and rows[1]["eur_calendar"] is None


def test_unit_reading_is_lateral_weighted_and_states_no_forecast_classes():
    conn = _Conn([_row(1, eur=100_000.0, lat=10_000.0, prox=1.046),
                  _row(2, eur=40_000.0, lat=5_000.0, prox=0.96, parents=2),
                  _row(3, coverage="not_covered_no_precedent")],
                 {1: [10_000.0, 20_000.0, 30_000.0], 2: [4_000.0, 8_000.0, 12_000.0]})
    locs = [{"id": 1, "src": "box", "name": "a"}, {"id": 2, "src": "box"}, {"id": 3, "src": "box"}, {"id": 4, "src": "box"},
            {"id": "gen-0", "src": "narvi_preview"}]
    r = br.unit_reading(locs, br.fetch(conn, br.box_ids(locs)), tc_eur_kft=9_000.0)
    assert (r["n_locations"], r["n_box"], r["n_generated"], r["n_forecast"]) == (5, 4, 1, 2)
    assert r["classes"] == {"covered": 2, "no_record_row": 1, "not_covered_no_precedent": 1}   # stated, never a zero
    assert r["eur_per_1000ft"] == pytest.approx(140_000.0 / 15_000.0 * 1000.0)                 # sum EUR / sum lateral
    cal = (6_000 + 16_000 + 27_000 + 36_000) + (2_400 + 6_400 + 10_800 + 14_400)
    assert r["eur_calendar_per_1000ft"] == pytest.approx(cal / 15_000.0 * 1000.0)
    assert r["vs_tc"] == pytest.approx(cal / 15.0 / 9_000.0 - 1.0)
    assert r["prox_factor_range"] == [0.96, 1.046] and (r["run_id"], r["data_through"]) == (36, "2026-09-01")
    assert br.unit_reading([{"id": "gen-0", "src": "narvi_preview"}], {}, 9_000.0) is None     # no BOX stick -> no reading


def test_partial_calendar_reading_is_not_reported():
    conn = _Conn([_row(1), _row(2)], {1: [10_000.0, 20_000.0, 30_000.0]})              # stick 2 has no month rows
    locs = [{"id": 1, "src": "box"}, {"id": 2, "src": "box"}]
    r = br.unit_reading(locs, br.fetch(conn, [1, 2]), 9_000.0)
    assert r["eur_per_1000ft"] is not None and r["eur_calendar_per_1000ft"] is None and r["vs_tc"] is None


def test_bench_reading_maps_each_unit_to_its_own_curve():
    conn = _Conn([_row(1), _row(2)], {1: [10_000.0, 20_000.0, 30_000.0], 2: [10_000.0, 20_000.0, 30_000.0]})
    B = {"units": {"u1": {"locations": [{"id": 1, "src": "box"}]}, "u2": {"locations": [{"id": 2, "src": "box"}]},
                   "u3": {"locations": [{"id": "gen-0", "src": "narvi_preview"}]}},
         "tc_groups": [{"units": ["u1"], "tc_preview": {"oil": {"eur_per_unit": 8_000.0}}},
                       {"units": ["u2", "u3"], "tc_preview": {"oil": {"eur_per_unit": 10_000.0}}}]}
    rec = br.bench_reading(conn, B)
    assert set(rec["units"]) == {"u1", "u2"}                                            # the all-generated unit has no row
    assert rec["units"]["u1"]["tc_oil_eur_per_1000ft"] == 8_000.0 and rec["units"]["u2"]["tc_oil_eur_per_1000ft"] == 10_000.0
    assert br.bench_reading(conn, {"units": {"u3": {"locations": [{"id": "gen-0", "src": "narvi_preview"}]}}}) is None


def test_render_rows():
    conn = _Conn([_row(1), _row(2, coverage="not_covered_conflict")], {1: [10_000.0, 20_000.0, 30_000.0]})
    locs = [{"id": 1, "src": "box", "name": "10967-BS1_S-01"}, {"id": 2, "src": "box"}]
    rec = {"units": {"u1": br.unit_reading(locs, br.fetch(conn, [1, 2]), 8_000.0)}}
    urows, srows = box_record_rows(rec, {"u1": "232558 Matador"})
    assert len(urows[0]) == len(BOX_RECORD_HEADERS) and urows[0][0] == "232558 Matador"
    assert urows[0][4] == "1 not_covered_conflict" and urows[0][5] == "1.046" and urows[0][9] == "+6.2%"   # 8,500 calendar vs 8,000
    assert len(srows) == 2 and all(len(r) == len(BOX_RECORD_STICK_HEADERS) for r in srows)
    assert srows[1][9] == "—"                                                           # no forecast -> a dash, not 0
    assert box_record_caption(rec) == "BOX record run 36, production through 2026-09-01"
