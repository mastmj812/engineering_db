"""D&C capex first pass for BOX inventory sticks, from public data only (OFFLINE STUDY, READ ONLY).

    python -m scripts.box_capex_study [--out docs/box/capex-study-2026-12-01]

Not an app or warehouse feature: nothing is stored, no PV / IRR / breakeven is computed (scope rule). It reads the record BOX
stick set per basin (inventory sticks only), applies one cost equation, and writes a per-stick CSV, a map per basin and report.md.

Equation (per well, 2026 cost level):
    D   = k_basin x (F0 + d1 x target_tvd_ft + d2 x drilled_lateral_ft)
    C   = k_basin x (c1 x completed_lateral_ft)
    F   = flat (Michael, 2026-12-01)
    U-turn wells add UTURN_ADDER_USD to D (a PLACEHOLDER, Michael 2026-12-01: no U-turn cost data yet), on top of the turn arc,
    which is already in drilled_lateral_ft and not in completed_lateral_ft.
Where each number comes from (inputs/ holds the two source tables):
    d1        within-operator slope of AFE drilling cost on TVD (NM OCD pooling AFEs, operator fixed effects)
    F0        fixed D&C cost that does not depend on depth; set so that fixed cost at 10,000 ft TVD equals FIXED_AT_10K, the
              central reading of the public lateral-length sensitivities (range in report.md)
    d2, c1    solved so the Delaware reference well matches the public Delaware D&C $/ft, split by the AFE drilling share
    k_basin   1 for the Delaware; for the Midland the ratio that matches the public Midland D&C $/ft
When inputs/internal_drilling_costs.csv exists (Michael's drilling costs for a 10,000 ft lateral by area + formation, with the
median TVD of nearby same-bench wells), the DRILLING fixed cost and TVD slope are refitted on it per basin; the drilled-lateral
term and all of completion stay on the public basis. Without the file (or with --public-only) the script is the public-data
first pass. The internal costs stay OUT of git (Michael 2026-12-02): that input, report_internal.md, the per-stick CSV and the
page are git-ignored; only the public-data report.md is committed.

Steven's capex is read as he splits it (drilling, completion, facilities per location: box_econ.box_pud_econ_full); nothing is backed out.
His numbers stay local: the repo is public, so report.md never carries them. The same run writes the full comparison (model vs Steven,
Novi vs Steven) to the git-ignored report_steven.md, or report_internal.md when drilling is calibrated on internal costs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from etl.db import get_connection

FACILITIES_USD = 1_000_000.0        # flat, per well, for THIS MODEL only (Michael 2026-12-01)
UTURN_ADDER_USD = 300_000.0         # placeholder per U-turn well, on drilling, both basins, not scaled by k_basin (Michael 2026-12-01)
INTERNAL_LATERAL_FT = 10_000.0      # the lateral the internal drilling costs are quoted for ("2-mile")
FIXED_AT_10K = 3.0e6                # fixed D&C $ at 10,000 ft TVD; public sensitivities imply $1.3-3.9 MM
FIXED_RANGE = (1.3e6, 3.9e6)
REF_LATERAL = {"delaware": 10_900.0, "midland": 12_000.0}   # the lateral the public $/ft figures refer to (EIA 2025 Permian mean; FANG / HighPeak)
VIRIDIS = ("#440154", "#46327e", "#365c8d", "#277f8e", "#1fa187", "#4ac16d", "#a0da39", "#fde725")
# The map shows DC&F only (Michael 2026-12-02): pick whose number, then total or per completed ft. One fixed scale per unit,
# shared by the three sources and both basins. Each source carries its own facilities: the model its flat figure, Steven his split, Novi its equip + tie-in.
MAP_SOURCES = {"model": "This model", "steven": "Steven", "novi": "Novi-implied (benchmark)",
               "vs_steven": "This model vs Steven (%)", "vs_novi": "This model vs Novi-implied (%)"}
MAP_BINS = {"mm": (6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.5), "ft": (600.0, 650.0, 700.0, 750.0, 800.0, 850.0, 950.0),
            "pct": (-15.0, -10.0, -5.0, -2.5, 2.5, 5.0, 10.0, 15.0)}
DIVERGING = ("#2166ac", "#4393c3", "#92c5de", "#c6dbef", "#9e9e9e", "#fcbba1", "#f4a582", "#d6604d", "#b2182b")  # blue = model below the other

STEVEN_COLS = ("steven_capex_mm", "steven_drill_mm", "steven_compl_mm", "steven_fac_mm")

_STICKS_SQL = """
SELECT s.location_id, s.basin, s.formation_blueox, s.well_name, s.well_type, s.pad_id,
       s.completed_lateral_ft, s.drilled_lateral_ft, s.target_tvd_ft, st.status,
       extensions.ST_AsGeoJSON(extensions.ST_SimplifyPreserveTopology(s.legs_geom, 0.0002), 5),
       extensions.ST_AsGeoJSON(extensions.ST_SimplifyPreserveTopology(s.turn_geom, 0.00005), 5)   -- the U-turn arc; NULL for a single
FROM box.location_stick s
JOIN box.location_set ls ON ls.set_id = s.set_id AND ls.is_record
JOIN curated.box_location_status st ON st.location_id = s.location_id
WHERE st.counts_as_inventory
"""
_STEVEN_SQL = """
SELECT e.location_id, e.capex_mm, e.drill_capex_mm, e.completion_capex_mm, e.facility_capex_mm
FROM box_econ.box_pud_econ_full e JOIN box.forecast_run r USING (run_id)
WHERE r.is_record AND e.deck_id = 'wti70_hh3' AND e.capex_mm IS NOT NULL
"""
_NOVI_SQL = """
-- BENCHMARK ONLY (Novi Intelligence is comparison only): Novi's own cost on Novi's own planned sticks. Nothing is fitted to it.
SELECT l.basin, COALESCE(f.formation_blueox, '(unmapped)'), l.tvd, l.ll_ft, l.dc_cost, l.dcet_cost
FROM curated.intel_locations l LEFT JOIN curated.intel_formation_blueox f USING (stick_id)
WHERE l.category <> 'PDP' AND l.dc_cost IS NOT NULL AND l.ll_ft > 3000 AND l.tvd > 3000
"""


def fit(afe: pd.DataFrame, pub: pd.DataFrame, tvd_ref: dict[str, float]) -> dict:
    """The five numbers of the equation plus the evidence behind each."""
    d = afe[afe.use_d == 1]
    ops = pd.get_dummies(d.operator, dtype=float)
    co, *_ = np.linalg.lstsq(np.column_stack([ops.to_numpy(), d.tvd_ft.to_numpy()]), d.drilling_usd.to_numpy(), rcond=None)
    d1 = float(co[-1])
    own = {op: float(np.polyfit(g.tvd_ft, g.drilling_usd, 1)[0]) for op, g in d.groupby("operator") if g.tvd_ft.max() - g.tvd_ft.min() > 300}
    c = afe[afe.use_c == 1]
    opc = pd.get_dummies(c.operator, dtype=float)
    cc, *_ = np.linalg.lstsq(np.column_stack([opc.to_numpy(), c.tvd_ft.to_numpy()]), c.completion_usd.to_numpy(), rcond=None)
    share = c.assign(sh=c.drilling_usd / (c.drilling_usd + c.completion_usd)).groupby("operator").sh.mean()
    d_share = float(share.mean())                                      # operators weighted equally
    f0 = FIXED_AT_10K - d1 * 10_000.0
    level = pub[pub.use_for_level == 1].groupby("basin").usd_per_ft.median().to_dict()
    lr, tr = REF_LATERAL["delaware"], tvd_ref["delaware"]
    dc_ref = level["delaware"] * lr
    d2 = (d_share * dc_ref - f0 - d1 * tr) / lr
    c1 = (1.0 - d_share) * dc_ref / lr
    lm, tm = REF_LATERAL["midland"], tvd_ref["midland"]
    k_mid = level["midland"] * lm / (f0 + d1 * tm + (d2 + c1) * lm)
    return {"d1": d1, "d1_by_operator": own, "f0": f0, "d2": d2, "c1": c1, "k": {"delaware": 1.0, "midland": float(k_mid)},
            "d_share": d_share, "d_share_by_operator": share.round(3).to_dict(), "completion_tvd_slope": float(cc[-1]),
            "level": level, "tvd_ref": tvd_ref, "n_afe_d": len(d), "n_afe_c": len(c)}


def cost(p: dict, basin, tvd, drilled, completed) -> tuple[np.ndarray, np.ndarray]:
    k = np.asarray(pd.Series(basin).map(p["k"]), dtype=float) if not isinstance(basin, str) else p["k"][basin]
    comp = k * (p["c1"] * completed)
    if "drill" not in p:
        return k * (p["f0"] + p["d1"] * tvd + p["d2"] * drilled), comp
    if isinstance(basin, str):
        f0, d1, d2 = p["drill"][basin]
    else:
        f0, d1, d2 = np.array([p["drill"][b] for b in basin], dtype=float).T
    return f0 + d1 * tvd + d2 * drilled, comp


def calibrate_drilling(p: dict, internal: pd.DataFrame) -> tuple[dict, dict]:
    """Per-basin drilling (fixed, per ft TVD, per ft drilled lateral) from the internal 10,000 ft drilling costs at local TVD.

    The rows carry no lateral variation, so the per-ft-of-lateral term stays the public one and the fixed cost is whatever
    makes the line pass through the internal fit at 10,000 ft.
    """
    terms, ev = {}, {}
    for b, g in internal[internal.use == 1].groupby("basin"):
        slope, icpt = (float(v) for v in np.polyfit(g.tvd_local_ft, g.drill_usd, 1))
        d2 = p["k"][b] * p["d2"]
        terms[b] = (icpt - d2 * INTERNAL_LATERAL_FT, slope, d2)
        res = g.drill_usd - (icpt + slope * g.tvd_local_ft)
        ev[b] = {"n": len(g), "tvd_lo": float(g.tvd_local_ft.min()), "tvd_hi": float(g.tvd_local_ft.max()), "icpt": icpt, "slope": slope,
                 "rmse": float(np.sqrt((res ** 2).mean())), "r2": float(1 - (res ** 2).sum() / ((g.drill_usd - g.drill_usd.mean()) ** 2).sum()),
                 "worst": float((res / g.drill_usd).abs().max())}
    return terms, ev


def check_split(sv: pd.DataFrame) -> None:
    """Steven's three pieces must be there and add up to his capex on every priced location; otherwise no comparison is written."""
    gap = (sv.steven_drill_mm + sv.steven_compl_mm + sv.steven_fac_mm - sv.steven_capex_mm).abs()
    bad = int((~(gap <= 0.001)).sum())      # NaN (a missing piece) counts as bad
    if bad or sv.empty:
        raise SystemExit(f"Steven's capex split is incomplete: {bad:,} of {len(sv):,} priced locations do not sum to capex_mm")


