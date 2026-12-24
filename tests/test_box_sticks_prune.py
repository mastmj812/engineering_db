"""BOX sticks prune command: the pure parts (no database)."""
from datetime import date
from pathlib import Path

import pytest

from scripts import box_sticks_prune as bp

SRC = Path(bp.__file__).read_text(encoding="utf-8")


def test_child_rows_go_bench_before_dsu_and_the_header_and_id_tables_are_never_deleted():
    assert set(bp.CHILD_TABLES) == {"box.location_stick", "box.location_set_dsu", "box.location_set_bench", "box.location_set_well"}
    assert bp.CHILD_TABLES.index("box.location_set_bench") < bp.CHILD_TABLES.index("box.location_set_dsu")   # bench references dsu
    assert "DELETE FROM box.location_set " not in SRC and "DELETE FROM box.location " not in SRC
    assert SRC.count("DELETE FROM") == 1                                                                     # the one loop over CHILD_TABLES


def test_the_header_note_carries_the_date():
    assert bp.note(date(2026, 11, 23)) == "pruned 2026-11-23: stick, dsu, bench and well rows deleted; header kept"


class _Cur:
    """Answers the header read only: a record set must be refused before anything else is asked."""

    def __init__(self, rows):
        self.rows, self.calls = rows, 0

    def execute(self, sql, params=None):
        self.calls += 1
        return self

    def fetchall(self):
        return self.rows


def test_a_record_set_and_an_unknown_set_are_refused_before_any_delete():
    cur = _Cur([(24, "delaware", True, None, "box_sticks_0.13", None)])
    with pytest.raises(SystemExit, match="record set"):
        bp.prune(cur, [24], date(2026, 11, 23))
    assert cur.calls == 1
    with pytest.raises(SystemExit, match="no set"):
        bp.prune(_Cur([]), [99], date(2026, 11, 23))


class _Q:
    """Answers inbound_rows' two reads: does the table have set_id, and how many of its rows sit on the sets."""

    def __init__(self, has_set_id, n):
        self.has, self.n, self.last = has_set_id, n, ""

    def __call__(self, sql, params=None):
        self.last = sql
        return self

    def fetchone(self):
        return ((1,) if self.has else None) if "information_schema" in self.last else (self.n,)


def test_an_outside_table_blocks_the_prune_only_through_rows_on_the_sets():
    assert bp.inbound_rows(_Q(True, 0), "box.stick_screen_stick", [24, 25]) == 0          # empty of those sets: nothing cascades
    assert bp.inbound_rows(_Q(True, 4237), "box.stick_screen_stick", [24, 25]) == 4237    # rows would cascade: blocks
    assert bp.inbound_rows(_Q(False, 0), "box.other", [24, 25]) is None                   # cannot be counted: blocks
    assert "inbound_rows(q, t, sets)) != 0" in SRC                                          # None != 0, so it blocks too
