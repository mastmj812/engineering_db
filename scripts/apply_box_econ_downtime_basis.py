"""Apply sql/86 (which replaces the wording of sql/85): the comment on box_econ.box_pud_econ.downtime_basis (comment only).

    python -m scripts.apply_box_econ_downtime_basis          everything runs, then ROLLBACK
    python -m scripts.apply_box_econ_downtime_basis --go     the same, then COMMIT and a read on a second connection

One transaction. Checks before COMMIT (any failure rolls back): the column comment equals the text in the SQL file, and every
constraint, column, grant, other comment and row count of the table is unchanged.
!! A write on the shared warehouse: Michael's explicit go.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from etl.db import get_connection

SQL = Path(__file__).resolve().parents[1] / "sql" / "86_box_econ_downtime_basis_month24.sql"
LABELS = ("steven_downtime_factor", "box_calendar_factor")
_COMMENT = ("SELECT col_description(attrelid, attnum) FROM pg_attribute WHERE attrelid = 'box_econ.box_pud_econ'::regclass "
            "AND attname = 'downtime_basis'")
_STATE = {
    "constraints": "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid = 'box_econ.box_pud_econ'::regclass ORDER BY 1",
    "columns": ("SELECT attname, atttypid::regtype::text, attnotnull FROM pg_attribute WHERE attrelid = 'box_econ.box_pud_econ'::regclass "
                "AND attnum > 0 AND NOT attisdropped ORDER BY attnum"),
    "owner and grants": "SELECT pg_get_userbyid(relowner), relacl::text FROM pg_class WHERE oid = 'box_econ.box_pud_econ'::regclass",
    "other comments": ("SELECT attname, col_description(attrelid, attnum) FROM pg_attribute WHERE attrelid = 'box_econ.box_pud_econ'::regclass "
                       "AND attnum > 0 AND NOT attisdropped AND attname <> 'downtime_basis' ORDER BY attnum"),
    "table comment": "SELECT obj_description('box_econ.box_pud_econ'::regclass)",
    "rows": "SELECT count(*) FROM box_econ.box_pud_econ",
}


def comment_text(sql_text: str) -> str:
    """The comment the SQL file sets, as Postgres will store it: one quoted piece per line, joined, '' read as '. The
    statement ends at the line that closes with ';' (the text itself may hold semicolons)."""
    out = []
    for line in sql_text.split("COMMENT ON COLUMN box_econ.box_pud_econ.downtime_basis IS", 1)[1].splitlines():
        line = line.strip()
        if not line:
            continue
        end = line.endswith("';")
        out.append(line[1:-2 if end else -1].replace("''", "'"))
        if end:
            break
    return "".join(out)


def state(q) -> dict:
    return {k: q(s).fetchall() for k, s in _STATE.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--go", action="store_true", help="COMMIT. Without it the transaction is rolled back.")
    a = ap.parse_args(argv)
    bad: list[str] = []

    def ck(ok: bool, msg: str) -> None:
        print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
        if not ok:
            bad.append(msg)

    text = SQL.read_text(encoding="utf-8")
    want = comment_text(text)
    conn = get_connection()
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            q = cur.execute
            q("SET LOCAL lock_timeout = '30s'")
            print(f"target {q('select inet_server_addr(), inet_server_port(), current_database()').fetchone()} ({'GO' if a.go else 'rolled back'})", flush=True)
            print(f"    before: {q(_COMMENT).fetchone()[0]}", flush=True)
            before = state(q)
            q(text)
            got = q(_COMMENT).fetchone()[0]
            print(f"    after:  {got}", flush=True)
            ck(got == want, f"the column comment equals the text in {SQL.name} ({len(want)} characters)")
            after = state(q)
            for k in before:
                ck(after[k] == before[k], f"unchanged: {k}")
        if bad or not a.go:
            conn.rollback()
            print(f"ROLLED BACK. {len(bad)} failed check(s)." if bad else "ROLLED BACK (rehearsal). All checks pass.", flush=True)
            return 1 if bad else 0
        conn.commit()
        print("COMMITTED.", flush=True)
    finally:
        conn.close()
    with get_connection() as c2, c2.cursor() as cur:
        ok = cur.execute(_COMMENT).fetchone()[0] == want
        print(f"second connection: comment {'matches the file' if ok else 'DIFFERS'}", flush=True)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