def novi_vs_steven(d: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Medians over the priced sticks, $MM per well; *_gap = median of the per-stick Novi / Steven - 1 (facilities: the difference, $MM)."""
    x = d[d.steven_capex_mm.notna()].assign(
        novi_fac_mm=lambda q: q.novi_implied_dcf_mm - q.novi_implied_dc_mm,
        dc_gap=lambda q: q.novi_implied_dc_mm / q.steven_dc_mm - 1, fac_gap=lambda q: q.novi_fac_mm - q.steven_fac_mm,
        all_gap=lambda q: q.novi_implied_dcf_mm / q.steven_capex_mm - 1)
    cols = ["steven_dc_mm", "novi_implied_dc_mm", "dc_gap", "steven_fac_mm", "novi_fac_mm", "fac_gap", "steven_capex_mm", "novi_implied_dcf_mm", "all_gap"]
    out = x.groupby(keys)[cols].median()
    out.insert(0, "n", x.groupby(keys).size())
    return out.reset_index()


def _fixed_sensitivity(pub_level: float, tvd: float, lat_ref: float, d1: float) -> pd.DataFrame:
    """D&C $/ft at four lateral lengths for the low / central / high fixed cost, each re-anchored on the same public level."""
    rows = []
    for name, fx in (("low", FIXED_RANGE[0]), ("central", FIXED_AT_10K), ("high", FIXED_RANGE[1])):
        fixed = fx + d1 * (tvd - 10_000.0)
        v = (pub_level * lat_ref - fixed) / lat_ref
        rows.append({"fixed cost case": f"{name} (${fx / 1e6:.1f} MM at 10,000 ft TVD)", **{f"{int(x):,} ft": round((fixed + v * x) / x) for x in (7_500, 10_000, 15_000, 20_000)}})
    return pd.DataFrame(rows)


def _md_to_html(md: str) -> str:
    """The small subset of Markdown report.md uses: headings, tables, bullet lists, paragraphs, **bold**, `code`."""
    out: list[str] = []
    para: list[str] = []
    tbl: list[str] = []
    in_ul = False

    def inline(t: str) -> str:
        t = html.escape(t, quote=False)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)

    def flush_para() -> None:
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    def flush_tbl() -> None:
        if not tbl:
            return
        rows = [[c.strip() for c in r.strip("|").split("|")] for r in tbl if not set(r) <= set("-|: ")]
        head = "<tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr>"
        body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
        out.append(f"<div class=tw><table>{head}{body}</table></div>")
        tbl.clear()

    def close_ul() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    for line in md.splitlines():
        s = line.strip()
        if s.startswith("|"):
            flush_para()
            close_ul()
            tbl.append(s)
            continue
        flush_tbl()
        if not s:
            flush_para()
        elif s.startswith("#"):
            flush_para()
            close_ul()
            n = len(s) - len(s.lstrip("#"))
            out.append(f"<h{n}>{inline(s[n:].strip())}</h{n}>")
        elif s.startswith("- "):
            flush_para()
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>" + inline(s[2:]) + "</li>")
        elif in_ul and line.startswith("  ") and out[-1].endswith("</li>"):
            out[-1] = out[-1][:-5] + " " + inline(s) + "</li>"
        else:
            close_ul()
            para.append(s)
    flush_para()
    flush_tbl()
    close_ul()
    return "\n".join(out)


def _share_page(d: pd.DataFrame, report_md: str, built: str) -> str:
    """One self-contained page to send: the map (basin switcher; DC&F by source, total or per ft) and the report."""
    basins = {}
    for b, gb in d.groupby("basin"):
        benches = sorted(gb.formation_blueox.unique())
        feats = []
        for r in gb.itertuples():
            g = json.loads(r.geo)
            legs = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
            if isinstance(r.turn_geo, str):
                legs = [*legs, json.loads(r.turn_geo)["coordinates"]]      # draw the non-producing arc with the legs
            feats.append([benches.index(r.formation_blueox), legs,
                          round(r.dcf_mm, 3), None if pd.isna(r.steven_capex_mm) else round(r.steven_capex_mm, 3), round(r.novi_implied_dcf_mm, 3),
                          r.well_name, int(r.completed_lateral_ft), int(r.target_tvd_ft), int(r.well_type == "uturn"), r.basis_flags])
        basins[b] = {"benches": benches, "f": feats}
    payload = json.dumps({"basins": basins, "src": MAP_SOURCES, "bins": MAP_BINS, "seq": VIRIDIS, "div": DIVERGING}, separators=(",", ":"))
    return f"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>BOX D&C capex: first pass</title>
<style>
:root{{--bg:#fff;--fg:#111827;--muted:#6b7280;--panel:rgba(255,255,255,.94);--line:#e5e7eb;--accent:#1d4ed8;--code:#f3f4f6}}
@media (prefers-color-scheme: dark){{:root{{--bg:#0f1115;--fg:#e5e7eb;--muted:#9ca3af;--panel:rgba(20,22,28,.94);--line:#2a2f3a;--accent:#93c5fd;--code:#1c2029}}}}
html,body{{margin:0;height:100%;background:var(--bg);color:var(--fg);font:13px/1.45 -apple-system,Segoe UI,Roboto,sans-serif}}
body{{display:flex;flex-direction:column}}
header{{display:flex;flex-wrap:wrap;align-items:center;gap:6px 16px;padding:8px 14px;border-bottom:1px solid var(--line)}}
header h1{{font-size:15px;margin:0;margin-right:auto}}
.seg{{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}}
.seg button,#zoom button{{font:inherit;color:var(--fg);background:transparent;border:0;padding:5px 12px;cursor:pointer}}
.seg button[aria-pressed=true]{{background:var(--accent);color:var(--bg)}}
main{{flex:1;position:relative;min-height:0;overflow:hidden}}
#cv,#report{{position:absolute;inset:0}} #cv{{width:100%;height:100%;cursor:grab;touch-action:none}} #report{{overflow:auto;display:none;background:var(--bg);z-index:5}}
#report article{{max-width:1040px;margin:0 auto;padding:8px 20px 60px;font-size:14px}}
#report h1{{font-size:22px}} #report h2{{font-size:17px;margin-top:28px;border-bottom:1px solid var(--line);padding-bottom:4px}} #report h3{{font-size:15px;margin-top:20px}}
#report code{{background:var(--code);padding:1px 4px;border-radius:3px;font-size:12px}}
.tw{{overflow-x:auto;margin:10px 0}} table{{border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}}
td,th{{border-bottom:1px solid var(--line);padding:3px 9px;text-align:right;white-space:nowrap}} th{{color:var(--muted);font-weight:600;white-space:normal;vertical-align:bottom}}
td:first-child,th:first-child,td:nth-child(2),th:nth-child(2){{text-align:left}}
.panel{{position:absolute;z-index:2;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:8px 10px;max-width:min(330px,calc(100vw - 32px))}}
#info{{top:10px;left:54px}} #leg{{bottom:34px;left:10px}} #bench{{top:10px;right:10px;max-height:calc(100% - 40px);overflow:auto}} .m{{color:var(--muted);font-size:11px}}
#zoom{{top:10px;left:10px;padding:0;display:flex;flex-direction:column}} #zoom button{{padding:4px 10px;font-size:16px;line-height:1.2}} #zoom button+button{{border-top:1px solid var(--line)}}
#leg span{{display:inline-block;width:22px;height:5px;margin-right:6px;vertical-align:middle}} #pick label,#bench label{{display:block;cursor:pointer;white-space:nowrap}}
#pop{{display:none;z-index:3;max-width:300px}} #pop button{{float:right;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:14px;margin:-4px -4px 0 6px}}
#scale{{position:absolute;z-index:2;left:10px;bottom:8px;border:1px solid var(--fg);border-top:0;height:5px;font-size:10px;line-height:0;text-align:center;color:var(--fg)}} #scale span{{position:relative;top:-8px}}
</style></head><body>
<header><h1>BOX D&amp;C capex: first pass</h1>
<div class=seg id=tabs><button data-t=map aria-pressed=true>Map</button><button data-t=report aria-pressed=false>Report</button></div>
<div class=seg id=basins></div></header>
<main><canvas id=cv></canvas>
<div class="panel" id=zoom><button id=zin title="Zoom in">+</button><button id=zout title="Zoom out">&minus;</button><button id=zfit title="Fit basin" style="font-size:12px">fit</button></div>
<div class="panel" id=info><div class=m id=cnt></div>
<div class=m>{'Drilling on internal costs, the rest public data' if 'Drilling calibrated on' in report_md else 'Public data only'}, 2026 cost level. An assumption for review, not a cost of record. Built {built}.
Drag to pan, scroll to zoom, click a stick for its numbers.</div>
<div style="margin-top:6px"><b>DC&amp;F</b> (each source with its own facilities)</div><div id=pick></div>
<div class=seg id=unit style="margin-top:6px"><button data-u=mm aria-pressed=false>Total $MM</button><button data-u=ft aria-pressed=true>$ per completed ft</button></div></div>
<div class="panel" id=bench></div><div class="panel" id=leg></div><div id=scale><span></span></div><div class="panel" id=pop></div>
<div id=report><article>{_md_to_html(report_md)}</article></div></main>
<script>
// Self-contained: no map library, no tiles, no network. Sticks are drawn on a canvas in a local flat projection.
const D={payload};
const cv=document.getElementById('cv'), ctx=cv.getContext('2d'), $=id=>document.getElementById(id);
const KX=Math.cos(31.8*Math.PI/180), FT_PER_DEG=364000, made={{}};
let src='model', unit='ft', basin=null, M=null, view={{cx:0,cy:0,s:1}}, W=0, H=0, raf=0;
// f = [bench, parts, model DC&F $MM, Steven capex $MM or null, Novi-implied DC&F $MM, name, completed ft, TVD ft, U-turn, flags]
const IDX={{model:2,steven:3,novi:4}}, isPct=()=>src.startsWith('vs_'), kind=()=>isPct()?'pct':unit;
const val=f=>{{if(src==='vs_steven')return f[3]===null?null:(f[2]/f[3]-1)*100;if(src==='vs_novi')return (f[2]/f[4]-1)*100;
  const v=f[IDX[src]];return v===null?null:unit==='mm'?v:v*1e6/f[6];}};
const col=v=>{{if(v===null)return '#555';const b=D.bins[kind()],c=isPct()?D.div:D.seq;let i=0;while(i<b.length&&v>=b[i])i++;return c[i];}};
function make(b){{
  const B=D.basins[b]; let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;
  const items=B.f.map(f=>{{const parts=f[1].map(leg=>{{const a=new Float32Array(leg.length*2);
      leg.forEach((p,i)=>{{const x=p[0]*KX,y=-p[1];a[2*i]=x;a[2*i+1]=y;if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;}});return a;}});return {{f,parts,c:''}};}});
  return {{B,items,box:[x0,y0,x1,y1],on:B.benches.map(()=>true),styled:null}};
}}
function restyle(){{const k=src+kind();if(M.styled===k)return;for(const it of M.items)it.c=col(val(it.f));M.styled=k;}}
function fit(){{const [x0,y0,x1,y1]=M.box;view.cx=(x0+x1)/2;view.cy=(y0+y1)/2;view.s=0.94*Math.min(W/(x1-x0),H/(y1-y0));}}
function resize(){{const r=cv.getBoundingClientRect(),d=window.devicePixelRatio||1;W=r.width;H=r.height;cv.width=Math.round(W*d);cv.height=Math.round(H*d);ctx.setTransform(d,0,0,d,0,0);}}
function draw(){{raf=0;if(!M)return;ctx.clearRect(0,0,W,H);
  const s=view.s,ox=W/2-view.cx*s,oy=H/2-view.cy*s,x0=-ox/s,x1=(W-ox)/s,y0=-oy/s,y1=(H-oy)/s,by={{}};
  for(const it of M.items){{if(!M.on[it.f[0]])continue;const p=it.parts[0];if(p[0]<x0-0.4||p[0]>x1+0.4||p[1]<y0-0.4||p[1]>y1+0.4)continue;(by[it.c]||(by[it.c]=[])).push(it);}}
  ctx.lineWidth=Math.max(0.9,Math.min(4,s*0.0011));ctx.lineCap='round';ctx.lineJoin='round';
  for(const c of ['#555',...Object.keys(by).filter(k=>k!=='#555')]){{if(!by[c])continue;ctx.beginPath();
    for(const it of by[c])for(const a of it.parts){{ctx.moveTo(a[0]*s+ox,a[1]*s+oy);for(let i=2;i<a.length;i+=2)ctx.lineTo(a[i]*s+ox,a[i+1]*s+oy);}}
    ctx.strokeStyle=c;ctx.stroke();}}
  let mi=110/s*FT_PER_DEG/5280,n=Math.pow(10,Math.floor(Math.log10(mi))),k=[5,2,1].find(q=>q*n<=mi)*n;
  $('scale').style.width=(k*5280/FT_PER_DEG*s)+'px';$('scale').firstChild.textContent=k>=1?k+' mi':Math.round(k*5280).toLocaleString()+' ft';
}}
const redraw=()=>{{if(!raf)raf=requestAnimationFrame(draw);}};
function zoomAt(px,py,k){{const s=Math.max(20,Math.min(4e5,view.s*k)),wx=(px-W/2)/view.s+view.cx,wy=(py-H/2)/view.s+view.cy;view.s=s;view.cx=wx-(px-W/2)/s;view.cy=wy-(py-H/2)/s;hidePop();redraw();}}
function hidePop(){{$('pop').style.display='none';}}
function pick(px,py){{const s=view.s,ox=W/2-view.cx*s,oy=H/2-view.cy*s;let best=null,bd=49;
  for(const it of M.items){{if(!M.on[it.f[0]])continue;for(const a of it.parts)for(let i=0;i+3<a.length;i+=2){{
    const ax=a[i]*s+ox,ay=a[i+1]*s+oy,bx=a[i+2]*s+ox,by=a[i+3]*s+oy,dx=bx-ax,dy=by-ay,L=dx*dx+dy*dy;
    let t=L?((px-ax)*dx+(py-ay)*dy)/L:0;t=t<0?0:t>1?1:t;const ex=ax+t*dx-px,ey=ay+t*dy-py,d=ex*ex+ey*ey;if(d<bd){{bd=d;best=it;}}}}}}
  return best;}}
function popup(it,px,py){{const f=it.f,p=$('pop'),L=f[6],ln=(n,v)=>n+' <b>$'+v.toFixed(2)+' MM</b> &middot; $'+Math.round(v*1e6/L).toLocaleString()+'/ft',
    pc=o=>{{const x=(f[2]/o-1)*100;return ' (model '+(x>0?'+':'')+x.toFixed(1)+'%)';}};
  p.innerHTML=`<button onclick="hidePop()">&#10005;</button><b>${{M.B.benches[f[0]]}}</b> &middot; ${{f[5]}}${{f[8]?' &middot; U-turn':''}}<br>completed lateral ${{L.toLocaleString()}} ft &middot; TVD ${{f[7].toLocaleString()}} ft<br><span class=m>DC&amp;F</span><br>${{ln('This model',f[2])}}<br>${{f[3]===null?'Steven: not priced':ln('Steven',f[3])+pc(f[3])}}<br>${{ln('Novi-implied',f[4])+pc(f[4])}}${{f[9]?'<br><i>'+f[9]+'</i>':''}}`;
  p.style.display='block';p.style.left=Math.min(px+12,W-310)+'px';p.style.top=Math.min(py+12,H-150)+'px';}}
let drag=null;
cv.addEventListener('pointerdown',e=>{{drag={{x:e.offsetX,y:e.offsetY,cx:view.cx,cy:view.cy,moved:false}};cv.setPointerCapture(e.pointerId);cv.style.cursor='grabbing';}});
cv.addEventListener('pointermove',e=>{{if(!drag)return;const dx=e.offsetX-drag.x,dy=e.offsetY-drag.y;if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;
  if(drag.moved){{view.cx=drag.cx-dx/view.s;view.cy=drag.cy-dy/view.s;hidePop();redraw();}}}});
cv.addEventListener('pointerup',e=>{{const d=drag;drag=null;cv.style.cursor='grab';if(d&&!d.moved){{const it=pick(e.offsetX,e.offsetY);if(it)popup(it,e.offsetX,e.offsetY);else hidePop();}}}});
cv.addEventListener('wheel',e=>{{e.preventDefault();zoomAt(e.offsetX,e.offsetY,Math.exp(-e.deltaY*0.0015));}},{{passive:false}});
$('zin').onclick=()=>zoomAt(W/2,H/2,1.6);$('zout').onclick=()=>zoomAt(W/2,H/2,1/1.6);$('zfit').onclick=()=>{{fit();hidePop();redraw();}};
window.addEventListener('resize',()=>{{resize();redraw();}});
function show(b){{basin=b;M=made[b]||(made[b]=make(b));restyle();resize();fit();hidePop();
  const n=M.B.benches.map(()=>0);for(const it of M.items)n[it.f[0]]++;
  $('bench').innerHTML=M.B.benches.map((x,i)=>`<label><input type=checkbox data-i=${{i}} ${{M.on[i]?'checked':''}}> ${{x}} (${{n[i].toLocaleString()}})</label>`).join('');
  $('bench').querySelectorAll('input').forEach(e=>e.onchange=()=>{{M.on[+e.dataset.i]=e.checked;hidePop();redraw();}});
  $('cnt').innerHTML='<b style="color:var(--fg);font-size:13px">'+b[0].toUpperCase()+b.slice(1)+'</b> &middot; '+M.items.length.toLocaleString()+' inventory sticks';
  document.querySelectorAll('#basins button').forEach(e=>e.setAttribute('aria-pressed',e.dataset.b===b));redraw();}}
function legend(){{const k=kind(),b=D.bins[k],c=isPct()?D.div:D.seq;
  let h='<b>'+D.src[src]+'</b><div class=m>DC&amp;F'+(k==='mm'?', total $MM':k==='ft'?', $ per completed ft':', difference in %')+'</div>';
  c.forEach((x,i)=>{{const t=i==0?'< '+b[0]:i==b.length?'\\u2265 '+b[i-1]:b[i-1]+' \\u2013 '+b[i];h+='<div><span style="background:'+x+'"></span>'+t+'</div>';}});
  if(src.includes('steven'))h+='<div><span style="background:#555"></span>not priced by Steven</div>';
  if(isPct())h+='<div class=m>blue = model below '+(src==='vs_steven'?'Steven':'Novi-implied')+'</div>';
  if(src.includes('novi'))h+='<div class=m>Novi-implied = a straight-line read-back of their D, C, equip + tie-in cost. Comparison only.</div>';
  $('leg').innerHTML=h+'<div class=m>U-shaped stick = U-turn (placeholder adder)</div>';}}
$('basins').innerHTML=Object.keys(D.basins).map(b=>`<button data-b=${{b}}>${{b[0].toUpperCase()+b.slice(1)}}</button>`).join('');
document.querySelectorAll('#basins button').forEach(e=>e.onclick=()=>show(e.dataset.b));
$('pick').innerHTML=Object.entries(D.src).map(([k,l])=>`<label><input type=radio name=m value=${{k}} ${{k==src?'checked':''}}> ${{l}}</label>`).join('');
function refresh(){{document.querySelectorAll('#unit button').forEach(e=>{{e.setAttribute('aria-pressed',e.dataset.u===unit);e.disabled=isPct();}});
  $('unit').style.opacity=isPct()?0.4:1;$('unit').title=isPct()?'A % difference is the same for the total and per ft':'';restyle();legend();hidePop();redraw();}}
document.querySelectorAll('input[name=m]').forEach(e=>e.onchange=()=>{{src=e.value;refresh();}});
document.querySelectorAll('#unit button').forEach(e=>e.onclick=()=>{{unit=e.dataset.u;refresh();}});
document.querySelectorAll('#tabs button').forEach(e=>e.onclick=()=>{{const r=e.dataset.t==='report';$('report').style.display=r?'block':'none';
  $('basins').style.visibility=r?'hidden':'visible';document.querySelectorAll('#tabs button').forEach(x=>x.setAttribute('aria-pressed',x===e));if(!r){{resize();redraw();}}}});
show(Object.keys(D.basins)[0]);refresh();
</script></body></html>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("docs") / "box" / "capex-study-2026-12-01")
    ap.add_argument("--public-only", action="store_true", help="ignore inputs/internal_drilling_costs.csv; writes the committed report.md")
    a = ap.parse_args(argv)
    afe = pd.read_csv(a.out / "inputs" / "nm_ocd_afes.csv")
    pub = pd.read_csv(a.out / "inputs" / "operator_costs.csv")
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(_STICKS_SQL)
        d = pd.DataFrame(cur.fetchall(), columns=["location_id", "basin", "formation_blueox", "well_name", "well_type", "pad_id",
                                                  "completed_lateral_ft", "drilled_lateral_ft", "target_tvd_ft", "status", "geo", "turn_geo"])
        cur.execute(_STEVEN_SQL)
        sv = pd.DataFrame(cur.fetchall(), columns=["location_id", *STEVEN_COLS])
        cur.execute(_NOVI_SQL)
        nv = pd.DataFrame(cur.fetchall(), columns=["basin", "bench", "tvd", "ll_ft", "dc_cost", "dcet_cost"])
        conn.rollback()
    for c in STEVEN_COLS:
        sv[c] = pd.to_numeric(sv[c])
    check_split(sv)
    for c in ("completed_lateral_ft", "drilled_lateral_ft", "target_tvd_ft"):
        d[c] = pd.to_numeric(d[c])
    tvd_ref = d.groupby("basin").target_tvd_ft.median().to_dict()
    p = fit(afe, pub, tvd_ref)
    dr0, co0 = cost(p, d.basin, d.target_tvd_ft.to_numpy(), d.drilled_lateral_ft.to_numpy(), d.completed_lateral_ft.to_numpy())
    d["dc_public_mm"] = (dr0 + co0 + UTURN_ADDER_USD * (d.well_type == "uturn").to_numpy()) / 1e6   # the public-data first pass, kept for comparison
    internal_path = a.out / "inputs" / "internal_drilling_costs.csv"
    internal, cal = None, {}
    if internal_path.exists() and not a.public_only:
        internal = pd.read_csv(internal_path, dtype={"ref_api10": str})
        p["drill"], cal = calibrate_drilling(p, internal)

    dr, co = cost(p, d.basin, d.target_tvd_ft.to_numpy(), d.drilled_lateral_ft.to_numpy(), d.completed_lateral_ft.to_numpy())
    is_u = (d.well_type == "uturn").to_numpy()
    d["drill_mm"], d["compl_mm"] = (dr + UTURN_ADDER_USD * is_u) / 1e6, co / 1e6
    d["dc_mm"] = d.drill_mm + d.compl_mm
    d["dcf_mm"] = d.dc_mm + FACILITIES_USD / 1e6
    d["dc_ft"] = d.dc_mm * 1e6 / d.completed_lateral_ft
    d["dcf_ft"] = d.dcf_mm * 1e6 / d.completed_lateral_ft
    fit_rows = afe[afe.use_d == 1]
    lat_lo, lat_hi = 0.95 * fit_rows.lateral_ft.min(), 1.05 * fit_rows.lateral_ft.max()  # 5 % tolerance: AFE laterals are nominal
    tvd_lo, tvd_hi = 0.95 * fit_rows.tvd_ft.min(), 1.05 * fit_rows.tvd_ft.max()
    flag = pd.DataFrame({"U-turn: placeholder adder": d.well_type == "uturn",
                         f"lateral outside AFE range {lat_lo:,.0f}-{lat_hi:,.0f} ft": ~d.completed_lateral_ft.between(lat_lo, lat_hi),
                         f"TVD outside AFE range {tvd_lo:,.0f}-{tvd_hi:,.0f} ft": ~d.target_tvd_ft.between(tvd_lo, tvd_hi)})
    if cal:
        lo, hi = d.basin.map({b: 0.95 * e["tvd_lo"] for b, e in cal.items()}), d.basin.map({b: 1.05 * e["tvd_hi"] for b, e in cal.items()})
        flag["TVD outside the internal drilling-cost range"] = ~d.target_tvd_ft.between(lo, hi)
    d["basis_flags"] = [" | ".join(c for c, v in zip(flag.columns, row, strict=True) if v) for row in flag.to_numpy()]
    d = d.merge(sv, on="location_id", how="left")
    d["steven_dc_mm"] = d.steven_drill_mm + d.steven_compl_mm      # NaN where Steven has not priced the stick
    # Novi-implied D&C on BOX sticks (BENCHMARK ONLY): Novi's planned-stick D&C read back as a line in lateral + TVD per basin,
    # evaluated at each BOX stick's completed lateral and TVD. A comparison column; the equation above never sees it.
    for c in ("tvd", "ll_ft", "dc_cost", "dcet_cost"):
        nv[c] = pd.to_numeric(nv[c], errors="coerce")
    nl = {}
    for b, g in nv.groupby("basin"):
        for c in ("dc_cost", "dcet_cost"):
            h = g[g[c].notna()]
            nl[b, c], *_ = np.linalg.lstsq(np.column_stack([np.ones(len(h)), h.ll_ft.to_numpy(), h.tvd.to_numpy()]), h[c].to_numpy(), rcond=None)
    for c, out in (("dc_cost", "novi_implied_dc_mm"), ("dcet_cost", "novi_implied_dcf_mm")):     # D&C; D, C, equip + tie-in
        k_ = np.array([nl[b, c] for b in d.basin])
        d[out] = (k_[:, 0] + k_[:, 1] * d.completed_lateral_ft.to_numpy() + k_[:, 2] * d.target_tvd_ft.to_numpy()) / 1e6
    d["novi_implied_ft"] = d.novi_implied_dc_mm * 1e6 / d.completed_lateral_ft
    two = d.groupby(["basin", "formation_blueox"]).agg(n=("location_id", "size"), model=("dc_ft", "median"), novi=("novi_implied_ft", "median")).reset_index()
    two_tbl = "\n".join(f"| {r.basin} | {r.formation_blueox} | {r.n:,} | {r.model:,.0f} | {r.novi:,.0f} | {r.model / r.novi - 1:+.0%} |" for r in two.itertuples())
    two_basin = "\n".join(f"| {b} | {len(g):,} | {g.dc_ft.median():,.0f} | {g.novi_implied_ft.median():,.0f} | {(g.dc_mm / g.novi_implied_dc_mm - 1).median():+.1%} |"
                          for b, g in d.groupby("basin"))

    a.out.mkdir(parents=True, exist_ok=True)
    cols = ["location_id", "basin", "formation_blueox", "well_name", "well_type", "pad_id", "status", "completed_lateral_ft", "drilled_lateral_ft",
            "target_tvd_ft", "drill_mm", "compl_mm", "dc_mm", "dcf_mm", "dc_ft", "dcf_ft", "dc_public_mm", *STEVEN_COLS, "steven_dc_mm",
            "novi_implied_dc_mm", "novi_implied_dcf_mm", "basis_flags"]
    d[cols].round({c: 1 if c in ("dc_ft", "dcf_ft") else 3 for c in cols if c.endswith("_mm") or c in ("dc_ft", "dcf_ft")}).to_csv(a.out / "sticks_capex.csv", index=False)
    built = dt.datetime.now(tz=dt.UTC).astimezone().isoformat(timespec="minutes")

    # ---- report tables
    def q(s: pd.Series, x: float) -> float:
        return float(s.quantile(x))
    by_bench = d.groupby(["basin", "formation_blueox"]).agg(
        sticks=("location_id", "size"), tvd_med=("target_tvd_ft", "median"), lat_med=("completed_lateral_ft", "median"),
        dc_mm=("dc_mm", "median"), dc_ft=("dc_ft", "median"), dcf_ft=("dcf_ft", "median")).reset_index()
    bench_tbl = "\n".join(f"| {r.basin} | {r.formation_blueox} | {r.sticks:,} | {r.tvd_med:,.0f} | {r.dc_mm:.2f} | {r.dc_ft:,.0f} | {r.dcf_ft:,.0f} |"
                          for r in by_bench.itertuples())
    basin_tbl = "\n".join(
        f"| {b} | {len(g):,} | {q(g.dc_mm, .1):.2f} / {q(g.dc_mm, .5):.2f} / {q(g.dc_mm, .9):.2f} | {q(g.dc_ft, .1):,.0f} / {q(g.dc_ft, .5):,.0f} / {q(g.dc_ft, .9):,.0f} | "
        f"{q(g.dcf_ft, .1):,.0f} / {q(g.dcf_ft, .5):,.0f} / {q(g.dcf_ft, .9):,.0f} | {(g.basis_flags != '').mean():.0%} |" for b, g in d.groupby("basin"))
    # ---- Novi benchmark: our equation evaluated at Novi's own lateral and TVD, against Novi's own D&C
    for c in ("tvd", "ll_ft", "dc_cost", "dcet_cost"):
        nv[c] = pd.to_numeric(nv[c], errors="coerce")
    nd, nc = cost(p, nv.basin, nv.tvd.to_numpy(), nv.ll_ft.to_numpy(), nv.ll_ft.to_numpy())
    nv["model_ft"] = (nd + nc) / nv.ll_ft
    nv["novi_ft"] = nv.dc_cost / nv.ll_ft
    nv["et_mm"] = (nv.dcet_cost - nv.dc_cost) / 1e6
    novi_basin_tbl, novi_read = [], []
    for b, g in nv.groupby("basin"):
        novi_basin_tbl.append(f"| {b} | {len(g):,} | {g.ll_ft.median():,.0f} | {g.tvd.median():,.0f} | {g.novi_ft.median():,.0f} | {g.model_ft.median():,.0f} | "
                              f"{(g.model_ft / g.novi_ft - 1).median():+.1%} | {g.et_mm.median():.2f} |")
        X = np.column_stack([np.ones(len(g)), g.ll_ft.to_numpy(), g.tvd.to_numpy()])
        y = g.dc_cost.to_numpy()
        co_, *_ = np.linalg.lstsq(X, y, rcond=None)
        r2 = 1 - (y - X @ co_).var() / y.var()
        kb = p["k"][b]
        mf0, md1, md2 = p["drill"][b] if "drill" in p else (kb * p["f0"], kb * p["d1"], kb * p["d2"])
        novi_read.append(f"| {b} | ${co_[0] / 1e6:.2f} MM | ${co_[1]:,.0f} | ${co_[2]:,.0f} | {r2:.2f} | ${mf0 / 1e6:.2f} MM | ${md2 + kb * p['c1']:,.0f} | ${md1:,.0f} |")
    nb = nv.groupby(["basin", "bench"]).agg(n=("ll_ft", "size"), tvd=("tvd", "median"), novi=("novi_ft", "median"), model=("model_ft", "median")).reset_index()
    novi_bench_tbl = "\n".join(f"| {r.basin} | {r.bench} | {r.n:,} | {r.tvd:,.0f} | {r.novi:,.0f} | {r.model:,.0f} | {r.model / r.novi - 1:+.0%} |" for r in nb[nb.n >= 300].itertuples())
    novi_basin_tbl, novi_read = "\n".join(novi_basin_tbl), "\n".join(novi_read)
    ut = d[d.well_type == "uturn"].assign(turn_ft=lambda x: x.drilled_lateral_ft - x.completed_lateral_ft)
    ut_rows = []
    for b, g in ut.groupby("basin"):
        base = g.dc_mm * 1e6 - UTURN_ADDER_USD
        ut_rows.append(f"  | {b} | {len(g):,} | " + " | ".join(f"{((base + x) / g.completed_lateral_ft).median():,.0f}" for x in (0.0, UTURN_ADDER_USD, 1.0e6)) + " |")
    ut_tbl = "  | Basin | U-turn sticks | $0 (arc only) | $" + f"{UTURN_ADDER_USD / 1e6:.1f}" + " MM (used) | $1.0 MM |\n  |---|---|---|---|---|\n" + "\n".join(ut_rows)
    # ---- everything on Steven's numbers (local report only)
    priced = d[d.steven_capex_mm.notna()]
    # How his D&C behaves, measured on his numbers rather than stated: his method changed with the December 2026 capex.
    shape_rows = []
    for b, g in priced[priced.well_type == "single"].groupby("basin"):
        y = g.steven_dc_mm.to_numpy() * 1e6
        ll = g.completed_lateral_ft.to_numpy()
        r2s = []
        for X in (pd.get_dummies(g.formation_blueox).to_numpy(float) * ll[:, None], np.c_[np.ones(len(g)), ll, g.target_tvd_ft]):
            k_, *_ = np.linalg.lstsq(X, y, rcond=None)
            r2s.append(1 - (y - X @ k_).var() / y.var())
        shape_rows.append(f"| {b} | {len(g):,} | {r2s[0]:.2f} | {r2s[1]:.2f} | ${k_[1]:,.0f} | ${k_[2]:,.0f} |")
    shape_tbl = "\n".join(shape_rows)
    ut_ratio = priced.assign(sv_ft=priced.steven_capex_mm * 1e6 / priced.completed_lateral_ft).groupby(["basin", "formation_blueox", "well_type"]).sv_ft.median().unstack()
    ut_ratio = (ut_ratio["uturn"] / ut_ratio["single"]).dropna()
    ut_ratio_md = f"{ut_ratio.min():.2f}-{ut_ratio.max():.2f}"
    # The state line in the Delaware is 32.0 N (a hair north of it on this datum); the Midland inventory is all Texas.
    legs = [json.loads(s)["coordinates"] for s in priced.geo]
    lat = np.array([np.mean([pt[1] for leg in (c if isinstance(c[0][0], list) else [c]) for pt in leg]) for c in legs])
    fac_rows = []
    for (b, stt), g in priced.assign(state=np.where((priced.basin == "delaware") & (lat > 32.0003), "New Mexico", "Texas")).groupby(["basin", "state"]):
        fac_rows.append(f"| {b} | {stt} | {len(g):,} | {q(g.steven_fac_mm, .1):.2f} / {q(g.steven_fac_mm, .5):.2f} / {q(g.steven_fac_mm, .9):.2f} | {g.steven_fac_mm.round(3).nunique()} |")
    fac_sv_tbl = "\n".join(fac_rows)
    parts_tbl = "\n".join(
        f"| {b} | {len(g):,} | " + " | ".join(f"{g[s].median():.2f} | {g[m].median():.2f} | {(g[m] / g[s] - 1).median():+.1%}" for s, m in
                                              (("steven_drill_mm", "drill_mm"), ("steven_compl_mm", "compl_mm"), ("steven_dc_mm", "dc_mm"), ("steven_capex_mm", "dcf_mm"))) + " |"
        for b, g in priced.groupby("basin"))

    def nvs(keys: list[str]) -> str:
        return "\n".join("| " + " | ".join(str(getattr(r, k_)) for k_ in keys) + f" | {r.n:,} | {r.steven_dc_mm:.2f} | {r.novi_implied_dc_mm:.2f} | {r.dc_gap:+.1%} | "
                         f"{r.steven_fac_mm:.2f} | {r.novi_fac_mm:.2f} | {r.fac_gap:+.2f} | {r.steven_capex_mm:.2f} | {r.novi_implied_dcf_mm:.2f} | {r.all_gap:+.1%} |"
                         for r in novi_vs_steven(d, keys).itertuples())
    model_bench = "\n".join(
        f"| {b} | {bn} | {len(g):,} | {(g.steven_dc_mm * 1e6 / g.completed_lateral_ft).median():,.0f} | {g.dc_ft.median():,.0f} | {(g.dc_mm / g.steven_dc_mm - 1).median():+.1%} |"
        for (b, bn), g in priced.groupby(["basin", "formation_blueox"]))
    nvs_head = "Priced sticks | Steven D&C | Novi D&C | Novi vs Steven | Steven facilities | Novi equip + tie-in | Difference $MM | Steven total | Novi total | Novi vs Steven |"
    steven_md = f"""
## Novi vs Steven (LOCAL ONLY: Steven's numbers, never committed)

$MM per well, medians over the sticks Steven has priced, default deck. Steven = his own split (drilling, completion, facilities); the
pieces sum to his `capex_mm` on every priced stick. Novi = a straight line in lateral and TVD read back from Novi's own planned wells,
one for D&C and one for D, C, equip + tie-in, evaluated at each stick. Comparison only. The gaps are medians of the per-stick gap, so
they do not equal the ratio of the medians beside them, and medians do not add across. Whether Novi's equip + tie-in covers the same
scope as Steven's facilities is not confirmed.

| Basin | {nvs_head}
|---|---|---|---|---|---|---|---|---|---|---|
{nvs(["basin"])}

| Basin | Bench | {nvs_head}
|---|---|---|---|---|---|---|---|---|---|---|---|
{nvs(["basin", "formation_blueox"])}

## Steven's facilities

| Basin | State | Priced sticks | $MM per well, P10 / P50 / P90 (P10 low) | Distinct values |
|---|---|---|---|---|
{fac_sv_tbl}

## This model vs Steven

$MM per well, medians over the priced sticks. The model's facilities are its own flat ${FACILITIES_USD / 1e6:.2f} MM, so the total also carries that difference.

| Basin | Priced sticks | Steven drilling | Model | Gap | Steven completion | Model | Gap | Steven D&C | Model | Gap | Steven total | Model | Gap |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
{parts_tbl}

| Basin | Bench | Priced sticks | Steven D&C $/ft | Model D&C $/ft | Gap (median per stick) |
|---|---|---|---|---|---|
{model_bench}

What his D&C follows, single-lateral wells: the share of its variation (R2) that one $/ft rate per bench explains, against a straight
line in completed lateral and TVD. The slopes describe his numbers; they are not his inputs and nothing here is fitted to them.

| Basin | Priced single-lateral sticks | R2, $/ft rate per bench | R2, lateral + TVD | $ per lateral ft | $ per ft of TVD |
|---|---|---|---|---|---|
{shape_tbl}

His median U-turn capex $/ft is {ut_ratio_md} x his single-well figure, depending on the bench (not matched on lateral or TVD).
"""
    chk = afe[afe.use_c == 1].copy()
    cd, cc_ = cost(p, "delaware", chk.tvd_ft.to_numpy(), chk.lateral_ft.to_numpy(), chk.lateral_ft.to_numpy())
    chk["ratio"] = (chk.drilling_usd + chk.completion_usd) / (cd + cc_)
    chk["afe_ft"] = (chk.drilling_usd + chk.completion_usd) / chk.lateral_ft
    afe_tbl = "\n".join(f"| {op} | {len(g)} | {g.lateral_ft.mean():,.0f} | {g.tvd_ft.min():,.0f}-{g.tvd_ft.max():,.0f} | {g.afe_ft.mean():,.0f} | {g.ratio.mean() - 1:+.0%} |"
                        for op, g in chk.groupby("operator"))
    fac = afe[afe.family == "separate"].assign(fe=lambda x: x.facilities_usd.fillna(0) + x.equip_usd.fillna(0)).groupby("operator").agg(
        facilities=("facilities_usd", "mean"), equip=("equip_usd", "mean"), both=("fe", "mean"))
    fac_tbl = "\n".join(f"| {op} | {r.facilities / 1e6:.2f} | " + (f"{r.equip / 1e6:.2f}" if pd.notna(r.equip) else "in other columns") + f" | {r.both / 1e6:.2f} |" for op, r in fac.iterrows())
    sens = _fixed_sensitivity(p["level"]["delaware"], tvd_ref["delaware"], REF_LATERAL["delaware"], p["d1"])
    sens_tbl = "| " + " | ".join(sens.columns) + " |\n|" + "---|" * len(sens.columns) + "\n" + "\n".join("| " + " | ".join(str(v) for v in row) + " |" for row in sens.to_numpy())
    long_d, long_c = cost(p, "delaware", tvd_ref["delaware"], np.array([11_000.0, 21_000.0]), np.array([11_000.0, 21_000.0]))
    long_ft = (long_d + long_c + FACILITIES_USD) / np.array([11_000.0, 21_000.0])
    wcd_d, _ = cost(p, "midland", 10_200.0, 12_000.0, 12_000.0)
    pub_tbl = "\n".join(f"| {r.operator} | {r.basin} | {r.period} | {r.usd_per_ft:,.0f} | {'' if pd.isna(r.lateral_ft) else format(r.lateral_ft, ',.0f')} | {r.scope} | {r.read} | {'yes' if r.use_for_level else 'no'} |"
                        for r in pub.itertuples())
    k = p["k"]["midland"]
    eq = p["drill"] if cal else {b: (kb_ * p["f0"], kb_ * p["d1"], kb_ * p["d2"]) for b, kb_ in p["k"].items()}
    src_fix = "internal drilling costs at local TVD (10,000 ft lateral), per basin" if cal else "public lateral-length sensitivities (weak; see below)"
    src_tvd = "internal drilling costs at local TVD, per basin" if cal else "NM pooling AFEs, within-operator"
    internal_md = ""
    if cal:
        it = internal.copy()
        it["model"] = [cost(p, r.basin, r.tvd_local_ft, INTERNAL_LATERAL_FT, INTERNAL_LATERAL_FT)[0] if r.use == 1 else np.nan for r in it.itertuples()]
        fit_tbl = "\n".join(
            f"| {b} | {e['n']} | {e['tvd_lo']:,.0f}-{e['tvd_hi']:,.0f} | ${e['icpt'] / 1e6:.2f} MM + ${e['slope']:,.0f} x TVD | {e['r2']:.2f} | ${e['rmse'] / 1e6:.2f} MM | {e['worst']:.0%} | "
            f"${p['k'][b] * p['d1']:,.0f} | {(d[d.basin == b].dc_public_mm * 1e6 / d[d.basin == b].completed_lateral_ft).median():,.0f} ->{d[d.basin == b].dc_ft.median():,.0f} | "
            f"{(d[d.basin == b].dc_mm / d[d.basin == b].dc_public_mm - 1).median():+.1%} |" for b, e in cal.items())
        row_tbl = "\n".join(
            f"| {r.basin} | {r.area} | {r.formation} | {'' if pd.isna(r.benches) else r.benches} | {'' if pd.isna(r.ref_api10) else r.ref_api10} | "
            f"{'' if pd.isna(r.tvd_typed_ft) else format(r.tvd_typed_ft, ',.0f')} | {'' if pd.isna(r.tvd_local_ft) else format(r.tvd_local_ft, ',.0f')} | "
            f"{r.n_wells if r.n_wells else ''} | {'' if pd.isna(r.radius_mi) else format(r.radius_mi, '.0f')} | {r.drill_usd / 1e6:.2f} | "
            f"{'' if pd.isna(r.model) else format(r.model / 1e6, '.2f')} | {'' if pd.isna(r.model) else format(r.model / r.drill_usd - 1, '+.0%')} | {'' if pd.isna(r.flag) else r.flag} |"
            for r in it.itertuples())
        internal_md = f"""
## Drilling calibrated on the internal drilling costs

The drilling fixed cost and TVD slope come from `inputs/internal_drilling_costs.csv`: the drilling costs in the current cost model
(the basis of Steven's capex) for a {INTERNAL_LATERAL_FT:,.0f} ft lateral on a 4-well pad, by drilling area and formation (3-string in the
Delaware, open loop in the Midland). Those costs carry no depth, so each row was given a local TVD: the median TVD of horizontal
wells on the row's bench within 3 mi of a reference well you named for the area (5 mi, then 10 mi, when fewer than 3 wells; planned
surveys and permit-round depths left out). One straight line per basin is fitted through the rows.

