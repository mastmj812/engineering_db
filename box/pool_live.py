"""BOX analog well lists built from the LIVE bench tags (Michael 2026-12-19; replaces the frozen lists + contract step 13e).

A bench's analog list is every producing horizontal whose live ``formation_blueox`` is one of the list's tags. The bench tag
is the one judgment of record: the nightly formation-tag rule, its human calls and the ratified overrides already hold what
the October lists decided separately with the consensus detector and the class rule (box/qc_rule), so that second judgment
is not carried. Two things still sit on top of the tag:

  * ``docs/box/exclusions.csv`` — applied at load time by every reader, exactly as before (box/exclusions.py);
  * card verdicts — a well a reviewer moved by hand on a card in an October list (``box_reason`` starting "card verdict")
    whose live tag does not yet say the same stays where the reviewer put it, and is listed so the call can be loaded as a
    tag seed. Once the tag agrees the carry is a no-op. A live tag that is itself a later human call (source
    ``ratified_override``) outranks the October card.

Pure: frames in, frames out. The writer is scripts/box_pool_live.py. File layout = the lists every reader already takes
(``wells_final_<list>.csv``, same columns), so ``--wells <dir>`` works unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd

RULE = "pool_live_1"
CARD_PREFIX = "card verdict"
HUMAN_SOURCE = "ratified_override"   # a live tag set by a later human call outranks an October card
# list name -> the live tags it holds. Delaware WCA rides WCA_1 + WCA_2 + WCXY (D19 / D95); every other list is its own tag.
DELAWARE: dict[str, tuple[str, ...]] = {"WCA": ("WCA_1", "WCA_2", "WCXY"), **{b: (b,) for b in (
    "BS2_S", "WCB_1", "WCB_2", "WCC", "BS1_S", "BS2_C", "BS3_S", "BS3_C", "AVA_0", "AVA_1", "AVA_2")}}
MIDLAND: dict[str, tuple[str, ...]] = {b: (b,) for b in ("WCA_1", "WCB_1", "WCB_2", "WCC", "WCD", "MS", "JM", "LSSH", "DEAN")}
LISTS: dict[str, dict[str, tuple[str, ...]]] = {"delaware": DELAWARE, "midland": MIDLAND}
COLUMNS = ["api10", "well_name", "operator", "state_code", "county", "formation_blueox", "box_bench", "box_action", "box_depth_witness",
           "box_reason", "planned", "tvd_ft", "tvd_round", "lateral_length_ft", "first_production_date", "cum_12m_oil_bbl", "oil12_kft",
           "gor12", "cohort", "mid_lon", "mid_lat", "cons_status", "cons_suggest", "cons_nearest_delta", "cons_own_delta", "sql23_nearest",
           "cons_gor_vote", "family_role"]


def list_of(tag: str, lists: Mapping[str, tuple[str, ...]]) -> str | None:
    """The list a live tag belongs to (None: the tag feeds no list, e.g. OTHER, WDFD, unmapped)."""
    for name, tags in lists.items():
        if tag in tags:
            return name
    return None


def carried_cards(old: Mapping[str, pd.DataFrame], live: pd.DataFrame, lists: Mapping[str, tuple[str, ...]]) -> pd.DataFrame:
    """Card-verdict rows of the old lists whose live tag does not put the well in that list (and is not a later human call):
    api10, list, old reason, live tag."""
    tag = dict(zip(live["api10"], live["formation_blueox"], strict=True))
    human = set(live.loc[live["formation_blueox_source"] == HUMAN_SOURCE, "api10"]) if "formation_blueox_source" in live else set()
    rows = []
    for name, d in old.items():
        c = d[d["box_reason"].fillna("").astype(str).str.startswith(CARD_PREFIX)]
        for a, why in zip(c["api10"], c["box_reason"], strict=True):
            if a in tag and a not in human and list_of(tag[a], lists) != name:
                rows.append({"api10": a, "list": name, "card": why, "live_tag": tag[a], "live_list": list_of(tag[a], lists)})
    return pd.DataFrame(rows, columns=["api10", "list", "card", "live_tag", "live_list"])


def build(live: pd.DataFrame, lists: Mapping[str, tuple[str, ...]], cards: pd.DataFrame, release: str) -> dict[str, pd.DataFrame]:
    """list name -> its rows (COLUMNS). `live` = the scored producer frame (box.bench_qc.score_consensus + box.qc_rule
    .apply_rule for the depth-witness column); a carried card moves its well from the tag's list to the reviewer's."""
    moved = dict(zip(cards["api10"], cards["list"], strict=True)) if len(cards) else {}
    why = dict(zip(cards["api10"], cards["card"], strict=True)) if len(cards) else {}
    home = [moved.get(a, list_of(t, lists)) for a, t in zip(live["api10"], live["formation_blueox"], strict=True)]
    out = {}
    for name in lists:
        d = live[[h == name for h in home]].copy()
        d["box_bench"] = name
        d["box_action"] = ["reassign" if a in moved else "keep" for a in d["api10"]]
        d["box_reason"] = [f"{why[a]} (carried; live tag {t})" if a in moved else f"live tag ({release})" for a, t in zip(d["api10"], d["formation_blueox"], strict=True)]
        d["family_role"] = "member"
        out[name] = d.reindex(columns=COLUMNS).sort_values("api10").reset_index(drop=True)
    return out


def compare(old: Mapping[str, pd.DataFrame], new: Mapping[str, pd.DataFrame], live: pd.DataFrame, lists: Mapping[str, tuple[str, ...]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(one row per well that left or joined a list, the per-list summary). A leaver's `to` is the list it is in now
    (or its live tag when that feeds no list, or 'not a live producer'); a joiner's `from` is the list it was in, or 'new'
    (first production after the newest in the old lists) or 'in no list'."""
    tag = dict(zip(live["api10"], live["formation_blueox"], strict=True))
    fp = dict(zip(live["api10"], live["first_production_date"], strict=True))
    was = {a: n for n, d in old.items() for a in d["api10"]}
    now = {a: n for n, d in new.items() for a in d["api10"]}
    newest = max(pd.to_datetime(d["first_production_date"]).max() for d in old.values() if len(d))
    rows = []
    for a, n in was.items():
        if now.get(a) != n:
            to = now.get(a) or tag.get(a, "not a live producer")
            rows.append({"api10": a, "list": n, "change": "left", "other": to, "live_tag": tag.get(a)})
    for a, n in now.items():
        if was.get(a) != n:
            frm = was.get(a) or ("new" if pd.Timestamp(fp[a]) > newest else "in no list")
            rows.append({"api10": a, "list": n, "change": "joined", "other": frm, "live_tag": tag.get(a)})
    moves = pd.DataFrame(rows, columns=["api10", "list", "change", "other", "live_tag"])
    summ = []
    for n in lists:
        m = moves[moves["list"] == n]
        left, joined = m[m["change"] == "left"], m[m["change"] == "joined"]
        o, k = len(old.get(n, [])), len(new[n])
        summ.append({"list": n, "old": o, "new": k, "kept": o - len(left), "left": len(left), "joined": len(joined),
                     "joined_new_wells": int((joined["other"] == "new").sum()), "joined_from_no_list": int((joined["other"] == "in no list").sum()),
                     "joined_from_other_lists": int((~joined["other"].isin(["new", "in no list"])).sum()),
                     "left_not_live": int((left["other"] == "not a live producer").sum()),
                     "turnover_pct": round(100.0 * (len(left) + len(joined)) / max(o, 1), 1)})
    return moves, pd.DataFrame(summ)


def manifest(basin: str, new: Mapping[str, pd.DataFrame], summ: pd.DataFrame, cards: pd.DataFrame, meta: Mapping[str, Any]) -> dict[str, Any]:
    return {"rule": RULE, "basin": basin, "lists": {n: {"tags": list(LISTS[basin][n]), "rows": len(d)} for n, d in new.items()},
            "summary": summ.to_dict("records"), "carried_cards": len(cards), **dict(meta)}
