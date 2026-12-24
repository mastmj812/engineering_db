"""The undo of a stick store (scripts.box_sticks_unstore) must take back every table the store writes. DB-free."""

import re
from pathlib import Path

from scripts import box_sticks_unstore as un

ROOT = Path(__file__).resolve().parent.parent


def test_the_undo_covers_every_set_table_the_store_writes():
    src = (ROOT / "scripts" / "box_sticks_run.py").read_text(encoding="utf-8")
    written = {f"box.{t}" for t in re.findall(r"INSERT INTO box\.(location_stick|location_set_[a-z]+)\b", src)}
    assert written and written <= set(un.CHILD)


def test_children_go_before_the_rows_they_reference():
    c = un.CHILD
    assert c.index("box.location_set_bench") < c.index("box.location_set_dsu")       # bench rows reference the DSU row
    assert "box.location_set" not in c and "box.location" not in c                   # header and locations are handled apart, after
