"""deal-intake gate 8 — hand the reviewed dossier to narvi + anduin.

`plan()` turns a finished `evaluate` run into the exact requests the apps will
receive, and checks them before anything is written:

* narvi — one composed scenario per unit (the UI's own save route, so narvi
  regenerates the sticks server-side): `deal_id` = the UI's slug of the parcel
  label, `scenario_id` = `plan_<slug>`, name = the label (the VaULt
  convention). narvi has no row rules (n_wells / keep_side / drop_<side>_rows /
  min_leg_ft), so the plan previews the IDENTICAL save recipe, matches every
  leg to the dossier's kept locations (midpoint <= MATCH_TOL_FT, same bench)
  and sends the rest as `culled_wells`. A unit whose dossier benches came from
  more than one generate call is PINNED (`ZoneModel.offset_ft`) where evaluate
  placed it — evaluate's anchor-and-shift stagger records `pin_offset_ft` per
  bench (older runs: re-derived from evaluate's own preview calls). Any dossier location the recipe
  cannot reproduce BLOCKS the unit — never a silent difference.
* anduin — one saved type curve per dossier curve (name = the dossier's
  compass name, members = the dossier cohort, peak_ramp, per lateral ft, Arps
  on every stream), the deal, and the Blue Ox zones: one zone per curve,
  scenario scope = that curve's units, tab order shallow -> deep then the
  dossier's curve order.

Read-only: narvi /api/generate previews and a warehouse read of narvi.scenario.
Cohort culls are the reviewer's job in anduin after the save (Michael
2026-10-08); a curve edited in anduin since the handoff is never overwritten.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from shapely.geometry import shape

from dealintake.geo import LocalFrame, narvi_azimuth, narvi_setbacks
from dealintake.select_wells import bench_code

MATCH_TOL_FT = 50.0
# anduin frontend DEFAULT_FILTER_SPEC (frontend/src/api/types.ts). A saved curve
# carries a FULL filter spec so anduin's "add wells" route reopens the Map tab on
# the curve's bench with PDP status, exactly like a UI-saved curve; the
# deal-intake run details ride under their own key (ignored by the UI).
ANDUIN_DEFAULT_FILTER: dict[str, Any] = {
    "formations": [], "operators": [], "counties": [], "statuses": ["PDP"],
    "first_prod_start": None, "first_prod_end": None, "lateral_min_ft": None, "lateral_max_ft": None,
    "spacing_min_ft": None, "spacing_max_ft": None,
    "spacing_include_no_neighbor": True, "spacing_include_no_data": True,
    "well_name_contains": None, "api10s": [], "water_sources": [], "scenario_classes": [],
    "scenario_benches": [], "parent_benches": [], "parent_side": "any",
    "parent_dtvd_max_ft": None, "parent_age_min_days": None, "parent_age_max_days": None,
}
FT_PER_M = 3.28084
NARVI_CATEGORIES = ["pdp", "box"]          # kept benches adopt narvi's BOX sticks (narvi #35); Novi names are refused


def slug(label: str) -> str:
    """narvi's `dealIdFor` (frontend/src/store.ts): lowercase, non-[a-z0-9] runs -> '_'."""
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def scenario_key(label: str) -> dict[str, str]:
    s = slug(label)
    return {"deal_id": s, "scenario_id": f"plan_{s}"}