| Basin | Rows in the fit | Local TVD ft | Drilling at {INTERNAL_LATERAL_FT:,.0f} ft lateral | R2 | Fit error (rmse) | Worst row | Public TVD slope it replaces | Median D&C $/ft, public -> calibrated | D&C change (median per stick) |
|---|---|---|---|---|---|---|---|---|---|
{fit_tbl}

- The rows hold one lateral length, so the cost per ft of drilled lateral is still the public one, and all of completion is unchanged.
- The cost model is steps (one cost across the Bone Spring in an area, a jump at the Wolfcamp, a casing change); the line smooths them.
- Because drilling now sits on the same cost basis as Steven's capex, the Steven comparison below no longer checks the drilling level
  independently. What it shows is the effect of depth, which his area + formation costs do not carry, plus the completion difference.
- Barnett and Mississippian rows are out of the fit (a different well design, and no BOX bench).

| Basin | Area | Formation | Benches matched | Reference well | TVD typed | TVD local | Wells | Radius mi | Drilling $MM | Line $MM | Line vs row | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
{row_tbl}
"""
    own = ", ".join(f"{op} ${v:,.0f}" for op, v in p["d1_by_operator"].items())
    report = f"""# BOX D&C capex: {"drilling on internal costs, the rest from public data" if cal else "first pass from public data"}

