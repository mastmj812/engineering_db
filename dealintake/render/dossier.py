"""Assemble the dossier (markdown) + per-bench artefacts from a run directory.

Conventions stated in the document itself: Di nominal /yr AND 1-yr effective,
EUR = raw 50-yr technical integral (anduin) / Novi's own EUR, SPE P10 = HIGH,
per-1,000-ft values, Novi comparison = MEDIAN of representative sticks.
No economics.
"""

from __future__ import annotations

import json
import math
import re
import zlib
from pathlib import Path
from typing import Any

from dealintake.decline import effective_from_nominal
from dealintake.render import maps
from dealintake.render.tables import (
    BOX_RECORD_HEADERS,
    BOX_RECORD_INTRO,
    BOX_RECORD_STICK_HEADERS,
    BUILDUP_HEADERS,
    NORMALIZE_COHORT_HEADERS,
    NORMALIZE_HEADERS,
    NORMALIZE_INTRO,
    PROXIMITY_HEADERS,
    bench_tvd_label,
    box_record_caption,
    box_record_rows,
    buildup_rows,
    di_pair,
    md,
    normalize_rows,
    num,
    p_value,
    pct,
    proximity_rows,
    write_csv,
)
from dealintake.select_wells import bench_code


def proposal_md(prop: dict[str, Any]) -> str:
    s = [f"# Deal proposal — {Path(prop['deal_file']).name}", ""]
    s.append(f"config_version {prop['config_version']} · snapshot: " + ", ".join(
        f"{k} {v}" for k, v in prop["snapshot"].items()))
    for w in prop.get("warnings", []):
        s.append(f"\n> WARNING: {w}")
    s.append("\n**Reviewer confirms before `evaluate`: the per-unit bench list and planned laterals in "
             "`benches.yaml` (seeded below — edit that file), the correlated window, per-bench spacing.** "
             "Declared land depths are NOT local depths (often a distant reference-log pick); formation "
             "phrases are resolved by stratigraphic order, never into a depth.\n")
    if any("bench_seed" in u for u in prop["units"]):
        s.append(md(["Unit", "DSU", "Rights", "Planned lateral ft", "Seeded ON", "Needs a look (edge / thin)"],
                    [[u["label"], u.get("dsu_name"), u.get("rights"), f"{u['planned_lateral']['median_ft']:,.0f}",
                      ", ".join(b for b, r in u["bench_seed"].items() if r["evaluate"]) or "—",
                      ", ".join(b for b, r in u["bench_seed"].items()
                                if r["why"].startswith(("edge", "thin"))) or "—"]
                     for u in prop["units"]]))
        s.append("")
    for u in prop["units"]:
        pl = u["planned_lateral"]
        s.append(f"## {u['label']} — {u['area_ac']:,.0f} ac" + (f" — DSU {u['dsu_name']}" if u.get("dsu_name") else ""))
        s.append(f"- Planned lateral: **{pl['median_ft']:,.0f} ft** median chord "
                 f"({pl['min_ft']:,.0f}–{pl['max_ft']:,.0f}), {pl['setback_ft']:.0f}-ft setback all sides, "
                 f"azimuth {pl['azimuth_deg']}° ({pl['azimuth_source']})")
        raw = u.get("declared_window_raw") or {}
        if u.get("rights"):
            s.append(f"- Rights: land file Min `{raw.get('Min_Depth')}` / Max `{raw.get('Max_Depth')}` → "
                     f"**{u['rights']}** (basin {u.get('basin')})")
        elif u.get("window_used"):
            s.append(f"- Depth window: declared {raw} → used {u['window_used']} ({u['window_source']})")
        else:
            s.append("- Depth window: no declared depths in the land file — no window applied")
        iou = u.get("pad_iou_advisory")
        s.append(f"- Novi pad IoU (advisory): {'—' if not iou else f'{iou['iou']:.2f} ({iou['pad_name']})'}")
        pdp = sorted({p["bench"] for p in u["pdp_in_unit"]})
        s.append(f"- PDP already in unit (>=30% inside): {', '.join(pdp) or 'none'}\n")
        seed = u.get("bench_seed") or {}
        if seed:
            seen = {bench_code(r["bench"]) for r in u["bench_proposal"]}
            s.append(md(["Bench", "Local median TVD ft", "Wells", "Status vs window", "Seed", "Why"],
                        [[r["bench"], r["median_tvd_ft"], r["wells"], r["status"],
                          "ON" if seed.get(bench_code(r["bench"]), {}).get("evaluate") else "off",
                          seed.get(bench_code(r["bench"]), {}).get("why", "not a target bench")]
                         for r in u["bench_proposal"]]
                        + [[b, None, 0, "—", "off", v["why"]] for b, v in seed.items() if b not in seen]))
        else:
            s.append(md(["Bench", "Local median TVD ft", "Wells", "Status vs window", "Margin ft", "Note"],
                        [[r["bench"], r["median_tvd_ft"], r["wells"], r["status"], r.get("margin_ft"), r.get("note")]
                         for r in u["bench_proposal"]]))
        s.append("\n**Gate 2 — location source per bench** (BOX sticks that count as inventory)\n")
        s.append(md(["Bench", "BOX inside", "BOX crossing", "U-turn", "Source", "Why"],
                    [[b, g.get("box_inside", 0), g.get("box_crossing", 0), g.get("box_uturn", 0),
                      g["source"], g["reason"]] for b, g in u["gate2"].items()]))
        s.append("")
    return "\n".join(s)


