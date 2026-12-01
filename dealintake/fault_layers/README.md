# Fault layers (deal-intake dossier context)

Mapped fault traces the dossier reads to report, per planned stick and per cohort well, whether the
lateral crosses a trace, runs near one, or is clear. Reported, never selected on (config `faults:`).

| File | Source file (Michael, 2026-12-01) | Features | What it is |
|---|---|---|---|
| `horne2022_bsmt.geojson` | `Horne et al.2022_DB-CBP_BSMT_V4.shp` | 741 | Basement faults, Delaware Basin + Central Basin Platform. Traces are drawn at the Top Ellenburger hanging-wall intersection, not at Wolfcamp depth. |
| `horne2022_snf.geojson` | `Horne_2022_SNF_Traces.shp` | 421 | Shallow normal faults (a dissolution feature in the Delaware). |

Converted from UTM 13N metres (WGS84) to lon/lat, vertices simplified at 2 m, attributes trimmed to
name, strike, dip, dip azimuth, throw, confidence, source, basis, datum / horizon. `throw` is carried
as given: the source file does not state its units.

To add or replace a layer: drop a lon/lat GeoJSON of LineStrings here and list it under `faults.layers`
in `config/thresholds.yaml`.