Built {built} by `python -m scripts.box_capex_study`. Offline study, read-only. Nothing is stored in the warehouse or shown in an app.
This is a cost ASSUMPTION for review. {"Drilling is calibrated on the internal drilling costs; no AFE of ours is in it yet." if cal else "No AFE of ours is in it yet."}

## The equation (per well, 2026 cost level)

| Term | Delaware | Midland | Source |
|---|---|---|---|
| Drilling, fixed | ${eq['delaware'][0] / 1e6:.2f} MM | ${eq['midland'][0] / 1e6:.2f} MM | {src_fix} |
| Drilling, per ft of target TVD | ${eq['delaware'][1]:,.0f}/ft | ${eq['midland'][1]:,.0f}/ft | {src_tvd} |
| Drilling, per ft of drilled lateral | ${eq['delaware'][2]:,.0f}/ft | ${eq['midland'][2]:,.0f}/ft | level from operator $/ft; D share from AFEs |
| Completion, per ft of completed lateral | ${p['c1']:,.0f}/ft | ${k * p['c1']:,.0f}/ft | level from operator $/ft; C share from AFEs |
| Drilling, U-turn adder per well | ${UTURN_ADDER_USD / 1e6:.2f} MM | ${UTURN_ADDER_USD / 1e6:.2f} MM | PLACEHOLDER (your call, 2026-12-01); no U-turn cost data |
| Facilities | ${FACILITIES_USD / 1e6:.2f} MM flat | ${FACILITIES_USD / 1e6:.2f} MM flat | flat assumption (your call, 2026-12-01) |

