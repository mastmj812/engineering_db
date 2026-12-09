"""Score the BOX sticks flow-unit screen on a fresh pull and store the flag (sql/81; design STEP3_DESIGN.md).

Three modes, from least to most:

    (default)    READ-ONLY. Pull the record stick sets, their status and the wells into --cache (a fresh pull when the
                 directory is empty, the cached pull otherwise), score the rule, build the rows, run every check that
                 needs no table, and compare with the scored result in --scored. Writes files only.
    --rehearse   the above, then the inserts and the in-database checks in ONE transaction that is ROLLED BACK.
    --store      the above, committed, then a read-back on a second connection.

--check (read-only): the stored record screens against tonight's status: flagged sticks that left inventory, flagged
windows whose DSU gained a producer since the pull.

!! --rehearse and --store write to the shared warehouse (schema box): explicit authorization required for each.
The tables must exist (scripts.apply_box_stick_screen). The store keeps the previous record screen of a basin and
moves is_record to the new one. No stick, forecast, econ or inventory row is changed. From repo root:
    python -m scripts.box_stick_screen_store --cache runs/stick_screen/<date> --out runs/stick_screen/<date> [--rehearse | --store]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from box.sticks import flow_units as fu
from box.sticks import screen_store as ss
from scripts import box_sticks_flow_screen as sc
from scripts import box_sticks_flow_units as s1

ROOT = Path(__file__).resolve().parent.parent
SCORED = ROOT / "docs" / "box_sticks" / "flow-units-2026-12-08" / "flow_unit_3"
BAND = 0.10                    # the fresh pull's flagged-stick count must be within this share of the scored count
SHARE_PCT = (1.0, 8.0)         # flagged share of inventory laterals per basin (bar H5)
LEFT_INVENTORY_MAX = 0.005     # flagged sticks no longer inventory at the store, as a share (status moves nightly)
_WCOLS = ("pad_id", "pass_no", "benches", "top_tvd_ft", "laterals", "per_section", "cap_per_section", "laterals_over", "cap_pad_id", "cap_dsus",
          "cap_radius_mi", "flagged_bench", "flagged_sticks", "alternate_benches", "alternate_clears", "choice", "reason")
_fail = 0


def _check(ok: bool, msg: str) -> None:
    global _fail
    print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
    _fail += 0 if ok else 1


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()


def pulled_at(cache: Path) -> dt.datetime:
    """The stamp of the pull in `cache`: written before a fresh pull starts, read back afterwards."""
    f = cache / "pulled_at.txt"
    if not f.exists():
        if cache.exists() and any(cache.glob("*.pkl")):
            raise SystemExit(f"{cache} holds a pull with no pulled_at.txt: use an empty directory for a fresh pull")
        cache.mkdir(parents=True, exist_ok=True)
        f.write_text(dt.datetime.now(dt.timezone.utc).isoformat(), encoding="utf-8")
    return dt.datetime.fromisoformat(f.read_text(encoding="utf-8").strip())


def score(cache: Path, rule: str) -> dict:
    """Pull (or read the cached pull), score twice, build the rows per basin."""
    cfg = fu.RULES[rule]
    stamp = pulled_at(cache)
    P = s1.pull(cache)
    L = s1.laterals(P)
    kw = {"tol": cfg["tol"], "rank": cfg["rank"], "pooled": cfg["targets"], "rule": cfg}
    F, log, dsu = sc.screen(L, P, **kw)
    F2, log2, _ = sc.screen(L, P, **kw)
    box = P["box"]
    inv = L[(L["kind"] == "stick") & L["inventory"] & L["in_section"]]
    legs_all = inv.groupby("id").size()
    legs_all.index = legs_all.index.astype("int64")
    legs_fl = F.groupby("location_id").size()
    sticks = F.drop_duplicates("location_id").merge(box[["location_id", "set_id", "inventory", "n_legs"]], on="location_id", how="left")
    basins = {}
    for b in sorted(set(box["basin"])):
        sets = sorted(set(box.loc[box["basin"] == b, "set_id"]))
        if len(sets) != 1:
            raise SystemExit(f"{b}: {len(sets)} record stick sets in the pull, expected 1")
        sb_ = sticks[sticks["basin"] == b]
        lg = log[log["basin"] == b].sort_values("step").to_dict("records") if len(log) else []
        per = sb_.groupby(["pad_id", "code"]).size()
        windows = ss.window_rows(lg, {(int(p), c): int(n) for (p, c), n in per.items()})
        rows = ss.stick_rows([(int(r.location_id), int(r.pad_id), r.code) for r in sb_.itertuples()], windows, int(sets[0]))
        inv_b = int((box["inventory"].astype(bool) & (box["basin"] == b)).sum())
        lat = int((inv["basin"] == b).sum())
        basins[b] = {"set_id": int(sets[0]), "windows": windows, "sticks": rows,
                     "counts": {"inventory_sticks": inv_b, "flagged_sticks": len(rows), "dsus_flagged": len({w["pad_id"] for w in windows}), "windows": len(windows),
                                "inventory_laterals": lat, "flagged_laterals": int((F["basin"] == b).sum())},
                     "choices": dict(pd.Series([w["choice"] for w in windows]).value_counts()) if windows else {}}
    digest = [hashlib.sha256(pd.util.hash_pandas_object(f.sort_values(["location_id", "x_ft"]), index=False).to_numpy().tobytes()).hexdigest() for f in (F, F2)]
    return {"rule": rule, "cfg": cfg, "pulled_at": stamp, "basins": basins, "dsu": dsu, "digest": digest, "same_log": log.equals(log2),
            "not_inventory": int((~sticks["inventory"].fillna(False).astype(bool)).sum()),
            "partial": int((legs_fl != legs_all.reindex(legs_fl.index)).sum()), "ids": set(sticks["location_id"].astype(int))}


def offline_checks(S: dict, scored: Path) -> dict:
    """Every check that needs no table. Returns the comparison with the scored result."""
    dsu = S["dsu"]
    for b, v in S["basins"].items():
        bad = ss.problems(v["windows"], v["sticks"])
        _check(not bad, f"{b}: rows consistent ({len(v['windows'])} windows, {len(v['sticks'])} sticks)" + ("" if not bad else ": " + "; ".join(bad[:3])))
        c = v["counts"]
        pct = 100 * c["flagged_laterals"] / max(c["inventory_laterals"], 1)
        _check(SHARE_PCT[0] <= pct <= SHARE_PCT[1], f"{b}: {pct:.1f} % of inventory laterals flagged (bar {SHARE_PCT[0]:.0f} to {SHARE_PCT[1]:.0f} %)")
    _check(S["not_inventory"] == 0, "every flagged stick counted as inventory at the pull")
    _check(S["partial"] == 0, "U-turn sticks flagged whole")
    _check(int(dsu["left_over"].sum()) == 0, "no window left over its cap")
    _check(int((dsu["flagged_laterals"] == dsu["stick_laterals"]).sum()) == 0, "no DSU loses all its inventory")
    _check(S["digest"][0] == S["digest"][1] and S["same_log"], "scoring the same pull twice gives the same flags")
    cmp: dict = {}
    f = scored / "flow_unit_flags.csv"
    if f.exists():
        old = set(pd.read_csv(f)["location_id"].astype(int))
        new = S["ids"]
        cmp = {"scored": len(old), "now": len(new), "in_both": len(old & new), "new": len(new - old), "dropped": len(old - new)}
        _check(abs(len(new) - len(old)) <= BAND * len(old), f"flagged sticks {len(new):,} against {len(old):,} scored (band {BAND:.0%}); {cmp['in_both']:,} in both, "
               f"{cmp['new']:,} new, {cmp['dropped']:,} dropped")
    else:
        _check(False, f"no scored result at {f}")
    return cmp


def write_files(S: dict, cmp: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    w = pd.DataFrame([{"basin": b, **r} for b, v in S["basins"].items() for r in v["windows"]])
    k = pd.DataFrame([{"basin": b, **r} for b, v in S["basins"].items() for r in v["sticks"]])
    w.to_csv(out / "windows.csv", index=False)
    k.to_csv(out / "sticks.csv", index=False)
    man = {"rule": S["rule"], "pulled_at": S["pulled_at"].isoformat(), "code_sha": _git("rev-parse", "HEAD"), "code_dirty": bool(_git("status", "--porcelain")),
           "basins": {b: {"set_id": v["set_id"], **v["counts"], "choices": {str(a): int(n) for a, n in v["choices"].items()}} for b, v in S["basins"].items()},
           "against_scored": cmp, "checks_failed": _fail}
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(json.dumps(man, indent=1), flush=True)


def write_db(conn, S: dict, sha: str) -> dict[str, int]:
    """Insert every basin's screen in the open transaction and check it there. Returns basin -> screen_id."""
    from psycopg.types.json import Jsonb

    out = {}
    with conn.cursor() as cur:
        _check(all(cur.execute("SELECT to_regclass(%s) IS NOT NULL", (r,)).fetchone()[0] for r in ("box.stick_screen", "box.stick_screen_window", "box.stick_screen_stick")),
               "sql/81 is applied")
        if _fail:
            return out
        before = cur.execute("SELECT (SELECT count(*) FROM box.location_stick), (SELECT count(*) FROM curated.box_location_status), "
                             "(SELECT count(*) FROM box.pud_forecast_stream)").fetchone()
        for b, v in S["basins"].items():
            rec = cur.execute("SELECT set_id FROM box.location_set WHERE basin = %s AND is_record", (b,)).fetchone()
            _check(rec is not None and int(rec[0]) == v["set_id"], f"{b}: set {v['set_id']} is still the record stick set")
            cur.execute("UPDATE box.stick_screen SET is_record = false WHERE basin = %s AND is_record", (b,))
            sid = cur.execute("INSERT INTO box.stick_screen (set_id, basin, rule, rule_cfg, code_sha, pulled_at, counts, is_record) VALUES (%s, %s, %s, %s, %s, %s, %s, true) "
                              "RETURNING screen_id", (v["set_id"], b, S["rule"], Jsonb(json.loads(json.dumps(S["cfg"], default=list))), sha, S["pulled_at"],
                                                      Jsonb(v["counts"]))).fetchone()[0]
            cur.executemany(f"INSERT INTO box.stick_screen_window (screen_id, {', '.join(_WCOLS)}) VALUES (%s, {', '.join(['%s'] * len(_WCOLS))})",
                            [(sid, *(w[c] for c in _WCOLS)) for w in v["windows"]])
            cur.executemany("INSERT INTO box.stick_screen_stick (screen_id, location_id, set_id, pad_id, pass_no) VALUES (%s, %s, %s, %s, %s)",
                            [(sid, k["location_id"], k["set_id"], k["pad_id"], k["pass_no"]) for k in v["sticks"]])
            nw, nk, nv, tie = cur.execute(
                "SELECT (SELECT count(*) FROM box.stick_screen_window WHERE screen_id = %(s)s), (SELECT count(*) FROM box.stick_screen_stick WHERE screen_id = %(s)s), "
                "(SELECT count(*) FROM box.stick_screen_record WHERE screen_id = %(s)s), "
                "(SELECT count(*) FROM box.stick_screen_window w WHERE w.screen_id = %(s)s AND w.flagged_sticks <> (SELECT count(*) FROM box.stick_screen_stick k "
                " WHERE k.screen_id = w.screen_id AND k.pad_id = w.pad_id AND k.pass_no = w.pass_no))", {"s": sid}).fetchone()
            _check((nw, nk, nv, tie) == (len(v["windows"]), len(v["sticks"]), len(v["sticks"]), 0),
                   f"{b}: screen {sid} holds {nw:,} windows and {nk:,} sticks, the record view shows {nv:,}, every window ties to its sticks")
            wrong = cur.execute("SELECT count(*) FROM box.stick_screen_stick k JOIN box.location_stick l ON l.set_id = k.set_id AND l.location_id = k.location_id "
                                "JOIN box.stick_screen_window w ON w.screen_id = k.screen_id AND w.pad_id = k.pad_id AND w.pass_no = k.pass_no "
                                "WHERE k.screen_id = %s AND (l.pad_id <> k.pad_id OR l.formation_blueox <> w.flagged_bench)", (sid,)).fetchone()[0]
            _check(wrong == 0, f"{b}: every flagged stick is a stick of its window's DSU and flagged bench")
            gone = cur.execute("SELECT count(*) FROM box.stick_screen_stick k JOIN curated.box_location_status s ON s.set_id = k.set_id AND s.location_id = k.location_id "
                               "WHERE k.screen_id = %s AND NOT s.counts_as_inventory", (sid,)).fetchone()[0]
            _check(gone <= LEFT_INVENTORY_MAX * max(len(v["sticks"]), 1), f"{b}: {gone} flagged sticks have left inventory since the pull (limit {LEFT_INVENTORY_MAX:.1%})")
            out[b] = int(sid)
        _check(cur.execute("SELECT count(*) FROM (SELECT basin FROM box.stick_screen WHERE is_record GROUP BY basin HAVING count(*) > 1) t").fetchone()[0] == 0,
               "one record screen per basin")
        after = cur.execute("SELECT (SELECT count(*) FROM box.location_stick), (SELECT count(*) FROM curated.box_location_status), "
                            "(SELECT count(*) FROM box.pud_forecast_stream)").fetchone()
        _check(after == before, f"sticks, status rows and forecast rows unchanged {before}")
    return out


