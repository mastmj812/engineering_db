"""The reviewer's Stage 2 picture: dossier.html rendered from signals.json.

Per bench (one pool per bench; per bench x lateral class under pooling=class): the map, the pool and its tiers, the split
test, and per TC group the RATE-TIME OVERLAY (anduin TC per 1,000 ft vs the
Novi representative-stick median, with the no-transfer curve when one
exists), the three-stream table, QC flags and the buildup table. A summary
table up top links every curve. Conventions as the markdown dossier: Di
nominal /yr with 1-yr effective beside it, EUR = raw 50-yr integral per
1,000 ft, Novi = MEDIAN of representative sticks (not a P50), no economics.
dossier.md stays as the plain-text record; this page is what Michael reads.
"""

from __future__ import annotations

import html
import io
import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from dealintake.decline import effective_from_nominal
from dealintake.render import maps
from dealintake.render.dossier import _slug, _stream_rows, _transfer_rows
from dealintake.render.tables import (
    BOX_RECORD_HEADERS,
    BOX_RECORD_INTRO,
    BOX_RECORD_STICK_HEADERS,
    BUILDUP_HEADERS,
    COHORT_HEADERS,
    NORMALIZE_COHORT_HEADERS,
    NORMALIZE_HEADERS,
    NORMALIZE_INTRO,
    PROXIMITY_HEADERS,
    bench_tvd_label,
    box_record_caption,
    box_record_rows,
    buildup_rows,
    cohort_rows,
    di_pair,
    normalize_rows,
    num,
    p_value,
    pct,
    proximity_rows,
)

INK = "#111827"
STREAM_UNIT = {"oil": "bbl/d per 1,000 ft", "gas": "Mcf/d per 1,000 ft", "water": "bbl/d per 1,000 ft"}
DAYS_PER_MONTH = 365.25 / 12


class _Raw(str):
    """Pre-escaped HTML."""


def _esc(v: Any) -> str:
    return html.escape("—" if v is None else str(v))


def _cell(v: Any) -> str:
    if isinstance(v, _Raw):
        return v
    if isinstance(v, float):
        return html.escape(f"{v:,.2f}" if abs(v) < 100 else f"{v:,.0f}")
    return _esc(v)


def _inj_cell(n: dict[str, Any] | None) -> Any:
    if not n:
        return "—"
    so = n.get("standoff_ft")
    st = "standoff n/a" if so is None else f"{abs(so):,.0f} ft {'above' if so > 0 else 'below'}"
    iv = n.get("interval_ft") or [None, None]
    ivs = f"{iv[0]:,.0f}–{iv[1]:,.0f} ft" if iv[0] is not None and iv[1] is not None else "interval n/p"
    return _Raw(f'{html.escape(str(n.get("name")))} <span class="meta">{html.escape(str(n.get("operator") or ""))}</span><br>'
                f"{n['dist_mi']:g} mi · {ivs} · {st}" + (" · <b>near</b>" if n.get("near") else ""))


