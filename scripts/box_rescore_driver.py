"""BOX re-score driver (2026-12-19): every bench group through scripts.box_rescore_harness, a few at a time.

    python -m scripts.box_rescore_driver --out <dir> [--parallel 4] [--workers 5] [--cutoffs 2021-12-01,...] [--only G1,G2]

Read-only against the warehouse. One sub-process per group, largest first; a group whose summary already exists is
skipped, so a stopped run resumes. Per group: <out>/<basin>/<group>/ (the harness outputs + fold_<yyyy>.pkl) and log.txt;
<out>/driver.log lists start, end and return code. Run it from a worktree frozen at one commit: the worker processes
re-import box/ from disk.
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DELAWARE_WELLS = "docs/box/pool-live-2026-12-19"
MIDLAND_WELLS = "docs/box/pool-live-midland-2026-12-19"
CUTOFFS = "2021-12-01,2022-12-01,2023-12-01,2024-12-01"
# largest first, the two basins interleaved
GROUPS: tuple[tuple[str, str], ...] = (
    ("delaware", "WCA"), ("midland", "MID_WCA_1"), ("midland", "MID_WCB_1"), ("delaware", "WCXY_WCA1"), ("midland", "MID_LSSH"),
    ("delaware", "BS2_S"), ("delaware", "BS3_S"), ("midland", "MID_WCB_2"), ("delaware", "WCB_1"), ("delaware", "BS3_C"),
    ("midland", "MID_JM"), ("midland", "MID_MS"), ("delaware", "WCB_2"), ("delaware", "BS1_S"), ("midland", "MID_WCD"),
    ("midland", "MID_DEAN"), ("delaware", "WCC"), ("delaware", "BS2_C"), ("delaware", "AVA_1"), ("delaware", "AVA_0"),
    ("midland", "MID_WCC"), ("delaware", "AVA_2"))


def _now() -> str:
    return dt.datetime.now(tz=dt.UTC).isoformat(timespec="seconds")


def run_group(basin: str, group: str, out: Path, workers: int, cutoffs: str) -> int:
    dst = out / basin / group
    if any(dst.glob("summary_*.json")):
        return -1
    dst.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-W", "ignore", "-m", "scripts.box_rescore_harness", *(["--record-only"] if basin == "delaware" else []),
           "--bench", group, "--fold", "analog", "--step16", "--wells", DELAWARE_WELLS if basin == "delaware" else MIDLAND_WELLS,
           "--out", str(dst), "--workers", str(workers), "--cutoffs", cutoffs]
    t0 = _now()
    with open(dst / "log.txt", "w", encoding="utf-8") as fh:
        rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=False).returncode
    with open(out / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(f"{group}: rc={rc} {t0} -> {_now()}\n")
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--cutoffs", default=CUTOFFS)
    ap.add_argument("--only", default=None)
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    jobs = [(b, g) for b, g in GROUPS if only is None or g in only]
    a.out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    with open(a.out / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(f"=== started {_now()} head {head} parallel {a.parallel} workers {a.workers} cutoffs {a.cutoffs} groups {len(jobs)}\n")
    with ThreadPoolExecutor(max_workers=a.parallel) as ex:
        rcs = list(ex.map(lambda j: run_group(j[0], j[1], a.out, a.workers, a.cutoffs), jobs))
    bad = [g for (_, g), rc in zip(jobs, rcs, strict=True) if rc not in (0, -1)]
    with open(a.out / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(f"=== finished {_now()} failed {bad}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