`D = fixed + a x TVD + b x drilled lateral`; `C = c x completed lateral`; `D&C = D + C`; `DC&F = D&C + {FACILITIES_USD / 1e6:.2f}`.
{"The two per-ft-of-lateral terms in the Midland column are the Delaware ones" if cal else "The Midland column is the Delaware column"} times {k:.3f} (one basin factor{"" if cal else " on all of D&C"}); the U-turn adder is not scaled.
A U-turn pays for its turn arc as drilled footage (not completed footage) plus the adder.
{"The drilling fixed cost is the value at zero lateral and zero depth of a line fitted at 10,000 ft lateral; it is not a cost on its own." if cal else ""}
{internal_md}
Reference wells the public level is tied to{" (completion and the per-ft-of-lateral drilling term; drilling level no longer)" if cal else ""}:
- Delaware: {REF_LATERAL['delaware']:,.0f} ft lateral at {tvd_ref['delaware']:,.0f} ft TVD (inventory median) = ${p['level']['delaware']:,.0f}/ft D&C, the median of the latest verified figure from each of Permian Resources, EOG, APA and Matador.
- Midland: {REF_LATERAL['midland']:,.0f} ft lateral at {tvd_ref['midland']:,.0f} ft TVD (inventory median) = ${p['level']['midland']:,.0f}/ft, the median of Diamondback, APA, Ovintiv and HighPeak.

