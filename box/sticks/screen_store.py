"""BOX sticks flow-unit screen: storage rows (sql/81). Pure and DB-free.

The screen (scripts.box_sticks_flow_screen.screen) returns a log (one row per flagged bench row) and the flagged stick
laterals. This turns them into box.stick_screen_window / box.stick_screen_stick rows and checks them. The writer is
scripts.box_stick_screen_store; nothing here connects to anything.
"""
from __future__ import annotations

import math

REVIEWER_PAIR = frozenset({"BS3_S", "WCXY"})        # no order holds between the two (Michael 2026-12-09): reviewer's choice
CHOICES = ("row", "either", "reviewer")


def _benches(v: object) -> list[str]:
    return [b for b in str(v).split("+") if b] if isinstance(v, str) else []


def choice_of(bench: str, alternates: list[str]) -> str:
    if not alternates:
        return "row"
    return "reviewer" if any({bench, a} == REVIEWER_PAIR for a in alternates) else "either"


def reason_of(r: dict, flagged_sticks: int, choice: str, alternates: list[str]) -> str:
    """The sentence a consumer shows. Densities are laterals per 5,280 ft of developed width."""
    window = " + ".join(_benches(r["benches"]))
    t = (f"{r['bench']} row flagged ({flagged_sticks} stick{'s' if flagged_sticks != 1 else ''}): the {window} window plans {int(r['laterals'])} laterals = "
         f"{float(r['wps']):.1f} per section; the most drilled nearby is {float(r['cap_wps']):.1f} ({float(r['excess']):.1f} laterals over).")
    if choice == "reviewer":
        t += " BS3_S or WCXY: reviewer's choice from local offsets."
    elif choice == "either":
        t += f" Either/or: flagging {' or '.join(alternates)} in its place " + ("also clears it." if str(r.get("alternate_clears")) == "True" else "would not clear it.")
    else:
        t += f" {r['bench']} has the least drilled precedent in the window ({int(r['drilled_nearby'])} wells within 5 mi)."
    return t


def window_rows(log: list[dict], sticks_of: dict[tuple, int]) -> list[dict]:
    """log = the screen's rows for ONE basin, in the order flagged; sticks_of = (pad_id, bench) -> flagged sticks."""
    out, seen = [], {}
    for r in log:
        pad, bench = int(r["pad_id"]), str(r["bench"])
        seen[pad] = seen.get(pad, 0) + 1
        alt = _benches(r.get("alternate"))
        choice = choice_of(bench, alt)
        n = int(sticks_of[(pad, bench)])
        cap_pad = r.get("cap_pad_id")
        out.append({
            "pad_id": pad, "pass_no": seen[pad], "benches": _benches(r["benches"]), "top_tvd_ft": round(float(r["top_ft"]), 1),
            "laterals": int(r["laterals"]), "per_section": round(float(r["wps"]), 2), "cap_per_section": round(float(r["cap_wps"]), 2),
            "laterals_over": round(float(r["excess"]), 2),
            "cap_pad_id": None if cap_pad is None or (isinstance(cap_pad, float) and math.isnan(cap_pad)) else int(cap_pad),
            "cap_dsus": int(r["cap_dsus"]), "cap_radius_mi": round(float(r["cap_radius_mi"]), 1),
            "flagged_bench": bench, "flagged_sticks": n, "alternate_benches": alt or None,
            "alternate_clears": (str(r.get("alternate_clears")) == "True") if alt else None,
            "choice": choice, "reason": reason_of(r, n, choice, alt),
        })
    return out


def stick_rows(flagged: list[tuple[int, int, str]], windows: list[dict], set_id: int) -> list[dict]:
    """flagged = (location_id, pad_id, bench) per flagged stick (one per stick, a U-turn once)."""
    at = {(w["pad_id"], w["flagged_bench"]): w["pass_no"] for w in windows}
    return [{"location_id": int(i), "set_id": int(set_id), "pad_id": int(p), "pass_no": at[(int(p), b)]} for i, p, b in sorted(flagged)]


def problems(windows: list[dict], sticks: list[dict]) -> list[str]:
    """Identity checks on a basin's rows before anything is written. Empty = consistent."""
    bad = []
    keys = [(w["pad_id"], w["pass_no"]) for w in windows]
    if len(set(keys)) != len(keys):
        bad.append("a window key repeats")
    if len({(w["pad_id"], w["flagged_bench"]) for w in windows}) != len(windows):
        bad.append("a bench row is flagged twice in one DSU")
    if len({s["location_id"] for s in sticks}) != len(sticks):
        bad.append("a stick is listed twice")
    per: dict[tuple, int] = {}
    for s in sticks:
        per[(s["pad_id"], s["pass_no"])] = per.get((s["pad_id"], s["pass_no"]), 0) + 1
    for w in windows:
        if per.get((w["pad_id"], w["pass_no"]), 0) != w["flagged_sticks"]:
            bad.append(f"pad {w['pad_id']} pass {w['pass_no']}: {per.get((w['pad_id'], w['pass_no']), 0)} sticks listed, window says {w['flagged_sticks']}")
        if w["flagged_bench"] not in w["benches"]:
            bad.append(f"pad {w['pad_id']} pass {w['pass_no']}: flagged bench not in its window")
        if w["choice"] not in CHOICES or (w["choice"] == "row") != (w["alternate_benches"] is None) or w["laterals_over"] <= 0:
            bad.append(f"pad {w['pad_id']} pass {w['pass_no']}: choice / alternate / excess inconsistent")
    if set(per) - set(keys):
        bad.append("a stick points at no window")
    return bad
