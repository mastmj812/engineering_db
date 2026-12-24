"""BOX sticks: UNDO the store of one stick set that never became the record (the reverse of scripts.box_sticks_run store).

    python -m scripts.box_sticks_unstore --set-id N          # rehearsal: everything runs, then ROLLBACK
    python -m scripts.box_sticks_unstore --set-id N --go

What a store did, and what this takes back, in ONE transaction:

  * the set's rows in box.location_stick, box.location_set_dsu / _bench / _well, box.location_set_density and
    box.location_set_dropped, and its box.location_set header: deleted;
  * the locations FIRST seen in the set (new ids): deleted;
  * the locations CARRIED into the set: geometry, lateral and last_seen_set put back from their stick row in the set the
    ids were carried from (box.location_set.prev_set_id), which is what they held before the store.

Refused when the set is or ever was a record (superseded sets included), when it is not the newest set of its basin, when a
forecast run, a flow-unit screen or the nightly status holds one of its sticks, or when the previous set's stick rows were pruned
(nothing to restore from). Location ids and the set id are NOT given back: the sequences have moved on, so a later store issues
higher numbers. This is not scripts.box_sticks_prune, which thins a superseded set and keeps its header.

!! Deletes on whatever DB_* points at: explicit authorization required. Container first.
"""
from __future__ import annotations

import argparse

from etl.db import get_connection

CHILD = ("box.location_set_density", "box.location_set_dropped", "box.location_set_bench", "box.location_set_well", "box.location_stick", "box.location_set_dsu")
# what must read the same before and after for everything that is NOT the set: every other set's rows and every location that
# the set did not create (compared on the values the store may have touched)
_OTHER_STICKS = ("SELECT count(*), md5(string_agg(set_id::text || ':' || location_id::text || ':' || well_name || ':' || target_tvd_ft::text, ',' "
                 "ORDER BY set_id, location_id)) FROM box.location_stick WHERE set_id <> %s")
_LOCATIONS = ("SELECT count(*), md5(string_agg(concat_ws(':', location_id, basin, formation_blueox, source, pad_id, slot_no, first_seen_set, last_seen_set, "
              "lateral_ft, md5(extensions.ST_AsEWKB(geom)::text)), ',' ORDER BY location_id)) FROM box.location WHERE first_seen_set IS DISTINCT FROM %s")
_SETS = "SELECT count(*), md5(string_agg(concat_ws(':', set_id, basin, is_record, superseded_by, prev_set_id), ',' ORDER BY set_id)) FROM box.location_set WHERE set_id <> %s"