def _swd_blocks(G: dict[str, Any], sticks: dict[str, dict[str, Any]], name: dict[str, str],
                meta: dict[str, Any] | None) -> list[str]:
    """SWD context (C4): injector proximity per DSU + cohort exposure beside
    performance. Reported, never selected on; older signals have no section."""
    out: list[str] = []
    sw = G.get("swd")
    unit_rows = [(u, v.get("swd")) for u, v in sticks.items() if v.get("swd")]
    if meta is not None and not meta.get("available"):
        out.append(f'<div class="meta">SWD context unavailable ({_esc(meta.get("reason") or "not configured")}).</div>')
        return out
    if not sw and not unit_rows:
        return out
    r_mi = (meta or {}).get("radius_mi") or (unit_rows[0][1]["radius_mi"] if unit_rows else None)
    vw = (meta or {}).get("vert_window_ft") or (unit_rows[0][1]["vert_window_ft"] if unit_rows else None)
    out.append('<div><b>SWD context (C4)</b> <span class="meta">saltwater-disposal injectors within '
               + (f"{r_mi:g} mi" if r_mi else "the radius") + " of a stick (surface point to the stick); standoff = landing TVD "
               "− permitted interval bottom; 'near' = interval within " + (f"{vw:,.0f} ft" if vw else "the window")
               + " of the landing; volumes = reported H-10 since 2015. Context for the reviewer — "
               "on Toucan (2026-10-06) exposure did not predict BS2_S performance.</span></div>")
    if unit_rows:
        out.append(_table(["DSU", "Planned sticks exposed", "Injectors (near / active)", "Nearest counted injector",
                           "Largest (MMbbl)", "Latest max psi"],
                          [[name.get(u, u), f"{v['n_sticks_exposed']}/{v['n_sticks']}",
                            f"{v['n_injectors']} ({v['n_near']} / {v['n_active']})" if v["n_injectors"] else "none within radius",
                            _inj_cell(v["nearest"]),
                            f"{v['biggest']['name']} {v['biggest']['cum_mmbbl']:g}" if v.get("biggest") else "—",
                            num(v.get("max_latest_psi"), ",.0f")]
                           for u, v in unit_rows]))
    if sw and sw.get("n"):
        out.append(f'<div><b>Cohort exposure</b> <span class="meta">{sw["n_exposed"]} of {sw["n"]} cohort wells have a counted '
                   f'injector within the radius; {sw["n_suspect"]} are both poor (≤ {num(sw.get("poor_cutoff"), ",.0f")} '
                   f'{_esc(sw["perf_metric"])}, half the cohort median {num(sw.get("perf_median"), ",.0f")}) and exposed.'
                   + (f' Exposed median {num(sw["exposed_median"], ",.0f")} (n={sw["n_exposed_scored"]}) vs clear '
                      f'{num(sw["clear_median"], ",.0f")} (n={sw["n_clear_scored"]}).'
                      if sw.get("exposed_median") is not None and sw.get("clear_median") is not None else "")
                   + "</span></div>")
        shown = [r for r in sw["wells"] if r["exposed"] or r["poor"]]
        if shown:
            out.append(_table(["Well", "First prod", "TVD ft", _esc(sw["perf_metric"]), "Read", "Injectors (near)",
                               "Nearest counted injector", "Injected before / first 24 mo (MMbbl)", "Latest max psi"],
                              [[f"{r['well_name']} ({r['api10']})", r.get("first_production_date") or "—",
                                num(r.get("tvd_ft"), ",.0f"), num(r.get("perf_per_1000ft"), ",.0f"),
                                _chip("SUSPECT: poor + exposed", "#dc2626") if r["suspect"]
                                else _chip("poor, not exposed", "#6b7280") if r["poor"]
                                else "exposed, not poor",
                                f"{r['n_injectors']} ({r['n_near']})" if r["n_injectors"] else "—",
                                _inj_cell(r["nearest"]),
                                (f"{r['nearest']['pre_mmbbl']:g} / {r['nearest']['w24_mmbbl']:g}"
                                 if r["nearest"] and r["nearest"].get("pre_mmbbl") is not None else "—"),
                                num(r.get("max_latest_psi"), ",.0f")]
                               for r in shown]))
            out.append('<div class="meta">Wells neither poor nor exposed are not listed. "Injected before" = the nearest '
                       "injector's H-10 volume before the well's first production month.</div>")
    return out


def _fault_blocks(G: dict[str, Any], sticks: dict[str, dict[str, Any]], name: dict[str, str],
                  meta: dict[str, Any] | None) -> list[str]:
    """Fault context (config v19): planned sticks and cohort wells against the mapped fault
    layers — crosses / near / clear beside performance. Reported, never selected on."""
    from dealintake import faults

    fg = G.get("faults")
    urows = faults.unit_rows({u: v.get("faults") for u, v in sticks.items() if v.get("faults")}, name)
    if not meta or not meta.get("available") or (not fg and not urows):
        return []
    out = ['<div><b>Fault context</b> <span class="meta">mapped fault traces against our sticks and the cohort: a lateral '
           f"crosses a trace, is near one (no crossing, within {meta['near_ft']:,.0f} ft) or is clear. Traces are 2-D map "
           "lines — " + _esc("; ".join(f"{ly['label']}: {ly['note']}" for ly in meta["layers"] if ly.get("note")))
           + ". A drawn fault end is an interpretation. The split is uncontrolled (operator, vintage, completion, "
           "location). Context for the reviewer; nothing is selected on it.</span></div>"]
    if urows:
        out.append(_table(faults.UNIT_HEADERS, urows))
    if fg and fg.get("layers"):
        out.append(f'<div><b>Cohort by fault class</b> <span class="meta">median {_esc(fg["perf_metric"])}</span></div>')
        out.append(_table(["Layer", "Class", "Wells", "Median per 1,000 ft"],
                          [[a, b, n, num(m, ",.0f")] for a, b, n, m in faults.split_rows(fg)]))
        headers, rows = faults.well_rows(fg)
        if rows:
            n_fixed = 5
            out.append(_table(headers, [r[:n_fixed] + [
                _chip(c, "#dc2626") if str(c).startswith("crosses") else _chip(c, "#d97706") if str(c).startswith("near") else c
                for c in r[n_fixed:]] for r in rows]))
        quiet = [ly["label"] for ly in fg["layers"].values() if not (ly["n_crosses"] or ly["n_near"])]
        if quiet:
            out.append(f'<div class="meta">No cohort well crosses or is near a trace of: {_esc(", ".join(quiet))}.</div>')
    return out