def read_back(S: dict, ids: dict[str, int]) -> None:
    from etl.db import get_connection

    with get_connection() as conn, conn.cursor() as cur:
        for b, v in S["basins"].items():
            got = cur.execute("SELECT location_id, pad_id, pass_no FROM box.stick_screen_record WHERE basin = %s ORDER BY location_id", (b,)).fetchall()
            want = [(k["location_id"], k["pad_id"], k["pass_no"]) for k in sorted(v["sticks"], key=lambda k: k["location_id"])]
            _check([tuple(int(x) for x in r) for r in got] == want, f"{b}: second connection reads screen {ids[b]} back as written ({len(got):,} sticks)")
            w = cur.execute("SELECT pad_id, pass_no, per_section, cap_per_section, laterals_over FROM box.stick_screen_window WHERE screen_id = %s ORDER BY 1, 2", (ids[b],)).fetchall()
            want_w = [(x["pad_id"], x["pass_no"], x["per_section"], x["cap_per_section"], x["laterals_over"]) for x in sorted(v["windows"], key=lambda x: (x["pad_id"], x["pass_no"]))]
            _check([(int(a), int(c), float(d), float(e), float(g)) for a, c, d, e, g in w] == want_w, f"{b}: window arithmetic reads back exactly ({len(w):,} windows)")


