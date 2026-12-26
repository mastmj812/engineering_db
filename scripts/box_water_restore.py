"""BOX refresh of December 2026: replace the WATER of one stored run, and nothing else (water tied to gas, 2026-12-25).

    python -m scripts.box_water_restore --basin B --run-id N --water <dir> --old-water <full/B/water> --crosswalk <id_crosswalk_B.csv>
                                        --out <dir> [--commit]

Why: sql/41 called water that is a fixed multiple of GAS `measured`, and BOX water took such wells as measured analogs. The label
rule is corrected (sql/41 v2, box/water11); `--water` is the water rebuilt with it by scripts.box_water_run build on the SAME oil
build (base/run.pkl) the run was stored from. The run keeps its id, sticks, oil and gas.

One transaction; ROLLS BACK unless --commit, and on any failed check.

  refuses   a water build from uncommitted code, one built before the corrected rule or without the water / oil cap on analog
            wells (box/water11.WOR_CAP), one on another oil build or data-through,
            a crosswalk that is not the one stored with the run, a forecast stick without water in the new build.
  before    the run's stored water must equal `--old-water` (the build it was stored from), stick by stick. That makes the old
            build file the backup of what is deleted; the stream and analog rows are also written to --out.
  replaces  the run's water rows in box.pud_forecast_stream, box.pud_forecast_month, box.location_water_analog.
  records   disclosure.water.restore_26: date, reason, both builds, before / after per bench, the gas-tied counts of the build.
  checks    oil and gas stream rows unchanged (ordered md5 of every row) and their month rows unchanged (count + exact sum);
            one water row per forecast stick; 600 months per stick summing to its EUR within 0.1 %; >= 3 named analogs per stick;
            every analog of a measured cohort is labelled measured; no analog is a well the cap left out; per-bench water EUR =
            the build's.

Nothing here reads or writes box_econ (D13): Steven's prices on the run are stale on water once this commits, and he reprices.

!! --commit writes box.* on whatever DB_* points at: explicit authorization required. Container first.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pickle
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from box import basin as bsn

COVERED = "covered"
REL = 1e-9
REASON = ("water tied to gas: wells whose reported water is a fixed multiple of gas were labelled measured (sql/41 before v2) and used as "
          "measured-water analogs; rebuilt with the corrected label rule (sql/41 v2, box/water11) and with the water / oil cap on analog wells "
          "(see analog_water_to_oil_cap). Oil and gas unchanged")
ACCURACY_NOTE = ("the water accuracy lines of this block (steps 11 / 12a) were scored before the correction, on analog pools that included "
                 "gas-tied water; the holdouts are spent, so the lines are kept as scored and not re-scored")
# exact, plan-independent identity of the oil / gas stream rows
_OILGAS = ("SELECT stream, count(*), md5(string_agg(concat_ws(':', location_id, coverage, tier, params::text, lateral_mult, eur_haircut, eur_raw, "
           "prox_factor, calibration, eur, eur_per_kft, cum12, cum24), ',' ORDER BY location_id)) FROM box.pud_forecast_stream "
           "WHERE run_id = %s AND stream <> 'water' GROUP BY 1 ORDER BY 1")
_OILGAS_MONTHS = ("SELECT stream, count(*), sum(volume::numeric) FROM box.pud_forecast_month WHERE run_id = %s AND stream <> 'water' "
                  "GROUP BY 1 ORDER BY 1")


_STREAM_COLS = "run_id, location_id, coverage, stream, tier, params, lateral_mult, eur_haircut, eur_raw, prox_factor, calibration, eur, eur_per_kft, cum12, cum24"
_ANALOG_COLS = "run_id, location_id, coverage, api10, rank, dist_ft, state_code, water_label, first_production"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def candidates(forecast: dict[int, str], xw: pd.DataFrame) -> dict[int, int]:
    """location_id -> the candidate id the build files know the stick by, for every forecast location of the run. Raises when a
    forecast location is not in the crosswalk or the crosswalk is not one to one."""
    if xw["location_id"].duplicated().any() or xw["candidate_id"].duplicated().any():
        raise SystemExit("the id crosswalk is not one to one")
    m = dict(zip(xw["location_id"].astype(int), xw["candidate_id"].astype(int), strict=True))
    missing = sorted(set(forecast) - set(m))
    if missing:
        raise SystemExit(f"{len(missing)} forecast locations of the run are not in the crosswalk ({missing[:10]})")
    return {lid: m[lid] for lid in forecast}


def check_water(water: dict[int, dict[str, Any]], cand: dict[int, int], what: str) -> None:
    """Every forecast stick has a water record that did not fail."""
    gone = [c for c in cand.values() if c not in water]
    failed = [c for c in cand.values() if c in water and "failed" in water[c]]
    if gone or failed:
        raise SystemExit(f"{what}: {len(gone)} forecast sticks without a water record, {len(failed)} with a failed ratio ({(gone + failed)[:10]})")


def by_bench(water: dict[int, dict[str, Any]], cand: dict[int, int], bench: dict[int, str]) -> dict[str, dict[str, float]]:
    """bench -> sticks and water EUR (bbl) of a build over the run's forecast sticks."""
    out: dict[str, dict[str, float]] = {}
    for lid, c in cand.items():
        b = out.setdefault(bench[lid], {"sticks": 0, "water_eur_bbl": 0.0})
        b["sticks"] += 1
        b["water_eur_bbl"] += float(water[c]["row"]["eur"])
    return dict(sorted(out.items()))