## Result on the inventory sticks

P10 / P50 / P90 here are the 10th / 50th / 90th percentile (P10 low), not SPE.

| Basin | Sticks | D&C $MM | D&C $/completed ft | DC&F $/completed ft | Flagged |
|---|---|---|---|---|---|
{basin_tbl}

| Basin | Bench | Sticks | Median TVD ft | Median D&C $MM | D&C $/ft | DC&F $/ft |
|---|---|---|---|---|---|---|
{bench_tbl}

All medians.
@@STEVEN@@
## Benchmark against Novi Intelligence (comparison only)

Novi ships its own cost per well (`curated.intel_locations.dc_cost`, `dcet_cost`): total D&C and D, C, equip + tie-in. No drilling vs
completion split and no stated method. Nothing in the equation is fitted to it. The comparison is on Novi's own planned sticks
(PUD + RES, current vintage per basin): Novi's D&C against this equation evaluated at Novi's lateral and TVD.

| Basin | Novi planned sticks | Median lateral ft | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi (median per stick) | Novi equip + tie-in $MM |
|---|---|---|---|---|---|---|---|
{novi_basin_tbl}

Novi's D&C read back as a straight line in lateral and TVD (a description of their numbers, not an input), beside this model:

| Basin | Novi fixed | Novi per ft lateral | Novi per ft TVD | R2 | Model fixed | Model per ft lateral | Model per ft TVD |
|---|---|---|---|---|---|---|---|
{novi_read}

