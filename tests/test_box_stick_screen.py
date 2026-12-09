"""BOX sticks flow-unit screen: the stored flag (sql/81). DB-free."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from box.sticks import screen_store as ss

ROOT = Path(__file__).resolve().parent.parent
SQL = re.sub(r"--.*", "", (ROOT / "sql" / "81_box_stick_screen.sql").read_text(encoding="utf-8"))


def _log(pad, bench, benches, alternate="", clears=None, **kw):
    return {"pad_id": pad, "bench": bench, "benches": benches, "top_ft": 8621.04, "laterals": 9, "wps": 10.018, "cap_wps": 7.594, "excess": 2.178,
            "drilled_nearby": 37, "alternate": alternate, "alternate_clears": clears, "cap_dsus": 14, "cap_radius_mi": 5.0, "cap_pad_id": 22917, **kw}


def test_choice():
    assert ss.choice_of("JM", []) == "row"
    assert ss.choice_of("WCB_2", ["WCC"]) == "either"
    assert ss.choice_of("WCXY", ["BS3_S"]) == "reviewer"
    assert ss.choice_of("BS3_S", ["WCXY"]) == "reviewer"
    assert ss.choice_of("WCXY", ["WCA_1"]) == "either"


def test_window_rows_number_passes_per_dsu_and_round():
    log = [_log(22909, "JM", "JM+MS"), _log(15020, "WCXY", "BS3_S+WCA_1+WCXY", "BS3_S", True), _log(15020, "WCB_2", "WCB_2+WCC", "WCC", False)]
    w = ss.window_rows(log, {(22909, "JM"): 3, (15020, "WCXY"): 6, (15020, "WCB_2"): 6})
    assert [(x["pad_id"], x["pass_no"], x["choice"]) for x in w] == [(22909, 1, "row"), (15020, 1, "reviewer"), (15020, 2, "either")]
    a = w[0]
    assert (a["benches"], a["per_section"], a["cap_per_section"], a["laterals_over"], a["top_tvd_ft"]) == (["JM", "MS"], 10.02, 7.59, 2.18, 8621.0)
    assert a["alternate_benches"] is None and a["alternate_clears"] is None and a["cap_pad_id"] == 22917
    assert "least drilled precedent" in a["reason"] and "3 sticks" in a["reason"]
    assert w[1]["alternate_benches"] == ["BS3_S"] and "reviewer's choice" in w[1]["reason"] and "WCXY gives way" not in w[1]["reason"]
    assert w[2]["alternate_clears"] is False and "would not clear" in w[2]["reason"]


def test_missing_alternate_values_mean_no_alternate():
    for v in (float("nan"), None, ""):
        w = ss.window_rows([_log(1, "JM", "JM+MS", v, float("nan"))], {(1, "JM"): 1})[0]
        assert w["choice"] == "row" and w["alternate_benches"] is None and w["alternate_clears"] is None


def test_stick_rows_point_at_their_window_and_tie():
    w = ss.window_rows([_log(7, "JM", "JM+MS"), _log(7, "DEAN", "DEAN+WCA_1")], {(7, "JM"): 2, (7, "DEAN"): 1})
    k = ss.stick_rows([(10121892, 7, "JM"), (10121890, 7, "JM"), (10121896, 7, "DEAN")], w, 25)
    assert [(x["location_id"], x["pass_no"], x["set_id"]) for x in k] == [(10121890, 1, 25), (10121892, 1, 25), (10121896, 2, 25)]
    assert ss.problems(w, k) == []


def test_problems_catch_a_broken_set():
    w = ss.window_rows([_log(7, "JM", "JM+MS")], {(7, "JM"): 2})
    k = ss.stick_rows([(1, 7, "JM")], w, 25)
    assert any("window says 2" in p for p in ss.problems(w, k))
    assert any("listed twice" in p for p in ss.problems(w, k + k))
    w[0]["flagged_bench"] = "LSSH"
    assert any("not in its window" in p for p in ss.problems(w, k))
    with pytest.raises(KeyError):
        ss.stick_rows([(1, 8, "JM")], w, 25)


def test_sql_matches_the_row_builder():
    from scripts import box_stick_screen_store as st

    body = SQL[SQL.index("CREATE TABLE IF NOT EXISTS box.stick_screen_window"):SQL.index("CREATE TABLE IF NOT EXISTS box.stick_screen_stick")]
    for c in st._WCOLS:
        assert re.search(rf"\b{c}\b", body), c
    assert set(re.search(r"choice IN \(([^)]*)\)", body).group(1).replace("'", "").replace(" ", "").split(",")) == set(ss.CHOICES)
    row = ss.window_rows([_log(7, "JM", "JM+MS")], {(7, "JM"): 1})[0]
    assert set(st._WCOLS) == set(row)


def test_sql_changes_no_existing_object_and_is_a_plain_store():
    assert "MATERIALIZED" not in SQL and "DROP " not in SQL and "ALTER " not in SQL
    created = set(re.findall(r"CREATE (?:TABLE IF NOT EXISTS|OR REPLACE VIEW) ([\w.]+)", SQL))
    assert created == {"box.stick_screen", "box.stick_screen_window", "box.stick_screen_stick", "box.stick_screen_record"}
    assert "curated." not in SQL.split("COMMENT ON")[0]              # no curated object is read or written by the DDL
    assert SQL.count("ON DELETE CASCADE") == 4                       # a screen goes with its stick set


def test_apply_script_points_at_the_file():
    from scripts import apply_box_stick_screen as ab

    assert ab.SQL.exists() and ab.SQL.name == "81_box_stick_screen.sql"
    assert set(ab.RELATIONS) == {"box.stick_screen", "box.stick_screen_window", "box.stick_screen_stick", "box.stick_screen_record"}