def unmeasured_analogs(water: dict[int, dict[str, Any]], cand: dict[int, int]) -> int:
    """Analogs not labelled measured on a stick whose cohort is the measured one (the calculated fallback may hold any label)."""
    return sum(1 for c in cand.values() if water[c]["sel"].get("source") != "calculated_fallback"
               for x in water[c]["analogs"] if x["water_label"] != "measured")


def capped_analogs(water: dict[int, dict[str, Any]], cand: dict[int, int], wor_cap: dict[str, Any]) -> int:
    """Analogs of the run's forecast sticks that the build's own cap list names (must be none)."""
    out = {g: set(v["api10"]) for g, v in wor_cap["by_group"].items()}
    return sum(1 for c in cand.values() for x in water[c]["analogs"] if x["api10"] in out.get(water[c]["group"], set()))


def changed(old: dict[int, dict[str, Any]], new: dict[int, dict[str, Any]], cand: dict[int, int]) -> int:
    return sum(1 for c in cand.values() if [x["api10"] for x in old[c]["analogs"]] != [x["api10"] for x in new[c]["analogs"]])


def month_block(rid: int, lid: int, v: np.ndarray) -> bytes:
    return "".join(f"{rid}\t{lid}\twater\t{m}\t{x!r}\n" for m, x in enumerate(v.tolist(), start=1)).encode()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--basin", choices=(bsn.DELAWARE, bsn.MIDLAND), required=True)
    ap.add_argument("--run-id", type=int, required=True)
    ap.add_argument("--water", type=Path, required=True, help="the rebuilt water (a scripts.box_water_run build dir)")
    ap.add_argument("--old-water", type=Path, required=True, help="the water dir of the build the run was stored from")
    ap.add_argument("--crosswalk", type=Path, required=True, help="id_crosswalk_<basin>.csv the run's store wrote")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--commit", action="store_true")
    a = ap.parse_args(argv)
    from psycopg.types.json import Jsonb

    from etl.db import get_connection
    from scripts import box_water_run as bw

    t0 = time.time()
    basin, rid = a.basin, a.run_id
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.water / "water.pkl", "rb") as fh:
        N = pickle.load(fh)
    with open(a.old_water / "water.pkl", "rb") as fh:
        O = pickle.load(fh)
    new, old, meta = N["water"], O["water"], N["meta"]
    if meta["code_sha"].endswith("-dirty"):
        raise SystemExit(f"refusing: the water was built from uncommitted code ({meta['code_sha']})")
    if "gas_tied" not in meta:
        raise SystemExit("refusing: the water was built before the corrected label rule (no gas_tied block in its meta)")
    if "wor_cap" not in meta:
        raise SystemExit("refusing: the water was built without the water / oil cap on analog wells (no wor_cap block in its meta)")
    if meta.get("basin") != basin or O["meta"].get("basin") != basin:
        raise SystemExit(f"the water builds are {meta.get('basin')} / {O['meta'].get('basin')}, not {basin}")
    if meta["run_built_from"] != O["meta"]["run_built_from"] or str(meta["data_through"]) != str(O["meta"]["data_through"]):
        raise SystemExit("the two water builds are not on the same oil build and data-through")
    xw = pd.read_csv(a.crosswalk)
    fails: list[str] = []

    def ck(ok: bool, msg: str) -> None:
        print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
        if not ok:
            fails.append(msg)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            q = cur.execute
            print(f"target {q('select inet_server_addr(), inet_server_port(), current_database()').fetchone()}", flush=True)
            r = q("SELECT basin, is_record, code_sha, data_through::text, disclosure #>> '{store_26,id_crosswalk,sha256}', "
                  "disclosure #> '{water,restore_26}' FROM box.forecast_run WHERE run_id = %s", (rid,)).fetchone()
            if r is None or r[0] != basin:
                raise SystemExit(f"run {rid} is not a stored {basin} run")
            if r[5] is not None:
                raise SystemExit(f"run {rid} already carries a water re-store ({r[5].get('date')})")
            ck(r[2] == meta["run_built_from"] and r[3] == str(meta["data_through"]),
               f"the water is built on the run's own oil build and data-through ({r[2][:7]}, {r[3]}); record: {r[1]}")
            ck(r[4] == sha(a.crosswalk), "the crosswalk is the one stored with the run (sha256)")
            if fails:
                raise RuntimeError("inputs")
            fc = {int(i): b for i, b in q("SELECT location_id, formation_blueox FROM box.pud_forecast WHERE run_id = %s AND coverage = %s",
                                          (rid, COVERED)).fetchall()}
            cand = candidates(fc, xw)
            check_water(new, cand, "new water")
            check_water(old, cand, "old water")
            n = len(fc)
            # ---- before
            og, ogm = q(_OILGAS, (rid,)).fetchall(), q(_OILGAS_MONTHS, (rid,)).fetchall()
            cur_w = {int(i): (float(e), float(c12)) for i, e, c12 in q("SELECT location_id, eur, cum12 FROM box.pud_forecast_stream WHERE run_id = %s "
                                                                       "AND stream = 'water'", (rid,)).fetchall()}
            ck(set(cur_w) == set(fc), f"the run carries one water row per forecast stick now ({len(cur_w):,} = {n:,})")
            off = sum(1 for lid, c in cand.items() if lid not in cur_w or abs(cur_w[lid][0] / float(old[c]["row"]["eur"]) - 1) > REL)
            ck(off == 0, f"the stored water = the old build's, stick by stick ({off} off): the old build file is the backup of what is deleted")
            if fails:
                raise RuntimeError("before")
            for t, cols in (("pud_forecast_stream", _STREAM_COLS), ("location_water_analog", _ANALOG_COLS)):
                where = "AND stream = 'water'" if t == "pud_forecast_stream" else ""
                rows = q(f"SELECT {cols} FROM box.{t} WHERE run_id = %s {where} ORDER BY location_id", (rid,)).fetchall()
                pd.DataFrame(rows, columns=[c.strip() for c in cols.split(",")]).to_csv(a.out / f"before_{t}_run{rid}.csv.gz", index=False)
            b0, b1 = by_bench(old, cand, fc), by_bench(new, cand, fc)
            n_changed = changed(old, new, cand)
            # ---- replace
            for t, where in (("pud_forecast_month", "AND stream = 'water'"), ("location_water_analog", ""), ("pud_forecast_stream", "AND stream = 'water'")):
                q(f"DELETE FROM box.{t} WHERE run_id = %s {where}", (rid,))
            st, an = [], []
            for lid, c in cand.items():
                w, x = new[c], new[c]["row"]
                st.append((rid, lid, COVERED, "water", w["tier"], Jsonb(bw.w_json(w["params"] | {"flags": w["flags"]})), x["lateral_mult"], x["eur_haircut"],
                           x["eur_raw"], 1.0, 1.0, x["eur"], x["eur_per_kft"], x["cum12"], x["cum24"]))
                an += [(rid, lid, COVERED, y["api10"], y["rank"], y["dist_ft"], y["state_code"], y["water_label"], y["first_production"]) for y in w["analogs"]]
            cur.executemany("INSERT INTO box.pud_forecast_stream (run_id, location_id, coverage, stream, tier, params, lateral_mult, eur_haircut, eur_raw, "
                            "prox_factor, calibration, eur, eur_per_kft, cum12, cum24) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", st)
            with cur.copy("COPY box.pud_forecast_month (run_id, location_id, stream, month_no, volume) FROM STDIN") as cp:
                for lid, c in cand.items():
                    cp.write(month_block(rid, lid, np.asarray(new[c]["months"], float)))
            with cur.copy("COPY box.location_water_analog (run_id, location_id, coverage, api10, rank, dist_ft, state_code, water_label, first_production) "
                          "FROM STDIN") as cp:
                for row in an:
                    cp.write_row(row)
            block = {"date": dt.datetime.now(tz=dt.UTC).date().isoformat(), "reason": REASON, "accuracy_lines": ACCURACY_NOTE,
                     "label_rule": meta.get("label_rule"), "water_build": {"dir": a.water.as_posix(), "code_sha": meta["code_sha"], "built_at": meta["built_at"],
                                                                           "sha256": sha(a.water / "water.pkl")},
                     "replaced_build": {"dir": a.old_water.as_posix(), "code_sha": O["meta"]["code_sha"], "sha256": sha(a.old_water / "water.pkl")},
                     "sticks": n, "sticks_with_a_changed_analog_list": n_changed, "gas_tied_pool_wells": meta["gas_tied"],
                     "analog_water_to_oil_cap": {"cap": meta["wor_cap"]["cap"], "rule": meta["wor_cap"]["rule"],
                                                 "pool_wells_left_out": {g: {k: v for k, v in x.items() if k != "api10"}
                                                                         for g, x in meta["wor_cap"]["by_group"].items()}},
                     "by_bench": {b: {"sticks": int(b1[b]["sticks"]), "water_eur_bbl_before": b0[b]["water_eur_bbl"], "water_eur_bbl_after": b1[b]["water_eur_bbl"]}
                                  for b in b1},
                     "econ": "prices stored on this run before this date used the replaced water (box_econ is not touched here, D13)"}
            q("UPDATE box.forecast_run SET disclosure = jsonb_set(disclosure, '{water,restore_26}', %s::jsonb) WHERE run_id = %s", (Jsonb(bw.w_json(block)), rid))
            for t in ("pud_forecast_stream", "pud_forecast_month", "location_water_analog"):
                q(f"ANALYZE box.{t}")
            print(f"    water replaced on run {rid} ({time.time() - t0:.0f} s); identities", flush=True)
            # ---- after
            ck(q(_OILGAS, (rid,)).fetchall() == og, "oil / gas stream rows unchanged (count + ordered md5 of every row)")
            ck(q(_OILGAS_MONTHS, (rid,)).fetchall() == ogm, f"oil / gas month rows unchanged (count + exact sum per stream): {[(s, c) for s, c, _ in ogm]}")
            got = {int(i): float(e) for i, e in q("SELECT location_id, eur FROM box.pud_forecast_stream WHERE run_id = %s AND stream = 'water'", (rid,)).fetchall()}
            ck(set(got) == set(fc) and all(abs(got[lid] / float(new[c]["row"]["eur"]) - 1) < REL for lid, c in cand.items()),
               f"one water row per forecast stick, each EUR = the new build's ({len(got):,} = {n:,})")
            g = q("""WITH m AS MATERIALIZED (SELECT location_id, count(*) n, sum(volume) v FROM box.pud_forecast_month WHERE run_id = %s AND stream = 'water' GROUP BY 1)
                     SELECT count(*), count(*) FILTER (WHERE m.n <> 600 OR abs(m.v - s.eur) > 1e-3 * s.eur) FROM m JOIN box.pud_forecast_stream s
                     ON s.run_id = %s AND s.location_id = m.location_id AND s.stream = 'water'""", (rid, rid)).fetchone()
            ck(g[0] == n and g[1] == 0, f"every water stream: 600 months summing to its EUR within 0.1 % ({g[0]:,} sticks, {g[1]} off)")
            na = q("SELECT min(c), count(*), sum(c) FROM (SELECT count(*) c FROM box.location_water_analog WHERE run_id = %s GROUP BY location_id) x", (rid,)).fetchone()
            ck(na[0] is not None and na[0] >= 3 and na[1] == n and int(na[2]) == len(an), f">= 3 named water analogs on every forecast stick (min {na[0]}; {int(na[2] or 0):,} rows = the build's)")
            ca = capped_analogs(new, cand, meta["wor_cap"])
            ck(ca == 0, f"no analog is a well the build left out for water / oil above {meta['wor_cap']['cap']:g} ({ca} are)")
            um = unmeasured_analogs(new, cand)
            ck(um == 0, f"every analog of a measured cohort is labelled measured by the corrected rule ({um} not)")
            db = {b: float(v) for b, v in q("SELECT p.formation_blueox, sum(s.eur) FROM box.pud_forecast p JOIN box.pud_forecast_stream s USING (run_id, location_id) "
                                            "WHERE p.run_id = %s AND s.stream = 'water' GROUP BY 1", (rid,)).fetchall()}
            ck(set(db) == set(b1) and all(abs(db[b] / b1[b]["water_eur_bbl"] - 1) < REL for b in b1), f"per bench ({len(b1)}): water EUR = the new build's")
            live = q("SELECT count(DISTINCT a.api10) FROM box.location_water_analog a JOIN curated.water_data_quality v USING (api10) WHERE a.run_id = %s "
                     "AND v.water_calc_basis = 'gas'", (rid,)).fetchone()[0]
            print(f"    info analogs that curated.water_data_quality calls gas-tied TODAY (all data, not the run's data-through): {live}", flush=True)
            tot0, tot1 = sum(v["water_eur_bbl"] for v in b0.values()), sum(v["water_eur_bbl"] for v in b1.values())
            print(f"    water EUR {tot0 / 1e6:,.1f} -> {tot1 / 1e6:,.1f} MMbbl ({tot1 / tot0 - 1:+.1%}); {n_changed:,} of {n:,} sticks with a changed analog list", flush=True)
            for b in b1:
                print(f"      {b:8s} {int(b1[b]['sticks']):6,d}  {b0[b]['water_eur_bbl'] / 1e6:10,.1f} -> {b1[b]['water_eur_bbl'] / 1e6:10,.1f}  "
                      f"({b1[b]['water_eur_bbl'] / b0[b]['water_eur_bbl'] - 1:+.1%})", flush=True)
            (a.out / f"water_restore_run{rid}.json").write_text(json.dumps(bw.w_json(block | {"run_id": rid, "failed": fails,
                                                                                               "committed": bool(a.commit and not fails)}), indent=1), encoding="utf-8")
        if fails:
            conn.rollback()
            print(f"ROLLED BACK: {len(fails)} check(s) failed", flush=True)
            return 1
        if a.commit:
            conn.commit()
            print(f"COMMITTED water on run {rid} ({time.time() - t0:.0f} s)", flush=True)
        else:
            conn.rollback()
            print(f"rehearsal OK: rolled back (pass --commit to store) ({time.time() - t0:.0f} s)", flush=True)
    except RuntimeError as e:
        conn.rollback()
        print(f"ROLLED BACK at {e}: {fails}", flush=True)
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
