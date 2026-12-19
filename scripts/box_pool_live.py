"""BOX analog well lists from the live bench tags (read-only against the warehouse; files only).

    python -m scripts.box_pool_live --basin delaware|midland [--old <dir>] [--out <dir>] [--dry-run]

Pulls the basin's producing horizontals (box.bench_qc.pull_producers, live tags), builds one list per bench by tag
(box/pool_live.py), carries the card verdicts of the old lists the tag does not yet reflect, and writes a new dated
directory: wells_final_<list>.csv for every list, moves.csv (every well that left or joined a list), carried_cards.csv,
summary.csv and manifest.json. The old directory is read, never changed. Feed the result to the builders with
`--wells <out>`. docs/box/exclusions.csv is NOT applied here: every reader applies it at load, as before.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

from box import pool_live as pl
from box.bench_qc import pull_producers, score_consensus
from box.qc_rule import apply_rule
from etl.db import get_connection

BOX_DOCS = Path("docs") / "box"
OLD = {"delaware": BOX_DOCS / "pool-2026-10-26", "midland": BOX_DOCS / "pool-midland-2026-10-31"}
_RUN_SQL = "SELECT max(run_id) FROM meta.formation_tag_run"


def _sha() -> str:
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "box/pool_live.py", "scripts/box_pool_live.py"], capture_output=True, text=True, check=True).stdout.strip()
    return head + ("-dirty" if dirty else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--basin", required=True, choices=sorted(pl.LISTS))
    ap.add_argument("--old", type=Path, default=None, help="the lists compared against and searched for card verdicts")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    today = f"{dt.datetime.now(tz=dt.UTC).astimezone():%Y-%m-%d}"
    old_dir = a.old or OLD[a.basin]
    out = a.out or BOX_DOCS / (f"pool-live-{today}" if a.basin == "delaware" else f"pool-live-midland-{today}")
    lists = pl.LISTS[a.basin]
    t0 = time.time()
    with get_connection() as conn:
        conn.execute("SET default_transaction_read_only = on")
        conn.commit()
        live = pull_producers(conn, a.basin)
        tag_run = conn.execute(_RUN_SQL).fetchone()[0]
        conn.rollback()
    asof = live.attrs.get("asof")
    live = apply_rule(score_consensus(live), verdicts=None)  # the scored columns the list files carry; membership ignores the rule
    live["api10"] = live["api10"].astype(str)
    old = {n: pd.read_csv(old_dir / f"wells_final_{n}.csv", dtype={"api10": str}, low_memory=False) for n in lists if (old_dir / f"wells_final_{n}.csv").exists()}
    release = f"tag run {tag_run}, {today}"
    cards = pl.carried_cards(old, live, lists)
    new = pl.build(live, lists, cards, release)
    moves, summ = pl.compare(old, new, live, lists)
    print(f"{a.basin}: live producing horizontals {len(live):,}, production through {asof}, {release}; old lists {old_dir}")
    print(summ.to_string(index=False))
    print(f"total old {summ['old'].sum():,} -> new {summ['new'].sum():,}; card verdicts carried {len(cards)}")
    if a.dry_run:
        print(f"dry run: nothing written ({time.time() - t0:.0f} s)")
        return 0
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for n, d in new.items():
        b = d.to_csv(index=False, lineterminator="\n").encode("utf-8")
        (out / f"wells_final_{n}.csv").write_bytes(b)
        files[n] = hashlib.sha256(b).hexdigest()
    moves.to_csv(out / "moves.csv", index=False, lineterminator="\n")
    cards.to_csv(out / "carried_cards.csv", index=False, lineterminator="\n")
    summ.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    man = pl.manifest(a.basin, new, summ, cards, {"built_at": dt.datetime.now(tz=dt.UTC).astimezone().isoformat(timespec="seconds"), "code_sha": _sha(),
                                                  "old_dir": old_dir.as_posix(), "production_through": str(asof), "tag_run_id": int(tag_run),
                                                  "n_live": len(live), "sha256": files, "exclusions": "docs/box/exclusions.csv applied by the readers at load, not here"})
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(f"wrote {out} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
