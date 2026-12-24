"""BOX refresh of December 2026, stage 5: the accepted forecast FILES of one basin stored as a box.forecast_run (sql/83).

    python -m scripts.box_refresh26_store --basin B --build <full/B> --set-id N --factors <report/B_factors.csv> --out <dir> [--commit]

`--build` is the folder scripts.box_refresh26_driver wrote for the basin (base/, prox/, forecast/, water/, density/). Nothing in it is
rebuilt or re-run: every number stored is read from those files. `--set-id` is the stick set the files' candidates were stored as
(scripts.box_sticks_run store --density): the survivors of the density step. One transaction; ROLLS BACK unless --commit, and on any
failed check. The run is stored NOT record (the flip is scripts.box_record23 flip, its own go).

  ids      the files carry the candidate ids of the rehearsal container. A stick is found in the live set by its NAME
           (<pad>-<bench>-<slot>, which the stick store proved equal to the density step's); the id crosswalk is written to --out
           and its digest stored with the run. A carried stick must keep its id.
  status   the status of each stick comes from the nightly's own judge (etl.box_recon), run read-only on the set: from
           curated.box_location_status when the set is the record and has been judged, else the judge is run here on the named set.
           producing = not in the run; conflict / crowded = not_covered_conflict; the rest are forecast or carry their refusal.
  rows     box.forecast_run, pud_forecast, pud_forecast_stream (oil, gas, water; eur = eur_raw x prox_factor x calibration),
           pud_forecast_month, location_analog, location_water_analog, pud_proximity (with the precedent flag), pud_proximity_parent.
           Every forecast stick is `covered`: the validated / provisional tier is retired (box/refresh26.py).

!! --commit writes box.* on whatever DB_* points at: explicit authorization required. Container first.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from box import basin as bsn
from box import production as pr
from box import prox_cont as pc
from box import record23 as rc
from box import refresh26 as r26

ROOT = Path(__file__).resolve().parent.parent
COVERED = "covered"
REFUSED = "not_covered_no_precedent"
CONFLICT = "not_covered_conflict"
NOT_DRILLABLE = ("conflict", "crowded")
REL = 1e-9
FILES = ("base/run.pkl", "prox/outcomes.csv.gz", "prox/pud_links.pkl", "forecast/sticks.csv.gz", "forecast/analogs.csv.gz", "forecast/months.npz",
         "forecast/summary.json", "water/water.pkl", "density/sticks_after_density.csv.gz", "density/density_log.csv", "density/density_summary.json")
_fails: list[str] = []


def ck(ok: bool, msg: str) -> None:
    print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
    if not ok:
        _fails.append(msg)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()


def _js(o: Any) -> Any:
    def d(v: Any) -> Any:
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.floating):
            return None if np.isnan(v) else float(v)
        if isinstance(v, np.ndarray):
            return v.tolist()
        if isinstance(v, (set, frozenset, tuple)):
            return list(v)
        return v.isoformat() if hasattr(v, "isoformat") else str(v)
    return json.loads(json.dumps(o, default=d).replace("NaN", "null"))


def status_of(q: Any, set_id: int) -> tuple[dict[int, str], str]:
    """location_id -> producing / conflict / crowded / open / permitted / pending, and where it was read."""
    from etl import box_recon as br

    rec = q("SELECT is_record FROM box.location_set WHERE set_id = %s", (set_id,)).fetchone()[0]
    n = q("SELECT count(*) FROM box.location_stick WHERE set_id = %s", (set_id,)).fetchone()[0]
    if rec and q("SELECT to_regclass('curated.box_location_status')").fetchone()[0] is not None:
        rows = q("SELECT location_id, CASE WHEN crowded THEN 'crowded' ELSE status END FROM curated.box_location_status WHERE set_id = %s", (set_id,)).fetchall()
        if len(rows) == n:
            run = q("SELECT max(run_id) FROM curated.box_location_status WHERE set_id = %s", (set_id,)).fetchone()[0]
            return {int(a): b for a, b in rows}, f"curated.box_location_status (meta.box_recon_run {run}, {br.VERSION})"
    q(f"SET LOCAL statement_timeout = '{br.TIMEOUT}'")
    rows = q("SELECT j.location_id, CASE WHEN j.crowded THEN 'crowded' ELSE j.status END FROM (" + br.judge_sql([set_id]) + ") j").fetchall()
    q("SET LOCAL statement_timeout = 0")  # the judge's limit must not ride on into the store's long copies (found in the stage5 rehearsal)
    if len(rows) != n:
        raise SystemExit(f"the judge returned {len(rows)} rows for the {n} sticks of set {set_id}")
    return {int(a): b for a, b in rows}, f"etl.box_recon.judge_sql([{set_id}]) at the store ({br.VERSION}); the set was {'the record, not yet judged' if rec else 'not yet the record'}"


def month_block(rid: int, lid: int, stream: str, v: np.ndarray) -> bytes:
    return "".join(f"{rid}\t{lid}\t{stream}\t{m}\t{x!r}\n" for m, x in enumerate(v.tolist(), start=1)).encode()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--basin", choices=(bsn.DELAWARE, bsn.MIDLAND), required=True)
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--set-id", type=int, required=True)
    ap.add_argument("--factors", type=Path, required=True, help="report/<basin>_factors.csv: the paired F(k) per bench published with the run")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args(argv)
    from psycopg.types.json import Jsonb

    from etl.db import get_connection
    from scripts import box_pud_run as bp
    from scripts import box_record23 as rec
    from scripts import box_water_run as bw

    t0 = time.time()
    basin, B = a.basin, a.build
    dirty = _git("status", "--porcelain", "--", "box", "scripts/box_refresh26_store.py", "scripts/box_record23.py", "etl/box_recon.py", "sql/83_box_refresh26.sql")
    if dirty and not a.allow_dirty:
        raise SystemExit(f"code not committed:\n{dirty}")
    code_sha = _git("rev-parse", "HEAD")
    a.out.mkdir(parents=True, exist_ok=True)

    # ---- the files, as accepted
    digests = {n: sha(B / n) for n in FILES}
    f = pd.read_csv(B / "density" / "sticks_after_density.csv.gz", low_memory=False)
    summ = json.loads((B / "forecast" / "summary.json").read_text(encoding="utf-8"))
    dsum = json.loads((B / "density" / "density_summary.json").read_text(encoding="utf-8"))
    if set(f["basin"]) != {basin} or summ["basin"] != basin or summ.get("pilot"):
        raise SystemExit(f"{B}: not the full {basin} build")
    with open(B / "base" / "run.pkl", "rb") as fh:
        A = pickle.load(fh)
    run, u = A["run"], A["universe"].set_index("stick_id")
    fit = {int(x["stick_id"]): (x, r) for x, r in zip(A["locs"], A["results"], strict=True)}
    del A
    oc = pd.read_csv(B / "prox" / "outcomes.csv.gz", low_memory=False).set_index("stick_id")
    with open(B / "prox" / "pud_links.pkl", "rb") as fh:
        links = pickle.load(fh)
    z = np.load(B / "forecast" / "months.npz")
    mrow = {int(s): i for i, s in enumerate(z["stick_id"])}
    mon = {s: z[s] for s in r26.STREAMS}
    an = pd.read_csv(B / "forecast" / "analogs.csv.gz", dtype={"api10": str})
    with open(B / "water" / "water.pkl", "rb") as fh:
        water = pickle.load(fh)["water"]
    fk = pd.read_csv(a.factors)
    print(f"{basin}: files read ({time.time() - t0:.0f} s): {len(f):,} candidates, {int(f['forecast'].sum()):,} forecast, {int(f['density_dropped'].sum()):,} dropped by "
          f"the density step", flush=True)
    if run["code_sha"] != summ["code_sha"] or str(run["data_through"]) != summ["data_through"] or len(run["report_version"]) != 1:
        raise SystemExit("the base build and the derive do not agree on code, data-through or vintage")
    surv = f[~f["density_dropped"].astype(bool)].copy()

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            q = cur.execute
            print(f"target {q('select inet_server_addr(), inet_server_port(), current_database()').fetchone()}", flush=True)
            if q("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'box' AND table_name = 'pud_forecast_stream' AND column_name = 'calibration'").fetchone()[0] != 1:
                raise SystemExit("box.pud_forecast_stream.calibration does not exist here: sql/83 is not applied")
            s = q("SELECT basin, is_record, inputs #>> '{density,sha256,sticks_after_density.csv.gz}', (counts->>'sticks')::int, generator_version "
                  "FROM box.location_set WHERE set_id = %s", (a.set_id,)).fetchone()
            ck(s is not None and s[0] == basin, f"set {a.set_id} is a stored {basin} stick set ({None if s is None else s[4]})")
            if _fails:
                raise RuntimeError("set")
            ck(s[2] == digests["density/sticks_after_density.csv.gz"], "the set was stored from THIS build's density step (sha256 of sticks_after_density.csv.gz)")
            # ---- ids: by name
            live = {n: (int(i), float(ll), float(tv), int(fs)) for n, i, ll, tv, fs in q(
                "SELECT k.well_name, k.location_id, k.completed_lateral_ft, k.target_tvd_ft, l.first_seen_set FROM box.location_stick k JOIN box.location l "
                "USING (location_id) WHERE k.set_id = %s", (a.set_id,)).fetchall()}
            ck(set(live) == set(surv["well_name"]) and len(live) == s[3], f"the set's sticks = the survivors of the density step, by name ({len(live):,} = {len(surv):,})")
            if _fails:
                raise RuntimeError("names")
            surv["location_id"] = [live[n][0] for n in surv["well_name"]]
            carried = np.array([live[n][3] < a.set_id for n in surv["well_name"]])
            ck(bool((surv.loc[carried, "location_id"] == surv.loc[carried, "stick_id"]).all()),
               f"every carried stick keeps the id the files know it by ({int(carried.sum()):,} carried; {int((~carried).sum()):,} new ids issued here)")
            ck(bool((np.abs(surv["lateral_ft"].to_numpy() - np.array([live[n][1] for n in surv["well_name"]])) < 0.06).all()
                    and (np.abs(surv["target_tvd_ft"].to_numpy() - np.array([live[n][2] for n in surv["well_name"]])) < 0.06).all()),
               "each stick's completed lateral and target TVD in the set = the files' (0.05 ft)")
            lid = dict(zip(surv["stick_id"].astype(int), surv["location_id"].astype(int), strict=True))
            xw = surv[["stick_id", "location_id", "well_name", "pad_id", "formation_blueox"]].rename(columns={"stick_id": "candidate_id"})
            xw.to_csv(a.out / f"id_crosswalk_{basin}.csv", index=False)
            xw_sha = sha(a.out / f"id_crosswalk_{basin}.csv")
            # ---- status
            st, st_src = status_of(q, a.set_id)
            surv["status"] = [st[i] for i in surv["location_id"]]
            by_status = surv["status"].value_counts().to_dict()
            print(f"    status ({st_src}): {by_status}", flush=True)
            fc0 = surv["forecast"].astype(bool)
            out_prod = surv["status"] == "producing"
            conf = surv["status"].isin(NOT_DRILLABLE)
            surv["cov"] = np.where(conf, CONFLICT, np.where(fc0, COVERED, REFUSED))
            other = surv[~fc0 & ~surv["reason"].astype(str).str.startswith("no_forecast_")]
            if len(other):
                raise SystemExit(f"{len(other)} sticks without a forecast for a reason this store does not know: {other['reason'].value_counts().to_dict()}")
            S = surv[~out_prod].copy()
            F = S[S["cov"] == COVERED]
            print(f"    in the run {len(S):,} (producing, left out: {int(out_prod.sum())}); forecast {len(F):,}; refused {int((S['cov'] == REFUSED).sum()):,}; "
                  f"conflict / crowded {int((S['cov'] == CONFLICT).sum()):,} of which had a forecast {int((conf & fc0).sum()):,}", flush=True)

            # ---- the run row
            rv = run["report_version"][0]
            _, rule = rc.d150(basin)
            table_ref = f"D150 {basin} {rule} F_rule, level NOT applied (refresh 2026-12) prox_cont {pc.DIGEST[:16]}"
            bb = run["by_bench"]
            jb = {c: bp._jsonable({**run[c], "by_bench": {b: x[c] for b, x in bb.items()}}) for c in ("haircut", "calendar_factor")}
            disc = {**_js(run["disclosure"]), "by_bench": {b: _js(x["disclosure"]) for b, x in bb.items()},
                    "method_26": summ["method"], "calibration_26": summ["calibration_26"],
                    "calendar_factor_paired_26": {"note": "F(k) of the folds the calibration was measured with: quote the calibration with THIS F(k) (a pair). Uncapped; "
                                                          "above 1.0 on some gas benches. Published, never applied (D63)",
                                                  "source": a.factors.as_posix(), "sha256": sha(a.factors),
                                                  "by_bench": {b: {r.stream: {"Fk12_pair": float(r.Fk12_pair), "Fk24_pair": float(r.Fk24_pair), "calibration": float(r.calibration),
                                                                              "wells_12": int(r.n12), "wells_24": int(r.n24)} for r in g.itertuples()}
                                                               for b, g in fk.groupby("bench")}},
                    "proximity": {"table_ref": table_ref, "decisions": "D150 curve without its level (refresh 2026-12)", "gas_exponent": r26.GAS_PROX_EXPONENT[basin],
                                  "method": "oil x F_rule of the D150 curve, level not applied; gas x F_rule ^ gas_exponent; refusals stand only near a producer",
                                  # every measured stick by outcome, forecast and refused alike (the shape erebor's proximity note reads)
                                  "counts": S.loc[S["cov"] != CONFLICT, "outcome"].value_counts().to_dict(),
                                  "far_parent_refusals_forecast": int(F["far_parents_only"].astype(bool).sum()),
                                  "local_precedent_flag": F["precedent"].value_counts().to_dict()},
                    "store_26": {"build": B.as_posix(), "build_code_sha": run["code_sha"], "store_code_sha": code_sha, "files_sha256": digests,
                                 "candidate_set": {"container_set_id": run["location_set_id"], "sticks": len(f)}, "location_set_id": a.set_id,
                                 "density": {k: v for k, v in dsum.items() if k not in ("seconds", "by_bench")},
                                 "id_crosswalk": {"file": f"id_crosswalk_{basin}.csv", "sha256": xw_sha, "carried_same_id": int(carried.sum()), "new_ids": int((~carried).sum())},
                                 "status": {"source": st_src, "by_status": by_status, "producing_not_in_run": int(out_prod.sum()),
                                            "not_drillable": list(NOT_DRILLABLE), "forecast_sticks_made_not_covered": int((conf & fc0).sum())},
                                 "coverage": "every forecast stick is `covered`: the validated / provisional tier is retired (one calibration per bench)",
                                 "departs_from_21d": summ.get("departs_from_21d")},
                    "water": bw.disclosure_json()}
            notes = (f"BOX refresh 2026-12 ({r26.NAME}): forecast = analog cohort x lateral x proximity x one calibration per bench; no walk-forward haircut, no D150 "
                     f"level, no tier. Oil x F_rule, gas x F_rule ^ {r26.GAS_PROX_EXPONENT[basin]:g}, water = D107 ratio on the raw cohort x lateral oil. Locations = BOX "
                     f"sticks of set {a.set_id} (the candidates of generator {s[4]} that survive the density step {dsum['version']}; {dsum['sticks_dropped']} dropped). "
                     f"Analog lists {r26.POOL_DIRS[basin]} (live tags). Stored from the accepted files of build {run['code_sha'][:7]}, data through {run['data_through']}; "
                     "uptime-free volumes, F(k) published not applied (D63); no economics")
            rid = q("INSERT INTO box.forecast_run (basin, spec, code_sha, engine_sha, dealintake_config, report_version, data_through, haircut, calendar_factor, "
                    "disclosure, extents, counts, notes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING run_id",
                    (basin, pr.SPEC, run["code_sha"], run["engine_sha"], run["dealintake_config"], rv, run["data_through"], Jsonb(jb["haircut"]),
                     Jsonb(jb["calendar_factor"]), Jsonb(_js(disc)), Jsonb({str(k): int(v) for k, v in u.groupby("bench")["extent_id"].first().dropna().items()}),
                     Jsonb({}), notes)).fetchone()[0]

            # ---- rows
            pf, st_rows, months, an_rows, wan_rows = [], [], [], [], []
            for w in S.itertuples():
                sid, L = int(w.stick_id), int(w.location_id)
                r, (loc, res) = u.loc[sid], fit[sid]
                fc, srch = w.cov == COVERED, w.cov != CONFLICT
                pf.append((rid, L, L, basin, r["bench"], r["formation_blueox"], w.status, w.cov, bool(r["inside_extent"]), int(r["extent_id"]), r["pad_name"],
                           float(r["ll_ft"]), loc["lateral_ft"] if fc else None, loc["planned_spacing_ft"] if fc else None, loc["spacing_source"] if fc else None,
                           res["search_mode"] if srch else None, res["radius_mi"] if srch else None, pr.radius_class(res["radius_mi"]) if srch else None,
                           res["n_analogs"] if srch else None, res["short_lateral"] if fc else None,
                           list(res["flags"]) + pr.bound_flags(res.get("streams", {}), loc.get("near_pdp_ft")), f"pad:{r['pad_name']}" if fc and r["pad_name"] else None))
                if not fc:
                    continue
                kft = loc["lateral_ft"] / 1000.0
                for sname in r26.STREAMS:
                    x = res["streams"][sname]
                    eur, raw, prox, cal = (float(getattr(w, f"{sname}_{k}")) for k in ("eur", "eur_raw", "proximity", "calibration"))
                    v = mon[sname][mrow[sid]]
                    if abs(float(v.sum()) / eur - 1) > REL or abs(raw / float(x["eur_raw"]) - 1) > REL:
                        raise SystemExit(f"stick {sid} {sname}: months / raw EUR do not agree with the sticks file")
                    st_rows.append((rid, L, COVERED, sname, None, Jsonb(_js(x["params"])), res["lateral_mult"], 1.0, raw, prox, cal, eur, eur / kft,
                                    float(getattr(w, f"{sname}_cum12")), float(getattr(w, f"{sname}_cum24"))))
                    months.append((L, sname, v))
                wr = water[sid]
                if "failed" in wr:
                    raise SystemExit(f"stick {sid}: no water in the build")
                x = wr["row"]
                st_rows.append((rid, L, COVERED, "water", wr["tier"], Jsonb(bw.w_json(wr["params"] | {"flags": wr["flags"]})), x["lateral_mult"], x["eur_haircut"],
                                x["eur_raw"], 1.0, 1.0, x["eur"], x["eur_per_kft"], x["cum12"], x["cum24"]))
                months.append((L, "water", np.asarray(wr["months"], float)))
                for y in wr["analogs"]:
                    wan_rows.append((rid, L, COVERED, y["api10"], y["rank"], y["dist_ft"], y["state_code"], y["water_label"], y["first_production"]))
            fids = set(F["stick_id"].astype(int))
            ana = an[an["stick_id"].isin(fids)]
            an_rows = [(rid, lid[int(r.stick_id)], COVERED, r.api10, int(r.rank), float(r.dist_ft), None if pd.isna(r.lateral_ft) else float(r.lateral_ft),
                        None if pd.isna(r.first_production) else r.first_production, bool(r.transfer)) for r in ana.itertuples()]
            with cur.copy("COPY box.pud_forecast (run_id, location_id, stick_id, basin, bench, formation_blueox, recon_status, coverage, inside_extent, "
                          "extent_id, pad_name, lateral_ft, completed_lateral_ft, planned_spacing_ft, spacing_source, search_mode, radius_mi, radius_class, "
                          "n_analogs, short_lateral, flags, workup_ref) FROM STDIN") as cp:
                for row in pf:
                    cp.write_row(row)
            q("ANALYZE box.pud_forecast")  # the child tables' foreign-key checks need statistics for this run's uncommitted rows
            # proximity (its CHECKs fail in seconds, before the slow month copy)
            px = oc.loc[S.loc[S["cov"] != CONFLICT, "stick_id"]].reset_index()
            px["location_id"] = px["stick_id"].map(lid).astype("int64")
            px["coverage"] = px["stick_id"].map(S.set_index("stick_id")["cov"])
            px["factor"] = px["F_rule"].astype(float)
            px["label"], px["table_ref"] = None, table_ref
            px["far_parents_only"] = px["far_parents_only"].astype(bool)
            px["zone_parents"] = px["zone_fills"]
            for c in ("n_permit_parents", "n_recent_producers"):  # not measured by the D150 measure: the columns' default
                if c not in px:
                    px[c] = 0
            for c in rec.PROX_COLS:
                if c not in px:
                    px[c] = None
            for c in (*rec.PROX_INT_COLS, "precedent_wells", "zone_parents"):
                px[c] = pd.to_numeric(px[c]).round().astype("Int64")
            for c in ("flanked_same", "flanked_topfill", "flanked_underfill"):
                px[c] = px[c].fillna(False).astype(bool)
            px = px.astype(object).where(px.notna(), None)
            pcols = [*rec.PROX_COLS, "far_parents_only", "precedent", "precedent_wells", "zone_parents", "zone_side"]
            rec._copy(cur, "box.pud_proximity", ["run_id", *pcols], px.assign(run_id=rid))
            par = rec.named_parents(links, basin)
            par = par[par["location_id"].isin(fids)].copy()
            n_par_by = par.groupby("location_id").size()
            par["location_id"] = par["location_id"].map(lid).astype("int64")
            rec._copy(cur, "box.pud_proximity_parent", ["run_id", *rec.PARENT_COLS], par.assign(run_id=rid))
            cur.executemany("INSERT INTO box.pud_forecast_stream (run_id, location_id, coverage, stream, tier, params, lateral_mult, eur_haircut, eur_raw, prox_factor, "
                            "calibration, eur, eur_per_kft, cum12, cum24) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", st_rows)
            q("ANALYZE box.pud_forecast_stream")
            print(f"    run {rid}: locations, proximity, parents, streams written ({time.time() - t0:.0f} s); months ...", flush=True)
            with cur.copy("COPY box.pud_forecast_month (run_id, location_id, stream, month_no, volume) FROM STDIN") as cp:
                for L, sname, v in months:
                    cp.write(month_block(rid, L, sname, v))
            print(f"    months written ({time.time() - t0:.0f} s)", flush=True)
            with cur.copy("COPY box.location_analog (run_id, location_id, coverage, api10, rank, dist_ft, lateral_ft, first_production, transfer) FROM STDIN") as cp:
                for row in an_rows:
                    cp.write_row(row)
            with cur.copy("COPY box.location_water_analog (run_id, location_id, coverage, api10, rank, dist_ft, state_code, water_label, first_production) "
                          "FROM STDIN") as cp:
                for row in wan_rows:
                    cp.write_row(row)
            q("UPDATE box.forecast_run SET counts = (SELECT jsonb_object_agg(coverage, n) FROM (SELECT coverage, count(*) n FROM box.pud_forecast "
              "WHERE run_id = %(r)s GROUP BY 1) c) WHERE run_id = %(r)s", {"r": rid})
            for t in ("pud_forecast", "pud_forecast_stream", "pud_forecast_month", "location_analog", "location_water_analog", "pud_proximity", "pud_proximity_parent"):
                q(f"ANALYZE box.{t}")
            print(f"    rows written + analyzed ({time.time() - t0:.0f} s); identities", flush=True)

            # ---- identities: the database against the files
            n = len(F)
            got = dict(q("SELECT coverage, count(*) FROM box.pud_forecast WHERE run_id = %s GROUP BY 1", (rid,)).fetchall())
            ck(sum(got.values()) == len(S) == len(live) - int(out_prod.sum()), f"run rows = the set's sticks - producing ({sum(got.values()):,} = {len(live):,} - {int(out_prod.sum())})")
            ck(got.get(COVERED, 0) == n and got.get(REFUSED, 0) == int((S["cov"] == REFUSED).sum()) and got.get(CONFLICT, 0) == int((S["cov"] == CONFLICT).sum()),
               f"by class {got}")
            ck(q("SELECT count(*) FROM box.pud_forecast p WHERE p.run_id = %s AND NOT EXISTS (SELECT 1 FROM box.location_stick k WHERE k.set_id = %s "
                 "AND k.location_id = p.location_id)", (rid, a.set_id)).fetchone()[0] == 0, f"every location of the run is a stick of set {a.set_id}")
            ck(q("SELECT count(*) FROM box.pud_forecast p JOIN box.location_set_dropped d ON d.set_id = %s AND d.prev_location_id = p.location_id WHERE p.run_id = %s",
                 (a.set_id, rid)).fetchone()[0] == 0, "no candidate the density step dropped is in the run")
            sr = {r[0]: r[1:] for r in q("SELECT stream, count(*), sum(eur), sum(eur_raw), count(*) FILTER (WHERE eur_haircut <> 1) FROM box.pud_forecast_stream "
                                          "WHERE run_id = %s GROUP BY 1", (rid,)).fetchall()}
            for sname in r26.STREAMS:
                want = float(F[f"{sname}_eur"].sum())
                ck(sr[sname][0] == n and abs(float(sr[sname][1]) / want - 1) < REL and sr[sname][3] == 0,
                   f"{sname}: {sr[sname][0]:,} stream rows = forecast sticks; EUR {float(sr[sname][1]) / 1e6:,.3f} MM = the files' {want / 1e6:,.3f}; no haircut")
            wwant = float(sum(water[int(i)]["row"]["eur"] for i in F["stick_id"]))
            ck(sr["water"][0] == n and abs(float(sr["water"][1]) / wwant - 1) < REL, f"water: {sr['water'][0]:,} rows; EUR {float(sr['water'][1]) / 1e6:,.3f} MM bbl = the files'")
            bench = {r[0]: (r[1], float(r[2]), float(r[3])) for r in q(
                "SELECT p.formation_blueox, count(*), sum(s.eur) FILTER (WHERE s.stream = 'oil'), sum(s.eur) FILTER (WHERE s.stream = 'gas') FROM box.pud_forecast p "
                "JOIN box.pud_forecast_stream s USING (run_id, location_id) WHERE p.run_id = %s AND s.stream IN ('oil', 'gas') GROUP BY 1", (rid,)).fetchall()}
            fb = F.groupby("formation_blueox").agg(n=("stick_id", "size"), oil=("oil_eur", "sum"), gas=("gas_eur", "sum"))
            ck(set(bench) == set(fb.index) and all(bench[b][0] == 2 * int(r.n) and abs(bench[b][1] / r.oil - 1) < REL and abs(bench[b][2] / r.gas - 1) < REL
                                                   for b, r in fb.iterrows()), f"per bench ({len(fb)}): sticks, oil EUR and gas EUR = the files'")
            cal = r26.calibration()
            bad = q("SELECT count(*) FROM box.pud_forecast_stream s JOIN box.pud_forecast p USING (run_id, location_id) JOIN (SELECT * FROM jsonb_each((SELECT disclosure "
                    "#> '{calibration_26,factors}' FROM box.forecast_run WHERE run_id = %(r)s))) c(bench, v) ON c.bench = p.formation_blueox WHERE s.run_id = %(r)s "
                    "AND s.stream IN ('oil', 'gas') AND abs(s.calibration - (c.v #>> ARRAY[s.stream, 'factor'])::float8) > 1e-12", {"r": rid}).fetchone()[0]
            ck(bad == 0 and all(abs(float(cal[(basin, b, 'oil')]["factor"]) - float(F.loc[F["formation_blueox"] == b, "oil_calibration"].iloc[0])) < 1e-12 for b in fb.index),
               "every stream's calibration = its bench's factor in the run's calibration block = the table approved 2026-12-22")
            g = q("""WITH m AS MATERIALIZED (SELECT location_id, stream, count(*) n, sum(volume) v FROM box.pud_forecast_month WHERE run_id = %s GROUP BY 1, 2)
                     SELECT count(*), count(*) FILTER (WHERE m.n <> 600 OR abs(m.v - s.eur) > 1e-3 * s.eur) FROM m JOIN box.pud_forecast_stream s
                     ON s.run_id = %s AND s.location_id = m.location_id AND s.stream = m.stream""", (rid, rid)).fetchone()
            ck(g[0] == 3 * n and g[1] == 0, f"every stream: 600 months summing to its EUR within 0.1 % ({g[0]:,} groups, {g[1]} off)")
            ck(q("SELECT count(*) FROM box.pud_proximity x JOIN box.pud_forecast_stream s ON s.run_id = x.run_id AND s.location_id = x.location_id AND s.stream = 'oil' "
                 "WHERE x.run_id = %s AND abs(s.prox_factor - x.factor) > 1e-12", (rid,)).fetchone()[0] == 0, "oil prox_factor = pud_proximity.factor on every forecast stick")
            ge = r26.GAS_PROX_EXPONENT[basin]
            ck(q("SELECT count(*) FROM box.pud_forecast_stream o JOIN box.pud_forecast_stream g2 USING (run_id, location_id) WHERE o.run_id = %s AND o.stream = 'oil' "
                 "AND g2.stream = 'gas' AND abs(g2.prox_factor - power(o.prox_factor, %s)) > 1e-12", (rid, ge)).fetchone()[0] == 0, f"gas prox_factor = oil's ^ {ge:g}")
            npx = q("SELECT count(*), count(*) FILTER (WHERE far_parents_only), count(precedent) FROM box.pud_proximity WHERE run_id = %s", (rid,)).fetchone()
            ck(npx[0] == len(S) - int((S["cov"] == CONFLICT).sum()) and npx[1] >= int(F["far_parents_only"].astype(bool).sum()) and npx[2] == npx[0],
               f"proximity rows = forecast + refused sticks ({npx[0]:,}); far-parent refusals forecast {int(F['far_parents_only'].astype(bool).sum()):,}; every row carries the precedent flag")
            na = q("SELECT count(*), count(DISTINCT location_id) FROM box.location_analog WHERE run_id = %s", (rid,)).fetchone()
            ck(na[0] == len(ana) and na[1] == n, f"analog rows = the files' for the forecast sticks ({na[0]:,}; {na[1]:,} sticks)")
            npar = q("SELECT count(*) FROM box.pud_proximity_parent WHERE run_id = %s", (rid,)).fetchone()[0]
            want_par = F.set_index("stick_id")["n_parents"].astype(int)
            same = n_par_by.reindex(want_par.index).fillna(0).astype(int)
            ck(npar == len(par) and bool((same == want_par).all()), f"named parents {npar:,}; each stick's count = the number its factor was computed from")
            nw = q("SELECT count(DISTINCT location_id) FROM box.location_water_analog WHERE run_id = %s", (rid,)).fetchone()[0]
            ck(nw == n, f"water analogs on every forecast stick ({nw:,})")
            ck(q("SELECT is_record FROM box.forecast_run WHERE run_id = %s AND basin = %s", (rid, basin)).fetchone()[0] is False, f"run {rid} is stored NOT record")
            rep = {"basin": basin, "run_id": int(rid), "set_id": a.set_id, "target": str(q("select current_database()").fetchone()[0]), "counts": got,
                   "status": by_status, "status_source": st_src, "oil_mmbbl": float(F["oil_eur"].sum() / 1e6), "gas_bcf": float(F["gas_eur"].sum() / 1e6),
                   "lateral_ft": float(F["lateral_ft"].sum()), "month_rows": 3 * 600 * n, "seconds": round(time.time() - t0), "failed": list(_fails),
                   "committed": bool(a.commit and not _fails)}
            (a.out / f"store_{basin}.json").write_text(json.dumps(_js(rep), indent=1), encoding="utf-8")
        if _fails:
            conn.rollback()
            print(f"ROLLED BACK: {len(_fails)} check(s) failed", flush=True)
            return 1
        if a.commit:
            conn.commit()
            print(f"COMMITTED run {rid} (not record) ({time.time() - t0:.0f} s)", flush=True)
        else:
            conn.rollback()
            print(f"rehearsal OK: rolled back (pass --commit to store) ({time.time() - t0:.0f} s)", flush=True)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
