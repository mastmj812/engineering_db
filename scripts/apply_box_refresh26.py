"""Apply sql/83: what the live schema needs to hold a record of the December 2026 refresh (box/refresh26.py).

Adds box.pud_forecast_stream.calibration, five columns on box.pud_proximity and the tables box.location_set_density and
box.location_set_dropped; relaxes three CHECKs (gas may carry a proximity factor; eur = eur_raw x eur_haircut x prox_factor x
calibration; a run may carry `calibration_26` + `method_26` in place of hindcast_bias / radius_ranges). No stored value changes:
checked by fingerprint of every stream, proximity and run row, before and after.

One transaction with checks; ROLLBACK unless --go. Live is an explicit go.

    python -m scripts.apply_box_refresh26          # rehearsal: everything runs, then ROLLBACK
    python -m scripts.apply_box_refresh26 --go
"""
from __future__ import annotations

import argparse
from pathlib import Path

from etl.db import get_connection

SQL = Path(__file__).resolve().parent.parent / "sql" / "83_box_refresh26.sql"
TABLES = ("box.location_set_density", "box.location_set_dropped")
PROX_COLS = ("far_parents_only", "precedent", "precedent_wells", "zone_parents", "zone_side")
CHECKS = {"box.pud_forecast_stream": ("box_pud_forecast_stream_calibration_ck", "box_pud_forecast_stream_eur_ck", "box_pud_forecast_stream_prox_factor_ck"),
          "box.pud_proximity": ("box_pud_proximity_precedent_ck",), "box.forecast_run": ("box_forecast_run_disclosure_ck",)}
# the stored values, without the new columns: must read the same after the apply
_STREAMS = ("SELECT count(*), md5(string_agg(concat_ws(':', run_id, location_id, stream, coverage, tier, md5(params::text), lateral_mult, eur_haircut, eur_raw, eur, "
            "eur_per_kft, cum12, cum24, prox_factor), ',' ORDER BY run_id, location_id, stream)) FROM box.pud_forecast_stream")
_PROX = ("SELECT count(*), md5(string_agg(concat_ws(':', run_id, location_id, coverage, outcome, factor, haircut_key, pair_key, table_ref), ',' "
         "ORDER BY run_id, location_id)) FROM box.pud_proximity")
_RUNS = ("SELECT count(*), md5(string_agg(concat_ws(':', run_id, basin, is_record, superseded_by, md5(disclosure::text), md5(haircut::text), md5(counts::text)), ',' "
         "ORDER BY run_id)) FROM box.forecast_run")
_SETS = ("SELECT count(*), md5(string_agg(concat_ws(':', set_id, basin, is_record, superseded_by, md5(counts::text)), ',' ORDER BY set_id)), "
         "(SELECT count(*) FROM box.location_stick), (SELECT count(*) FROM box.location) FROM box.location_set")
_DEF = "SELECT pg_get_constraintdef(oid), convalidated FROM pg_constraint WHERE conrelid = %s::regclass AND conname = %s"