The shape agrees (same TVD slope in the Delaware, similar fixed cost); Novi's level is higher. Novi's equip + tie-in is above the
${FACILITIES_USD / 1e6:.2f} MM flat facilities and grows with lateral.

### On the BOX sticks

The Novi line above evaluated at each BOX inventory stick's completed lateral and TVD ("Novi-implied": a read-back of their numbers,
not their figure for that location; it carries no proppant term). D&C $/completed ft, medians.
Columns `novi_implied_dc_mm` (D&C) and `novi_implied_dcf_mm` (D, C, equip + tie-in) in the CSV.

| Basin | BOX sticks | This model | Novi-implied | Model vs Novi-implied (median per stick) |
|---|---|---|---|---|
{two_basin}

| Basin | Bench | BOX sticks | This model | Novi-implied | Model vs Novi-implied |
|---|---|---|---|---|---|
{two_tbl}

### On Novi's own sticks

| Basin | Bench | Novi planned sticks | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi |
|---|---|---|---|---|---|---|
{novi_bench_tbl}

Medians; benches with at least 300 Novi sticks. Novi sticks are not BOX sticks, so this is not on the maps or in the per-stick CSV.

## What the data supports, and what it does not

**Depth in drilling: supported.** Drilling cost rises ${p['d1']:,.0f} per ft of TVD inside one operator's AFE set
({p['n_afe_d']} AFEs; operator's own slope: {own}).

**Depth in completion: small.** The same test on completion gives ${p['completion_tvd_slope']:,.0f} per ft of TVD, nearly all of it from one
operator (about 5 % of completion cost from Avalon to Wolfcamp B). It is left out. Your assumption holds to first order.

**Basin: needed.** TVD alone explains about ${p['d1'] * (tvd_ref['delaware'] - tvd_ref['midland']) / REF_LATERAL['midland']:,.0f}/ft of the Delaware-Midland gap. Operators that report both
basins show $155 to $330/ft. The model carries the rest as one Midland factor of {k:.3f}.

**Bench (formation_blueox): not testable yet.** No public source gives cost by bench. Two AFE sets show a step in drilling cost
at one depth (a casing-design change), which a TVD line smooths over. Our own AFEs would settle it.

**Lateral length: the weakest part.** No operator's AFE set here varies lateral, so the split between fixed and per-ft cost rests on
four public statements that imply fixed D&C of $1.3 to $3.9 MM. The model uses $3.0 MM at 10,000 ft TVD. The effect of that choice
on Delaware D&C $/ft:

{sens_tbl}

**Drilling vs completion split.** Drilling is {p['d_share']:.0%} of D&C in the AFEs with a clean split (by operator: {p['d_share_by_operator']}).

**Facilities.** ${FACILITIES_USD / 1e6:.2f} MM flat, against the AFEs that list facilities separately ($MM per well):

| Operator | Facilities | Tubing / lift / flowback | Both |
|---|---|---|---|
{fac_tbl}

Facilities on an AFE are a share of a pad battery, so they fall with wells per pad. Still worth a look before the flat number is used.

## Checks

AFE D&C against the Delaware equation at each AFE's own lateral and TVD (pooling AFEs are estimates, dated mid-2024 to 2026):

| Operator | AFEs | Lateral ft | TVD ft | AFE D&C $/ft | AFE vs model |
|---|---|---|---|---|---|
{afe_tbl}

- Long laterals: the model gives DC&F ${long_ft[0]:,.0f}/ft at 11,000 ft and ${long_ft[1]:,.0f}/ft at 21,000 ft (Delaware, median TVD), a drop of {1 - long_ft[1] / long_ft[0]:.0%}.
  Devon's 2027 outlook (analyst reading, all-in) is $765 falling to $630 for four-mile wells, a drop of 18 %.
- Midland deep zone: the model's drilling cost for a 12,000 ft Wolfcamp D lateral at 10,200 ft TVD is ${float(wcd_d) / 12_000:,.0f}/ft of lateral.
  Diamondback's 2026 drilling-only budget for Wolfcamp D is $350 to $360/ft. The model is low for deep Midland zones.

## Limits

- All AFEs are Delaware Basin, New Mexico. The Midland rests on four operator $/ft figures and one factor.
- The level is the average of large, efficient operators. A smaller program would run higher.
- U-turns ({(d.well_type == 'uturn').mean():.0%} of sticks; median turn arc {ut.turn_ft.median():,.0f} ft on {ut.completed_lateral_ft.median():,.0f} ft completed) are dashed on the maps.
  The ${UTURN_ADDER_USD / 1e6:.1f} MM adder is a placeholder. Median U-turn D&C $/completed ft by adder:

{ut_tbl}

  The one public increment found is $0.16 MM (DJ Basin).
- {(d.basis_flags != '').mean():.0%} of sticks carry at least one flag (U-turn, or lateral / TVD outside the AFE range (5 % tolerance) {lat_lo:,.0f}-{lat_hi:,.0f} ft and {tvd_lo:,.0f}-{tvd_hi:,.0f} ft).
- Operator figures differ in what they include (D&C, DC&E, undefined "well cost") and in the denominator (lateral vs completed lateral).
- Several AFE reads came from scanned PDFs; rows with a doubtful read are in the input table but out of the fit (`use_d` / `use_c` = 0).

## Operator figures

| Operator | Basin | Period | $/ft | Lateral ft | Scope | Read on | Sets the level |
|---|---|---|---|---|---|---|---|
{pub_tbl}

Sources (URLs) are in `inputs/operator_costs.csv`. AFE rows and OCD case numbers are in `inputs/nm_ocd_afes.csv`;
packets are at `https://ocdimage.emnrd.nm.gov/Imaging/FileStore/santafe/cf/...` under the case number.

## Files

Written beside this report by a run; git-ignored.

- `sticks_capex.csv`: one row per inventory stick.
- `box_capex_first_pass.html`: one page to send. Map of the sticks with a basin switcher, plus the report. Everything on the map is DC&F,
  each source with its own facilities, as total $MM or $ per completed ft, or as a % difference between sources. One scale per unit,
  shared by the sources and both basins. No external library or tiles: it opens anywhere.
"""
    # Steven's numbers and the internal cost rows go to git-ignored files only; the committed report.md carries neither.
    public, full = report.replace("@@STEVEN@@\n", ""), report.replace("@@STEVEN@@", steven_md)
    if cal:
        (a.out / "report_internal.md").write_text(full, encoding="utf-8")
    else:
        if "Steven" in public:
            raise SystemExit("report.md would carry Steven's numbers; nothing written")
        (a.out / "report.md").write_text(public, encoding="utf-8")
        (a.out / "report_steven.md").write_text(full, encoding="utf-8")
    print(json.dumps({k_: v for k_, v in p.items()}, indent=1, default=float))
    print(basin_tbl, afe_tbl, sep="\n")
    share = a.out / "box_capex_first_pass.html"
    share.write_text(_share_page(d, full, built), encoding="utf-8")
    print(f"{share} {share.stat().st_size / 1e6:.1f} MB")
    print(d[["dc_mm", "dc_ft", "dcf_ft"]].describe(percentiles=[.05, .25, .5, .75, .95]).round(1).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
