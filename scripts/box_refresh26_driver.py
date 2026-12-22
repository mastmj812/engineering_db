"""BOX refresh 2026-12, stage 4 driver: both basins' forecast chains, one after the other per basin, the two basins side by side.

    python -m scripts.box_refresh26_driver --out <dir> --runs <main checkout>/runs [--workers 9] [--basins delaware,midland]
                                           [--pilot-dir <dir holding pilot_<basin>.txt>] [--no-water]

Per basin, in <out>/<basin>/:
    base/      scripts.box_pud_run / scripts.box_record23_midland build --calibrated --box-db rehearsal   (resumes per bench group)
    prox/      scripts.box_refresh26 measure
    forecast/  scripts.box_refresh26 derive        <- the forecasts on files: sticks.csv.gz, analogs.csv.gz, parents.csv.gz, months.npz
    water/     scripts.box_water_run build          (on the raw oil, as in every record; not needed for the density step)

Read-only against the live warehouse; the candidate stick set is read from the rehearsal container, which must be running. A
finished step is skipped, so running the same command again resumes. <out>/driver.log lists every step's start, end and return
code; each step writes <out>/<basin>/<step>.log. Run it from a worktree frozen at one commit: the worker processes re-import box/
from disk.
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from box import refresh13 as r13
from box import refresh26 as r26


def _now() -> str:
    return dt.datetime.now(tz=dt.UTC).isoformat(timespec="seconds")


def steps(basin: str, out: Path, runs: Path, workers: int, pilot: Path | None, water: bool) -> list[tuple[str, Path, list[str]]]:
    """(name, the file whose existence means done, the command) in order."""
    d = out / basin
    only = [] if pilot is None else ["--only-file", str(pilot / f"pilot_{basin}.txt")]
    groups = ",".join(r13.groups_for(basin))
    common = ["--source", "box_sticks", "--calibrated", "--box-db", "rehearsal", "--wells", r26.POOL_DIRS[basin], "--workers", str(workers),
              "--out", str(d / "base"), *only]
    base = (["scripts.box_pud_run", "build", "--selection", "r2", "--benches", groups, *common] if basin == "delaware" else
            ["scripts.box_record23_midland", "build", "--groups", groups, *common])
    out_steps = [("base", d / "base" / "run.pkl", base),
                 ("prox", d / "prox" / "summary.json", ["scripts.box_refresh26", "measure", "--build", str(d / "base"), "--out", str(d / "prox"), "--runs", str(runs)]),
                 ("forecast", d / "forecast" / "summary.json",
                  ["scripts.box_refresh26", "derive", "--build", str(d / "base"), "--prox", str(d / "prox"), "--out", str(d / "forecast")])]
    if water:
        w = ["scripts.box_water_run", "build", "--run-pkl", str(d / "base" / "run.pkl"), "--out", str(d / "water"), "--workers", str(workers)]
        out_steps.append(("water", d / "water" / "water.pkl", w + (["--groups", groups] if basin == "midland" else [])))
    return out_steps


def run_basin(basin: str, a: argparse.Namespace) -> int:
    (a.out / basin).mkdir(parents=True, exist_ok=True)
    for name, done, cmd in steps(basin, a.out, a.runs, a.workers, a.pilot_dir, not a.no_water):
        if done.exists():
            continue
        t0 = _now()
        with open(a.out / basin / f"{name}.log", "a", encoding="utf-8") as fh:
            fh.write(f"=== {t0} {' '.join(cmd)}\n")
            fh.flush()
            rc = subprocess.run([sys.executable, "-W", "ignore", "-m", *cmd], stdout=fh, stderr=subprocess.STDOUT, check=False).returncode
        with open(a.out / "driver.log", "a", encoding="utf-8") as fh:
            fh.write(f"{basin} {name}: rc={rc} {t0} -> {_now()}\n")
        if rc:
            return rc
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--runs", required=True, type=Path)
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--basins", type=lambda v: [x.strip() for x in v.split(",") if x.strip()], default=["delaware", "midland"])
    ap.add_argument("--pilot-dir", type=Path, default=None)
    ap.add_argument("--no-water", action="store_true")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    with open(a.out / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(f"=== started {_now()} head {head} workers {a.workers} basins {a.basins} pilot {a.pilot_dir}\n")
    with ThreadPoolExecutor(max_workers=len(a.basins)) as ex:
        rcs = list(ex.map(lambda b: run_basin(b, a), a.basins))
    bad = [b for b, rc in zip(a.basins, rcs, strict=True) if rc]
    with open(a.out / "driver.log", "a", encoding="utf-8") as fh:
        fh.write(f"=== finished {_now()} failed {bad}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
