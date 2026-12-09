"""The BOX flow-unit screen at gate 2 (config v20, `flow_screen:`) — Michael 2026-12-08 / 12-09.

BOX stick density is set one bench at a time, so adjacent benches each get full credit: a DSU can
plan more laterals inside one 300 ft interval than anyone has drilled nearby (David / Goliath:
BOX 45 sticks, his plan 29). The warehouse stores a SCREEN on the record stick sets
(`box.stick_screen_record`, engineering_db sql/81, rule `flow_unit_3`): whole bench rows flagged
where a window is 2 or more laterals over the most drilled in those benches within 5 mi.

Here, on a FIRST propose only:
  * a bench whose BOX sticks in the unit are ALL flagged seeds OFF, with the screen's sentence and
    the alternate row in its why. Turning it back on in benches.yaml IS the recorded override.
  * a bench flagged in part keeps its seed; the why says how many (flag only).
A reviewer's benches.yaml is never touched: the page shows the flag beside the reviewer's call.

`choice` says how firm the row choice is: `row` (least drilled precedent in the window), `either`
(a substitute bench could give way in its place), `reviewer` (BS3_S or WCXY: no order holds, the
reviewer chooses from local offsets). The screen cannot thin a row; `laterals_over` is what a
reviewer would thin by in place of dropping the row.

Pure and DB-free: the flag arrives on the sticks `warehouse.box_sticks` returns.
"""

from __future__ import annotations

from typing import Any

IN_UNIT = ("inside", "crossing")
WHY_PREFIX = "flow-unit screen"


def bench_flags(sticks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """bench -> the screen's read of its BOX sticks in the unit. Only benches with a flagged stick."""
    out: dict[str, dict[str, Any]] = {}
    for s in sticks:
        if s.get("relation") not in IN_UNIT:
            continue
        b = s.get("formation_blueox") or "(unmapped)"
        f = out.setdefault(b, {"box_sticks": 0, "flagged": 0, "choice": None, "alternates": [], "laterals_over": None,
                               "reason": None, "rule": None, "stick_ids": []})
        f["box_sticks"] += 1
        if s.get("flow_choice"):
            f["flagged"] += 1
            f["stick_ids"].append(int(s["stick_id"]))
            over = None if s.get("flow_laterals_over") is None else float(s["flow_laterals_over"])
            if f["laterals_over"] is None or (over is not None and over > f["laterals_over"]):   # a unit across two DSUs: the worse window speaks
                f.update(choice=s["flow_choice"], alternates=list(s.get("flow_alternates") or []), laterals_over=over,
                         reason=s.get("flow_reason"), rule=s.get("flow_rule"))
    return {b: f for b, f in out.items() if f["flagged"]}


def describe(b: str, f: dict[str, Any]) -> str:
    """One line for a why / a table cell."""
    n, m = f["flagged"], f["box_sticks"]
    t = f"all {n} BOX stick(s) flagged" if n == m else f"{n} of {m} BOX stick(s) flagged"
    if f.get("laterals_over") is not None:
        t += f", window {f['laterals_over']:.1f} laterals over the most drilled nearby"
    if f.get("choice") == "reviewer":
        t += f"; {b} or {' / '.join(f['alternates'])}: reviewer's choice from local offsets"
    elif f.get("choice") == "either":
        t += f"; either/or with {' / '.join(f['alternates'])}"
    return t


def apply_to_seed(bench_seed: dict[str, dict[str, Any]], flags: dict[str, dict[str, Any]], seed_off_share: float = 1.0) -> list[str]:
    """Seed OFF the benches the screen flags whole; note the ones flagged in part. Returns the benches turned off."""
    off = []
    for b, f in flags.items():
        st = bench_seed.get(b)
        if not st or not st.get("evaluate"):
            continue
        if f["flagged"] >= seed_off_share * f["box_sticks"]:
            bench_seed[b] = {"evaluate": False, "why": f"{WHY_PREFIX}: {describe(b, f)} — override by turning it on (seed: {st['why']})"}
            off.append(b)
        else:
            st["why"] += f"; {WHY_PREFIX}: {describe(b, f)} — flag only"
    return off


def overrides(benches_on: list[str], flags: dict[str, dict[str, Any]], seed_off_share: float = 1.0) -> list[str]:
    """Benches a reviewer has ON although the screen flags them whole: the recorded override, for the page."""
    return [b for b in benches_on if b in flags and flags[b]["flagged"] >= seed_off_share * flags[b]["box_sticks"]]