def unstore(cur, sid: int) -> list[str]:
    q, bad = cur.execute, []

    def ck(ok: bool, msg: str) -> None:
        print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
        if not ok:
            bad.append(msg)

    row = q("SELECT basin, is_record, prev_set_id, (counts->>'sticks')::int, generator_version FROM box.location_set WHERE set_id = %s", (sid,)).fetchone()
    if row is None:
        raise SystemExit(f"box.location_set has no set {sid}")
    basin, is_rec, prev, n_sticks, version = row
    print(f"set {sid} ({basin}, {version}): {n_sticks:,} sticks, ids carried from set {prev}", flush=True)
    ck(not is_rec, "the set is not the record")
    ck(q("SELECT count(*) FROM box.location_set WHERE superseded_by = %s OR prev_set_id = %s", (sid, sid)).fetchone()[0] == 0,
       "no set was superseded by it and no later set carried ids from it (it never was a record)")
    ck(q("SELECT max(set_id) FROM box.location_set WHERE basin = %s", (basin,)).fetchone()[0] == sid, f"it is the newest {basin} set")
    ck(q("SELECT count(*) FROM box.pud_forecast p JOIN box.location l USING (location_id) WHERE l.first_seen_set = %s", (sid,)).fetchone()[0] == 0,
       "no forecast run holds a location this set created")
    runs = [int(r[0]) for r in q("SELECT run_id FROM box.forecast_run WHERE (disclosure #>> '{store_26,location_set_id}')::bigint = %s", (sid,)).fetchall()]
    ck(not runs, f"no forecast run was stored on this set ({runs}): prune the run first")
    if q("SELECT to_regclass('box.stick_screen')").fetchone()[0] is not None:
        ck(q("SELECT count(*) FROM box.stick_screen WHERE set_id = %s", (sid,)).fetchone()[0] == 0, "no flow-unit screen was scored on it")
    if q("SELECT to_regclass('curated.box_location_status')").fetchone()[0] is not None:
        ck(q("SELECT count(*) FROM curated.box_location_status WHERE set_id = %s", (sid,)).fetchone()[0] == 0, "the nightly status holds no stick of it")
    carried = q("SELECT count(*) FROM box.location_stick k JOIN box.location l USING (location_id) WHERE k.set_id = %s AND l.first_seen_set <> %s", (sid, sid)).fetchone()[0]
    fresh = q("SELECT count(*) FROM box.location WHERE first_seen_set = %s", (sid,)).fetchone()[0]
    ck(carried + fresh == n_sticks, f"its sticks = carried {carried:,} + new {fresh:,} locations ({n_sticks:,})")
    if carried:
        ck(prev is not None and q("SELECT count(*) FROM box.location_stick k JOIN box.location_stick p ON p.set_id = %s AND p.location_id = k.location_id "
                                  "JOIN box.location l ON l.location_id = k.location_id WHERE k.set_id = %s AND l.first_seen_set <> %s", (prev, sid, sid)).fetchone()[0] == carried,
           f"every carried location still has its stick row in set {prev} to restore from")
    ck(q("SELECT count(*) FROM box.location WHERE last_seen_set = %s AND first_seen_set <> %s", (sid, sid)).fetchone()[0] == carried,
       "the locations marked as last seen in the set are exactly the carried ones")
    if bad:
        return bad
    before = {k: tuple(q(s, (sid,)).fetchone()) for k, s in (("other sets' sticks", _OTHER_STICKS), ("other sets", _SETS))}
    n_loc = q("SELECT count(*) FROM box.location").fetchone()[0]

    q("UPDATE box.location l SET geom = p.legs_geom, lateral_ft = p.completed_lateral_ft, last_seen_set = %s FROM box.location_stick k "
      "JOIN box.location_stick p ON p.set_id = %s AND p.location_id = k.location_id WHERE k.set_id = %s AND l.location_id = k.location_id AND l.first_seen_set <> %s",
      (prev, prev, sid, sid))
    ck(cur.rowcount == carried, f"carried locations restored from set {prev}: {cur.rowcount:,}")
    deleted = {}
    for t in CHILD:
        if q("SELECT to_regclass(%s)", (t,)).fetchone()[0] is None:
            continue
        q(f"DELETE FROM {t} WHERE set_id = %s", (sid,))  # fixed table names
        deleted[t] = cur.rowcount
    q("DELETE FROM box.location WHERE first_seen_set = %s", (sid,))
    ck(cur.rowcount == fresh, f"new locations deleted: {cur.rowcount:,}")
    q("DELETE FROM box.location_set WHERE set_id = %s", (sid,))
    print("    deleted " + ", ".join(f"{t.split('.')[1]} {n:,}" for t, n in deleted.items()), flush=True)
    ck(deleted.get("box.location_stick") == n_sticks, f"stick rows deleted = the set's sticks ({deleted.get('box.location_stick'):,})")
    ck(q("SELECT count(*) FROM box.location WHERE first_seen_set = %s OR last_seen_set = %s", (sid, sid)).fetchone()[0] == 0, "no location points at the set")
    ck(q("SELECT count(*) FROM box.location").fetchone()[0] == n_loc - fresh, f"box.location holds {n_loc - fresh:,} rows (= before - new)")
    ck(q("SELECT count(*) FROM box.location l JOIN box.location_stick p ON p.set_id = %s AND p.location_id = l.location_id WHERE l.last_seen_set = %s "
         "AND (NOT extensions.ST_Equals(l.geom, p.legs_geom) OR l.lateral_ft <> p.completed_lateral_ft)", (prev, prev)).fetchone()[0] == 0,
       f"every location last seen in set {prev} holds that set's geometry and lateral")
    for k, s in (("other sets' sticks", _OTHER_STICKS), ("other sets", _SETS)):
        ck(tuple(q(s, (sid,)).fetchone()) == before[k], f"unchanged: {k} ({before[k][0]:,} rows, same fingerprint)")
    rec = q("SELECT basin, array_agg(set_id ORDER BY set_id) FROM box.location_set WHERE is_record GROUP BY 1 ORDER BY 1").fetchall()
    print(f"    records {rec}", flush=True)
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set-id", required=True, type=int)
    ap.add_argument("--go", action="store_true", help="COMMIT (explicit authorization required); default is a rolled-back rehearsal")
    a = ap.parse_args(argv)
    conn = get_connection()
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            print(f"target {cur.execute('select inet_server_addr(), inet_server_port(), current_database()').fetchone()}", flush=True)
            bad = unstore(cur, a.set_id)
            if bad or not a.go:
                conn.rollback()
                print(f"ROLLED BACK ({len(bad)} check(s) failed)" if bad else "rehearsal: ROLLED BACK (pass --go to keep it)", flush=True)
                return 1 if bad else 0
            conn.commit()
            print(f"UNSTORED set {a.set_id}", flush=True)
            return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