def _transfer_rows(G: dict[str, Any]) -> list[list[Any]]:
    """Oil + gas TC with (default) vs without the short-history transfer."""
    wo_all = G.get("tc_preview_no_transfer") or {}
    rows = []
    for stream in ("oil", "gas"):
        w, wo = (G.get("tc_preview") or {}).get(stream), wo_all.get(stream)
        if not w or not wo:
            continue
        for label, p in (("with transfer (default)", w), ("own fits (without)", wo)):
            dn, de = di_pair(p.get("Di"), p.get("b"))
            delta = None
            if label.startswith("with") and wo.get("eur_per_unit"):
                delta = f"{w['eur_per_unit'] / wo['eur_per_unit'] - 1:+.1%}"
            rows.append([stream, label, p.get("qi"), dn, de, p.get("b"), p.get("eur_per_unit"),
                         delta if delta is not None else "—"])
    return rows


def _stream_rows(B: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for stream in ("oil", "gas", "water"):
        nv = (B.get("novi") or {}).get(stream)
        if nv:
            cap = nv.get("seg1_at_cap_frac")
            seg2 = nv.get("seg2_di_nominal")
            rows.append([stream, f"Novi (median of {nv['n']} sticks)", nv.get("qi_per_1000ft"),
                         (f"{nv['di_nominal']:.2f}" if nv.get("di_nominal") is not None else "—")
                         + (f" ({cap:.0%} at 3.65 cap)" if cap else "")
                         + (f"; seg-2 {seg2:.2f}" if seg2 is not None else ""),
                         pct(nv.get("di_effective")), nv.get("b"), nv.get("eur_per_1000ft")])
        tc = (B.get("tc_preview") or {}).get(stream)
        if tc:
            dn, de = di_pair(tc.get("Di"), tc.get("b"))
            rows.append([stream, f"anduin TC preview (n={B.get('tc_preview_n_wells')})", tc.get("qi"),
                         dn, de, tc.get("b"), tc.get("eur_per_unit")])
        gr = B.get("tc_preview_gas_ratio") if stream == "gas" else None
        if gr and gr.get("eur_per_unit") is not None:
            arps = ((B.get("tc_preview") or {}).get("gas") or {}).get("eur_per_unit")
            vs = f"; {gr['eur_per_unit'] / arps:.2f}x Arps EUR" if arps else ""
            fit = (f"GOR fit {gr.get('sub_mode')}, R² {gr['r2']:.2f}" if gr.get("r2") is not None
                   else f"GOR fit {gr.get('sub_mode')}")
            rows.append([stream, f"anduin TC — ratio to cum oil ({fit}{vs})", None,
                         "— (derived)", pct(gr.get("implied_effective_decline_yr1")), None,
                         gr["eur_per_unit"]])
        wr = B.get("tc_preview_water_ratio") if stream == "water" else None
        wc = B.get("water_cohort") or {}
        if wr and wr.get("eur_per_unit") is not None:
            arps = ((B.get("tc_preview") or {}).get("water") or {}).get("eur_per_unit")
            vs = f"; {wr['eur_per_unit'] / arps:.2f}x Arps EUR" if arps else ""
            wor = math.exp(wr["alpha"]) if wr.get("alpha") is not None else None
            src = "measured" if wc.get("source") == "measured" else "CALCULATED fallback"
            rows.append([stream, f"anduin TC — WOR vs cum oil on {len(wc.get('api10s') or [])} {src} wells, "
                                 f"{wc.get('radius_mi') or 0:g} mi (WOR@0 {wor:.2f}; water tier {str(wc.get('tier', '')).upper()}{vs})"
                                 if wor is not None else f"anduin TC — WOR on measured-water analogs{vs}",
                         None, "— (derived)", pct(wr.get("implied_effective_decline_yr1")), None, wr["eur_per_unit"]])
    return rows


def _slug(text: str) -> str:
    """File-name-safe key: 'WCB_1 @ 12,620 ft' -> 'WCB_1_12620ft'. Long group
    names (many units joined by ' + ') are capped — Windows paths are finite."""
    out = re.sub(r"[^A-Za-z0-9_+-]+", "_", text.replace(",", "").replace(" ft", "ft").replace("@", "")).strip("_")
    out = re.sub(r"_+", "_", out)
    return out if len(out) <= 80 else f"{out[:64]}_{zlib.crc32(out.encode()):08x}"


def _fault_md(G: dict[str, Any], units: dict[str, Any], meta: dict[str, Any] | None) -> list[str]:
    """Fault context (config v19): our sticks and the cohort against the mapped fault layers.
    Reported, never selected on; older signals have no section."""
    from dealintake import faults

    fg = G.get("faults")
    urows = faults.unit_rows({u: v for u, v in units.items() if v})
    if not meta or not meta.get("available") or (not fg and not urows):
        return []
    s = ["\n**Fault context** — mapped fault traces against our sticks and the cohort: a lateral *crosses* a trace, is "
         f"*near* one (no crossing, within {meta['near_ft']:,.0f} ft) or is *clear*. Reported, never selected on. Traces "
         "are 2-D map lines (" + "; ".join(f"{ly['label']}: {ly['note']}" for ly in meta["layers"] if ly.get("note"))
         + "); the split is uncontrolled (operator, vintage, completion, location).\n"]
    if urows:
        s.append(md(faults.UNIT_HEADERS, urows))
    if fg and fg.get("layers"):
        s.append(f"\nCohort by fault class ({fg['perf_metric']}, median):\n")
        s.append(md(["Layer", "Class", "Wells", "Median per 1,000 ft"], faults.split_rows(fg)))
        headers, rows = faults.well_rows(fg)
        if rows:
            s.append("")
            s.append(md(headers, rows))
        quiet = [ly["label"] for ly in fg["layers"].values() if not (ly["n_crosses"] or ly["n_near"])]
        if quiet:
            s.append(f"\nNo cohort well crosses or is near a trace of: {', '.join(quiet)}.\n")
    return s


def render(run_dir: Path) -> Path:
    prop = json.loads((run_dir / "proposal.json").read_text(encoding="utf-8"))
    sig = json.loads((run_dir / "signals.json").read_text(encoding="utf-8"))
    s = [f"# Deal dossier — {Path(prop['deal_file']).stem}", ""]
    s.append("## Run snapshot (gate 0)\n")
    snap = [[k, v] for k, v in sig["snapshot"].items()]
    snap += [["config_version", sig["config_version"]], ["planned stack (shallow→deep)", ", ".join(sig["planned_stack"])],
             ["planned lateral (median of units)", f"{sig['planned_lateral_ft']:,.0f} ft"]]
    s.append(md(["Field", "Value"], snap))
    s.append("\nConventions: Di = nominal /yr with 1-yr effective beside it; EUR = raw 50-yr technical "
             "integral, per 1,000 ft of lateral; Novi figures are the MEDIAN of representative sticks "
             "(not a P50, not the erebor export's cohort mean); no economics.\n")
    for f in sig["flags"]:
        s.append(f"> FLAG: {f}")

    plan = sig.get("unit_plan")
    if plan:
        by = {u["label"]: u for u in prop["units"]}
        cls_of = {u: c["planned_lateral_ft"] for c in sig.get("lateral_classes", []) for u in c["units"]}
        s.append(f"\n## Unit plan (reviewer — {sig.get('plan_source')})\n")
        s.append(md(["Unit", "DSU", "Rights", "Benches evaluated", "Planned lateral ft",
                     *(["Lateral class ft"] if cls_of else []), "Edited vs seed"],
                    [[lb, by.get(lb, {}).get("dsu_name"), by.get(lb, {}).get("rights"),
                      ", ".join(p["benches"]) or "NOT EVALUATED", f"{p['planned_lateral_ft']:,.0f}",
                      *([f"{cls_of[lb]:,.0f}" if lb in cls_of else "—"] if cls_of else []),
                      "yes" if p["edited"] else "no"]
                     for lb, p in plan.items()]))

    s.append("\n## Bench matrix (unit x bench)\n")
    rows = []
    for bench, B in sig["benches"].items():
        for label, ub in B["units"].items():
            g3 = ub["gate3"]
            rows.append([label, bench, f"{g3['n_locations']} ({ub['gate2']['source']})",
                         g3["pdp_count_3mi_median"], g3["status"], g3["tvd_excess_3mi_ft_max"],
                         "yes" if ub["has_pdp_in_adjacent_bench"] else "no",
                         next((G["name"] for G in B["tc_groups"] if label in G["units"]), "—"),
                         "yes" if B["edge_trigger"]["fired"] else "no"])
    s.append(md(["Unit", "Bench", "Locations (src)", "pdp_count_3mi med", "Gate 3", "TVD excess max ft",
                 "PDP in adjacent bench", "TC group", "Edge"], rows))
    prox = proximity_rows(sig)
    if prox:
        s.append(f"\n## PDP proximity (unit x bench) — {sig['pdp_proximity']['rule']} (PROVISIONAL)\n")
        s.append("Rows inside an existing producer's depletion envelope are culled before the reviewer's row rules "
                 "(benches that keep BOX sticks: flagged only). Near-miss = kept, inside the flag band.\n")
        s.append(md(PROXIMITY_HEADERS, prox))

    sticks = maps.load_sticks(run_dir)
    for bench, B in sig["benches"].items():            # key: "WCB_1" or "WCB_1 @ 12,620 ft" (lateral class)
        s.append(f"\n## {bench} — {bench_tvd_label(B)}, spacing {B['spacing_ft']:,.0f} ft ({B['spacing_source']}), basin {B.get('basin')}\n")
        cls = B.get("class_units")
        if cls:
            band = B.get("lateral_band_ft")
            s.append(f"Units: {', '.join(cls)} — median planned lateral {B['planned_lateral_ft']:,.0f} ft"
                     + (f"; pool lateral band {band[0]:,.0f}-{band[1]:,.0f} ft.\n" if band else ".\n"))
            lc = B.get("length_check") or {}
            if lc.get("buckets"):
                s.append(f"**Length check** ({lc['metric']}, per 1,000 ft; flag only):\n")
                s.append(md(["Lateral bucket", "Pool wells", "Median lateral ft", "Median per 1,000 ft", "vs pool", "Flag"],
                            [[b["bucket"], b["n"], num(b["median_lateral_ft"], ",.0f"), num(b["median_per_1000ft"], ",.0f"),
                              "—" if b["vs_pool"] is None else f"{b['vs_pool'] - 1:+.0%}",
                              "FLAG" if b["flagged"] else ("ok" if b["judged"] else "too few")] for b in lc["buckets"]]))
        png = f"map_{_slug(bench)}.png"
        b_units = [u for u in prop["units"] if not cls or u["label"] in cls]
        labels = maps.curve_labels(bench, B, b_units)
        maps.bench_map(run_dir / png, bench, b_units, B, labels, sticks=sticks)
        if len(B["tc_groups"]) > 1:
            s.append(f"![{bench} map]({png})\n")
        pool = B["pool"]
        s.append(f"**Eligible pool:** {pool['n_eligible']} wells ({pool['n_excluded']} excluded: " + ", ".join(
            f"{k} {v}" for k, v in sorted(pool["exclusion_reasons"].items(), key=lambda kv: -kv[1])) + "). "
            f"Adjacent planned benches: {', '.join(pool['adjacent_planned']) or 'none'}. {pool['order_reason']}.")
        for f in pool["flags"]:
            s.append(f"\n> {f}")

        tr = B.get("short_history_transfer")
        if tr:
            s.append(f"\n### Short-history cohort transfer (default on, cutoff {tr['cutoff_months']} post-peak months)\n")
            if tr.get("error"):
                s.append(f"> {tr['flag']}: {tr['error']}")
            else:
                donors = "; ".join(
                    f"{d['stream']} Di {d['cohort_di']:.2f}/yr ({pct(effective_from_nominal(d['cohort_di'], d['cohort_b']))} eff) "
                    f"b {d['cohort_b']:.2f} from {d['donor_count']} wells" for d in tr["donors"])
                s.append(f"{tr['n_long']} long wells lent median decline to {tr['n_short']} short wells "
                         f"({len(tr['written'])} anduin forecasts rewritten; {len(tr['skipped_locked'])} locked rows "
                         f"kept; {len(tr['skipped_no_peak'])} with no peak). Lender medians: {donors}.")
                if tr["n_short"]:
                    s.append(f"\nVintage: lenders' median first prod {num(tr['long_fp_year_median'], '.1f')} vs "
                             f"short wells {num(tr['short_fp_year_median'], '.1f')}; proppant "
                             f"{num(tr['long_proppant_lbs_ft_median'], ',.0f')} vs "
                             f"{num(tr['short_proppant_lbs_ft_median'], ',.0f')} lb/ft.")
                else:
                    s.append("\nNo short wells in the pool — nothing borrowed, nothing rewritten.")
                if tr.get("flag"):
                    s.append(f"\n> {tr['flag']}")
                if tr["written"]:
                    s.append(f"\nRewritten: {', '.join(tr['written'])}")
            cmp_ = B.get("transfer_compare") or {}
            if cmp_.get("note"):
                s.append(f"\n> With/without: {cmp_['note']}.")
            if cmp_.get("flag"):
                s.append(f"\n> **{cmp_['flag']}**")

        sp = B["split"]
        s.append(f"\n### TC granularity (gate 5b, run on the whole pool): **{sp['recommendation']}** "
                 f"— metric {sp['metric']}\n")
        if sp["groups"]:
            s.append(md(["Unit", "Pool wells (nearest-unit)", "Offsets ≤ 1 mi (shared)", "Median /1,000 ft", "Eligible for own TC"],
                        [[g["unit"], g["n"], g.get("n_within_1mi"), g["median"], g["eligible"]] for g in sp["groups"]]))
        test = f"{sp['test']} p {p_value(sp['p_value'])}" if sp.get("test") else "no rank test (< 2 eligible groups)"
        s.append(f"\nMedian ratio {num(sp['median_ratio'])}, {test}; gradient "
                 f"{num(sp['gradient_per_mile'], '+,.0f')} bbl/1,000 ft per mile along the cohort axis "
                 f"(R² {num(sp['gradient_r2'])}).")
        for n in sp["notes"]:
            s.append(f"\n> {n}")
        ov = sp.get("reviewer_override")
        if ov:
            s.append(f"\n> **Reviewer grouping** (test said {ov['test_said']}): "
                     + " | ".join(" + ".join(c) for c in ov["groups"]))

        for gi, G in enumerate(B["tc_groups"]):
            s.append(f"\n### Curve {labels[gi]} — applies to {', '.join(G['units'])}; built from {len(G['tc_wells'])} wells\n")
            s.append(f"![{labels[gi]} map]({maps.curve_png(Path(png), gi).name})\n")
            if G.get("note"):
                s.append(f"> {G['note']}\n")
            if G.get("scenario"):
                s.append(f"Scenario — {G['order_reason']}; tier order {' → '.join(G.get('tier_order') or [])}.\n")
            so = G.get("standoff")
            if so:
                c = so["cohort"]
                s.append(f"**Standoff** (reported, never selected on) — cohort: {c['n_with_parent']} of {c['n']} wells had a "
                         "vertical parent" + (f", median standoff {c['median_abs_dtvd_ft']:,.0f} ft" if c["n_with_parent"] else "") + ".\n")
                s.append(md(["Unit", "Planned sticks", "Over/under a producer", "Nearest producer", "Vertical standoff ft"],
                            [[u, v["n_sticks"], v["n_with_parent"], v["nearest_bench"] or "—",
                              "—" if v["nearest_dtvd_ft"] is None else f"{v['nearest_dtvd_ft']:+,.0f}"]
                             for u, v in so["units"].items() if v]))
            meta_swd = sig.get("swd")
            if meta_swd is not None and not meta_swd.get("available"):
                s.append(f"\nSWD context unavailable ({meta_swd.get('reason') or 'not configured'}).\n")
            else:
                urows = [(u, (B["units"].get(u) or {}).get("swd")) for u in G["units"]]
                urows = [(u, v) for u, v in urows if v]
                sw = G.get("swd")
                if urows or (sw and sw.get("n")):
                    s.append("\n**SWD context (C4)** — injectors near our sticks and the cohort; standoff = landing TVD − "
                             "interval bottom (+ = above). Reported, never selected on.\n")
                if urows:
                    s.append(md(["Unit", "Sticks exposed", "Injectors (near/active)", "Nearest counted", "Distance mi",
                                 "Interval ft", "Standoff ft", "Cum MMbbl", "Status"],
                                [[u, f"{v['n_sticks_exposed']}/{v['n_sticks']}", f"{v['n_injectors']} ({v['n_near']}/{v['n_active']})",
                                  (v["nearest"] or {}).get("name") or "—", (v["nearest"] or {}).get("dist_mi") if v["nearest"] else "—",
                                  (f"{v['nearest']['interval_ft'][0]:,.0f}–{v['nearest']['interval_ft'][1]:,.0f}"
                                   if v["nearest"] and v["nearest"]["interval_ft"][0] is not None and v["nearest"]["interval_ft"][1] is not None else "—"),
                                  (f"{v['nearest']['standoff_ft']:+,.0f}" if v["nearest"] and v["nearest"]["standoff_ft"] is not None else "—"),
                                  v["nearest"]["cum_mmbbl"] if v["nearest"] else "—", (v["nearest"] or {}).get("status") or "—"]
                                 for u, v in urows]))
                if sw and sw.get("n"):
                    s.append(f"\nCohort exposure: {sw['n_exposed']} of {sw['n']} exposed; {sw['n_suspect']} poor AND exposed "
                             f"(poor = ≤ {num(sw.get('poor_cutoff'), ',.0f')} {sw['perf_metric']}).\n")
                    shown = [r for r in sw["wells"] if r["exposed"] or r["poor"]]
                    if shown:
                        s.append(md(["Well", "api10", "First prod", "TVD ft", sw["perf_metric"], "Read", "Nearest counted",
                                     "Distance mi", "Standoff ft", "Cum MMbbl", "Before / first 24 mo MMbbl"],
                                    [[r["well_name"], r["api10"], r.get("first_production_date") or "—", num(r.get("tvd_ft"), ",.0f"),
                                      num(r.get("perf_per_1000ft"), ",.0f"),
                                      "SUSPECT" if r["suspect"] else "poor" if r["poor"] else "exposed",
                                      (r["nearest"] or {}).get("name") or "—", (r["nearest"] or {}).get("dist_mi") if r["nearest"] else "—",
                                      (f"{r['nearest']['standoff_ft']:+,.0f}" if r["nearest"] and r["nearest"]["standoff_ft"] is not None else "—"),
                                      r["nearest"]["cum_mmbbl"] if r["nearest"] else "—",
                                      (f"{r['nearest']['pre_mmbbl']:g} / {r['nearest']['w24_mmbbl']:g}"
                                       if r["nearest"] and r["nearest"].get("pre_mmbbl") is not None else "—")]
                                     for r in shown]))
            s += _fault_md(G, {u: (B["units"].get(u) or {}).get("faults") for u in G["units"]}, sig.get("faults"))
            s.append(md(["Tier", "TC wells", "Median Novi EUR/1,000 ft (group pool)"],
                        [[t, G["tier_counts"].get(t, 0), G["tier_medians_novi_eur_per_1000ft"].get(t)]
                         for t in G.get("tier_order") or pool["tier_order"]]))
            for f in G["flags"]:
                s.append(f"\n> {f}")
            write_csv(run_dir / f"buildup_{_slug(f'{bench}_{G['name']}')}.csv", G["tc_wells"])
            s.append("\n**Buildup table**\n")
            s.append(md(BUILDUP_HEADERS, buildup_rows(G["tc_wells"], G.get("anduin_oil") or {})))
            s.append("\n**Three-stream comparison — Novi vs anduin TC**\n")
            s.append("Novi Di = segment 1 (days 0-540; spans year 1, so its 1-yr effective compares directly); "
                     "Novi pins segment-1 Di at 3.65/yr on many sticks — the cap share is shown. "
                     "Segment-2 Di beside it.\n")
            s.append(md(["Stream", "Source", "qi /1,000 ft (cal-day)", "Di nom /yr", "Di eff yr-1", "b",
                         "EUR /1,000 ft"], _stream_rows(G)))
            wo = _transfer_rows(G)
            if wo:
                s.append(f"\n**With vs without short-history transfer** — {G['n_transferred_in_cohort']} of "
                         f"{len(G['tc_wells'])} cohort wells carry borrowed Di/b (default = with)\n")
                s.append(md(["Stream", "TC", "qi /1,000 ft (cal-day)", "Di nom /yr", "Di eff yr-1", "b",
                             "EUR /1,000 ft", "EUR vs without"], wo))
            qc = G.get("qc")
            s.append("\n**Autoforecast QC (flags only)**\n")
            if qc:
                s.append(md(["Stream", "n", "Median Di eff", "IQR eff", "Median Di nom", "Median b", "Cohort flag"],
                            [[k, v["n"], pct(v["de_median"]),
                              None if v["de_p25"] is None else f"{pct(v['de_p25'])}–{pct(v['de_p75'])}",
                              v["di_nominal_median"], v["b_median"],
                              v["cohort_flag"] or ("—" if v["flagged"] else "report-only")]
                             for k, v in qc["streams"].items()]))
                if qc["well_flags"]:
                    s.append("\n" + md(["api10", "Stream", "Flag", "Value", "Threshold"],
                                       [[f["api10"], f["stream"], f["flag"], f["value"], f["threshold"]]
                                        for f in qc["well_flags"]]))
            else:
                s.append("_anduin not run (--no-anduin)._")
        nz = B.get("normalize")
        if nz:
            s.append(f"\n### {bench} — proximity + lateral normalization (PROTOTYPE, report-only)\n")
            if nz.get("error"):
                s.append(f"> prototype failed: {nz['error']}")
            else:
                s.append(NORMALIZE_INTRO + "\n")
                urows, wrows = normalize_rows(nz)
                s.append(md(NORMALIZE_HEADERS, urows))
                s.append(f"\n**Cohort B** — {len(wrows)} nearest wells, radius {nz['radius_mi']:g} mi, "
                         f"{nz['cohort_b_rule']}, laterals {nz['lateral_window_ft'][0]:,.0f}–{nz['lateral_window_ft'][1]:,.0f} ft\n")
                s.append(md(NORMALIZE_COHORT_HEADERS, wrows))
        rec = B.get("box_record")
        if rec:
            s.append(f"\n### {bench} — BOX record forecast on the kept BOX sticks (report-only)\n")
            if rec.get("error"):
                s.append(f"> BOX record read failed: {rec['error']}")
            else:
                s.append(BOX_RECORD_INTRO + "\n")
                urows, srows = box_record_rows(rec)
                s.append(f"_{box_record_caption(rec)}_\n")
                s.append(md(BOX_RECORD_HEADERS, urows))
                s.append(f"\n**Sticks** — {len(srows)} kept BOX sticks\n")
                s.append(md(BOX_RECORD_STICK_HEADERS, srows))

    s.append("\n## Decision log\n")
    s.append(md(["#", "Gate", "Bench", "Signal", "Decision", "By"],
                [[i + 1, d["gate"], d.get("bench"), d["signal"], d["decision"], d["by"]]
                 for i, d in enumerate(sig.get("decision_log", []))]))
    s.append("\n## Handoff\n\n- anduin TC: preview only — save in anduin after review (`included_api10s` = buildup CSV)."
             "\n- narvi scenario: generated benches are previews — build + save the scenario in narvi."
             "\n- Forecast to finance: Michael's call per bench.")
    out = run_dir / "dossier.md"
    out.write_text("\n".join(s) + "\n", encoding="utf-8")
    return out