def _table(headers: list[str], rows: list[list[Any]], cls: str = "") -> str:
    h = "".join(f"<th>{_esc(x)}</th>" for x in headers)
    body = "".join("<tr>" + "".join(f"<td>{_cell(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'


def _chip(text: str, color: str) -> _Raw:
    return _Raw(f'<span class="chip" style="background:{color}">{html.escape(text)}</span>')


def _svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight")
    plt.close(fig)
    body = buf.getvalue()
    return body[body.index("<svg"):]


def novi_curve(nv: dict[str, Any], months: int) -> list[float] | None:
    """Novi's 2-segment Arps from the representative-stick medians, per
    1,000 ft, monthly: segment 1 (Di1, b1) to seg1_days, then segment 2
    (Di2, b2) continuing from the segment-1 rate. Median-of-parameters, so a
    shape for comparison — not a stick's own forecast."""
    qi, d1, b1 = nv.get("qi_per_1000ft"), nv.get("di_nominal"), nv.get("b")
    if not qi or d1 is None or b1 is None:
        return None
    t1 = float(nv.get("seg1_days") or 540) / 365.25
    d2 = nv.get("seg2_di_nominal") if nv.get("seg2_di_nominal") is not None else d1
    b2 = nv.get("seg2_b") if nv.get("seg2_b") is not None else b1

    def arps(q0: float, d: float, b: float, t: float) -> float:
        return q0 * math.exp(-d * t) if abs(b) < 1e-6 else q0 / (1.0 + b * d * t) ** (1.0 / b)

    q_seam = arps(qi, d1, b1, t1)
    out = []
    for m in range(months):
        t = m / 12.0
        out.append(arps(qi, d1, b1, t) if t <= t1 else arps(q_seam, d2, b2, t - t1))
    return out


def cum_curve(rates: list[float]) -> list[float]:
    """Cumulative per 1,000 ft from monthly calendar-day rates (x days/month)."""
    out, acc = [], 0.0
    for r in rates:
        acc += r * DAYS_PER_MONTH
        out.append(acc)
    return out


def rate_time_chart(G: dict[str, Any], months: int = 120) -> str:
    """Rate vs time (log) on top, cumulative vs time below — oil and gas, per
    1,000 ft. anduin TC = smoothed_rate; Novi = 2-segment Arps from the
    representative-stick medians; own fits dotted when the transfer touched
    the cohort (Michael 2026-09-26: cum beside rate)."""
    streams = [st for st in ("oil", "gas") if (G.get("tc_preview") or {}).get(st)]
    if not streams:
        return ""
    fig, axes = plt.subplots(2, len(streams), figsize=(5.2 * len(streams), 6.6), dpi=100, squeeze=False)
    legend: dict[str, Any] = {}                 # label -> handle, across both streams
    for col, st in enumerate(streams):
        ax_r, ax_c = axes[0][col], axes[1][col]
        tc = G["tc_preview"][st]
        sr = list(tc.get("smoothed_rate") or [])[:months]
        dn, de = di_pair(tc.get("Di"), tc.get("b"))
        series: list[tuple[list[float], dict[str, Any], str]] = []
        if sr:
            series.append((sr, {"color": INK, "linewidth": 1.8},
                           (f"anduin TC (n={G.get('tc_preview_n_wells')}): qi {tc.get('qi', 0):,.0f}, Di {dn}/yr ({de}), "
                            f"b {tc.get('b', 0):.2f}, EUR {tc.get('eur_per_unit', 0):,.0f}")))
        wo = list(((G.get("tc_preview_no_transfer") or {}).get(st) or {}).get("smoothed_rate") or [])[:months]
        if wo:
            series.append((wo, {"color": "#6b7280", "linewidth": 1.2, "linestyle": ":"}, "own fits (without transfer)"))
        nv = (G.get("novi") or {}).get(st)
        cv = novi_curve(nv, months) if nv else None
        if cv:
            series.append((cv, {"color": "#7c3aed", "linewidth": 1.6, "linestyle": "--"},
                           f"Novi median of {nv['n']} sticks: qi {nv['qi_per_1000ft']:,.0f}, Di {nv['di_nominal']:.2f}/yr "
                           f"({pct(nv.get('di_effective'))}), b {nv['b']:.2f}; seg-2 Di {num(nv.get('seg2_di_nominal'))}"
                           + (f", EUR {nv['eur_per_1000ft']:,.0f}" if nv.get("eur_per_1000ft") else "")))
        for ys, style, label in series:
            ax_r.plot(range(len(ys)), ys, label=label, **style)
            ax_c.plot(range(len(ys)), [c / 1000.0 for c in cum_curve(ys)], label=label, **style)
        ax_r.set_yscale("log")
        ax_r.set_ylabel(STREAM_UNIT[st], fontsize=8)
        ax_r.set_title(f"{st} — rate", fontsize=9)
        ax_c.set_ylabel(("Mbbl" if st != "gas" else "MMcf") + " per 1,000 ft", fontsize=8)
        ax_c.set_title(f"{st} — cumulative", fontsize=9)
        ax_c.set_xlabel("months from first production", fontsize=8)
        for ax in (ax_r, ax_c):
            ax.set_xlim(0, months)
            ax.grid(True, which="both", linewidth=0.3, alpha=0.5)
            ax.tick_params(labelsize=7)
        for h, lab in zip(*ax_r.get_legend_handles_labels()):
            legend.setdefault(lab, h)
    if legend:
        fig.legend(list(legend.values()), list(legend), fontsize=6.5, loc="lower center",
                   bbox_to_anchor=(0.5, -0.02), frameon=False, ncol=1)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    return _svg(fig)


def _labels(key: str, B: dict[str, Any], prop: dict[str, Any]) -> list[str]:
    cls = B.get("class_units")
    return maps.curve_labels(key, B, [u for u in prop["units"] if not cls or u["label"] in cls])


def _summary_rows(sig: dict[str, Any], prop: dict[str, Any], name: dict[str, str]) -> list[list[Any]]:
    rows = []
    for key, B in sig["benches"].items():
        labels = _labels(key, B, prop)
        for gi, G in enumerate(B["tc_groups"]):
            anchor = _slug(f"{key}_curve_{gi}")
            tc = G.get("tc_preview") or {}
            o, g = tc.get("oil") or {}, tc.get("gas") or {}
            nv = (G.get("novi") or {}).get("oil") or {}
            dn, de = di_pair(o.get("Di"), o.get("b"))
            oe, ne = o.get("eur_per_unit"), nv.get("eur_per_1000ft")
            delta = f"{oe / ne - 1:+.0%}" if oe and ne else "—"
            gas_ratio = (G.get("novi_vs_tc") or {}).get("gas")
            gas_cell = "—" if gas_ratio is None else (_chip(f"Novi {gas_ratio:.1f}x", "#dc2626") if gas_ratio > 1.5 or gas_ratio < 1 / 1.5
                                                       else f"Novi {gas_ratio:.1f}x")
            sp = B["split"]["recommendation"]
            sticks = {u: len((B["units"].get(u) or {}).get("locations", [])) for u in G["units"]}
            rows.append([_Raw(f'<a href="#{anchor}">{_esc(labels[gi])}</a>'),
                         _Raw("<br>".join(f"{_esc(name.get(u, u))} ({n})" for u, n in sticks.items())), sum(sticks.values()),
                         B["pool"]["n_eligible"], G.get("tc_preview_n_wells"),
                         oe, ne, nv.get("n"), delta, f"{dn} ({de})" if o else "—", o.get("b"), g.get("eur_per_unit"), gas_cell,
                         _chip(sp, {"single_tc": "#059669", "split_by_polygon": "#2563eb", "escalate": "#d97706"}.get(sp, "#9ca3af")),
                         len((G.get("qc") or {}).get("well_flags", []))])
    return rows


_CSS = """
body{font:13px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;color:#111827;margin:0 24px 48px;max-width:1500px}
h1{font-size:20px;margin:18px 0 4px} h2{font-size:16px;margin:36px 0 6px;border-top:2px solid #e5e7eb;padding-top:14px}
h3{font-size:14px;margin:18px 0 4px} .meta{color:#6b7280;font-size:12px}
.flag{background:#fffbeb;border-left:4px solid #d97706;padding:4px 10px;margin:4px 0} .bad{background:#fef2f2;border-left-color:#dc2626}
.row{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap} .row img{max-width:520px;height:auto} svg{max-width:100%;height:auto}
table{border-collapse:collapse;font-size:12px;margin:8px 0} th,td{border:1px solid #e5e7eb;padding:3px 7px;text-align:left;vertical-align:top}
th{background:#f9fafb} .chip{display:inline-block;color:#fff;border-radius:3px;padding:0 6px;font-weight:600;font-size:11px}
details{margin:6px 0} summary{cursor:pointer;color:#374151;font-size:12px} .toc a{margin-right:10px;font-size:12px}
"""


def render(run_dir: Path) -> Path:
    prop = json.loads((run_dir / "proposal.json").read_text(encoding="utf-8"))
    sig = json.loads((run_dir / "signals.json").read_text(encoding="utf-8"))
    name = {u["label"]: u.get("dsu_name") or u["label"] for u in prop["units"]}
    title = _esc(Path(prop["deal_file"]).stem)
    p: list[str] = [(f'<!doctype html><html><head><meta charset="utf-8"><title>Deal dossier — {title}</title>'
                     f"<style>{_CSS}</style></head><body>"),
                    f"<h1>Deal dossier — {title}</h1>",
                    '<div class="meta">' + " · ".join(f"{_esc(k)} {_esc(v)}" for k, v in sig["snapshot"].items())
                    + f" · config v{_esc(sig['config_version'])} · planned stack {_esc(', '.join(sig['planned_stack']))}</div>",
                    ("<p>Di = nominal /yr with 1-yr effective beside it; EUR = raw 50-yr technical integral per 1,000 ft of "
                     "lateral (calendar-day rates); Novi figures are the MEDIAN of representative sticks (not a P50, not the "
                     "erebor export's cohort mean); no economics. Curves are previews — nothing is saved in anduin or narvi.</p>")]
    for f in sig.get("flags", []):
        p.append(f'<div class="flag">{_esc(f)}</div>')

    # ---- unit plan + summary of every curve ------------------------------------
    plan = sig.get("unit_plan") or {}
    if plan:
        cls_of = {u: c["planned_lateral_ft"] for c in sig.get("lateral_classes", []) for u in c["units"]}
        p.append("<h2>Unit plan (reviewer)</h2>")
        cls_col = ["Lateral class ft"] if cls_of else []
        p.append(_table(["DSU", "Benches evaluated", "Planned lateral ft", *cls_col, "Edited vs seed"],
                        [[name.get(lb, lb), ", ".join(v["benches"]) or "NOT EVALUATED", f"{v['planned_lateral_ft']:,.0f}",
                          *([f"{cls_of[lb]:,.0f}" if lb in cls_of else "—"] if cls_of else []),
                          "yes" if v["edited"] else "no"]
                         for lb, v in plan.items()]))
    by_class = bool(sig.get("lateral_classes"))
    p.append("<h2>Type curves — every bench" + (" × lateral class" if by_class else " (one pool per bench, per 1,000 ft)") + "</h2>")
    p.append('<div class="meta">One row per type curve. "Applies to" = the DSUs whose planned sticks take that curve '
             "(sticks in brackets); \"Built from\" = the producing wells in its cohort. Click a curve for its map, "
             "well list and charts.</div>")
    p.append(_table(["Curve", "Applies to (sticks)", "Sticks", "Pool", "Built from (wells)", "Oil EUR/1,000 ft", "Novi", "Novi n", "TC vs Novi",
                     "Di nom (eff)", "b", "Gas EUR/1,000 ft", "Gas: Novi/TC", "Split test", "QC flags"], _summary_rows(sig, prop, name)))

    # ---- bench matrix ---------------------------------------------------------
    rows = []
    for key, B in sig["benches"].items():
        for lb, ub in B["units"].items():
            g3 = ub["gate3"]
            loc = f"{g3['n_locations']} ({ub['gate2']['source']})" + (" UPSIDE" if ub.get("role") == "upside" else "")
            if ub.get("row_rules"):
                loc += " · " + "; ".join(ub["row_rules"])
            rows.append([name.get(lb, lb), key, loc, g3["pdp_count_3mi_median"],
                         g3["status"], g3["tvd_excess_3mi_ft_max"], "yes" if ub["has_pdp_in_adjacent_bench"] else "no",
                         next((lab for lab, G in zip(_labels(key, B, prop), B["tc_groups"], strict=True)
                               if lb in G["units"]), "—"),
                         "yes" if B["edge_trigger"]["fired"] else "no"])
    p.append("<details><summary>Bench matrix (unit × bench): locations, support, edge</summary>"
             + _table(["Unit", "Bench @ class", "Locations (src)", "pdp_count_3mi med", "Gate 3", "TVD excess max ft",
                       "PDP in adjacent bench", "Curve", "Edge"], rows) + "</details>")
    prox = proximity_rows(sig)
    if prox:
        p.append(f"<details open><summary>PDP proximity (unit × bench) — {_esc(sig['pdp_proximity']['rule'])} "
                 "(PROVISIONAL)</summary><div class=\"meta\">Rows inside an existing producer's depletion envelope are "
                 "culled before the reviewer's row rules; benches that keep BOX sticks are flagged only. Near-miss = kept, inside "
                 "the flag band.</div>" + _table(PROXIMITY_HEADERS, prox) + "</details>")
    p.append('<div class="toc">' + " ".join(f'<a href="#{_slug(k)}">{_esc(k)}</a>' for k in sig["benches"]) + "</div>")

    # ---- per bench x class -------------------------------------------------------
    for key, B in sig["benches"].items():
        pool = B["pool"]
        p.append(f'<h2 id="{_slug(key)}">{_esc(key)} <span class="meta">{_esc(bench_tvd_label(B))} · spacing {B["spacing_ft"]:,.0f} ft '
                 f'({_esc(B["spacing_source"])}) · basin {_esc(B.get("basin"))}</span></h2>')
        if B.get("class_units"):
            band = B.get("lateral_band_ft")
            p.append(f'<div class="meta">Units: {_esc(", ".join(name.get(u, u) for u in B["class_units"]))} — '
                     + (f'pool lateral band {band[0]:,.0f}–{band[1]:,.0f} ft; median planned lateral '
                        f'{B["planned_lateral_ft"]:,.0f} ft.</div>' if band else
                        f'planned lateral {B["planned_lateral_ft"]:,.0f} ft centres the lateral band.</div>'))
        excl = ", ".join(f"{k} {v}" for k, v in sorted(pool["exclusion_reasons"].items(), key=lambda kv: -kv[1]))
        p.append(f"<div><b>Eligible pool</b> {pool['n_eligible']} wells ({pool['n_excluded']} excluded: {_esc(excl)}). "
                 f"Adjacent planned benches: {_esc(', '.join(pool['adjacent_planned']) or 'none')}. "
                 f"{_esc(pool['order_reason'][:1].upper() + pool['order_reason'][1:])}.</div>")
        for f in pool["flags"]:
            p.append(f'<div class="flag">{_esc(f)}</div>')
        tr = B.get("short_history_transfer")
        if tr:
            if tr.get("error"):
                p.append(f'<div class="flag">Short-history transfer NOT applied: {_esc(tr["error"][:160])}</div>')
            else:
                donors = "; ".join(f"{d['stream']} Di {d['cohort_di']:.2f}/yr ({pct(effective_from_nominal(d['cohort_di'], d['cohort_b']))}) "
                                   f"b {d['cohort_b']:.2f} from {d['donor_count']}" for d in tr["donors"])
                p.append(f"<div class=\"meta\">Short-history transfer (cutoff {tr['cutoff_months']} post-peak months): "
                         f"{tr['n_long']} long wells lent to {tr['n_short']} short ({len(tr['written'])} rewritten, "
                         f"{len(tr['skipped_locked'])} locked kept). Lenders: {_esc(donors)}.</div>")
                if tr.get("flag"):
                    p.append(f'<div class="flag">{_esc(tr["flag"])}</div>')
        cmp_ = B.get("transfer_compare") or {}
        if cmp_.get("flag"):
            p.append(f'<div class="flag bad"><b>{_esc(cmp_["flag"])}</b></div>')
        lc = B.get("length_check") or {}
        if lc.get("buckets"):
            p.append(f"<h3>Length check <span class=\"meta\">does per-1,000-ft performance move with lateral length in this pool? "
                     f"metric {_esc(lc['metric'])}; pool median {num(lc['pool_median_per_1000ft'], ',.0f')} over {lc['n']} wells; "
                     f"a bucket of ≥ {lc['min_wells']} wells beyond {lc['flag_ratio']:g}× is flagged — flag only, never a filter</span></h3>")
            p.append(_table(["Lateral bucket", "Pool wells", "Median lateral ft", "Median per 1,000 ft", "vs pool median", "Read"],
                            [[b["bucket"], b["n"], num(b["median_lateral_ft"], ",.0f"), num(b["median_per_1000ft"], ",.0f"),
                              "—" if b["vs_pool"] is None else f"{b['vs_pool'] - 1:+.0%}",
                              _chip("FLAG", "#dc2626") if b["flagged"] else ("ok" if b["judged"] else "too few wells to judge")]
                             for b in lc["buckets"]]))
        sp = B["split"]
        p.append(f"<h3>TC granularity: {_esc(sp['recommendation'])} <span class=\"meta\">metric {_esc(sp['metric'])}; "
                 f"median ratio {num(sp['median_ratio'])}, "
                 f"{(_esc(sp['test']) + ' p ' + p_value(sp['p_value'])) if sp.get('test') else 'no rank test'}; "
                 f"gradient {num(sp['gradient_per_mile'], '+,.0f')} per mile (R² {num(sp['gradient_r2'])})</span></h3>")
        if sp["groups"]:
            p.append(_table(["Unit", "Pool wells (assigned to nearest unit)", "Offsets ≤ 1 mi (shared, not exclusive)",
                             "Median EUR/1,000 ft", "Eligible for own TC"],
                            [[name.get(g["unit"], g["unit"]), g["n"], g.get("n_within_1mi"), g["median"], g["eligible"]]
                             for g in sp["groups"]]))
        for n in sp["notes"]:
            p.append(f'<div class="flag">{_esc(n)}</div>')
        if sp.get("reviewer_override"):
            ov = sp["reviewer_override"]
            p.append(f'<div class="flag"><b>Reviewer grouping</b> (test said {_esc(ov["test_said"])}): '
                     f'{_esc(" | ".join(" + ".join(name.get(u, u) for u in c) for c in ov["groups"]))}</div>')
        labels = _labels(key, B, prop)
        p.append(f"<h3>Curves on this bench: {len(labels)} <span class=\"meta\">each unit and its planned sticks are drawn "
                 "in the colour of the curve they take, linked to the wells that build it; those wells are drawn as their "
                 "laterals, coloured by anduin oil EUR per ft (same scale on every map of this bench)</span></h3>")
        if len(labels) > 1:
            p.append(f'<div class="row"><img src="map_{_slug(key)}.png" alt="map" style="max-width:900px"></div>')

        for gi, G in enumerate(B["tc_groups"]):
            gname = G["name"]
            col = maps.CURVE_COLOR[gi % len(maps.CURVE_COLOR)]
            tcp0 = (G.get("tc_preview") or {}).get("oil") or {}
            p.append(f'<h3 id="{_slug(f"{key}_curve_{gi}")}" style="border-left:6px solid {col};padding-left:8px">'
                     f"Curve {_esc(labels[gi])} <span class=\"meta\">oil "
                     f"{num(tcp0.get('eur_per_unit'), ',.0f')} bbl per 1,000 ft</span></h3>")
            sticks = {u: (B["units"].get(u) or {}) for u in G["units"]}
            p.append(f"<div><b>Applies to</b> — {sum(len(v.get('locations', [])) for v in sticks.values())} planned sticks in "
                     f"{len(sticks)} unit(s)</div>")
            p.append(_table(["DSU", "Planned sticks", "Landing TVD ft", "Spacing ft", "Spacing from", "Location source", "Role"],
                            [[name.get(u, u), len(v.get("locations", [])), num(v.get("tvd_ft"), ",.0f"),
                              num(v.get("spacing_ft"), ",.0f"), v.get("spacing_source", "—"),
                              (v.get("gate2") or {}).get("source"), v.get("role", "base")]
                             for u, v in sticks.items()]))
            p.append(f'<div class="row"><img src="{maps.curve_png(Path(f"map_{_slug(key)}.png"), gi).name}" '
                     'alt="curve map" style="max-width:100%"></div>')
            p.append("<details><summary>Every planned stick on this curve</summary>"
                     + _table(["DSU", "Stick", "Source", "Lateral ft", "TVD ft", "Curve"],
                              [[name.get(u, u), loc["id"], "BOX stick kept" if loc["src"] == "box" else "generated",
                                num(loc.get("ll_ft"), ",.0f"), num(loc.get("tvd"), ",.0f"), labels[gi]]
                               for u, v in sticks.items() for loc in v.get("locations", [])])
                     + "</details>")
            ops: dict[str, int] = {}
            for w in G["tc_wells"]:
                ops[w.get("operator") or "—"] = ops.get(w.get("operator") or "—", 0) + 1
            p.append(f"<div><b>Built from</b> — {len(G['tc_wells'])} producing wells, nearest first ("
                     + _esc(", ".join(f"{k} {v}" for k, v in sorted(ops.items(), key=lambda kv: -kv[1]))) + ")</div>")
            p.append(_table(COHORT_HEADERS, cohort_rows(G["tc_wells"], name)))
            if G.get("note"):
                p.append(f'<div class="flag">{_esc(G["note"])}</div>')
            if G.get("scenario"):
                p.append(f'<div class="meta">Scenario — {_esc(G["order_reason"])}; tier order '
                         f'{_esc(" → ".join(G.get("tier_order") or []))}.</div>')
            so = G.get("standoff")
            if so:
                c = so["cohort"]
                p.append("<div><b>Standoff — our sticks vs the cohort</b> <span class=\"meta\">vertical distance to the nearest "
                         "other-bench producer inside the parent gate; reported, never selected on. Cohort: "
                         f"{c['n_with_parent']} of {c['n']} wells came on over/under a parent"
                         + (f", standoff median {c['median_abs_dtvd_ft']:,.0f} ft (range {c['min_abs_dtvd_ft']:,.0f}–"
                            f"{c['max_abs_dtvd_ft']:,.0f})" if c["n_with_parent"] else "") + ".</span></div>")
                p.append(_table(["DSU", "Planned sticks", "Sticks over/under a producer", "Same landing, other tag",
                                 "Nearest producer", "Vertical standoff ft", "Read"],
                                [[name.get(u, u), s["n_sticks"], s["n_with_parent"],
                                  f"{s['n_same_landing']} ({', '.join(s['same_landing_benches'])})" if s.get("n_same_landing") else "—",
                                  s["nearest_bench"] or "—",
                                  "—" if s["nearest_dtvd_ft"] is None else
                                  f"{abs(s['nearest_dtvd_ft']):,.0f} ({'producer below' if s['nearest_dtvd_ft'] > 0 else 'producer above'})",
                                  "no parent in gate" if not s["n_with_parent"] else
                                  (_chip("tighter than the cohort", "#d97706")
                                   if c["min_abs_dtvd_ft"] is None or abs(s["nearest_dtvd_ft"]) < (c["median_abs_dtvd_ft"] or 0)
                                   else "more standoff than the cohort median")]
                                 for u, s in so["units"].items() if s]))
            p += _swd_blocks(G, sticks, name, sig.get("swd"))
            p += _fault_blocks(G, sticks, name, sig.get("faults"))
            p.append(_table(["Scenario of the well (own history)" if so else "Tier", "TC wells", "Median Novi EUR/1,000 ft (group pool)"],
                            [[t, G["tier_counts"].get(t, 0), G["tier_medians_novi_eur_per_1000ft"].get(t)] for t in G.get("tier_order") or pool["tier_order"]]))
            for f in G["flags"]:
                p.append(f'<div class="flag">{_esc(f)}</div>')
            chart = rate_time_chart(G)
            if chart:
                p.append(chart)
                p.append('<div class="meta">anduin TC = peak_ramp cohort curve per 1,000 ft (smoothed rate incl. terminal decline); '
                         "Novi = 2-segment Arps from the representative-stick MEDIAN parameters (a shape for comparison, "
                         "not a stick's own forecast); terminal decline not shown for Novi.</div>")
            p.append(_table(["Stream", "Source", "qi /1,000 ft (cal-day)", "Di nom /yr", "Di eff yr-1", "b", "EUR /1,000 ft"],
                            _stream_rows(G)))
            ls = G.get("lateral_support") or []
            if ls:
                tcp = G.get("tc_preview") or {}
                oe, ge = (tcp.get("oil") or {}).get("eur_per_unit"), (tcp.get("gas") or {}).get("eur_per_unit")
                p.append("<div><b>Scaled to each unit's lateral</b> <span class=\"meta\">linear per 1,000 ft; EUR = raw 50-yr "
                         "technical integral per well</span></div>")
                p.append(_table(["DSU", "Planned lateral ft", "Oil EUR / well (bbl)", "Gas EUR / well (mcf)",
                                 "Cohort wells within the unit's band", "Cohort lateral range ft", "Read"],
                                [[name.get(r["unit"], r["unit"]), f"{r['planned_lateral_ft']:,.0f}",
                                  num(oe * r["planned_lateral_ft"] / 1000.0, ",.0f") if oe else "—",
                                  num(ge * r["planned_lateral_ft"] / 1000.0, ",.0f") if ge else "—",
                                  f"{r['n_within_band']} (±{r['band_tol']:.0%})",
                                  "—" if r["cohort_min_ft"] is None else f"{r['cohort_min_ft']:,.0f}–{r['cohort_max_ft']:,.0f}",
                                  _chip("EXTRAPOLATED", "#dc2626") if r["extrapolated"]
                                  else _chip("thin at this length", "#d97706") if r["thin"] else "inside range"]
                                 for r in ls]))
            wo = _transfer_rows(G)
            if wo:
                p.append(f"<div><b>With vs without short-history transfer</b> — {G.get('n_transferred_in_cohort')} of "
                         f"{len(G['tc_wells'])} cohort wells carry borrowed Di/b (default = with)</div>")
                p.append(_table(["Stream", "TC", "qi /1,000 ft", "Di nom /yr", "Di eff yr-1", "b", "EUR /1,000 ft", "EUR vs without"], wo))
            qc = G.get("qc")
            if qc:
                p.append("<details><summary>Autoforecast QC — cohort per stream + "
                         f"{len(qc['well_flags'])} well flags (flags only, never auto-drop)</summary>")
                p.append(_table(["Stream", "n", "Median Di eff", "IQR eff", "Median Di nom", "Median b", "Cohort flag"],
                                [[k, v["n"], pct(v["de_median"]),
                                  None if v["de_p25"] is None else f"{pct(v['de_p25'])}–{pct(v['de_p75'])}",
                                  v["di_nominal_median"], v["b_median"], v["cohort_flag"] or ("—" if v["flagged"] else "report-only")]
                                 for k, v in qc["streams"].items()]))
                if qc["well_flags"]:
                    p.append(_table(["api10", "Stream", "Flag", "Value", "Threshold"],
                                    [[f["api10"], f["stream"], f["flag"], f["value"], f["threshold"]] for f in qc["well_flags"]]))
                p.append("</details>")
            csv = f"buildup_{_slug(f'{key}_{G['name']}')}.csv"
            p.append(f'<details><summary>Buildup table — {len(G["tc_wells"])} wells (<a href="{_esc(csv)}">{_esc(csv)}</a>)</summary>')
            p.append(_table(BUILDUP_HEADERS, buildup_rows(G["tc_wells"], G.get("anduin_oil") or {})))
            p.append("</details>")
            _ = gname
        nz = B.get("normalize")
        if nz:
            p.append(f'<h3 id="{_slug(f"{key}_normalize")}">Proximity + lateral normalization '
                     f'{_chip("PROTOTYPE · report-only", "#7c3aed")}</h3>')
            if nz.get("error"):
                p.append(f'<div class="flag">prototype failed: {_esc(nz["error"])}</div>')
            else:
                p.append(f'<div class="meta">{_esc(NORMALIZE_INTRO)}</div>')
                urows, wrows = normalize_rows(nz, name)
                p.append(_table(NORMALIZE_HEADERS, urows))
                p.append(f"<details><summary>Cohort B — {len(wrows)} nearest wells, radius {nz['radius_mi']:g} mi, "
                         f"{_esc(nz['cohort_b_rule'])}, laterals {nz['lateral_window_ft'][0]:,.0f}–"
                         f"{nz['lateral_window_ft'][1]:,.0f} ft</summary>"
                         + _table(NORMALIZE_COHORT_HEADERS, wrows) + "</details>")
        rec = B.get("box_record")
        if rec:
            p.append(f'<h3 id="{_slug(f"{key}_box_record")}">BOX record forecast on the kept BOX sticks '
                     f'{_chip("report-only", "#7c3aed")}</h3>')
            if rec.get("error"):
                p.append(f'<div class="flag">BOX record read failed: {_esc(rec["error"])}</div>')
            else:
                p.append(f'<div class="meta">{_esc(BOX_RECORD_INTRO)}</div>')
                urows, srows = box_record_rows(rec, name)
                p.append(f'<div class="meta">{_esc(box_record_caption(rec))}</div>')
                p.append(_table(BOX_RECORD_HEADERS, urows))
                p.append(f"<details><summary>Sticks — {len(srows)} kept BOX sticks</summary>"
                         + _table(BOX_RECORD_STICK_HEADERS, srows) + "</details>")

    # ---- decision log + handoff ---------------------------------------------------
    p.append("<h2>Decision log</h2>")
    p.append(_table(["#", "Gate", "Bench / unit", "Signal", "Decision", "By"],
                    [[i + 1, d["gate"], name.get(d.get("bench"), d.get("bench")), d["signal"], d["decision"], d["by"]]
                     for i, d in enumerate(sig.get("decision_log", []))]))
    p.append("<h2>Handoff</h2><ul><li>anduin TC: preview only — save in anduin after review (the buildup CSV is "
             "<code>included_api10s</code>, minus any wells you cull).</li><li>narvi scenario: generated benches are previews — "
             "build + save the scenario in narvi.</li><li>Forecast to finance: Michael's call per bench.</li></ul>")
    p.append("</body></html>")
    out = run_dir / "dossier.html"
    out.write_text("\n".join(p), encoding="utf-8")
    return out
