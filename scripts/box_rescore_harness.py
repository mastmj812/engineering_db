"""BOX re-score (2026-12-19): the acceptance harness run unchanged, with each scored well's analogs and the fold's fits SAVED.

    python -m scripts.box_rescore_harness [--record-only] <the scripts.box_acceptance arguments, verbatim>

Why: the harness writes each scored well's forecast and analog COUNT, not the analog list or the as-of per-well fits, so a
question about a cohort (which wells, what they did, how their curves were fitted) could not be answered without re-running
it. This wrapper calls `scripts.box_acceptance.main(argv)` exactly; the only additions are pass-through wrappers that copy
what the harness already computed into `<out>/fold_<yyyy>.pkl`:
  scored    api10 of the scored view, in view order
  analogs   variant -> one list of analog api10 per scored well (box.analog.predict_location_v2's `<variant>_analogs`)
  months    variant -> stream -> [wells, K] uptime-free monthly forecast (before F(k))
  fits      api10 -> stream -> the as-of fit parameters of every pool well of the fold
  frame     the fold's pool frame (api10, first production, lateral, months on, tvd, x, y)
Nothing the harness computes or writes changes. Read-only against the warehouse.
"""

from __future__ import annotations

import pickle
import sys
from pathlib import Path
from typing import Any

from box import acceptance as ac
from box import analog as an
from box import backtest_report as br

_orig_fold = br.run_fold_analog
_orig_many = an.predict_many_v2
_CUR: dict[str, Any] = {}
_OUT: dict[str, Path] = {}
RECORD = "box_v2s_r2"
FRAME_COLS = ("api10", "first_production_date", "lateral_ft", "months", "tvd_ft", "x", "y", "fit_oil", "oil12_kft")


def _fold(conn: Any, wells: Any, extent_ft: Any, cutoff: Any, *args: Any, **kw: Any) -> Any:
    f = _orig_fold(conn, wells, extent_ft, cutoff, *args, **kw)
    cb = f["cb"]
    _CUR.clear()
    _CUR.update({"cutoff": str(cutoff), "calls": 0,
                 "fits": {a: {s: (v.get(s) or {}).get("params") for s in ("oil", "gas", "water")} for a, v in cb["fits"].items()},
                 "frame": cb["frame"][[c for c in FRAME_COLS if c in cb["frame"].columns]].copy()})
    return f


def _many(locs: Any, *args: Any, **kw: Any) -> Any:
    preds = _orig_many(locs, *args, **kw)
    if _CUR and _CUR["calls"] == 0:  # the scored view; the next call of the fold is the F(k) training sample
        variants = sorted({k[: -len("_analogs")] for p in preds for k in p if k.endswith("_analogs") and k != "n_analogs"})
        months = an.monthly_arrays_v2(preds, ac.K_MONTHS, tuple(v for v in variants if any(v in p for p in preds)))
        dst = _OUT["dir"] / f"fold_{_CUR['cutoff'][:4]}.pkl"
        with open(dst, "wb") as fh:
            pickle.dump({"cutoff": _CUR["cutoff"], "scored": [str(p["api10"]) for p in preds],
                         "analogs": {v: [p.get(f"{v}_analogs") for p in preds] for v in variants},
                         "months": months, "fits": _CUR["fits"], "frame": _CUR["frame"]}, fh)
        print(f"saved {dst} ({len(preds)} scored wells, variants {variants})", flush=True)
    if _CUR:
        _CUR["calls"] += 1
    return preds


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--record-only" in argv:      # Delaware --step16: predict only the selection of record (r2), not the six step-16 variants
        argv.remove("--record-only")
        from box import step16 as s16

        s16.VARIANTS = {RECORD: s16.VARIANTS[RECORD]}
        s16.LINEAR_TWINS, s16.SCORED, s16.BASE = (), (RECORD,), RECORD
    _OUT["dir"] = Path(argv[argv.index("--out") + 1])
    _OUT["dir"].mkdir(parents=True, exist_ok=True)
    br.run_fold_analog = _fold       # both are looked up as module attributes at call time by box/acceptance
    an.predict_many_v2 = _many
    from scripts import box_acceptance

    return box_acceptance.main(argv)


if __name__ == "__main__":
    sys.exit(main())
