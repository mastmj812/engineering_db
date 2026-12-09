"""Apply sql/81 (BOX sticks flow-unit screen: the stored flag) and verify it.

  1. sql/81, twice (idempotent): three tables, one view, grants, comments. No existing object is changed.
  2. Validate: the four relations exist; the one-record-per-basin index exists; analyst_ro can read them; row counts of
     box.location_set, box.location_stick, curated.box_location_status and the record sets and runs are unchanged.
  3. Smoke inside savepoints that are ROLLED BACK: a screen, a window and a stick row of an existing stick are
     accepted and show in the record view; a second record screen for one basin, a window with an unknown choice, a
     'row' window that names an alternate and a stick that points at no window are refused.

--dry-run runs all three steps in ONE transaction and rolls it back; nothing persists.

!! DDL on the shared warehouse (schema box): explicit authorization ("go apply") required, with or without --dry-run.
New objects only: no lock on an existing table beyond the brief one a foreign key to box.location_set /
box.location_stick takes. From repo root:
    python -m scripts.apply_box_stick_screen [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from psycopg import errors
from psycopg.types.json import Jsonb

from etl.db import get_connection

SQL = Path(__file__).resolve().parent.parent / "sql" / "81_box_stick_screen.sql"
RELATIONS = ("box.stick_screen", "box.stick_screen_window", "box.stick_screen_stick", "box.stick_screen_record")
_COUNTS = ("SELECT (SELECT count(*) FROM box.location_set), (SELECT count(*) FROM box.location_stick), (SELECT count(*) FROM curated.box_location_status), "
           "(SELECT string_agg(set_id::text, ',' ORDER BY set_id) FROM box.location_set WHERE is_record), "
           "(SELECT string_agg(basin || ':' || run_id, ',' ORDER BY basin) FROM box.forecast_run WHERE is_record)")   # the record run of each basin
_WINDOW = ("INSERT INTO box.stick_screen_window (screen_id, pad_id, pass_no, benches, top_tvd_ft, laterals, per_section, cap_per_section, laterals_over, "
           "cap_dsus, cap_radius_mi, flagged_bench, flagged_sticks, alternate_benches, alternate_clears, choice, reason) "
           "VALUES (%s, %s, %s, %s, 9000, 9, 10.0, 7.6, 2.2, 14, 5.0, %s, 1, %s, %s, %s, 'smoke')")
_fail = 0


def _check(ok: bool, msg: str) -> None:
    global _fail
    print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
    _fail += 0 if ok else 1


def _refused(cur, sql: str, args: tuple, kinds: tuple) -> bool:
    cur.execute("SAVEPOINT t")
    try:
        cur.execute(sql, args)
    except kinds:
        cur.execute("ROLLBACK TO SAVEPOINT t")
        return True
    cur.execute("ROLLBACK TO SAVEPOINT t")
    return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="one transaction, rolled back at the end: nothing persists")
    a = ap.parse_args(argv)
    ddl = SQL.read_text(encoding="utf-8")
    with get_connection() as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            print(f"[1/3] sql/81 (run twice) on {conn.info.host}:{conn.info.port}", flush=True)
            before = cur.execute(_COUNTS).fetchone()
            existed = cur.execute("SELECT to_regclass('box.stick_screen') IS NOT NULL").fetchone()[0]
            cur.execute(ddl)
            cur.execute(ddl)
            print("[2/3] validate", flush=True)
            for r in RELATIONS:
                _check(cur.execute("SELECT to_regclass(%s) IS NOT NULL", (r,)).fetchone()[0], f"{r} exists")
                _check(cur.execute("SELECT has_table_privilege('analyst_ro', %s, 'SELECT')", (r,)).fetchone()[0], f"analyst_ro can read {r}")
            _check(cur.execute("SELECT count(*) FROM pg_indexes WHERE schemaname = 'box' AND indexname = 'box_stick_screen_record_basin_uq'").fetchone()[0] == 1,
                   "one record screen per basin (partial unique index)")
            if not existed:
                _check(cur.execute("SELECT (SELECT count(*) FROM box.stick_screen) + (SELECT count(*) FROM box.stick_screen_stick)").fetchone()[0] == 0, "new tables are empty")
            _check(cur.execute(_COUNTS).fetchone() == before, f"sticks, status rows, record sets and record runs unchanged {before}")
            print("[3/3] smoke (savepoints, rolled back)", flush=True)
            one = cur.execute("SELECT k.set_id, k.location_id, k.basin, k.pad_id, k.formation_blueox FROM box.location_stick k JOIN box.location_set t "
                              "ON t.set_id = k.set_id AND t.is_record LIMIT 1").fetchone()
            if one is None:
                _check(True, "no record stick to try (empty table)")
            else:
                sid, lid, basin, pad, bench = one
                cur.execute("SAVEPOINT s")
                n0 = cur.execute("SELECT count(*) FROM box.stick_screen_record").fetchone()[0]
                cur.execute("UPDATE box.stick_screen SET is_record = false WHERE basin = %s AND is_record", (basin,))
                scr = cur.execute("INSERT INTO box.stick_screen (set_id, basin, rule, rule_cfg, code_sha, pulled_at, is_record) VALUES (%s, %s, 'smoke', %s, 'smoke', now(), true) "
                                  "RETURNING screen_id", (sid, basin, Jsonb({}))).fetchone()[0]
                cur.execute(_WINDOW, (scr, pad, 1, [bench, "X"], bench, None, None, "row"))
                _check(_refused(cur, "INSERT INTO box.stick_screen_stick (screen_id, location_id, set_id, pad_id, pass_no) VALUES (%s, %s, %s, %s, 7)",
                                (scr, lid, sid, pad), (errors.ForeignKeyViolation,)), "a stick that points at no window is refused")
                cur.execute("INSERT INTO box.stick_screen_stick (screen_id, location_id, set_id, pad_id, pass_no) VALUES (%s, %s, %s, %s, 1)", (scr, lid, sid, pad))
                got = cur.execute("SELECT flagged_bench, choice FROM box.stick_screen_record WHERE set_id = %s AND location_id = %s", (sid, lid)).fetchall()
                _check(got == [(bench, "row")], "a screen, a window and a stick are accepted and show in the record view")
                _check(_refused(cur, "INSERT INTO box.stick_screen (set_id, basin, rule, rule_cfg, code_sha, pulled_at, is_record) VALUES (%s, %s, 'smoke2', %s, 'x', now(), true)",
                                (sid, basin, Jsonb({})), (errors.UniqueViolation,)), "a second record screen for one basin is refused")
                _check(_refused(cur, _WINDOW, (scr, pad, 2, ["A", "B"], "A", None, None, "guess"), (errors.CheckViolation,)), "an unknown choice is refused")
                _check(_refused(cur, _WINDOW, (scr, pad, 2, ["A", "B"], "A", ["B"], True, "row"), (errors.CheckViolation,)), "a 'row' window that names an alternate is refused")
                cur.execute("ROLLBACK TO SAVEPOINT s")
                _check(cur.execute("SELECT count(*) FROM box.stick_screen_record").fetchone()[0] == n0, "nothing left behind by the smoke")
            _check(cur.execute(_COUNTS).fetchone() == before, "existing tables untouched after the smoke")
        if a.dry_run or _fail:
            conn.rollback()
            print("ROLLED BACK: nothing persisted" + (f" ({_fail} FAILED)" if _fail else ""), flush=True)
        else:
            conn.commit()
            print("COMMITTED", flush=True)
    print("all checks passed" if not _fail else f"{_fail} check(s) FAILED", flush=True)
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