def check_stored() -> None:
    """Read-only: the stored record screens against tonight's status."""
    from etl.db import get_connection

    with get_connection() as conn, conn.cursor() as cur:
        rows = cur.execute(
            "SELECT n.basin, n.screen_id, n.rule, n.pulled_at, count(*) AS sticks, count(*) FILTER (WHERE s.counts_as_inventory IS FALSE) AS left_inventory, "
            "count(DISTINCT r.pad_id) FILTER (WHERE s.status_since > n.pulled_at::date AND s.counts_as_inventory IS FALSE) AS dsus_changed "
            "FROM box.stick_screen n JOIN box.stick_screen_record r ON r.screen_id = n.screen_id "
            "LEFT JOIN curated.box_location_status s ON s.set_id = r.set_id AND s.location_id = r.location_id WHERE n.is_record GROUP BY 1, 2, 3, 4 ORDER BY 1").fetchall()
        if not rows:
            print("no record screen stored", flush=True)
        for b, sid, rule, at, n, gone, pads in rows:
            print(f"{b}: screen {sid} ({rule}, pulled {at:%Y-%m-%d}): {n:,} flagged sticks, {gone:,} no longer inventory, in {pads:,} DSUs", flush=True)
        stale = cur.execute("SELECT n.basin, n.set_id FROM box.stick_screen n JOIN box.location_set t ON t.set_id = n.set_id WHERE n.is_record AND NOT t.is_record").fetchall()
        for b, s in stale:
            print(f"{b}: the record screen is on stick set {s}, which is no longer the record set: re-score", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, help="pull directory: empty = fresh pull, otherwise the pull it holds")
    ap.add_argument("--out", type=Path, help="where windows.csv, sticks.csv and manifest.json go")
    ap.add_argument("--rule", default="flow_unit_3", choices=sorted(fu.RULES))
    ap.add_argument("--scored", type=Path, default=SCORED, help="the scored result this store must reproduce within the band")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--rehearse", action="store_true", help="insert and check in one transaction, then ROLL BACK (explicit authorization required)")
    g.add_argument("--store", action="store_true", help="insert, check, COMMIT, read back (explicit authorization required)")
    g.add_argument("--check", action="store_true", help="read-only: the stored record screens against tonight's status")
    a = ap.parse_args(argv)
    if a.check:
        check_stored()
        return 0
    if not a.cache or not a.out:
        ap.error("--cache and --out are required")
    print(f"[1] score {a.rule} on the pull in {a.cache}", flush=True)
    S = score(a.cache, a.rule)
    print("[2] checks that need no table", flush=True)
    cmp = offline_checks(S, a.scored)
    write_files(S, cmp, a.out)
    if not (a.rehearse or a.store):
        print("READ-ONLY: nothing written to the warehouse", flush=True)
    elif _fail:
        print("checks failed: the warehouse was not touched", flush=True)
    else:
        from etl.db import get_connection

        sha = _git("rev-parse", "HEAD")
        if a.store and _git("status", "--porcelain"):
            raise SystemExit("uncommitted changes: a store records its code_sha, commit first")
        with get_connection() as conn:
            conn.autocommit = False
            print(f"[3] insert + checks in one transaction on {conn.info.host}:{conn.info.port}", flush=True)
            ids = write_db(conn, S, sha)
            if a.rehearse or _fail:
                conn.rollback()
                print("ROLLED BACK: nothing persisted" + (f" ({_fail} FAILED)" if _fail else ""), flush=True)
            else:
                conn.commit()
                print(f"COMMITTED: record screens {ids}", flush=True)
        if a.store and not _fail:
            print("[4] read back on a second connection", flush=True)
            read_back(S, ids)
    print("all checks passed" if not _fail else f"{_fail} check(s) FAILED", flush=True)
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