def apply(cur) -> list[str]:
    q, bad = cur.execute, []

    def ck(ok: bool, msg: str) -> None:
        print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
        if not ok:
            bad.append(msg)

    before = {k: tuple(q(s).fetchone()) for k, s in (("streams", _STREAMS), ("proximity", _PROX), ("runs", _RUNS), ("sets", _SETS))}
    sql = SQL.read_text(encoding="utf-8")
    q(sql)
    q(sql)  # idempotent: a second run changes nothing and raises nothing
    col = q("SELECT data_type, is_nullable, column_default FROM information_schema.columns WHERE table_schema = 'box' AND table_name = 'pud_forecast_stream' "
            "AND column_name = 'calibration'").fetchone()
    ck(col is not None and col[0] == "double precision" and col[1] == "NO" and str(col[2]) == "1", f"box.pud_forecast_stream.calibration: double precision NOT NULL DEFAULT 1 ({col})")
    n = q("SELECT count(*), count(*) FILTER (WHERE calibration = 1) FROM box.pud_forecast_stream").fetchone()
    ck(n[0] == n[1] == before["streams"][0], f"every stored stream reads calibration = 1 ({n[1]:,} of {n[0]:,})")
    have = {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_schema = 'box' AND table_name = 'pud_proximity'").fetchall()}
    ck(set(PROX_COLS) <= have, f"box.pud_proximity carries {', '.join(PROX_COLS)}")
    npx = q("SELECT count(*) FROM box.pud_proximity WHERE " + " OR ".join(f"{c} IS NOT NULL" for c in PROX_COLS)).fetchone()[0]
    ck(npx == 0 or before["proximity"][0] == 0, f"the new proximity columns are NULL on every stored row ({npx} are not)")
    for t, names in CHECKS.items():
        for c in names:
            d = q(_DEF, (t, c)).fetchone()
            ck(d is not None and d[1], f"{t}: {c} exists and is validated against the stored rows")
    d = q(_DEF, ("box.pud_forecast_stream", "box_pud_forecast_stream_eur_ck")).fetchone()[0]
    ck("calibration" in d and "prox_factor" in d and "eur_haircut" in d, "eur = eur_raw x eur_haircut x prox_factor x calibration is the stored identity")
    d = q(_DEF, ("box.pud_forecast_stream", "box_pud_forecast_stream_prox_factor_ck")).fetchone()[0]
    ck("'water'" in d and "'oil'" not in d, "prox_factor is held at 1 on water only (gas may carry one)")
    d = q(_DEF, ("box.forecast_run", "box_forecast_run_disclosure_ck")).fetchone()[0]
    ck(all(w in d for w in ("hindcast_bias", "radius_ranges", "calibration_26", "method_26")), "a run discloses hindcast_bias + radius_ranges, or calibration_26 + method_26")
    for t in TABLES:
        s, name = t.split(".")
        ck(q("SELECT to_regclass(%s)", (t,)).fetchone()[0] is not None and q(f"SELECT count(*) FROM {t}").fetchone()[0] == 0, f"{t} exists and is empty")  # fixed names
        ck(q("SELECT has_table_privilege('analyst_ro', %s, 'SELECT')", (t,)).fetchone()[0], f"analyst_ro can read {t}")
        ck(q("SELECT obj_description(%s::regclass, 'pg_class')", (t,)).fetchone()[0] is not None, f"{t} carries its comment")
        ck(q("SELECT count(*) FROM pg_constraint WHERE conrelid = %s::regclass AND contype = 'p'", (t,)).fetchone()[0] == 1, f"{name} has its primary key")
    # the new constraints refuse what they should (savepoint, rolled back)
    src = q("SELECT run_id, location_id, stream FROM box.pud_forecast_stream WHERE stream = 'water' LIMIT 1").fetchone()
    if src is not None:
        for what, setc in (("a calibration on water", "calibration = 1.1, eur = eur * 1.1"), ("a proximity factor on water", "prox_factor = 0.9, eur = eur * 0.9"),
                           ("an EUR that is not the product of its terms", "eur = eur * 1.5")):
            q("SAVEPOINT s")
            try:
                q(f"UPDATE box.pud_forecast_stream SET {setc} WHERE run_id = %s AND location_id = %s AND stream = %s", src)  # fixed SET clauses
                ok = False
            except Exception:  # noqa: BLE001 - any refusal is the pass
                ok = True
            q("ROLLBACK TO SAVEPOINT s")
            ck(ok, f"{what} is refused")
    for k, s in (("streams", _STREAMS), ("proximity", _PROX), ("runs", _RUNS), ("sets", _SETS)):
        ck(tuple(q(s).fetchone()) == before[k], f"no stored value changed: {k} ({before[k][0]:,} rows, same fingerprint)")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--go", action="store_true", help="COMMIT. Without it the transaction is rolled back.")
    a = ap.parse_args(argv)
    conn = get_connection()
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '30s'")
            print(f"target {cur.execute('select inet_server_addr(), inet_server_port(), current_database()').fetchone()}", flush=True)
            print(f"sql/83 ({'GO' if a.go else 'rehearsal, rolled back'})", flush=True)
            bad = apply(cur)
        if bad or not a.go:
            conn.rollback()
            print(f"ROLLED BACK. {len(bad)} failed check(s)." if bad else "ROLLED BACK (rehearsal). All checks pass.", flush=True)
            return 1 if bad else 0
        conn.commit()
        print("COMMITTED.", flush=True)
    finally:
        conn.close()
    with get_connection() as c2, c2.cursor() as cur:
        n = cur.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace s ON s.oid = c.relnamespace WHERE s.nspname = 'box' AND c.relname = ANY (%s)",
                        ([t.split(".")[1] for t in TABLES],)).fetchone()[0]
        c = cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'box' AND table_name = 'pud_forecast_stream' AND column_name = 'calibration'").fetchone()[0]
        print(f"second connection: {n} of {len(TABLES)} tables, calibration column {'present' if c else 'MISSING'}", flush=True)
        return 0 if n == len(TABLES) and c == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