def load_run(run_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    sig = json.loads((run_dir / "signals.json").read_text(encoding="utf-8"))
    prop = json.loads((run_dir / "proposal.json").read_text(encoding="utf-8"))
    return sig, prop


def unit_benches(sig: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """{unit label: {bench: UB}} over every evaluated bench (lateral classes merged)."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for B in sig["benches"].values():
        for label, UB in B["units"].items():
            if UB.get("locations"):
                out.setdefault(label, {})[B["bench"]] = UB
    return out


# ---------------------------------------------------------------------------
# narvi
# ---------------------------------------------------------------------------

def _mid(wkt_or_geom: Any) -> Any:
    """Mid-lateral point; a U-turn's (two legs) is the centroid between them."""
    from shapely import wkt as shp_wkt

    from dealintake.geo import stick_midpoint
    g = shp_wkt.loads(wkt_or_geom) if isinstance(wkt_or_geom, str) else wkt_or_geom
    return stick_midpoint(g)


def match_legs(
    targets: list[dict[str, Any]], legs: list[dict[str, Any]], frame: LocalFrame, tol_ft: float = MATCH_TOL_FT,
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], list[int]]:
    """Greedy nearest-midpoint match of dossier locations to preview legs (one
    bench). Returns ({target index: leg}, unmatched legs, unmatched target indices)."""
    tm = [frame.to_local(_mid(t["wkt"])) for t in targets]
    lm = [frame.to_local(_mid(lg["geom"])) for lg in legs]
    pairs = sorted((tm[i].distance(lm[j]) * FT_PER_M, i, j) for i in range(len(tm)) for j in range(len(lm)))
    got: dict[int, dict[str, Any]] = {}
    used: set[int] = set()
    for d, i, j in pairs:
        if d > tol_ft or i in got or j in used:
            continue
        got[i] = {**legs[j], "match_ft": round(d, 1)}
        used.add(j)
    return got, [lg for j, lg in enumerate(legs) if j not in used], [i for i in range(len(targets)) if i not in got]


def _by_bench(legs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for lg in legs:
        out.setdefault(bench_code(str(lg.get("formation") or "")), []).append(lg)
    return out


def plan_unit(
    narvi: Any, unit: dict[str, Any], ubs: dict[str, dict[str, Any]], setback_ft: float,
    upload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The composed-save body for one unit + its row match against the dossier.
    `upload` = narvi's own parcel record for this label (attributes + tracts in
    the shape its parcel card reads); None -> proposal attributes, no tracts."""
    # U-turn legs grouped: one well, one location
    from dealintake.clients.narvi import wells as narvi_legs

    label, geom = unit["label"], shape(unit["geometry"])
    frame = LocalFrame.around(geom)
    az_true = float(unit["planned_lateral"]["azimuth_deg"])
    az_grid = narvi_azimuth(az_true, geom.centroid.x, geom.centroid.y)
    if any(UB["gate2"]["source"] == "novi" for UB in ubs.values()):
        raise HandoffRefused(f"{unit['label']}: this run keeps Novi sticks ("
                             + ", ".join(sorted(b for b, UB in ubs.items() if UB["gate2"]["source"] == "novi"))
                             + "), which are no longer locations — re-run propose and evaluate (config v18)")
    gen = {b: UB for b, UB in ubs.items() if UB["gate2"]["source"] != "box"}
    kept = {b: UB for b, UB in ubs.items() if UB["gate2"]["source"] == "box"}
    order = sorted(gen, key=lambda b: gen[b]["tvd_ft"])
    zones = [{"formation": b, "target_tvd_ft": gen[b]["tvd_ft"], "spacing_ft": gen[b]["spacing_ft"],
              **({"well_type": gen[b]["well_type"]} if gen[b].get("well_type", "single") != "single" else {})}
             for b in order]
    # the reviewer's unit anchor (east / west lease line, center) — evaluate records it on every bench
    anchor = next((UB.get("anchor") for UB in ubs.values() if UB.get("anchor")), None)
    # the reviewer's heel/toe setback (benches.yaml unit `end_setback_ft`) — evaluate records it on every bench
    end_sb = next((UB.get("end_setback_ft") for UB in ubs.values() if UB.get("end_setback_ft") is not None), None)
    sbk = narvi_setbacks(az_true, setback_ft, end_sb)
    base_sp = zones[0]["spacing_ft"] if zones else 0.0
    issues: list[str] = []

    # evaluate's own calls: winerack benches together, every other bench alone
    wr = [b for b in order if gen[b].get("winerack")]
    calls = ([wr] if wr else []) + [[b] for b in order if b not in wr]
    # evaluate records the stagger pins (narvi frame) it placed each bench with
    pins: dict[str, float] = {b: float(gen[b]["pin_offset_ft"]) for b in order if gen[b].get("pin_offset_ft") is not None}
    if not pins and len(calls) > 1:              # runs before 2026-10-08: re-derive from the preview calls
        for call in calls:
            zs = [z for z in zones if z["formation"] in call]
            got = _by_bench(narvi_legs(narvi.generate(geom, zs, setback_ft=setback_ft,
                                                      spacing_ft=zs[0]["spacing_ft"], azimuth_deg=az_grid,
                                                      anchor=anchor, **sbk)))
            for b in call:
                hit, _, miss = match_legs(gen[b]["locations"], got.get(b, []), frame)
                if miss or not hit:
                    issues.append(f"{b}: {len(miss)} dossier location(s) not reproduced by narvi's preview "
                                  "— re-run evaluate (narvi or inputs changed since)")
                    continue
                pins[b] = float(hit[min(hit)]["gunbarrel_x_ft"])
    for z in zones:
        if z["formation"] in pins:
            z["offset_ft"] = pins[z["formation"]]

    params = {"spacing_ft": base_sp, "setback_ft": setback_ft, "azimuth_deg": az_grid, "well_type": "single",
              **({"anchor": anchor} if anchor else {}), **sbk}
    rows: list[dict[str, Any]] = []
    culled: list[str] = []
    if zones and not issues:
        save_legs = _by_bench(narvi_legs(narvi.generate(geom, zones, setback_ft=setback_ft, spacing_ft=base_sp,
                                                        anchor=anchor,
                                                        azimuth_deg=az_grid, **sbk)))
        for b in order:
            targets = gen[b]["locations"]
            hit, extra, miss = match_legs(targets, save_legs.get(b, []), frame)
            for i, t in enumerate(targets):
                lg = hit.get(i)
                rows.append({"bench": b, "well_name": lg and lg["well_name"], "status": "kept" if lg else "MISSING",
                             "lateral_ft": lg and lg.get("completed_lateral_ft"), "match_ft": lg and lg["match_ft"],
                             "offset_ft": lg and lg.get("gunbarrel_x_ft"), "tvd_ft": gen[b]["tvd_ft"],
                             "leg_offsets_ft": lg and lg.get("gunbarrel_xs"), "wkt": t["wkt"]})
            for lg in extra:
                culled.append(lg["well_name"])
                rows.append({"bench": b, "well_name": lg["well_name"], "status": "culled",
                             "lateral_ft": lg.get("completed_lateral_ft"), "match_ft": None, "wkt": lg["geom"].wkt,
                             "offset_ft": lg.get("gunbarrel_x_ft"), "tvd_ft": gen[b]["tvd_ft"],
                             "leg_offsets_ft": lg.get("gunbarrel_xs"),
                             "why": "; ".join(gen[b].get("row_rules") or []) or "not a dossier location"})
            if miss:
                issues.append(f"{b}: {len(miss)} of {len(targets)} dossier location(s) not in the save recipe's sticks")
            for lg in save_legs.get(b, []):
                if not lg.get("well_name"):
                    issues.append(f"{b}: preview leg without a well_name — cannot cull by name")
        stray = sorted(set(save_legs) - set(order))
        if stray:
            issues.append(f"save recipe generated unexpected bench(es) {stray}")

    win = unit.get("window_used") or [None, None]
    declared = str(unit.get("window_source") or "").startswith("declared")
    body = {
        **scenario_key(label), "name": label, "parcel": unit["geometry"],   # what evaluate generated on
        "bench_sources": {**{b: "generate" for b in gen}, **{b: "box" for b in kept}},
        # kept benches: the BOX sticks the reviewer's cull_box_pdp dropped are culled from narvi's adoption by name
        "categories": NARVI_CATEGORIES,
        "culled_wells": sorted({*culled, *(n for UB in kept.values() for n in UB.get("box_culled") or [])}),
        "category_overrides": {},
        "params": params, "zones": zones, "source_azimuth": False,
        "deal_terms": {
            "min_depth_ft": win[0], "max_depth_ft": win[1],
            # narvi reads a basis starting "land file declared" as not-yet-correlated
            "basis": (f"land file declared — {unit.get('rights') or ''}" if declared
                      else str(unit.get("window_source") or "")),
            "attributes": (upload or {}).get("attributes") or unit.get("attributes") or {},
            "tracts": (upload or {}).get("tracts") or [],
        },
    }
    return {
        "label": label, "dsu": unit.get("dsu_name") or label, "body": body, "rows": rows,
        "pins": pins, "azimuth_true_deg": az_true, "azimuth_grid_deg": round(az_grid, 2),
        "expected": {b: len(UB["locations"]) for b, UB in ubs.items()},
        "box_benches": {b: [loc["id"] for loc in UB["locations"]] for b, UB in kept.items()},
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# anduin
# ---------------------------------------------------------------------------

def codename_for(deal_folder: str) -> str:
    """Blue Ox codename from the Deal Folder name: lowercase, letters and digits
    only — `RALLY CAPS` -> `rallycaps`, `Gator Tails` -> `gatortails`."""
    return re.sub(r"[^a-z0-9]", "", deal_folder.lower())


def water_save(sig: dict[str, Any], G: dict[str, Any]) -> dict[str, Any] | None:
    """Save the screen curve's water as WOR-on-measured-analogs (anduin ratio_cohorts) when the run's config says so
    (water.save_ratio — off until the Blue Ox drop accepts ratio water, ledger §14) and the preview built one."""
    wc, prev = G.get("water_cohort") or {}, G.get("tc_preview_water_ratio")
    if not (sig.get("water_save_ratio") and wc.get("api10s") and prev):
        return None
    return {"api10s": list(wc["api10s"]),
            "record": {k: wc.get(k) for k in ("method", "tier", "source", "radius_mi", "thin", "nm_share", "n_eligible")}
                      | {"n_wells": len(wc["api10s"])}}


def pool_rule_text(rule: dict[str, Any]) -> str:
    """One line for a reviewer pool rule (config v16), as the dossier states it."""
    parts = [f"tags {', '.join(rule.get('tags') or [])}"] if rule.get("tags") else []
    if rule.get("min_standoff_ft") is not None:
        parts.append(f">= {float(rule['min_standoff_ft']):,.0f} ft below the local {'/'.join(rule.get('below') or [])} "
                     "median TVD")
    if rule.get("scenario_classes"):
        parts.append(f"dev_scenario class {' / '.join(rule['scenario_classes'])} only")
    if rule.get("admit_standalone"):
        parts.append(f"standalone well(s) admitted: {', '.join(rule['admit_standalone'])}")
    return "; ".join(parts)


def plan_curves(sig: dict[str, Any], prop: dict[str, Any], run_dir: Path, codename: str = "") -> list[dict[str, Any]]:
    """One saved type curve + one Blue Ox zone per dossier curve, in tab order.
    The saved CURVE name carries the deal codename in front (`rallycaps_WCB_2_SE`)
    so curves stay unique across deals in the anduin library; the Blue Ox ZONE
    name (= the workbook tab) does not (`WCB_2_SE`) — Michael 2026-10-08."""
    from dealintake.render.dossier_html import _labels

    out: list[dict[str, Any]] = []
    benches = sorted(sig["benches"].items(), key=lambda kv: kv[1].get("tvd_ft") or 0.0)
    for key, B in benches:
        groups = B.get("tc_groups") or []
        for G, label in zip(groups, _labels(key, B, prop), strict=True):
            name = f"{codename}_{label}" if codename else label
            api10s = [w["api10"] for w in G["tc_wells"]]
            roles = {(B["units"].get(u) or {}).get("role", "base") for u in G["units"]}
            issues = []
            if len(roles) > 1:
                issues.append(f"units mix roles {sorted(roles)} — one zone needs one reserve category")
            if not api10s:
                issues.append("empty cohort")
            oil = (G.get("tc_preview") or {}).get("oil") or {}
            water_ratio = water_save(sig, G)
            prule = {k: v for k, v in (B.get("pool_rule") or {}).items() if v is not None}
            formations = list(prule.get("tags") or [B["bench"]])
            out.append({
                "name": name, "bench": B["bench"], "key": key, "units": G["units"],
                "dsus": [next((u.get("dsu_name") for u in prop["units"] if u["label"] == lb), lb) for lb in G["units"]],
                "n_wells": len(api10s),
                "reserve_category": "UPSIDE" if roles == {"upside"} else "PUD",
                "preview_oil": {k: oil.get(k) for k in ("qi", "Di", "b", "Df", "eur_per_unit")},
                "issues": issues,
                "save_body": {
                    "name": name,
                    "notes": f"deal-intake handoff: {run_dir.as_posix()} (config v{sig.get('config_version')}), "
                             f"bench {B['bench']}, units {', '.join(G['units'])}",
                    # A reviewer pool rule (config v16) widens the tags and may select on
                    # dev_scenario class — the saved spec says so, or anduin's buildup
                    # would call the extra-tag members off-filter (Eggs Tyrone WCB_1).
                    "filter_spec": {**ANDUIN_DEFAULT_FILTER, "formations": formations,
                                    "scenario_classes": list(prule.get("scenario_classes") or []),
                                    "dealintake": {"run_dir": run_dir.as_posix(),
                                                   "config_version": sig.get("config_version"),
                                                   "units": G["units"],
                                                   "cohort_rule": (f"reviewer pool rule: {pool_rule_text(prule)}"
                                                                   if prule else G.get("order_reason")),
                                                   **({"pool_rule": prule} if prule else {}),
                                                   **({"water": water_ratio["record"]} if water_ratio else {})}},
                    "included_api10s": api10s,
                    "normalization_basis": "per_lateral_ft",
                    "alignment_method": "peak_ramp",
                    **({"stream_modes": {"water": "ratio"}, "ratio_cohorts": {"water": water_ratio["api10s"]}}
                       if water_ratio else {}),
                    "provenance": {
                        "selection_events": [{"kind": "click_add", "at": datetime.now(UTC).isoformat(),
                                              "api10s": api10s,
                                              "filters": {"source": "deal-intake cohort", "group": G["name"]}}],
                        "formations": formations,
                    },
                },
                "zone": {"zone_name": label, "reserve_category": "UPSIDE" if roles == {"upside"} else "PUD",
                         "benches": [B["bench"]], "scenario_scope": [scenario_key(u) for u in G["units"]]},
            })
    return out


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------

def existing_scenarios(conn: Any, keys: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Read-only: what narvi already holds under the planned ids."""
    if not keys:
        return {}
    rows = conn.execute(
        "SELECT deal_id, scenario_id, name, updated_at, "
        "(SELECT count(*) FROM jsonb_object_keys(COALESCE(summary->'category_overrides', '{}'::jsonb))) "
        "AS n_overrides "
        "FROM narvi.scenario WHERE deal_id = ANY(%s)", ([k["deal_id"] for k in keys],)).fetchall()
    return {(r[0], r[1]): {"name": r[2], "updated_at": r[3].isoformat() if r[3] else None, "n_overrides": r[4]}
            for r in rows}


def plan(
    run_dir: Path, narvi: Any, cfg: Any, *, deal: str, codename: str, deal_folder: str | None = None, conn: Any = None,
) -> dict[str, Any]:
    sig, prop = load_run(run_dir)
    setback = float(cfg["planned_lateral"]["setback_ft"])
    ub = unit_benches(sig)
    issues: list[str] = []
    uploads: dict[str, dict[str, Any]] = {}
    deal_file = Path(prop.get("deal_file") or "")
    if deal_file.is_file():
        uploads = {pc["label"]: pc for pc in narvi.upload_parcels(deal_file)}   # stateless parse
    else:
        issues.append(f"deal file {deal_file} not found — narvi parcel cards would lose the land tracts")
    units = [plan_unit(narvi, u, ub[u["label"]], setback, uploads.get(u["label"]))
             for u in prop["units"] if u["label"] in ub]
    for u in units:
        if uploads and u["label"] not in uploads:
            issues.append(f"{u['label']}: not in the deal file's parcels (relabelled since propose?)")
    curves = plan_curves(sig, prop, run_dir, codename)
    keys = [scenario_key(u["label"]) for u in units]
    have = existing_scenarios(conn, keys) if conn is not None else None
    for u in units:
        k = (u["body"]["deal_id"], u["body"]["scenario_id"])
        u["existing"] = None if have is None else have.get(k)
    covered = {(lb, c["bench"]) for c in curves for lb in c["units"]}
    issues += [f"{u['label']} {b}: located in the dossier but no curve applies to it"
              for u in units for b in u["expected"] if (u["label"], b) not in covered]
    names = [c["zone"]["zone_name"] for c in curves]
    issues += [f"duplicate zone name {n}" for n in sorted({n for n in names if names.count(n) > 1})]
    issues += [f"zone name {n!r} is over 26 characters (Blue Ox tab limit)" for n in names if len(n) > 26]
    blocked = issues + [f"{u['label']}: {i}" for u in units for i in u["issues"]] \
        + [f"{c['name']}: {i}" for c in curves for i in c["issues"]]
    return {
        "deal": deal, "codename": codename, "deal_folder": deal_folder or codename, "run_dir": run_dir.as_posix(),
        "config_version": sig.get("config_version"), "planned_at": datetime.now(UTC).isoformat(),
        "status": "BLOCKED" if blocked else "READY", "blocked": blocked,
        "units": units, "curves": curves,
        "blueox_zones": [c["zone"] for c in curves],
        "narvi_selections": keys,
        "narvi_checked": have is not None,
    }


# ---------------------------------------------------------------------------
# apply (--apply): narvi first (the Blue Ox config pins its updated_at), then
# anduin curves -> deal -> Blue Ox config. handoff_state.json in the run dir
# records what THIS handoff wrote, so a re-run can tell its own rows from rows
# the reviewer edited since: edited rows are never overwritten. anduin
# "versions" are never used (Michael 2026-10-08: confusing, hidden behind one
# name) — a handoff curve is the frozen SCREEN record; the reviewer's work-up
# is a separate `<name>_v2` curve. A re-run after a fresh evaluate updates the
# handoff's OWN untouched curves in place (same id: membership + re-aggregate).
# ---------------------------------------------------------------------------

STATE_FILE = "handoff_state.json"
PLANNED = ("generated", "box")


class HandoffRefused(RuntimeError):
    pass


def _hash(obj: Any) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def load_state(run_dir: Path) -> dict[str, Any]:
    f = run_dir / STATE_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"narvi": {}, "anduin": {"curves": {}}}


def _save_state(run_dir: Path, state: dict[str, Any]) -> None:
    (run_dir / STATE_FILE).write_text(json.dumps(state, indent=1, default=str), encoding="utf-8")


def narvi_saved(conn: Any, deal_id: str, scenario_id: str) -> dict[str, Any]:
    """Read-only: the saved header stamp + planned sticks per bench."""
    hdr = conn.execute("SELECT updated_at FROM narvi.scenario WHERE deal_id = %s AND scenario_id = %s",
                       (deal_id, scenario_id)).fetchone()
    rows = conn.execute(
        "SELECT formation, detail->>'category', count(*) FROM narvi.inventory_well "
        "WHERE deal_id = %s AND scenario_id = %s GROUP BY 1, 2", (deal_id, scenario_id)).fetchall()
    per: dict[str, int] = {}
    for f, cat, n in rows:
        if cat in PLANNED:
            per[bench_code(f)] = per.get(bench_code(f), 0) + int(n)
    return {"updated_at": hdr[0].isoformat() if hdr and hdr[0] else None, "planned": per}


def curve_snapshot(row: dict[str, Any]) -> str:
    """What the reviewer can change on a saved curve: name, membership, per-well
    fit overrides, risking, fitted parameters, post-save membership edits."""
    streams = (row.get("series") or {}).get("streams") or {}
    fitted = {s: {k: round(float(v), 6) for k, v in ((d or {}).get("fitted") or {}).items()
                  if k in ("qi", "Di", "b", "Df", "qo", "peak_index") and v is not None}
              for s, d in streams.items()}
    prov = row.get("provenance") or {}
    return _hash({"name": row.get("name"), "api10s": sorted(row.get("included_api10s") or []),
                  "risk": row.get("risk_multipliers") or {}, "fitted": fitted,
                  "overrides": row.get("forecast_overrides") or {},
                  "post": [prov.get("post_save_removals"), prov.get("post_save_additions")]})


def _refuse_edited_narvi(P: dict[str, Any], state: dict[str, Any], live: dict[str, Any], replace: bool) -> None:
    refused = []
    for u in P["units"]:
        k = f"{u['body']['deal_id']}/{u['body']['scenario_id']}"
        st, now = state["narvi"].get(k), live[k]
        if now["updated_at"] and not replace and (st is None or st["updated_at"] != now["updated_at"]):
            refused.append(f"narvi {k}: " + ("already saved outside this handoff" if st is None
                                             else f"edited in narvi since the handoff ({now['updated_at'][:16]})"))
    if refused:
        raise HandoffRefused("; ".join(refused) + " — nothing written. Re-run with --replace to overwrite narvi.")


def _norm_name(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def find_deal(deals: list[dict[str, Any]], name: str, codename: str, config_of: Any = None) -> dict[str, Any] | None:
    """The anduin deal this handoff writes to, or None (create one).

    One anduin deal = one Blue Ox codename = one governing workbook, so the match must not
    hinge on spelling (Snare 2026-12-01: the reviewer's deal was `snare`, the handoff asked
    for `Snare`, found nothing and created a second deal on the same codename). Order:
      1. the exact name;
      2. the same name or the codename ignoring case, spaces and punctuation;
      3. a deal whose saved Blue Ox config already carries this codename (`config_of`).
    More than one candidate at a step is refused by name — the reviewer says which."""
    def one(found: list[dict[str, Any]], how: str) -> dict[str, Any] | None:
        if len(found) > 1:
            raise HandoffRefused(
                f"{len(found)} anduin deals match {name!r} / codename {codename!r} ({how}): "
                + ", ".join(f"{d['name']!r} ({str(d.get('created_at') or '')[:10] or d['id']})" for d in found)
                + " — one deal per codename; remove or rename the extra one, then re-run. Nothing written to anduin.")
        return found[0] if found else None

    exact = one([d for d in deals if d["name"] == name], "same name")
    if exact:
        return exact
    keys = {_norm_name(name), _norm_name(codename)} - {""}
    loose = one([d for d in deals if _norm_name(d["name"]) in keys], "same name ignoring case and spacing")
    if loose or config_of is None:
        return loose
    return one([d for d in deals
                if _norm_name(((config_of(d["id"]) or {}).get("config") or {}).get("codename")) == _norm_name(codename)
                and _norm_name(codename)], "same Blue Ox codename")


def last_drop_settings(anduin: Any, skip_deal_id: str) -> dict[str, Any]:
    """levels / curve_months / prepared_by from the newest OTHER deal with a Blue Ox
    config — the house convention (every 2026 drop: P10/P25/P75/P90, 600 months,
    'Mast'); a new deal never ships P50-only by accident."""
    for d in sorted(anduin.deals(), key=lambda d: str(d.get("created_at") or ""), reverse=True):
        if d["id"] == skip_deal_id:
            continue
        c = (anduin.blueox_config(d["id"]) or {}).get("config")
        if c:
            return {k: c[k] for k in ("levels", "curve_months", "prepared_by") if k in c}
    return {}


def apply(
    P: dict[str, Any], run_dir: Path, narvi: Any, anduin: Any, conn_factory: Any, *,
    replace: bool = False, saved_fn: Any = narvi_saved,
) -> dict[str, Any]:
    """Write the plan. Refuses (HandoffRefused) on a BLOCKED plan, on any curve
    edited in anduin since this handoff wrote it (always), and on narvi / Blue Ox
    config rows edited since (unless replace)."""
    if P["status"] != "READY":
        raise HandoffRefused("plan is BLOCKED — fix what handoff.html lists, then re-run the dry run")
    state = load_state(run_dir)
    out: dict[str, Any] = {"applied_at": datetime.now(UTC).isoformat(), "narvi": [], "curves": [], "notes": []}

    # ---- narvi ---------------------------------------------------------------
    keys = {f"{u['body']['deal_id']}/{u['body']['scenario_id']}": u for u in P["units"]}
    with conn_factory() as conn:
        live = {k: saved_fn(conn, u["body"]["deal_id"], u["body"]["scenario_id"]) for k, u in keys.items()}
    _refuse_edited_narvi(P, state, live, replace)
    anduin.login()                                   # fail on a stale login BEFORE the first write
    for k, u in keys.items():
        b, st = u["body"], state["narvi"].get(k)
        if st and st["body"] == _hash(b) and live[k]["updated_at"] == st["updated_at"]:
            out["narvi"].append({"scenario": k, "action": "unchanged", "verified": True})
            continue
        narvi.save_composed(b)
        with conn_factory() as conn:
            got = saved_fn(conn, b["deal_id"], b["scenario_id"])
        ok = got["planned"] == u["expected"]
        state["narvi"][k] = {"updated_at": got["updated_at"], "body": _hash(b)}
        _save_state(run_dir, state)
        out["narvi"].append({"scenario": k, "action": "saved", "planned": got["planned"],
                             "expected": u["expected"], "verified": ok})
        if not ok:
            raise HandoffRefused(f"narvi {k}: saved sticks {got['planned']} != plan {u['expected']} — stopped "
                                 "before anduin; open the scenario in narvi")

    # Curve names are zone names once a drop ships (contract: FINAL). A naming-rule
    # change must never rename a handed-off deal's curves or add duplicates beside them.
    had = set(state["anduin"]["curves"])
    if had and not had <= {c["name"] for c in P["curves"]}:
        gone = sorted(had - {c["name"] for c in P["curves"]})
        raise HandoffRefused(f"curve names changed since this deal's handoff ({', '.join(gone)} no longer planned) — "
                             "names are final once a drop ships; nothing written to anduin")

    # ---- anduin: deal ----------------------------------------------------------
    deal = find_deal(anduin.deals(), P["deal"], P["codename"], anduin.blueox_config)
    if deal is None:
        deal = anduin.create_deal(P["deal"], f"deal-intake handoff {P['run_dir']}")
        out["notes"].append(f"anduin deal {P['deal']} created")
    elif deal["name"] != P["deal"]:
        out["notes"].append(f"anduin deal {P['deal']!r} matched to the EXISTING deal {deal['name']!r} "
                            "(same name ignoring case / same Blue Ox codename) — no second deal created")
    state["anduin"]["deal_id"] = deal["id"]
    on_deal = {c["name"]: c["id"] for c in (anduin.deal(deal["id"]).get("curves") or [])}

    # ---- anduin: curves ----------------------------------------------------------
    ids: dict[str, str] = {}
    for c in P["curves"]:
        body, st = c["save_body"], state["anduin"]["curves"].get(c["name"])
        prev_id = st["id"] if st else on_deal.get(c["name"])
        edited = None
        if st:
            try:
                row = anduin.type_curve(st["id"])
            except Exception:  # noqa: BLE001 — a deleted curve: save fresh
                row, prev_id = None, None
            if row is not None and (curve_snapshot(row) != st["snapshot"]
                                    or str(row.get("deal_id")) != str(deal["id"])):
                edited = "edited in anduin since the handoff"
        elif prev_id:
            edited = "a curve with this name is already on the deal (not from this handoff)"
        if edited:
            raise HandoffRefused(f"anduin curve {c['name']}: {edited} — stopped; your edits are kept and the "
                                 f"handoff never overwrites an edited curve. Save a work-up as {c['name']}_v2.")
        if st and prev_id and st["body"] == _hash(body["included_api10s"]):
            ids[c["name"]] = st["id"]
            out["curves"].append({"name": c["name"], "id": st["id"], "action": "unchanged"})
            continue
        if st and prev_id:
            # our own untouched curve, cohort changed by a re-evaluate: same id, new members
            old, new = set(row["included_api10s"]), set(body["included_api10s"])
            anduin.patch_membership(prev_id, sorted(new - old), sorted(old - new),
                                    {"code": "other", "note": f"deal-intake re-evaluate {P['run_dir']}: cohort rule"})
            row, action = anduin.reaggregate(prev_id), "updated in place"
        else:
            row = anduin.save_type_curve(body)
            row, action = anduin.patch_type_curve(row["id"], {"deal_id": deal["id"]}), "saved"
        ids[c["name"]] = row["id"]
        oil = (((row.get("series") or {}).get("streams") or {}).get("oil") or {}).get("fitted") or {}
        want, got = c["preview_oil"].get("eur_per_unit"), oil.get("eur_per_unit")
        state["anduin"]["curves"][c["name"]] = {"id": row["id"], "snapshot": curve_snapshot(row),
                                               "body": _hash(body["included_api10s"])}
        _save_state(run_dir, state)
        out["curves"].append({"name": c["name"], "id": row["id"], "action": action,
                              "oil_eur_per_1000ft": got, "dossier_preview": want,
                              "diff_pct": round(100 * (got / want - 1.0), 2) if want and got else None})

    # ---- anduin: Blue Ox config ------------------------------------------------
    cur = (anduin.blueox_config(deal["id"]) or {}).get("config")
    if cur and state["anduin"].get("config") and _hash(cur) != state["anduin"]["config"] and not replace:
        raise HandoffRefused("anduin Blue Ox config edited since the handoff — curves saved, config NOT "
                             "touched. Re-run with --replace to overwrite it.")
    if cur and (cur.get("zones") or []) and not state["anduin"].get("config") and not replace:
        # an existing deal with zones this handoff never wrote (the reviewer's own drop config):
        # its zones point at HIS curves — never re-point them silently (Snare 2026-12-01)
        _save_state(run_dir, state)
        raise HandoffRefused(
            f"anduin deal {deal['name']!r} already has a Blue Ox config this handoff did not write (zones "
            + ", ".join(str(z.get("zone_name")) for z in cur["zones"])
            + ") — curves saved on the deal, config NOT touched. Re-run with --replace to re-point its zones "
            "at the handoff curves.")
    house = cur or last_drop_settings(anduin, deal["id"])
    cfg = {
        "codename": P["codename"],
        "curve_months": house.get("curve_months", 600),
        "levels": house.get("levels", ["P10", "P25", "P75", "P90"]),
        "prepared_by": house.get("prepared_by") or (anduin.user or {}).get("display_name") or "Mast",
        "zones": [{**c["zone"], "type_curve_id": ids[c["name"]]} for c in P["curves"]],
        "narvi_selections": P["narvi_selections"],
        "exclude_benches": (cur or {}).get("exclude_benches", []),
    }
    saved = anduin.put_blueox_config(deal["id"], cfg)
    state["anduin"]["config"] = _hash(saved.get("config"))
    _save_state(run_dir, state)
    out["deal"] = {"name": P["deal"], "id": deal["id"], "zones": len(cfg["zones"]),
                   "scenarios_pinned": len(cfg["narvi_selections"])}
    return out
