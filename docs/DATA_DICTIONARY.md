# oilgas data dictionary

*Generated 2026-12-28 by `scripts/gen_data_dictionary.py` from the live catalog — do not hand-edit. Descriptions are Postgres COMMENTs (`sql/31_comments.sql`); re-run this script after schema changes.*

## Data flow

**Novi Insights (nightly) + Enverus (nightly) + Novi Intelligence (quarterly Snowflake share) -> raw schemas -> `curated` matviews -> apps (anduin / erebor / narvi) and direct read-only users.** Nightly: `scripts.run_daily` loads raw then refreshes the curated matviews in dependency order. Quarterly: the intel reload chain rebuilds the intel-derived matviews (`load_intel_sf` -> `apply_intel_formation_blueox` -> `apply_reconciled_inventory` -> `apply_intel_forecast_accuracy` -> `apply_erebor_locations --after-reload`); it does not drop `curated.erebor_locations`. The `narvi` schema is app-owned and not documented here.

## Conventions that affect interpretation

- `api10` is the universal well key; Novi <-> Enverus join is `LEFT(api14, 10) = api10`.
- Formation grouping always uses `formation_blueox`, never raw free-text `formation`.
- Rates for fitting/aggregation are calendar-day (`rate_calday_*`); `rate_prodday_*` is a per-well diagnostic.
- Novi NPV/IRR columns are a vendor screen, not authoritative economics; economics happens downstream of exports.
- SPE percentiles: P10 = HIGH case, P90 = LOW case.

## Schema `raw_novi`

### `raw_novi.DirectionalSurveys` (table)

~17,046,264 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `Path` | integer |  |
| `Basin` | character varying(36) |  |
| `Subbasin` | character varying(36) |  |
| `MD` | integer |  |
| `Inclination` | double precision |  |
| `Azimuth` | double precision |  |
| `TVD` | integer |  |
| `SubSeaTVD` | integer |  |
| `NS` | integer |  |
| `EW` | integer |  |
| `LocationType` | integer |  |
| `Latitude` | double precision |  |
| `Longitude` | double precision |  |
| `Interpolated` | boolean |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi.ForecastWellMonths` (table)

Novi unified history+forecast time series. IsForecasted=false rows duplicate raw_novi."WellMonths" actuals; IsForecasted=true rows are Novi's algorithmic decline forecast. Curated layer should filter on IsForecasted=TRUE to isolate new information.

~17,335,462 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `Date` | date |  |
| `MonthsOnProduction` | smallint |  |
| `IsForecasted` | boolean |  |
| `Basin` | character varying(36) |  |
| `Subbasin` | character varying(36) |  |
| `OilPerDay` | double precision |  |
| `OilPerMonth` | integer |  |
| `CumulativeOil` | integer |  |
| `GasPerDay` | double precision |  |
| `GasPerMonth` | integer |  |
| `CumulativeGas` | integer |  |
| `WaterPerDay` | double precision |  |
| `WaterPerMonth` | integer |  |
| `CumulativeWater` | integer |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi.WellDetails` (table)

Novi Insights extended per-well attributes (completion intensity, cums, EURs, spacing, peak rates), one row per API10. Nightly full TRUNCATE + COPY from the bulk TSV. Primary source behind curated.wells.

~96,761 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `IsHorizontalWell` | boolean |  |
| `Direction` | character varying(32) |  |
| `WellName` | character varying(64) |  |
| `WellType` | character varying(16) |  |
| `OriginalOperator` | character varying(64) |  |
| `CurrentOperator` | character varying(64) |  |
| `CurrentOperatorEntity` | character varying(64) |  |
| `LeaseID` | character varying |  |
| `Basin` | character varying(36) |  |
| `Subbasin` | character varying(36) |  |
| `State` | character varying(16) |  |
| `StateCode` | integer |  |
| `County` | character varying(32) |  |
| `CountyUnique` | character varying(32) |  |
| `CountyCode` | character varying(5) |  |
| `Field` | character varying(64) |  |
| `Formation` | character varying(64) |  |
| `ReportedFormation` | character varying(64) |  |
| `ReportedFormationRaw` | character varying(1024) |  |
| `GridFormation` | character varying(64) |  |
| `SHLLatitude` | double precision |  |
| `SHLLongitude` | double precision |  |
| `BHLLatitude` | double precision |  |
| `BHLLongitude` | double precision |  |
| `LPLatitude` | double precision |  |
| `LPLongitude` | double precision |  |
| `MPLatitude` | double precision |  |
| `MPLongitude` | double precision |  |
| `HasPLSSData` | boolean |  |
| `Meridian` | character varying(36) |  |
| `Township` | character varying(5) |  |
| `Range` | character varying(5) |  |
| `Section` | integer |  |
| `Quarter` | character varying(10) |  |
| `TXBlock` | character varying(36) |  |
| `TXSurvey` | character varying(36) |  |
| `TXAbstract` | character varying(36) |  |
| `TVD` | integer |  |
| `MD` | integer |  |
| `WellboreLocations` | integer |  |
| `PermitID` | character varying(32) |  |
| `PermitSubmitDate` | date |  |
| `PermitApprovedDate` | date |  |
| `PermitExpirationDate` | date |  |
| `SpudDate` | date |  |
| `DrillingEndDate` | date |  |
| `DrillingCompletionDate` | date |  |
| `FirstCompletionDate` | date |  |
| `FirstProductionDate` | date |  |
| `HasAccurateFirstProductionDate` | boolean |  |
| `FirstProductionDateFromState` | date |  |
| `FirstProductionYear` | integer |  |
| `LastReportedMonth` | date |  |
| `LastReportedMonthsOnProduction` | integer |  |
| `LastWellStatus` | character varying |  |
| `WellStatus` | text |  |
| `WellStatusReportedNormalized` | character varying(64) |  |
| `ReportedWellStatus` | character varying(64) |  |
| `PluggedDate` | date |  |
| `HasProductionSharing` | boolean |  |
| `LateralLength` | integer |  |
| `LateralLengthSource` | character varying |  |
| `FirstCompletionProppantMass` | integer |  |
| `FirstCompletionFluidVolume` | integer |  |
| `FirstCompletionStages` | integer |  |
| `Refrac` | integer |  |
| `FirstCompletionStages_AvgSpacing` | integer |  |
| `FirstCompletionProppantLbsPerGal` | real |  |
| `FirstCompletionProppantLbsPerFt` | integer |  |
| `SoakTimeDays` | integer |  |
| `Altitude` | integer |  |
| `Cum12MOil` | integer |  |
| `Cum12MGas` | integer |  |
| `Cum12MWater` | integer |  |
| `Cum12MBOE` | integer |  |
| `Cum24MOil` | integer |  |
| `Cum24MGas` | integer |  |
| `Cum24MWater` | integer |  |
| `Cum24MBOE` | integer |  |
| `CumLifeOil` | integer |  |
| `CumLifeGas` | integer |  |
| `CumLifeWater` | integer |  |
| `CumLifeBOE` | integer |  |
| `CumLifeGOR` | double precision |  |
| `EUR20YROil` | integer |  |
| `EUR20YRGas` | integer |  |
| `EUR20YRWater` | integer |  |
| `EUR20YRBOE` | integer |  |
| `EUR30YROil` | integer |  |
| `EUR30YRGas` | integer |  |
| `EUR30YRWater` | integer |  |
| `EUR30YRBOE` | integer |  |
| `EUR50YROil` | integer |  |
| `EUR50YRGas` | integer |  |
| `EUR50YRWater` | integer |  |
| `EUR50YRBOE` | integer |  |
| `PeakMonthOil` | integer |  |
| `PeakMonthGas` | integer |  |
| `PeakMonthWater` | integer |  |
| `PeakMonthBOE` | integer |  |
| `PeakMonthOilRate` | integer |  |
| `PeakMonthGasRate` | integer |  |
| `PeakMonthWaterRate` | integer |  |
| `PeakMonthBOERate` | integer |  |
| `SpacingIsChild` | boolean |  |
| `SpacingClosestWellXY` | double precision |  |
| `DirectionalSurveyIsPlanned` | boolean |  |
| `ReportedSlant` | character varying |  |
| `ReportedSlantNormalized` | character varying(36) |  |
| `SlantCalculated` | character varying(32) |  |
| `UpperPerforation` | bigint |  |
| `LowerPerforation` | bigint |  |
| `PerforationInterval` | bigint |  |
| `WellboreLateralLength` | integer |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |
| `IsSyntheticApi` | boolean |  |
| `LastRefracDate` | date |  |
| `LatestOilAPIGravity` | double precision |  |
| `LatestOilAPIGravityTestDate` | date |  |
| `LatestGasSpecificGravity` | double precision |  |
| `LatestGasSpecificGravityTestDate` | date |  |
| `ReportedWellType` | character varying(255) |  |

### `raw_novi.WellMonths` (table)

Novi Insights monthly production actuals, grain (API10, Year, Month). Nightly INCREMENTAL upsert of rows newer than the live max(ModifiedAt) watermark (full snapshot rewrite is too heavy for the instance); deletions caught by on-demand reconcile.

~5,339,988 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `Year` | integer |  |
| `Month` | integer |  |
| `Date` | date |  |
| `Operator` | character varying(64) |  |
| `OperatorEntity` | character varying(64) |  |
| `OilPerDay` | double precision |  |
| `OilPerMonth` | integer |  |
| `CumulativeOil` | integer |  |
| `GasPerDay` | double precision |  |
| `GasPerMonth` | integer |  |
| `CumulativeGas` | integer |  |
| `WaterPerDay` | double precision |  |
| `WaterPerMonth` | integer |  |
| `CumulativeWater` | integer |  |
| `ProducingDays` | integer |  |
| `CumulativeProducingDays` | integer |  |
| `MonthsOnProduction` | integer |  |
| `FlaredGasPerDay` | double precision |  |
| `FlaredGasPerMonth` | integer |  |
| `CumulativeFlaredGas` | integer |  |
| `Basin` | character varying(36) |  |
| `Subbasin` | character varying(36) |  |
| `IsOilFromProductionSharing` | boolean |  |
| `IsGasFromProductionSharing` | boolean |  |
| `IsGasFlaredFromProductionSharing` | boolean |  |
| `IsWaterFromProductionSharing` | boolean |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi.WellSpacing` (table)

Novi Insights per-well spacing metrics (closest-well distance ft, wells in radius, avg of closest two), one row per API10. Nightly full TRUNCATE + COPY from the bulk TSV.

~65,409 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `Basin` | character varying(36) |  |
| `ClosestWellXY` | double precision |  |
| `WellsInRadius` | integer |  |
| `ClosestTwoAvgXY` | double precision |  |
| `WellsInRadiusAvgXY` | double precision |  |
| `IsChild` | boolean |  |
| `ParentCount` | integer |  |
| `ParentDaysOnline` | double precision |  |
| `LateralCloserXY` | double precision |  |
| `StaggerCloserTangent` | double precision |  |
| `StackCloserZ` | bigint |  |
| `BoundednessScore` | bigint |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi.Wells` (table)

Novi Insights well header mirror, one row per wellbore keyed API10 (some synthetic Novi APIs). Nightly full TRUNCATE + COPY from the bulk TSV (etl/novi/load.py; sync forces no_diffs=True). Column names are quoted PascalCase as shipped.

~96,761 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `API10` | character varying(32) |  |
| `IsHorizontalWell` | boolean |  |
| `WellName` | character varying(64) |  |
| `WellType` | character varying(16) |  |
| `OriginalOperator` | character varying(64) |  |
| `CurrentOperator` | character varying(64) |  |
| `CurrentOperatorEntity` | character varying(64) |  |
| `LeaseID` | character varying |  |
| `Basin` | character varying(36) |  |
| `Subbasin` | character varying(36) |  |
| `State` | character varying(16) |  |
| `StateCode` | integer |  |
| `County` | character varying(32) |  |
| `CountyUnique` | character varying(32) |  |
| `CountyCode` | character varying(5) |  |
| `Field` | character varying(64) |  |
| `Formation` | character varying(64) |  |
| `ReportedFormation` | character varying(64) |  |
| `ReportedFormationRaw` | character varying(1024) |  |
| `GridFormation` | character varying(64) |  |
| `SHLLatitude` | double precision |  |
| `SHLLongitude` | double precision |  |
| `BHLLatitude` | double precision |  |
| `BHLLongitude` | double precision |  |
| `HasPLSSData` | boolean |  |
| `Meridian` | character varying(36) |  |
| `Township` | character varying(5) |  |
| `Range` | character varying(5) |  |
| `Section` | integer |  |
| `Quarter` | character varying(10) |  |
| `TXBlock` | character varying(36) |  |
| `TXSurvey` | character varying(36) |  |
| `TXAbstract` | character varying(36) |  |
| `TVD` | integer |  |
| `MD` | integer |  |
| `WellboreLocations` | integer |  |
| `SpudDate` | date |  |
| `DrillingEndDate` | date |  |
| `DrillingCompletionDate` | date |  |
| `FirstCompletionDate` | date |  |
| `FirstProductionDate` | date |  |
| `HasAccurateFirstProductionDate` | boolean |  |
| `LastReportedMonth` | date |  |
| `PluggedDate` | date |  |
| `HasProductionSharing` | boolean |  |
| `LateralLength` | integer |  |
| `LateralLengthSource` | character varying |  |
| `FirstCompletionProppantMass` | integer |  |
| `FirstCompletionFluidVolume` | integer |  |
| `FirstCompletionStages` | integer |  |
| `Refrac` | integer |  |
| `Altitude` | integer |  |
| `LastWellStatus` | character varying |  |
| `WellStatus` | text |  |
| `WellStatusReportedNormalized` | character varying(64) |  |
| `ReportedWellStatus` | character varying(64) |  |
| `DirectionalSurveyIsPlanned` | boolean |  |
| `ReportedSlant` | character varying |  |
| `ReportedSlantNormalized` | character varying(36) |  |
| `SlantCalculated` | character varying(32) |  |
| `PermitID` | character varying(32) |  |
| `PermitSubmitDate` | date |  |
| `PermitApprovedDate` | date |  |
| `PermitExpirationDate` | date |  |
| `UpperPerforation` | bigint |  |
| `LowerPerforation` | bigint |  |
| `PerforationInterval` | bigint |  |
| `WellboreLateralLength` | integer |  |
| `IsSyntheticApi` | boolean |  |
| `CreatedAt` | timestamp without time zone |  |
| `ModifiedAt` | timestamp without time zone |  |
| `DeletedAt` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |
| `LastRefracDate` | date |  |
| `ReportedWellType` | character varying(255) |  |

## Schema `raw_enverus`

### `raw_enverus.wells` (table)

Enverus DirectAccess v3 wells dataset mirror; one row per completion event, upsert key (wellid, completionid). Nightly incremental pull (updateddate cursor from meta.etl_log; etl/enverus/pull.py). Intake lowercases Enverus PascalCase keys and converts literal "NULL" strings to SQL NULL.

~638,089 rows | nightly (scripts.run_daily raw load)

| column | type | description |
|---|---|---|
| `api_uwi` | text |  |
| `api_uwi_12` | text |  |
| `api_uwi_12_unformatted` | text |  |
| `api_uwi_14` | text |  |
| `api_uwi_14_unformatted` | text |  |
| `api_uwi_unformatted` | text |  |
| `abstract` | text |  |
| `acidvolume_bbl` | real |  |
| `alternativewellname` | text |  |
| `averagestagespacing_ft` | real |  |
| `avgbreakdownpressure_psi` | integer |  |
| `avgclusterspacingperstage_ft` | integer |  |
| `avgclusterspacing_ft` | integer |  |
| `avgfluidpercluster_bbl` | integer |  |
| `avgfluidpershot_bbl` | integer |  |
| `avgfluidperstage_bbl` | integer |  |
| `avgfracgradient_psiperft` | double precision |  |
| `avgisip_psi` | integer |  |
| `avgmilltime_min` | integer |  |
| `avgportsleeveopeningpressure_psi` | integer |  |
| `avgproppantpercluster_lbs` | integer |  |
| `avgproppantpershot_lbs` | integer |  |
| `avgproppantperstage_lbs` | integer |  |
| `avgshotspercluster` | integer |  |
| `avgshotsperft` | integer |  |
| `avgtreatmentpressure_psi` | integer |  |
| `avgtreatmentrate_bblpermin` | double precision |  |
| `biocide_lbs` | real |  |
| `block` | text |  |
| `bottomholeage` | text |  |
| `bottomholeformationname` | text |  |
| `bottomholelithology` | text |  |
| `bottom_hole_temp_degf` | double precision |  |
| `breaker_lbs` | real |  |
| `buffer_lbs` | real |  |
| `casingpressure_psi` | real |  |
| `chokesize_64in` | integer |  |
| `claycontrol_lbs` | real |  |
| `clustersper1000ft` | integer |  |
| `clustersperstage` | integer |  |
| `completiondate` | timestamp without time zone |  |
| `completiondesign` | text |  |
| `completionid` | bigint |  |
| `completionnumber` | integer |  |
| `completiontime_days` | integer |  |
| `contract` | text |  |
| `coordinatequality` | text |  |
| `coordinatesource` | text |  |
| `country` | text |  |
| `county` | text |  |
| `crosslinker_lbs` | real |  |
| `cumgas_mcf` | real |  |
| `cumgas_mcfper1000ft` | real |  |
| `cumoil_bbl` | real |  |
| `cumoil_bblper1000ft` | real |  |
| `cumprod_boe` | real |  |
| `cumprod_boeper1000ft` | real |  |
| `cumprod_mcfe` | real |  |
| `cumprod_mcfeper1000ft` | real |  |
| `cumwater_bbl` | real |  |
| `cumulativesor` | real |  |
| `deleteddate` | timestamp without time zone |  |
| `developmentflag` | integer |  |
| `discovermagnitudecomments` | text |  |
| `discoverytype` | text |  |
| `district` | text |  |
| `diverter_lbs` | real |  |
| `drillingenddate` | timestamp without time zone |  |
| `drillingtddate` | timestamp without time zone |  |
| `drillingtddatequalifier` | text |  |
| `envbasin` | text |  |
| `envcompinserteddate` | timestamp without time zone |  |
| `envelevationglsource` | text |  |
| `envelevationgl_ft` | double precision |  |
| `envelevationkbsource` | text |  |
| `envelevationkb_ft` | double precision |  |
| `envfluidtype` | text |  |
| `envfracjobtype` | text |  |
| `envinterval` | text |  |
| `envintervalsource` | text |  |
| `envoperator` | text |  |
| `envpeergroup` | text |  |
| `envplay` | text |  |
| `envprodwelltype` | text |  |
| `envproducingmethod` | text |  |
| `envproppantbrand` | text |  |
| `envproppanttype` | text |  |
| `envregion` | text |  |
| `envstockexchange` | text |  |
| `envsubplay` | text |  |
| `envticker` | text |  |
| `envwellgrouping` | text |  |
| `envwellserviceprovider` | text |  |
| `envwellstatus` | text |  |
| `envwelltype` | text |  |
| `envwellboretype` | text |  |
| `elevationgl_ft` | double precision |  |
| `elevationkb_ft` | double precision |  |
| `enddatequalifier` | text |  |
| `energizer_lbs` | real |  |
| `environment` | text |  |
| `explorationflag` | integer |  |
| `field` | text |  |
| `first12monthflaredgas_mcf` | real |  |
| `first12monthgas_mcf` | real |  |
| `first12monthgas_mcfper1000ft` | real |  |
| `first12monthoil_bbl` | real |  |
| `first12monthoil_bblper1000ft` | real |  |
| `first12monthprod_boe` | real |  |
| `first12monthprod_boeper1000ft` | real |  |
| `first12monthprod_mcfe` | real |  |
| `first12monthprod_mcfeper1000ft` | real |  |
| `first12monthwater_bbl` | real |  |
| `first36monthgas_mcf` | double precision |  |
| `first36monthgas_mcfper1000ft` | double precision |  |
| `first36monthoil_bbl` | double precision |  |
| `first36monthoil_bblper1000ft` | double precision |  |
| `first36monthprod_boe` | double precision |  |
| `first36monthprod_boeper1000ft` | double precision |  |
| `first36monthprod_mcfe` | double precision |  |
| `first36monthprod_mcfeper1000ft` | double precision |  |
| `first36monthwaterproductionbblper1000ft` | double precision |  |
| `first36monthwater_bbl` | double precision |  |
| `first3monthflaredgas_mcf` | real |  |
| `first3monthgas_mcf` | real |  |
| `first3monthgas_mcfper1000ft` | real |  |
| `first3monthoil_bbl` | real |  |
| `first3monthoil_bblper1000ft` | real |  |
| `first3monthprod_boe` | real |  |
| `first3monthprod_boeper1000ft` | real |  |
| `first3monthprod_mcfe` | real |  |
| `first3monthprod_mcfeper1000ft` | real |  |
| `first3monthwater_bbl` | real |  |
| `first6monthflaredgas_mcf` | real |  |
| `first6monthgas_mcf` | real |  |
| `first6monthgas_mcfper1000ft` | real |  |
| `first6monthoil_bbl` | real |  |
| `first6monthoil_bblper1000ft` | real |  |
| `first6monthprod_boe` | real |  |
| `first6monthprod_boeper1000ft` | real |  |
| `first6monthprod_mcfe` | real |  |
| `first6monthprod_mcfeper1000ft` | real |  |
| `first6monthwater_bbl` | real |  |
| `first9monthflaredgas_mcf` | real |  |
| `first9monthgas_mcf` | real |  |
| `first9monthgas_mcfper1000ft` | real |  |
| `first9monthoil_bbl` | real |  |
| `first9monthoil_bblper1000ft` | real |  |
| `first9monthprod_boe` | real |  |
| `first9monthprod_boeper1000ft` | real |  |
| `first9monthprod_mcfe` | real |  |
| `first9monthprod_mcfeper1000ft` | real |  |
| `first9monthwater_bbl` | real |  |
| `firstday` | timestamp without time zone |  |
| `firstproddate` | timestamp without time zone |  |
| `firstprodmonth` | text |  |
| `firstprodquarter` | text |  |
| `firstprodyear` | text |  |
| `flaredgasratio` | real |  |
| `flowingtubingpressure_psi` | real |  |
| `fluidintensity_bblperft` | real |  |
| `formation` | text |  |
| `fracrigonsitedate` | timestamp without time zone |  |
| `fracrigreleasedate` | timestamp without time zone |  |
| `fracstages` | integer |  |
| `frictionreducer_lbs` | real |  |
| `gor_scfperbbl` | real |  |
| `gasgravity_sg` | double precision |  |
| `gastestrate_mcfperday` | real |  |
| `gastestrate_mcfperdayper1000ft` | real |  |
| `gellingagent_lbs` | real |  |
| `generalcomments` | text |  |
| `geombhl_point` | text |  |
| `geomshl_point` | text |  |
| `governmentwellid` | text |  |
| `initialoperator` | text |  |
| `ironcontrol_lbs` | real |  |
| `last12monthgasproduction_mcf` | real |  |
| `last12monthoilproduction_bbl` | real |  |
| `last12monthproduction_boe` | real |  |
| `last12monthwaterproduction_bbl` | real |  |
| `last3monthisor` | real |  |
| `lastmonthflaredgas_mcf` | real |  |
| `lastmonthgasproduction_mcf` | double precision |  |
| `lastmonthliquidsproduction_bbl` | double precision |  |
| `lastmonthwaterproduction_bbl` | double precision |  |
| `lastproducingmonth` | timestamp without time zone |  |
| `laterallength_ft` | real |  |
| `lateralline` | text |  |
| `latitude` | double precision |  |
| `latitude_bh` | double precision |  |
| `lease` | text |  |
| `leasename` | text |  |
| `longitude` | double precision |  |
| `longitude_bh` | double precision |  |
| `lowerperf_ft` | integer |  |
| `md_ft` | double precision |  |
| `monthstopeakproduction` | bigint |  |
| `numberofstrings` | integer |  |
| `objectiveage` | text |  |
| `objectivelithology` | text |  |
| `offconfidentialdate` | timestamp without time zone |  |
| `oilgravity_api` | double precision |  |
| `oilprodpriortest_bbl` | double precision |  |
| `oiltestmethodname` | text |  |
| `oiltestrate_bblperday` | real |  |
| `oiltestrate_bblperdayper1000ft` | real |  |
| `onconfidential` | text |  |
| `onoffshore` | text |  |
| `peakflaredgas_mcf` | real |  |
| `peakgas_mcf` | real |  |
| `peakgas_mcfper1000ft` | real |  |
| `peakoil_bbl` | real |  |
| `peakoil_bblper1000ft` | real |  |
| `peakprod_boe` | real |  |
| `peakprod_boeper1000ft` | real |  |
| `peakprod_mcfe` | real |  |
| `peakprod_mcfeper1000ft` | real |  |
| `peakproductiondate` | timestamp without time zone |  |
| `peakwater_bbl` | real |  |
| `perfinterval_ft` | integer |  |
| `permitapproveddate` | timestamp without time zone |  |
| `permitsubmitteddate` | timestamp without time zone |  |
| `permittospud_days` | bigint |  |
| `platform` | text |  |
| `plugdate` | timestamp without time zone |  |
| `plugbackmeasureddepth_ft` | integer |  |
| `plugbacktrueverticaldepth_ft` | integer |  |
| `proppantintensity_lbsperft` | real |  |
| `proppantloading_lbspergal` | real |  |
| `proppant_lbs` | double precision |  |
| `range` | text |  |
| `rawoperator` | text |  |
| `rawvintage` | integer |  |
| `resourcemagnitude` | text |  |
| `resourcemagnitudereviewdate` | timestamp without time zone |  |
| `resourcesourcequalifier` | text |  |
| `resourcevolumegasbcf` | text |  |
| `resourcevolumeliquidsmmb` | text |  |
| `rigreleasedate` | timestamp without time zone |  |
| `scaleinhibitor_lbs` | real |  |
| `section` | text |  |
| `section_township_range` | text |  |
| `shotsper1000ft` | integer |  |
| `shotsperstage` | integer |  |
| `shutinpressure_psi` | real |  |
| `soaktime_days` | bigint |  |
| `spuddate` | timestamp without time zone |  |
| `spuddatequalifier` | text |  |
| `spuddatesource` | text |  |
| `spudtocompletion_days` | bigint |  |
| `spudtorigrelease_days` | bigint |  |
| `spudtosales_days` | bigint |  |
| `statefilenumber` | text |  |
| `stateprovince` | text |  |
| `statewelltype` | text |  |
| `stimulatedstages` | integer |  |
| `surfacelatlongsource` | text |  |
| `surfactant_lbs` | real |  |
| `tvd_ft` | double precision |  |
| `testcomments` | text |  |
| `testdate` | timestamp without time zone |  |
| `testrate_boeperday` | real |  |
| `testrate_boeperdayper1000ft` | real |  |
| `testrate_mcfeperday` | real |  |
| `testrate_mcfeperdayper1000ft` | real |  |
| `testwhliquids_pct` | real |  |
| `totalclusters` | integer |  |
| `totalfluidpumped_bbl` | double precision |  |
| `totalproducingmonths` | bigint |  |
| `totalshots` | integer |  |
| `totalwaterpumped_gal` | real |  |
| `township` | text |  |
| `trajectory` | text |  |
| `unconventionalflag` | integer |  |
| `unconventionaltype` | text |  |
| `unit_name` | text |  |
| `updateddate` | timestamp without time zone |  |
| `upperperf_ft` | integer |  |
| `vintage` | text |  |
| `whliquids_pct` | real |  |
| `waterdepth` | double precision |  |
| `waterintensity_galperft` | real |  |
| `watersaturation_pct` | double precision |  |
| `watertestrate_bblperday` | real |  |
| `watertestrate_bblperdayper1000ft` | real |  |
| `wellid` | bigint |  |
| `wellname` | text |  |
| `wellnumber` | text |  |
| `wellpaddirection` | text |  |
| `wellpadid` | text |  |
| `wellsymbols` | text |  |
| `wellboreid` | bigint |  |
| `ingested_at` | timestamp with time zone |  |
| `envcompanytype` | text |  |
| `enveffectivelaterallength` | real |  |
| `enveffectivelaterallengthsource` | text |  |
| `envwellborestatus` | text |  |
| `firstinjdate` | timestamp without time zone |  |
| `injectorwellclass` | text |  |
| `lastinjdate` | timestamp without time zone |  |
| `numberofwellbores` | integer |  |
| `survey` | text |  |

## Schema `raw_intel`

### `raw_intel.arps_forecast` (table)

Snowflake share ARPS_FORECAST: segmented Arps decline parameters (b, NOMINAL per-year Di, secant/tangent effective declines, segment rates/days), planned wells only as of 2025Q3. Key (well_ref [PW-{id}], stream, segment_number, report_name).

~4,092,650 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_ref` | text |  |
| `inventory_class` | text |  |
| `stream` | text |  |
| `segment_number` | integer |  |
| `kind` | text |  |
| `segment_curve_type` | text |  |
| `b_factor` | double precision |  |
| `nominal_decline_rate` | double precision |  |
| `effective_decline_rate_secant` | double precision |  |
| `effective_decline_rate_tangent` | double precision |  |
| `segment_start_rate` | double precision |  |
| `segment_end_rate` | double precision |  |
| `terminal_transition_day` | integer |  |
| `day_start` | integer |  |
| `day_stop` | integer |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `created_at` | timestamp without time zone |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.basin` (table)

Snowflake share BASIN dimension (Permian -> Delaware/Midland subbasins), keyed basin_id. Tiny global dim; full-replace on the quarterly intel load.

~28 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `basin_id` | bigint |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.econ_price_assumption` (table)

Flat price decks behind the Novi economics (WTI/HH/NGL prices + differentials), key (price_deck_id [content hash, repeats across reports], report_name). Quarterly slice reload.

~4 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `price_deck_id` | text |  |
| `name` | text |  |
| `detail` | text |  |
| `effective_date` | date |  |
| `currency` | text |  |
| `oil_price` | double precision |  |
| `gas_price` | double precision |  |
| `ngl_price` | double precision |  |
| `oil_price_differential` | double precision |  |
| `gas_price_differential` | double precision |  |
| `oil_price_node` | text |  |
| `gas_price_node` | text |  |
| `oil_price_units` | text |  |
| `gas_price_units` | text |  |
| `ngl_price_units` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.operator` (table)

Snowflake share OPERATOR dimension (reported + normalized names, contact fields), keyed operator_id. Global dim; full-replace on the quarterly intel load.

~41,734 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `operator_id` | bigint |  |
| `reporting_state` | text |  |
| `external_operator_id` | text |  |
| `name_reported` | text |  |
| `name_normalized` | text |  |
| `address` | text |  |
| `address2` | text |  |
| `zip` | text |  |
| `city` | text |  |
| `state` | text |  |
| `country` | text |  |
| `phone` | text |  |
| `emergency_phone` | text |  |
| `email` | text |  |
| `website` | text |  |
| `comments` | text |  |
| `source_id` | bigint |  |
| `verified` | boolean |  |
| `created_at` | timestamp with time zone |  |
| `updated_at` | timestamp with time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.pad` (table)

Snowflake share PAD dimension, key (pad_id, report_name). latitude/longitude unpopulated as of 2025Q3. Loader adds basin_slug/report_version; quarterly slice reload.

~14,002 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `pad_id` | bigint |  |
| `name` | text |  |
| `latitude` | double precision |  |
| `longitude` | double precision |  |
| `crs` | text |  |
| `operator_name` | text |  |
| `surface_location_id` | bigint |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.planned_well` (table)

Snowflake share PLANNED_WELL entity: undrilled locations, inventory_class BASE_CASE (PUD) or EMERGING (RES), key (planned_well_id, report_name). name = the legacy sticks unique_id for BASE_CASE. planned_til_date entirely NULL as of 2025Q3. Quarterly slice reload.

~456,017 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `planned_well_id` | bigint |  |
| `name` | text |  |
| `operator_id` | bigint |  |
| `basin_id` | bigint |  |
| `county` | text |  |
| `pad_id` | bigint |  |
| `drilling_template_id` | text |  |
| `completion_template_id` | text |  |
| `target_formation` | text |  |
| `lateral_length` | double precision |  |
| `azimuth_deg` | double precision |  |
| `status` | text |  |
| `inventory_class` | text |  |
| `planned_spud_date` | date |  |
| `planned_til_date` | date |  |
| `materialized_well_id` | bigint |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.production_forecast` (table)

Snowflake share PRODUCTION_FORECAST: monthly P50 stream forecast for planned wells, 30-day forecast_day steps, ~73M rows (no ingested_at by design). Loaded via the separate --forecast gate after the legacy 7.7 GB table is dropped (disk headroom). Condensate columns all-NULL for Permian.

~96,002,688 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `production_forecast_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `period_granularity` | text |  |
| `forecast_day` | integer |  |
| `year` | integer |  |
| `month` | integer |  |
| `scenario` | text |  |
| `oil_per_day` | double precision |  |
| `cumulative_oil` | double precision |  |
| `gas_per_day` | double precision |  |
| `cumulative_gas` | double precision |  |
| `ngl_per_day` | double precision |  |
| `cumulative_ngl` | double precision |  |
| `water_per_day` | double precision |  |
| `cumulative_water` | double precision |  |
| `condensate_per_day` | double precision |  |
| `cumulative_condensate` | double precision |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |

### `raw_intel.source` (table)

Snowflake share SOURCE dimension: one row per source file/collection. collection (basin_research__<Basin>__<yyyyQq>) feeds the nightly new-report detection (etl/intel_sf/detect.py -> meta.intel_report_watermark). Global dim: full-replace load.

~56 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `source_id` | bigint |  |
| `system` | text |  |
| `collection` | text |  |
| `source_file` | text |  |
| `source_path` | text |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.stick_id_map` (table)

Append-only well_ref -> stable positive stick_id registry; survives DDL re-runs and quarterly reloads. Do NOT drop or truncate: downstream matviews and erebor selections key on stick_id.

~528,356 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_ref` | text |  |
| `stick_id` | bigint |  |
| `first_seen` | timestamp with time zone |  |

### `raw_intel.surface_location` (table)

Snowflake share SURFACE_LOCATION: surface-hole lat/lon + legal description (block/township, section, TX survey/abstract) per well or planned well. Key (surface_location_id, report_name). Quarterly slice reload.

~569,622 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `surface_location_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `latitude` | double precision |  |
| `longitude` | double precision |  |
| `crs` | text |  |
| `legal_description` | text |  |
| `block_township` | text |  |
| `section` | text |  |
| `tx_survey` | text |  |
| `abstract_lot` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well` (table)

Snowflake share WELL entity: existing (PDP) wells, key (well_id, report_name). uwi_api is a 10-digit API on every row -- the api10 crosswalk to curated.wells. Quarterly slice reload.

~113,633 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_id` | bigint |  |
| `well_name` | text |  |
| `uwi_api` | text |  |
| `operator_id` | bigint |  |
| `lease_name` | text |  |
| `basin_id` | bigint |  |
| `county` | text |  |
| `well_type` | text |  |
| `state` | text |  |
| `field_name` | text |  |
| `offshore_region` | text |  |
| `country` | text |  |
| `status_reported` | text |  |
| `status_reported_normalized` | text |  |
| `status` | text |  |
| `first_production_date` | date |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well_completion` (table)

Snowflake share WELL_COMPLETION: completion design -- proppant_loading lb/ft, fluid_loading gal/ft, masses/volumes. Planned wells only as of 2025Q3 (zero PDP rows; gap raised with Novi). Key (well_completion_id, report_name).

~456,017 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_completion_id` | bigint |  |
| `well_id` | bigint |  |
| `wellbore_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `completion_sequence` | integer |  |
| `completion_state` | text |  |
| `completion_start_date` | date |  |
| `completion_end_date` | date |  |
| `proppant_mass` | double precision |  |
| `fluid_volume` | double precision |  |
| `proppant_loading` | double precision |  |
| `fluid_loading` | double precision |  |
| `lateral_length_ft` | double precision |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well_cost_summary` (table)

Snowflake share WELL_COST_SUMMARY: Novi D&C and DCET cost totals (USD) and per-lateral-ft normalizations (USD/ft). Vendor screen inputs. Key (well_cost_summary_id, report_name).

~569,650 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_cost_summary_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `currency` | text |  |
| `total_dc_cost` | numeric(28,7) |  |
| `total_dcet_cost` | numeric(28,7) |  |
| `normalized_dc_cost_per_ft` | numeric(28,7) |  |
| `normalized_dcet_cost_per_ft` | numeric(28,7) |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well_economics_summary` (table)

Snowflake share WELL_ECONOMICS_SUMMARY: Novi NPV/PV (5-25%), IRR, paybacks, breakevens, 30-yr EURs + IPs per well. irr unit is inconsistent by slice (fraction vs fraction/100; raised with Novi) -- normalized downstream in curated.intel_locations. Vendor screen, not authoritative economics. Key (well_economics_summary_id, report_name).

~569,373 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_economics_summary_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `npv5` | numeric(28,7) |  |
| `npv10` | numeric(28,7) |  |
| `npv15` | numeric(28,7) |  |
| `npv20` | numeric(28,7) |  |
| `npv25` | numeric(28,7) |  |
| `pv5` | numeric(28,7) |  |
| `pv10` | numeric(28,7) |  |
| `pv15` | numeric(28,7) |  |
| `pv20` | numeric(28,7) |  |
| `pv25` | numeric(28,7) |  |
| `npv` | numeric(28,7) |  |
| `irr` | double precision |  |
| `pvi` | double precision |  |
| `payback_months` | integer |  |
| `double_payback_months` | integer |  |
| `breakeven_1yr` | double precision |  |
| `breakeven_2yr` | double precision |  |
| `breakeven_3yr` | double precision |  |
| `npv5_breakeven` | double precision |  |
| `npv10_breakeven` | double precision |  |
| `npv15_breakeven` | double precision |  |
| `npv20_breakeven` | double precision |  |
| `npv25_breakeven` | double precision |  |
| `lifetime_months` | integer |  |
| `eur_oil_30yr` | double precision |  |
| `eur_gas_30yr` | double precision |  |
| `eur_ngl_30yr` | double precision |  |
| `eur_dry_gas_30yr` | double precision |  |
| `eur_water_30yr` | double precision |  |
| `ip_oil` | double precision |  |
| `ip_ngl` | double precision |  |
| `ip_gas` | double precision |  |
| `ip_dry_gas` | double precision |  |
| `ip_water` | double precision |  |
| `ngl_yield` | double precision |  |
| `ngl_shrink` | double precision |  |
| `stream` | text |  |
| `currency` | text |  |
| `price_deck_id` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well_master` (table)

Snowflake share WELL_MASTER: the spine uniting PDP + BASE_CASE + EMERGING, grain (well_ref, report_name, inventory_class); well_ref = uwi_api (PDP) or PW-{id} (planned). geometry_wkt landed as text; geom populated post-COPY. Feeds curated.intel_locations. Quarterly slice reload.

~566,007 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_ref` | text |  |
| `inventory_class` | text |  |
| `uwi_api` | text |  |
| `name` | text |  |
| `wellbore_type` | text |  |
| `status` | text |  |
| `spud_date` | date |  |
| `td_date` | date |  |
| `pa_date` | date |  |
| `first_production_date` | date |  |
| `planned_til_date` | date |  |
| `lateral_length` | double precision |  |
| `azimuth_deg` | double precision |  |
| `tvd_td` | double precision |  |
| `md_td` | double precision |  |
| `formation` | text |  |
| `latitude` | double precision |  |
| `longitude` | double precision |  |
| `midpoint_latitude` | double precision |  |
| `midpoint_longitude` | double precision |  |
| `bottom_hole_latitude` | double precision |  |
| `bottom_hole_longitude` | double precision |  |
| `geometry_wkt` | text |  |
| `operator_name` | text |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `county` | text |  |
| `pad_name` | text |  |
| `report_name` | text |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |
| `geom` | geometry(Geometry,4326) |  |

### `raw_intel.well_ml_score` (table)

Snowflake share WELL_ML_SCORE: Novi ML spacing / prior-depletion / completion scores + tiers (Tier-1..Tier-4) per well x stream. Scores are sensitivity values, NOT footage. Replaces raw_novi_intel.pud_attrs; covers PDP too. Key (well_ml_score_id, report_name).

~408,912 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_ml_score_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `external_id` | text |  |
| `external_id_system` | text |  |
| `well_class` | text |  |
| `stream` | text |  |
| `operator_id` | bigint |  |
| `operator_name` | text |  |
| `formation` | text |  |
| `spacing_score` | double precision |  |
| `spacing_tier` | text |  |
| `prior_depletion_score` | double precision |  |
| `prior_depletion_tier` | text |  |
| `completion_score` | double precision |  |
| `completion_tier` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.well_rock_quality` (table)

Snowflake share WELL_ROCK_QUALITY: Novi ML rock-quality score + tier per well x stream. Key (well_rock_quality_id, report_name). Quarterly slice reload.

~412,984 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `well_rock_quality_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `trajectory_id` | bigint |  |
| `external_id` | text |  |
| `external_id_system` | text |  |
| `well_class` | text |  |
| `stream` | text |  |
| `operator_id` | bigint |  |
| `operator_name` | text |  |
| `formation` | text |  |
| `rock_quality_score` | double precision |  |
| `rock_quality_tier` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.wellbore` (table)

Snowflake share WELLBORE entity: depths (tvd_td/md_td ft), lateral length ft, heel/mid/BH lat-lon, formation fields; exactly one of well_id / planned_well_id set. Key (wellbore_id, report_name). Quarterly slice reload.

~569,650 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `wellbore_id` | bigint |  |
| `well_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `wellbore_name` | text |  |
| `wellbore_type` | text |  |
| `tvd_td` | double precision |  |
| `md_td` | double precision |  |
| `lateral_length` | double precision |  |
| `azimuth_deg` | double precision |  |
| `midpoint_latitude` | double precision |  |
| `midpoint_longitude` | double precision |  |
| `bottom_hole_latitude` | double precision |  |
| `bottom_hole_longitude` | double precision |  |
| `heelpoint_latitude` | double precision |  |
| `heelpoint_longitude` | double precision |  |
| `formation_reported` | text |  |
| `formation_reported_normalized` | text |  |
| `formation` | text |  |
| `formation_calculated` | text |  |
| `sequence_number` | integer |  |
| `status` | text |  |
| `spud_date` | date |  |
| `td_date` | date |  |
| `pa_date` | date |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_intel.wellbore_trajectory` (table)

Snowflake share lateral trajectories: geometry_wkt (LINESTRING, EPSG:4326) landed as text, geom populated post-COPY per slice (share GEO columns are not mirrored). Key (trajectory_id, report_name). Quarterly slice reload.

~570,712 rows | quarterly (scripts.load_intel_sf, Novi Snowflake share)

| column | type | description |
|---|---|---|
| `trajectory_id` | bigint |  |
| `wellbore_id` | bigint |  |
| `planned_well_id` | bigint |  |
| `geometry_wkt` | text |  |
| `crs` | text |  |
| `source_id` | bigint |  |
| `created_at` | timestamp without time zone |  |
| `updated_at` | timestamp without time zone |  |
| `basin` | text |  |
| `subbasin` | text |  |
| `report_name` | text |  |
| `basin_slug` | text |  |
| `report_version` | text |  |
| `ingested_at` | timestamp with time zone |  |
| `geom` | geometry(Geometry,4326) |  |

## Schema `raw_novi_intel`

### `raw_novi_intel.basin_outline` (table)

Novi-supplied basin outline polygons from the file drop, tagged (basin, report_version). STILL IN USE as a map overlay: the Snowflake share has no equivalent geometry.

~2 rows | per Novi shapefile drop (pads 2026Q3, land grid/outline frozen at 3Q25; share has no geometry)

| column | type | description |
|---|---|---|
| `outline_id` | bigint |  |
| `basin` | text |  |
| `report_version` | text |  |
| `attrs` | jsonb |  |
| `geom` | geometry(Geometry,4326) |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi_intel.land_grid` (table)

Novi-supplied land grid polygons (raw DBF attributes in JSONB) from the file drop, tagged (basin, report_version). STILL IN USE as a map overlay: the Snowflake share has no equivalent geometry.

~42,668 rows | per Novi shapefile drop (pads 2026Q3, land grid/outline frozen at 3Q25; share has no geometry)

| column | type | description |
|---|---|---|
| `grid_id` | bigint |  |
| `basin` | text |  |
| `report_version` | text |  |
| `attrs` | jsonb |  |
| `geom` | geometry(Geometry,4326) |  |
| `ingested_at` | timestamp with time zone |  |

### `raw_novi_intel.pads` (table)

Novi DSU pad polygons from the quarterly shapefile drop, tagged (basin, report_version), as shipped. 3Q25 rows = the legacy drop; 2026Q3 rows = the official 2026Q3 drop (Mid-Cycle pad summary; Strip has identical polygons), ALL polygons including WellCnt = 0 (no Novi-economic well; not an empty DSU). The DSU geometry of record (planned BOX-location infill); curated.intel_pad_geom (sql/67) takes the polygon for each pad whose report_version matches curated.intel_locations. The Snowflake share ships no pad geometry. NPV columns are Novi's pad rollup — not read by apps.

~25,625 rows | per Novi shapefile drop (pads 2026Q3, land grid/outline frozen at 3Q25; share has no geometry)

| column | type | description |
|---|---|---|
| `pad_id` | bigint |  |
| `basin` | text |  |
| `report_version` | text |  |
| `pad_name` | text |  |
| `npv5` | double precision |  |
| `npv10` | double precision |  |
| `npv15` | double precision |  |
| `npv20` | double precision |  |
| `npv25` | double precision |  |
| `geom` | geometry(Geometry,4326) |  |
| `ingested_at` | timestamp with time zone |  |
| `operator` | text | Most common operator among the pad's wells, per Novi (2026Q3+; often blank). |
| `npv0` | double precision | Novi NPV0 pad sum over wells with NPV25 >= 0 (2026Q3 Delaware only). |
| `ll_sum_ft` | double precision | Summed lateral feet of the pad's wells with Novi NPV25 >= 0 (2026Q3+ Pad Summary filter). |
| `well_cnt` | integer | Count of the pad's wells with Novi NPV25 >= 0 (2026Q3+ Pad Summary filter). 0 = no Novi-economic well, NOT an empty DSU; the polygon is kept either way. |

## Schema `ref`

### `ref.formation_crosswalk` (table)

Maps raw upstream formation strings (Novi formation names or Enverus ENVInterval strings) to Blue Ox canonical nomenclature codes, per basin. Seeded from seeds/formation_crosswalk.csv. Joined by curated.wells on (basin, raw_value) to populate formation_blueox.

~196 rows | static reference

| column | type | description |
|---|---|---|
| `basin` | text |  |
| `source` | text |  |
| `raw_value` | text |  |
| `canonical_code` | text |  |
| `notes` | text |  |

### `ref.formation_tag_class` (table)

Every decided change class of the tag rule (Step 1 card rounds, Step 3 class A): (step, basin, vendor tag -> rule code, basis), accept/reject with the card count. A rule change is applied only in an accepted class; an undecided class queues for cards. Seeded from seeds/formation_tag_class.csv (scripts/tag_rule_seeds). sql/72.

~16 rows | static reference

| column | type | description |
|---|---|---|
| `step` | integer |  |
| `basin` | text |  |
| `from_code` | text |  |
| `to_code` | text |  |
| `basis` | text |  |
| `decision` | text |  |
| `agree` | integer |  |
| `judged` | integer |  |
| `class_wells` | integer |  |
| `card_set` | text |  |

### `ref.formation_tag_depth_exclusions` (table)

Wells whose depth Michael judged untrustworthy on a card (SUSPECT TVD, Q5): never judged and never a witness while the recorded depth and depth source stand; the exclusion lapses when either changes. sql/16 ignores them (the well keeps its vendor tag). Seeded from seeds/formation_tag_depth_exclusions.csv. sql/72.

~27 rows | static reference

| column | type | description |
|---|---|---|
| `api10` | text |  |
| `depth_ft` | numeric |  |
| `depth_source` | text |  |
| `tag_kept` | text |  |
| `card` | text |  |
| `note` | text |  |

### `ref.formation_tag_overrides` (table)

Human-ratified per-well formation_blueox corrections (api10-keyed), seeded from seeds/formation_tag_overrides.csv. Overrides win over the crosswalk in curated.formation_blueox (source becomes ratified_override). Rows are decisions of record: the 2026-09 Delaware WCB consensus audit (98 wells, ratified well-by-well) and the 2026-10-28 BOX step-20a Midland Wolfcamp tag screen (336 wells: 93 carded well-by-well, 12 direct calls, 231 class-accepted = uncarded wells of a class MM accepted on a 7/10 card sample, note "class-accepted <class> k/n cards <date>"). Detectors propose, MM ratifies; nothing lands here automatically. Edit loop in sql/44 header.

~1,375 rows | static reference

| column | type | description |
|---|---|---|
| `api10` | text |  |
| `corrected_code` | text |  |
| `was` | text |  |
| `note` | text |  |

### `ref.formation_tag_policy` (table)

Step 1 (vendor choice) frozen pattern winners, keyed on (basin, Novi string, Enverus string), versioned (policy v1 = box/policy/step1_patterns_v1.csv, adopted 2026-11-09). Seeded from seeds/formation_tag_policy.csv; the nightly applies it and only REPORTS drift against what the data would learn. sql/72.

~0 rows | static reference

| column | type | description |
|---|---|---|
| `policy_version` | integer |  |
| `basin` | text |  |
| `novi_raw` | text |  |
| `env_raw` | text |  |
| `u_novi` | text |  |
| `u_env` | text |  |
| `decided` | integer |  |
| `novi_share` | numeric |  |
| `winner` | text |  |

### `ref.formation_tag_switch` (table)

One row. use_rule FALSE (shadow): sql/16 ignores curated.formation_tag_rule and sql/23 keeps its legacy flip. TRUE (after cutover): sql/16 applies rule rows whose inputs still match and sql/23 is a pass-through. Flip with scripts/apply_formation_tag_rule --cutover / --rollback. sql/72.

~0 rows | static reference

| column | type | description |
|---|---|---|
| `id` | boolean |  |
| `use_rule` | boolean |  |
| `changed_at` | timestamp with time zone |  |
| `note` | text |  |

## Schema `curated`

### `curated.bench_reference` (materialized view)

Candidate pool for TVD-aware sub-bench inference: curated laterals in the splitting benches (Delaware AVA/WCA/WCB, Midland WCB; ~30k rows), one row per api10, pre-joined to formation_blueox and GiST-indexed on geom. Feeds curated.intel_formation_blueox (sql/19). Not in the nightly etl.refresh list - refresh manually alongside curated.formation_blueox / on the quarterly intel rebuild.

~39,054 rows | quarterly (Novi intel reload chain) | reads: `curated.formation_blueox`, `curated.wells`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Universal well key (Novi 10-digit API); unique index supports REFRESH CONCURRENTLY. |
| `geom` | geometry | Wellstick LINESTRING (4326) from curated.wells; GiST-indexed as the <-> KNN driver for sub-bench inference. |
| `tvd` | integer | True vertical depth, ft (curated.wells.tvd_ft); NOT NULL by filter - the depth discriminator between stacked benches. |
| `basin` | text | Blue Ox basin token (delaware or midland) from curated.formation_blueox. |
| `bench` | text | Blue Ox sub-bench code: one of WCA_1, WCA_2, WCB_1, WCB_2, AVA_0, AVA_1, AVA_2 (only the parents that split). |
| `parent` | text | 3-char parent group = left(bench, 3): WCA, WCB or AVA; the KNN recheck filter alongside basin. |

### `curated.box_dsu_bench_stale` (table)

DSU x bench of the record sets holding a producing well of that bench that the set never read, with >= 30 % of its lateral inside the DSU (sql/74). The work list of the next regeneration. est_sticks is an ESTIMATE of what a regeneration would leave: the lower of (sticks - sticks_out) and (sticks - new_producers, not below 0), sticks_out = the sticks these new producers took out by status or crowding. Measured against a regeneration (docs/box_sticks/phase5b-2026-11-19, 156 DSU x bench per basin): total -7.3 % Delaware / +7.8 % Midland, exactly right on 58 % / 64 % of rows, mean absolute error 0.5 sticks. DSU x bench outside this list barely move in a regeneration (under 5 % change count).

~1 rows | on demand | consumers: regeneration work list (sql/74): DSU x bench holding a new producer, with an ESTIMATED stick count; no reader yet

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `basin` | text |  |
| `pad_id` | bigint |  |
| `formation_blueox` | text |  |
| `new_producers` | integer |  |
| `new_api10` | text[] |  |
| `sticks` | integer |  |
| `sticks_out` | integer |  |
| `est_sticks` | integer | Estimated sticks after a regeneration, NOT a count of record: LEAST(sticks - sticks_out, GREATEST(sticks - new_producers, 0)). |
| `stale_since` | date |  |
| `run_id` | bigint |  |

### `curated.box_location_status` (table)

Nightly status of every BOX stick of the RECORD box.location_set per basin (sql/74, etl/box_recon.py). Recomputed from scratch every night, never latched: a wrong match heals. Keyed on location_id = the app-facing stick_id. Only a PRODUCING well (first production date) takes a stick out of inventory; drilled-not-producing wells and permits only flag (decision 2026-11-18). A technical screen: no economics, no forecast. A stick is never moved, added or removed here; regeneration is periodic and explicit-go. NOTHING reads this table until gate 5 of docs/box_sticks_plan.md.

~74,658 rows | on demand | consumers: nightly BOX sticks reconciliation (sql/74, etl/box_recon.py): status of every record stick; NO reader until gate 5 of docs/box_sticks_plan.md (shadow only)

| column | type | description |
|---|---|---|
| `location_id` | bigint |  |
| `set_id` | bigint |  |
| `basin` | text |  |
| `pad_id` | bigint |  |
| `formation_blueox` | text |  |
| `n_legs` | smallint |  |
| `status` | text | open: no match. permitted: an approved permit lies along >= 50 % of a leg (flag; still inventory). pending: a well that is drilled but not yet producing lies along >= 50 % of a leg (flag; still inventory; re-judged the night it produces). producing: a producing well lies along >= 50 % of a leg, inside its 150 ft corridor, same bench (same code within 500 ft TVD, or within 150 ft whatever the tag). conflict: a producing well alongside 30 to 50 % of a leg, or two producing wells on one leg; not inventory, listed for review. |
| `counts_as_inventory` | boolean | TRUE for open / permitted / pending sticks that are not crowded. The undrilled count once gate 5 lets this table drive it. |
| `legs_matched` | smallint | Legs a producing well matched. A U-turn stick is out of inventory with ONE leg matched (the generator does not place an odd leg). |
| `matched_api10` | text |  |
| `match_overlap` | numeric(4,3) |  |
| `match_basis` | text | depth = the realizing well has depth evidence. planned = it has none (planned survey or round-100 TVD): matched at the DSU's landing of its tagged bench, or on formation family where that bench has no row; re-judged when the survey lands. |
| `conflict_reason` | text |  |
| `pending_api10` | text |  |
| `permit_api10` | text |  |
| `crowded` | boolean | An open / permitted / pending stick now inside the record set's own no-place envelope (box.location_set.cfg -> generator) of a producing well: the generator would not place it. Not inventory. crowd_api10 = the well. |
| `crowd_api10` | text |  |
| `status_since` | date | First night of the current status, carried while the status holds. |
| `run_id` | bigint |  |

### `curated.box_location_status_log` (table)

History of curated.box_location_status (sql/74): one row per location per night it changed (status, crowded flag, realizing well, or the record set under it). cause: first_run, well (a well changed it), set_change (a new record set: carried ids are re-judged, ids that stopped get new_status = stopped), rule_change (etl.box_recon.VERSION changed). Append-only.

~250,757 rows | on demand | consumers: history of curated.box_location_status (sql/74): one row per location per night it changed; audit

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `set_id` | bigint |  |
| `cause` | text |  |
| `old_status` | text |  |
| `new_status` | text |  |
| `old_crowded` | boolean |  |
| `new_crowded` | boolean |  |
| `old_api10` | text |  |
| `new_api10` | text |  |
| `match_overlap` | numeric(4,3) |  |
| `match_basis` | text |  |
| `logged_at` | timestamp with time zone |  |

### `curated.box_scout_locations` (view)

Land team's BOX locations (sql/69 v6): one row per undrilled stick location that has a BOX record-run forecast. Econ columns carry Steven's default-deck econ (WTI $70 / HH $3) for THAT record run, and are blank until he has priced it (never an older run's econ). geom = the stick, EPSG 4326 LineString. box_tier: calibrated on a record of the December 2026 refresh (one calibration per bench, no tier); validated or provisional on earlier records (report apart). EUR = raw 50-yr technical integral. Econ is Steven's, display only (D13). Plain view: always current with the latest BOX record run and Steven's latest push.

~0 rows | n/a (plain view, always current) | reads: `box.forecast_run`, `box.pud_forecast`, `box.pud_forecast_stream`, `box_econ.box_pud_econ`, `curated.erebor_locations` | consumers: land team / analyst_ro QGIS: undrilled locations with a BOX record-run forecast, Steven's default-deck econ for that run where priced (blank until then), minimal columns (sql/69 v5)

| column | type | description |
|---|---|---|
| `stick_id` | bigint | Location key (unique in this view). |
| `location_name` | text | Stick name: <DSU id>-<bench>-<slot>. |
| `basin` | text | delaware / midland. |
| `bench` | text | Landing bench (Blue Ox code, e.g. WCA_1, BS2_S). |
| `pad_name` | text | Name of the Novi DSU the stick was generated in. |
| `geom` | geometry | Stick linestring, EPSG 4326 (in QGIS: LineString / EPSG:4326). A U-turn stick is drawn with its turn, so the line is longer than lateral_ft. |
| `lateral_ft` | double precision | Lateral length BOX forecast on, ft. |
| `tvd_ft` | double precision | Landing TVD of the stick, ft: the BOX stick's own landing depth (same-bench producers first; the geologist's grids where well control is thin). |
| `box_tier` | text | calibrated = the record run carries one calibration per bench, measured on the bench's recent wells (refresh of December 2026; no tier). On earlier records: validated = bench passed BOX's out-of-time test; provisional = not yet (D105), kept apart in any total. |
| `oil_eur_bbl` | double precision | BOX oil EUR, bbl (50-yr technical, no economic limit). |
| `oil_eur_bbl_per_ft` | double precision | BOX oil EUR per lateral foot, bbl/ft. To total a group: SUM(oil_eur_bbl) / SUM(lateral_ft), not an average of this column. |
| `gas_eur_mcf` | double precision | BOX gas EUR, mcf. |
| `gas_eur_mcf_per_ft` | double precision | BOX gas EUR per lateral foot, mcf/ft. |
| `water_eur_bbl` | double precision | BOX water EUR, bbl. |
| `water_eur_bbl_per_ft` | double precision | BOX water EUR per lateral foot, bbl/ft. |
| `pv0_mm` | double precision | Steven's undiscounted PV (PV0) at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `pv10_mm` | double precision | Steven's PV10 at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `pv15_mm` | double precision | Steven's PV15 at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `pv20_mm` | double precision | Steven's PV20 at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `pv25_mm` | double precision | Steven's PV25 at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `pv30_mm` | double precision | Steven's PV30 at the econ_deck prices, $MM (display only); blank until Steven prices this record run. |
| `irr_pct` | double precision | Steven's IRR, %; blank where he reports none or has not yet priced this record run. Summarise with a median, never a sum or mean. |
| `roi` | double precision | Steven's return on investment at the econ_deck prices, as he reports it (display only); blank where he reports none or has not yet priced this record run. A per-location ratio: never sum it. |
| `payback_months` | double precision | Steven's payback (months to payout) at the econ_deck prices; blank where the location never pays out in his run or he has not yet priced this record run. Summarise with a median, never a sum. |
| `breakeven_wti_pv20` | double precision | Steven's breakeven WTI price at PV20, $/bbl (lower = better); blank until Steven prices this record run. |
| `breakeven_reason` | text | Steven's note on breakeven_wti_pv20 (e.g. why it is blank or capped), as he reports it; blank where he gives none or has not yet priced this record run. |
| `capex_mm` | double precision | Steven's capex, $MM; blank until Steven prices this record run. |
| `econ_deck` | text | Price deck of the econ columns (Steven's default: WTI $70 / HH $3); blank until Steven prices this record run. |
| `box_run_id` | bigint | BOX record run the forecast comes from (its basin's record: one record run per basin, D130). |
| `econ_pushed_at` | timestamp with time zone | When Steven pushed these econ numbers; blank until Steven prices this record run. |

### `curated.codev_context` (materialized view)

Per producing horizontal (api10): adjacent-bench development context at first production, for deal-intake v2 co-development-aware type-curve selection. Neighbor = any producing horizontal (any TVD-corrected formation_blueox bench, NULL -> '(unmapped)') whose stick is within 1,320 ft (geography) AND whose lateral covers >= 30% of the subject lateral when projected onto it (co-extent, not min-distance). Per neighbor bench (bench_context jsonb): counts of codev (|dfp| <= 180 d), parent (neighbor online > 180 d earlier) and child (> 180 d later) neighbors, min |dfp| days, median stick distance ft, median TVD delta ft (neighbor minus subject). Arrays codev_/parent_/child_benches list benches per relation; helper counts split same vs other bench. Constants (1,320 ft, 180 d, 30%) are baked; the runner asserts its config matches. Empty arrays on a scorable well = genuinely no neighbors (stack standalone); scorable=FALSE (no stick geometry) -> NULL context. Tiering into codev / stack_standalone / topfill_underfill is deal-specific and done by dealintake, not here. Nightly refresh. sql/47.

~65,610 rows | nightly (etl.refresh, 7/16) | reads: `curated.formation_blueox`, `curated.formation_blueox_tvd`, `curated.wells` | consumers: deal-intake v2 co-development tiering (dealintake/select_wells.py); curated.dev_scenario (sql/50)

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Subject well (producing horizontal, sql/40 is_horizontal semantics, first_production_date NOT NULL). UNIQUE; row set = every producing horizontal in curated.wells. |
| `bench` | text | Subject bench: TVD-corrected formation_blueox (formation_blueox_tvd.corrected_code over formation_blueox); NULL -> '(unmapped)' (same key server- and client-side). |
| `first_production_date` | date | Subject first production date (curated.wells); the t0 every neighbor dfp_days is measured from. |
| `tvd_ft` | integer | Subject TVD, ft (curated.wells.tvd_ft); median_dtvd_ft in bench_context is neighbor minus this. |
| `scorable` | boolean | FALSE when the subject has no wellstick_geom; every context column is then NULL (no basis), distinct from empty arrays (checked, no neighbors). |
| `n_neighbors` | integer | Co-extent neighbors, all benches: producing horizontals within 1,320 ft (stick-to-stick geography) whose lateral covers >= 30% of the subject lateral when projected onto it. 0 = standalone. |
| `bench_context` | jsonb | jsonb keyed by neighbor bench: {n, n_codev (\|dfp\| <= 180 d), n_parent (neighbor online > 180 d EARLIER), n_child (> 180 d LATER), min_abs_dfp_days, median_dist_ft, median_dtvd_ft (neighbor minus subject; negative = shallower), and parent-only parent_min_offset_ft (closest parent lateral MIDPOINT to the subject lateral, ft), parent_nearest_dtvd_ft (that parent's TVD delta), parent_min_age_days / parent_max_age_days (youngest / oldest parent, days online before subject FP) - JSON null when n_parent = 0, and codev-only codev_nearest_dtvd_ft (TVD delta of the vertically closest codev neighbor; JSON null when n_codev = 0)}. Includes the subject's own bench. Child counts are right-censored for young wells. Parent-only and codev_nearest keys feed curated.dev_scenario (sql/50). |
| `codev_benches` | text[] | Benches (sorted, incl. own) with >= 1 neighbor online within 180 d of the subject. Empty array = none. GIN-indexed for @> containment. |
| `parent_benches` | text[] | Benches with >= 1 neighbor online > 180 d BEFORE the subject (subject is a topfill/underfill/infill child of that bench). |
| `child_benches` | text[] | Benches with >= 1 neighbor online > 180 d AFTER the subject (subject was later infilled from that bench). Right-censored for young wells. |
| `n_codev_same_bench` | integer | Codev neighbors in the subject's own bench (pad-mates at the same landing). |
| `n_codev_other_bench` | integer | Codev neighbors in any OTHER bench (stacked co-development). Adjacency to a planned stack is decided by dealintake, not here. |
| `n_parent_other_bench` | integer | Parent neighbors (online > 180 d earlier) in any other bench. |
| `n_child_other_bench` | integer | Child neighbors (online > 180 d later) in any other bench. Right-censored for young wells. |

### `curated.dev_scenario` (view)

Per producing horizontal (api10; row set = curated.codev_context): vertical development scenario at first production, derived from codev_context (house co-extent rule). Vertical parent bench = other mapped bench with a parent online > 180 d earlier whose lateral midpoint is within 660 ft of the subject lateral and whose TVD delta is within 1,000 ft; above/below by the sign of that parent's TVD delta. A side is SHIELDED (does not count) when a co-developed other-bench well sits strictly between subject and the nearest parent on that side. scenario_class: sandwich (unshielded parents above and below) > topfill (below) > underfill (above) > codev_stack (other-bench neighbor within +-180 d) > standalone; NULL when not scorable. Same-bench (lateral infill) parents flagged separately. Class is parent-side and not censored; child_benches_other is right-censored (child_censored). Thresholds baked in the view body. sql/50.

~0 rows | n/a (plain view, always current) | reads: `curated.codev_context` | consumers: scripts/find_analogs.py; anduin header sync (warehouse_client/wells.py)

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Subject well; row set = curated.codev_context (every producing horizontal). |
| `bench` | text | Subject bench (TVD-corrected formation_blueox, NULL -> '(unmapped)'), from codev_context. |
| `first_production_date` | date | Subject first production date; parent ages are measured back from it. |
| `tvd_ft` | integer | Subject TVD, ft; dtvd columns are neighbor minus this. |
| `scorable` | boolean | FALSE when the subject has no stick geometry; scenario columns are then NULL (no basis). |
| `scenario_class` | text | sandwich (unshielded vertical parents above AND below) > topfill (below only) > underfill (above only) > codev_stack (other mapped bench neighbor within +-180 d) > standalone. Vertical parent = other mapped bench, parent online > 180 d before subject FP, closest parent lateral midpoint <= 660 ft from the subject lateral, \|TVD delta\| <= 1,000 ft. A side is SHIELDED (does not count) when a co-developed other-bench well sits strictly between subject and the nearest parent on that side. NULL when not scorable. Parent-side: NOT censored. |
| `parent_benches_below` | text[] | Qualifying vertical-parent benches DEEPER than the subject, listed BEFORE shielding (see shielded_below). Sorted; empty = none. |
| `parent_benches_above` | text[] | Qualifying vertical-parent benches SHALLOWER than the subject, listed BEFORE shielding (see shielded_above). Sorted; empty = none. |
| `nearest_parent_below_dtvd_ft` | numeric | Smallest positive TVD delta (neighbor minus subject, ft) among qualifying parent benches below. NULL = none. |
| `nearest_parent_above_dtvd_ft` | numeric | TVD delta closest to zero among qualifying parent benches above (negative, ft). NULL = none. |
| `shielded_below` | boolean | TRUE when a co-developed (+-180 d) other-mapped-bench well sits strictly between the subject and its nearest qualifying parent BELOW (0 < codev dTVD < parent dTVD): that parent does not make the subject a topfill. FALSE when no parent below or not shielded. |
| `shielded_above` | boolean | Mirror of shielded_below for the nearest qualifying parent ABOVE (underfill side). |
| `nearest_codev_below_dtvd_ft` | numeric | Smallest positive TVD delta (ft) among co-developed other-mapped-bench neighbors (the would-be shield below). NULL = none. |
| `nearest_codev_above_dtvd_ft` | numeric | TVD delta closest to zero (negative, ft) among co-developed other-mapped-bench neighbors above. NULL = none. |
| `nearest_parent_offset_ft` | numeric | Smallest lateral-midpoint offset (ft) among qualifying vertical parents. NULL = none. |
| `youngest_parent_age_days` | integer | Min over qualifying vertical-parent benches of the youngest parent age: days that parent was online before subject FP (> 180 by construction). Covers every parent in a qualifying bench, not only the <= 660 ft one. |
| `oldest_parent_age_days` | integer | Max over qualifying vertical-parent benches of the oldest parent age (days online before subject FP). |
| `has_same_bench_parent` | boolean | TRUE when a co-extent neighbor in the subject's OWN bench came on > 180 d earlier (lateral infill child). Independent of scenario_class. NULL when not scorable. |
| `codev_benches_other` | text[] | Other mapped benches with >= 1 neighbor within +-180 d of subject FP (no offset gate). |
| `child_benches_other` | text[] | Other mapped benches with >= 1 neighbor online > 180 d AFTER subject FP (subject later got a vertical child). Right-censored: see child_censored. |
| `child_censored` | boolean | TRUE when subject FP is within 180 d of the newest first_production_date in the load: it cannot have a child yet, so child_benches_other reads short. Does NOT affect scenario_class. |
| `bench_context` | jsonb | Pass-through of codev_context.bench_context for BENCH-PAIR queries with no vertical window or shielding (e.g. WCA_1 wells with an LSSH parent above: bench_context->'LSSH' n_parent > 0, parent_min_offset_ft <= 660, parent_nearest_dtvd_ft < 0). scripts/find_analogs.py --parent-bench does exactly this. |

### `curated.enverus_lateral_lines` (materialized view)

Enverus survey-derived lateral path (LateralLine WKT parsed to LINESTRING 4326), one row per api10 -- latest completion event that has a usable line (deliberately not latest-overall, so a newer completion row without a LateralLine cannot null out the well). Guards: literal-string 'NULL' sentinel rejected, LINESTRING% textual pre-filter, ST_NPoints >= 2, ST_IsValid, and geodesic length >= max(500 ft, 50% of the completion's laterallength_ft) -- Enverus occasionally ships valid-but-degenerate few-foot stubs that would displace the 4-point fallback. Built to fix u-turn/horseshoe sticks: the 4-point Novi SHL/LP/MP/BHL wellstick_geom in curated.wells degenerates when the lateral doubles back. Consumer: anduin header sync COALESCEs this over wells_enriched.wellstick_geom. Nightly refresh; standalone so sql/04 never rebuilds for stick-geometry work.

~99,012 rows | nightly (etl.refresh, 1/16) | reads: `raw_enverus.wells` | consumers: anduin sync (COALESCEd over wellstick_geom)

| column | type | description |
|---|---|---|
| `api10` | text | 10-digit API wellbore id (LEFT(Enverus api14, 10)); the universal well key. PK / unique index. |
| `lateral_geom` | geometry | Full lateral path as LINESTRING (SRID 4326) from Enverus LateralLine WKT; typically 60-120 vertices, traces u-turn/horseshoe geometry the 4-point wellstick cannot. Vertex direction (heel->toe vs reverse) is unspecified by Enverus -- consumers must not depend on order. |

### `curated.erebor_locations` (materialized view)

erebor display spine and the base of the land team's view (sql/69). Undrilled locations = the RECORD BOX stick set of each basin (category BOX; stick_id = box.location.location_id, 10,000,001 and up; one LineString per stick, a U-turn stick including its turn arc; tvd = the stick's landing TVD; recon_status = the nightly reconciliation of sql/74; a producing stick is not a row). Producing wells = curated.wells_enriched horizontals (category PDP; stick_id = -(api10)). Novi sticks are no longer here: see curated.intel_locations (sql/29). No Novi Intelligence relation is read (phase 7 item 2): the Novi-only columns (deplet_t, rqs, rqt, operator on BOX rows, NPV / PV / EUR / prices, the offset-support family) are kept for shape and are NULL; the only Novi input is a BOX stick's DSU name and id (raw_novi_intel.pads). UNIQUE(stick_id) enables CONCURRENTLY refresh; refreshed nightly; a quarterly Novi reload does not drop it.

~136,092 rows | nightly (etl.refresh, 13/16) (also DROP+recreated by the quarterly intel reload) | reads: `box.location_set`, `box.location_stick`, `curated.box_location_status`, `curated.wells_enriched`, `raw_novi_intel.pads` | consumers: erebor map tiles, lasso selection, Highgrade population (the record BOX stick set + producing wells, with the nightly recon_status; BOX forecast values are joined at query time, NOT stored here); curated.box_scout_locations; land team direct GIS; narvi (producing wells only)

| column | type | description |
|---|---|---|
| `stick_id` | bigint | Location key. BOX stick (undrilled location): box.location.location_id, 10,000,001 and up. Producing well (PDP): minus its 10-digit API number. The sign is load-bearing: never abs() it. |
| `unique_id` | text | BOX stick: its name '<Novi DSU id>-<bench>-<slot>'. Producing well: the 10-digit API number. |
| `category` | text | BOX = an undrilled BOX stick of the record stick set; PDP = a producing horizontal well (from the warehouse, what physically exists). Novi PUD / RES sticks are no longer here (curated.intel_locations). |
| `inventory_class` | text | Same as category since the BOX sticks cutover (BOX / PDP). |
| `basin` | text | Basin slug: delaware or midland. |
| `formation` | text | BOX stick: the bench code (same as formation_blueox). Producing well: the raw vendor formation name (free text) -- display only. Group and filter on formation_blueox. |
| `formation_blueox` | text | Standardized Blue Ox bench code (e.g. WCA_1, WCB_2, BS2_S) -- the formation field of record. BOX stick: the bench the stick was generated on. |
| `basin_blueox` | text | Blue Ox basin slug (delaware/midland), aligned with formation_blueox. |
| `formation_blueox_source` | text | box_sticks on a BOX stick (the generator placed it on that bench); the wells crosswalk / tag-rule chain on a producing well. |
| `recon_status` | text | BOX stick: the nightly reconciliation (curated.box_location_status, sql/74): open / permitted / pending / conflict, or crowded (a producer inside the stick's envelope at another landing); NULL = not judged yet. conflict and crowded sticks carry no BOX forecast; a producing stick is not a row at all. Producing well: NULL. |
| `deplet_t` | text | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `rqs` | double precision | NULL on every row since phase 7 item 2 (docs/box_sticks_plan.md): kept for shape. Novi's rock-quality score of a drilled well is in curated.intel_locations (category PDP), for comparison only. |
| `rqt` | text | NULL on every row since phase 7 item 2: kept for shape. Novi's rock-quality tier of a drilled well is in curated.intel_locations (category PDP), for comparison only. |
| `operator` | text | Producing well: current operator from the warehouse. NULL on a BOX stick. |
| `pad_name` | text | BOX stick: the name of the Novi DSU the stick was generated in. NULL on a producing well. |
| `tvd` | double precision | True vertical depth, ft. BOX stick: its landing TVD (box.location_stick.target_tvd_ft: same-bench producers first, the geologist's grids where control is thin). Producing well: the well's TVD. |
| `ll_ft` | double precision | Lateral length, ft. BOX stick: completed lateral (both legs of a U-turn stick, without the turn arc). Producing well: the well's lateral length. |
| `npv5` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `npv10` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `npv15` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `npv20` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `npv25` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pv5` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pv10` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pv15` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pv20` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pv25` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `oil_eur` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `gas_eur` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `wti_price` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `hh_price` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `ngl_price` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `wti_diff` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `hh_diff` | double precision | NULL on every row since the BOX sticks cutover (docs/box_sticks_plan.md phase 6): a Novi stick attribute. The Novi sticks and this column's values are in curated.intel_locations (sql/29). |
| `pdp_count_1mi` | bigint |  |
| `pdp_count_3mi` | bigint |  |
| `pdp_count_5mi` | bigint |  |
| `dist_nearest_ft` | double precision |  |
| `dist_3rd_nearest_ft` | double precision |  |
| `support_lateral_ft_5mi` | bigint |  |
| `n_offsets_5mi` | bigint |  |
| `offset_median_eur_ft` | double precision |  |
| `inflation_ratio` | double precision |  |
| `offset_median_tvd` | double precision |  |
| `tvd_delta_ft` | double precision |  |
| `tvd_excess_3mi_ft` | double precision |  |
| `wca_delta_ft` | double precision |  |
| `pad_id` | bigint | BOX stick: id of the Novi DSU it was generated in (raw_novi_intel.pads.pad_id at the record set's DSU vintage); erebor Highgrade groups sticks by it. NULL on a producing well. |
| `wellstick_geom` | geometry | LineString, EPSG:4326; GIST-indexed. BOX stick: the drilled path (a U-turn stick: leg + turn arc + leg, so longer than ll_ft). Producing well: the wellstick. |

### `curated.formation_blueox` (materialized view)

Blue Ox standardized formation mapping, one row per curated.wells api10 (~90k rows). Precedence: human call (ref.formation_tag_overrides) > nightly tag rule (curated.formation_tag_rule, sql/72; only while ref.formation_tag_switch.use_rule is TRUE and the rule row's recorded inputs still match) > crosswalk: Novi formation preferred, Enverus ENVInterval substituted for coarse Novi values, mapped via ref.formation_crosswalk. Factored out of curated.wells so crosswalk / override / rule changes are a cheap REFRESH, not a production-chain DROP CASCADE. Refreshed nightly by etl.refresh right after the tag-rule step.

~96,115 rows | nightly (etl.refresh, 4/16) | reads: `curated.formation_tag_rule`, `curated.wells`, `ref.formation_crosswalk`, `ref.formation_tag_overrides`, `ref.formation_tag_switch`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Universal well key (Novi 10-digit API); unique index supports REFRESH CONCURRENTLY. |
| `formation_blueox_raw` | character varying | Raw formation string selected by the precedence rule - Novi formation normally, Enverus ENVInterval when the Novi value is coarse/unreliable - before crosswalk mapping. |
| `formation_blueox_source` | text | Where the code came from: ratified_override (a human call, ref.formation_tag_overrides), rule_step1 / rule_step3 (the nightly tag rule, sql/72), else the source of the raw string: novi or enverus (Enverus wins on trigger values: WOLFCAMP A/B variants, LOWER SPRABERRY SAND, generic WOLFCAMP/BONE SPRING(S)/SPRABERRY/UNKNOWN, SUB-WOODFORD); NULL when both sources are empty. |
| `basin_blueox` | text | Blue Ox basin token: delaware, midland or cbp - from Novi Subbasin, falling back to Enverus ENVBasin; NULL outside the three nomenclature basins. |
| `formation_blueox` | text | Blue Ox canonical bench code mapped via ref.formation_crosswalk on (basin_blueox, raw_value). NULL = crosswalk gap (delaware/midland, review); OTHER = unmapped CBP conventional shelf by design. Group/filter on this, never raw formation. |
| `formation_blueox_is_mapped` | boolean | TRUE = the crosswalk matched the raw string. FALSE rows are genuine gaps in delaware/midland but intentional in cbp (bucketed to OTHER). |

### `curated.formation_blueox_tvd` (materialized view)

TVD-sanity audit, one row per producing horizontal (api10): local 40-NN per-bench depth bands vs the assigned formation_blueox, flipping only gross depth outliers. Being retired (sql/72): never flips a human call, and is a pass-through (corrected FALSE) while ref.formation_tag_switch.use_rule is TRUE, the tag rule's Step 3 depth check having replaced it. Consumed by curated.wells_enriched. Refreshed nightly after producing_reference.

~62,058 rows | nightly (etl.refresh, 6/16) | reads: `curated.producing_reference`, `ref.formation_tag_overrides`, `ref.formation_tag_switch`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Universal well key (Novi 10-digit API); one row per producing horizontal in curated.producing_reference with TVD and a bench code. |
| `basin` | text | Blue Ox basin token (delaware/midland) carried from curated.producing_reference. |
| `assigned_code` | text | Blue Ox bench assigned by curated.formation_blueox (sql/16) BEFORE this depth audit. |
| `tvd` | integer | Well true vertical depth, ft (curated.wells.tvd_ft). |
| `assigned_med` | double precision | Local median TVD, ft, of the well's assigned bench among its 40 nearest producing neighbours (same basin; permit-round x100 depths excluded from the band). |
| `assigned_n` | bigint | Neighbour count behind assigned_med; a flip requires >= 5 so the home band is well established. |
| `nearest_code` | text | Bench whose local median TVD is closest to the well's TVD, among neighbour bands with >= 3 wells. |
| `nearest_med` | double precision | Local median TVD, ft, of the depth-nearest bench (nearest_code). |
| `nearest_n` | bigint | Neighbour count behind nearest_med; a flip requires >= 3. |
| `survey_planned` | boolean | TRUE = the directional survey on file is the operator's pre-drill plan (DirectionalSurveyIsPlanned), so the TVD is provisional; ~44% of NM producers, ~0% TX. |
| `tvd_round` | boolean | TRUE = TVD is an exact multiple of 100 ft - the permit/plan-depth tell (a real survey reads 12415 ft, not 12000); ~3% of wells, the only tell in TX. |
| `permit_suspect` | boolean | tvd_round OR survey_planned: the depth is likely a permit number, so the outlier gap required to flip widens to 1000 ft (vs 600 ft for a trusted survey depth). |
| `assigned_gap` | double precision | abs(tvd - assigned_med), ft: how far the well sits from its own bench's local depth band. |
| `nearest_gap` | double precision | abs(tvd - nearest_med), ft: distance to the depth-nearest bench's local band. |
| `corrected` | boolean | TRUE = all flip guards passed: gap > 600/1000 ft, target band >= 400 ft closer, band support (5/3), no flips into/out of WDFD/BRNT/MISS or to OTHER, no sand<->carb swaps, not a human call, and the tag rule switch is off (sql/72). Always FALSE after the rule cutover. |
| `corrected_code` | text | Bench of record after the audit: nearest_code when corrected, else assigned_code. Consumed by curated.wells_enriched as the canonical formation_blueox. |

### `curated.formation_tag_rule` (table)

Nightly tag-rule output, one row per judged producing horizontal (etl/tag_rule.py, replaced whole in one transaction behind the circuit breaker). applied_code is what sql/16 uses while the switch is on AND novi_raw / env_raw / tvd_ft / planned still equal the well's current inputs; otherwise the well keeps its vendor tag until the next run. Queue flags list what needs cards. sql/72.

~57,877 rows | on demand | consumers: curated.formation_blueox (sql/16) reads applied rows only while ref.formation_tag_switch.use_rule is ON (shadow until cutover W5); tag-rule queue/drift review

| column | type | description |
|---|---|---|
| `api10` | text |  |
| `basin` | text |  |
| `applied` | boolean |  |
| `applied_code` | text |  |
| `applied_step` | integer |  |
| `applied_class` | text |  |
| `vendor_code` | text |  |
| `step1_code` | text |  |
| `step1_basis` | text |  |
| `step2_code` | text |  |
| `step2_basis` | text |  |
| `step3_code` | text |  |
| `step3_basis` | text |  |
| `human_call` | text |  |
| `step1_queue` | boolean |  |
| `step2_queue` | boolean |  |
| `step3_queue` | boolean |  |
| `novi_raw` | text |  |
| `env_raw` | text |  |
| `tvd_ft` | numeric |  |
| `planned` | boolean |  |
| `depth_ft` | numeric |  |
| `depth_source` | text |  |
| `in_box_extents` | boolean |  |
| `run_id` | bigint |  |

### `curated.intel_arps` (view)

Novi Intelligence Arps decline parameters per stick and stream (from raw_intel.arps_forecast). d_nom is NOMINAL per-year decline. Rebuilt quarterly by the intel reload chain.

~0 rows | quarterly (Novi intel reload chain) | reads: `raw_intel.arps_forecast`, `raw_intel.planned_well`, `raw_intel.stick_id_map`, `raw_intel.well_master`

| column | type | description |
|---|---|---|
| `basin` | text | Basin slug: delaware or midland. |
| `novi_wellname` | text | Novi planned-well name; joins intel_locations.unique_id for PUD/RES (share Arps covers planned wells only). |
| `production_stream` | text | Forecast stream: oil, gas, or water (3 segments each). |
| `segment` | integer | Decline segment number (1..3) within the stream's piecewise Arps forecast. |
| `segment_curve_type` | text | Curve type of this segment (e.g. hyperbolic, exponential terminal). |
| `b` | double precision | Arps b-factor of the segment (dimensionless). |
| `d_nom` | double precision | Segment initial decline Di, NOMINAL per-year (not effective; values > 1/yr are normal). Effective equivalents are d_eff_secant / d_eff_tangent. |
| `d_eff_secant` | double precision | Effective annual decline, secant convention (fraction/yr). |
| `d_eff_tangent` | double precision | Effective annual decline, tangent convention (fraction/yr). |
| `q_start` | double precision | Segment start rate qi (bbl/d for oil/water, Mcf/d for gas). |
| `q_stop` | double precision | Segment end rate (bbl/d for oil/water, Mcf/d for gas). |
| `terminal_day` | integer | Producing day on which the terminal (exponential) decline takes over. |
| `day_start` | integer | First producing day covered by this segment (days since first production). |
| `day_stop` | integer | Last producing day covered by this segment. |
| `planned_well_id` | text | Share well_ref of the planned well (text, format PW-{id}); lineage back to raw_intel. |
| `well_inventory_name` | text | Always NULL: no source in the Snowflake share. Column retained for the legacy output contract. |
| `stick_id` | bigint | Stable suite stick key (raw_intel.stick_id_map); joins curated.erebor_locations.stick_id / curated.intel_locations.stick_id. NULL for forecast names with no well_master stick. Added sql/34. |

### `curated.intel_forecast` (view)

Novi Intelligence monthly production forecast per stick (P50, 30-day months, planned wells only; from raw_intel.production_forecast). Rebuilt quarterly by the intel reload chain.

~0 rows | quarterly (Novi intel reload chain) | reads: `raw_intel.planned_well`, `raw_intel.production_forecast`, `raw_intel.stick_id_map`, `raw_intel.well_master`

| column | type | description |
|---|---|---|
| `basin` | text | Basin slug: delaware or midland. |
| `novi_wellname` | text | Novi planned-well name; joins intel_locations.unique_id for PUD/RES (forecast covers planned wells only). |
| `ip_day` | integer | Forecast day since first production, in 30-day steps (share forecast_day). |
| `mop` | integer | Approximate month on production = ip_day / 30 (integer). |
| `oil` | double precision | Forecast oil rate for the month, bbl/d (Novi P50). |
| `gas` | double precision | Forecast gas rate for the month, Mcf/d (Novi P50). |
| `water` | double precision | Forecast water rate for the month, bbl/d (Novi P50). |
| `stick_id` | bigint | Stable suite stick key (raw_intel.stick_id_map); joins curated.erebor_locations.stick_id / curated.intel_locations.stick_id. NULL for forecast names with no well_master stick. Added sql/34. |

### `curated.intel_forecast_accuracy` (materialized view)

Novi Intelligence forecast vs realized actuals, one row per Novi-blind producer per aligned month (api10, mop 1-24). Population: producing horizontals with first prod >= curated.intel_pdp_cliff_date() (2024-12-01 on 2025Q3 — the vendor's empirical PDP data cut, ~10 months before the report-label vintage) absent from the Novi PDP class. tier=direct compares against the co-extent-realized stick's own forecast (raw + per-ft errors); tier=proxy against the per-ft median of intel_representative_sticks (per-ft only; n_rep<3 = low_n). Cum-based percent errors; 30-day forecast months vs calendar actual months (~0.8% drift at mop 6) and the partial first calendar month are documented, accepted biases — mute mop 1-2 in displays and exclude is_latest_reported rows from aggregates. Novi forecast is P50: mean error = bias is the calibration number. Refreshed nightly; DROP-CASCADEd + rebuilt by the quarterly intel reload (apply_intel_forecast_accuracy, before apply_erebor_locations). Calibration target for deal-intake inflation_ratio_band. sql/38.

~0 rows | nightly (etl.refresh, 14/16) (also DROP+recreated by the quarterly intel reload) | reads: `curated.formation_blueox_tvd`, `curated.intel_forecast`, `curated.intel_locations`, `curated.producing_reference`, `curated.production`, `curated.reconciled_inventory` | consumers: erebor Accuracy tab, deal-intake inflation-band calibration

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Well key (universal 10-digit API). One blind producer per api10. |
| `mop` | integer | Aligned month index, 1-based: production.months_on_production = intel_forecast.mop (forecast months are 30-day; ~1.6%/yr drift vs calendar, accepted). |
| `tier` | text | direct = well co-extent-realized a Novi stick, PUD or RES (D117) (its own forecast; raw + per-ft errors). proxy = no co-extent stick; forecast is the per-ft median of the representative infill set (per-ft errors only). |
| `basin` | text |  |
| `formation_blueox` | text |  |
| `operator` | character varying(64) |  |
| `first_production_date` | date |  |
| `stick_id` | bigint | Direct tier: the matched Novi stick (best match_overlap when the well realizes several). NULL on proxy rows. |
| `match_overlap` | numeric | Direct tier: co-extent overlap fraction of the matched stick (reconciled_inventory). |
| `n_sticks_for_well` | bigint | Direct tier: number of realized sticks matching this well; >1 = Novi planned more sticks than were drilled (kept on the best match, flagged not summed). |
| `pad_name` | text |  |
| `n_rep` | integer | Proxy tier: representative sticks in the benchmark set (same bench, 1 mi, lateral tol 25% delaware / 40% midland). 0 = no benchmark -> NULL errors. |
| `low_n` | boolean | Proxy tier with n_rep < 3: benchmark is thin — flag in displays, never hide. |
| `drilled_ll_ft` | double precision |  |
| `novi_ll_ft` | double precision |  |
| `rep_median_ll_ft` | double precision |  |
| `ll_ratio` | double precision | Direct tier: drilled_ll_ft / novi_ll_ft. Decomposition identity: pct_err_perft = (1 + pct_err)/ll_ratio - 1. |
| `fcst_cum_oil` | double precision |  |
| `actual_cum_oil` | double precision |  |
| `pct_err_oil` | double precision | Direct tier raw cum error: (actual_cum_oil - fcst_cum_oil)/fcst_cum_oil. NULL on proxy rows (rep sticks are not the well). |
| `fcst_cum_oil_perft` | double precision |  |
| `actual_cum_oil_perft` | double precision |  |
| `pct_err_oil_perft` | double precision | Per-1,000-ft-basis cum error (actually per-ft; the ratio is scale-free): actual bbl/ft vs forecast bbl/ft. The primary bias metric — valid on both tiers. |
| `fcst_cum_gas` | double precision |  |
| `actual_cum_gas` | double precision |  |
| `pct_err_gas` | double precision |  |
| `fcst_cum_gas_perft` | double precision |  |
| `actual_cum_gas_perft` | double precision |  |
| `pct_err_gas_perft` | double precision |  |
| `fcst_cum_water` | double precision |  |
| `actual_cum_water` | double precision |  |
| `pct_err_water` | double precision |  |
| `fcst_cum_water_perft` | double precision |  |
| `actual_cum_water_perft` | double precision |  |
| `pct_err_water_perft` | double precision |  |
| `producing_day_frac` | numeric | sum(producing_days through this month) / (mop x 30.44): uptime + partial-first-month diagnostic. Low values explain low actual cums without a forecast miss. NULL when any month to date lacks reported producing_days (~74% of Novi well-months). |
| `is_latest_reported` | boolean | This is the well's newest posted production month — often incomplete under reporting lag. EXCLUDE from aggregates. |

### `curated.intel_forecast_accuracy_vintage` (materialized view)

Novi Intelligence forecast accuracy per RETAINED vintage: one row per (report_version, api10, mop 1-24) over each vintage's own blind-producer population (first prod >= that vintage's per-basin recognition cliff, absent from its PDP class), read from raw_intel directly — superseded vintages keep accruing out-of-sample actuals after the curated views stop serving them. DIRECT TIER ONLY (co-extent BASE_CASE stick, sql/21 predicates, bench codes re-derived per vintage); tier=unmatched rows keep NULL forecasts; no proxy tier by design (the rep-stick SSOT is latest-vintage). Measurement conventions = sql/38 (cum-based errors, 30-day months, exclude is_latest_reported from aggregates, bias = mean pct error on the per-ft columns). sql/38 remains the live-vintage surface of record (erebor Accuracy tab). Refreshed nightly; DROP-CASCADEd by the quarterly reload's sql/20 rebuild and restored by apply_intel_forecast_accuracy. sql/43.

~132,460 rows | nightly (etl.refresh, 15/16) (also DROP+recreated by the quarterly intel reload) | reads: `curated.bench_reference`, `curated.formation_blueox_tvd`, `curated.producing_reference`, `curated.production`, `raw_intel.production_forecast`, `raw_intel.stick_id_map`, `raw_intel.well_master`, `ref.formation_crosswalk` | consumers: vintage-over-vintage Novi calibration (superseded vintages vs accrued actuals)

| column | type | description |
|---|---|---|
| `report_version` | text | Novi report vintage this row scores, e.g. 2025Q3. The same well may be blind under several vintages and is scored against each. |
| `api10` | character varying(32) |  |
| `mop` | integer |  |
| `tier` | text | direct = co-extent-realized BASE_CASE stick of this vintage (raw + per-ft errors). unmatched = no qualifying stick; forecast columns NULL. No proxy tier (sql/38 only). |
| `basin` | text |  |
| `formation_blueox` | text |  |
| `operator` | character varying(64) |  |
| `first_production_date` | date |  |
| `cliff_date` | date | This (vintage, basin)'s empirical PDP recognition cliff (curated.intel_pdp_cliff_date(report_version, basin)); lower bound of the blind population. |
| `novi_well_ref` | text | Matched stick's well_ref (PW-<planned_well_id>) in raw_intel for this vintage. Novi renumbers planned wells every vintage — never join sticks across vintages. |
| `stick_id` | bigint | Stable stick_id of the matched well_ref via raw_intel.stick_id_map (append-only, so superseded vintages keep their ids). |
| `match_overlap` | double precision |  |
| `n_sticks_for_well` | bigint |  |
| `drilled_ll_ft` | double precision |  |
| `novi_ll_ft` | double precision |  |
| `ll_ratio` | double precision |  |
| `fcst_cum_oil` | double precision |  |
| `actual_cum_oil` | double precision |  |
| `pct_err_oil` | double precision |  |
| `fcst_cum_oil_perft` | double precision |  |
| `actual_cum_oil_perft` | double precision |  |
| `pct_err_oil_perft` | double precision | Per-ft cum error at this mop: (actual bbl/ft)/(forecast bbl/ft) - 1. The primary bias metric; mean = bias, cf. sql/38. |
| `fcst_cum_gas` | double precision |  |
| `actual_cum_gas` | double precision |  |
| `pct_err_gas` | double precision |  |
| `fcst_cum_gas_perft` | double precision |  |
| `actual_cum_gas_perft` | double precision |  |
| `pct_err_gas_perft` | double precision |  |
| `fcst_cum_water` | double precision |  |
| `actual_cum_water` | double precision |  |
| `pct_err_water` | double precision |  |
| `fcst_cum_water_perft` | double precision |  |
| `actual_cum_water_perft` | double precision |  |
| `pct_err_water_perft` | double precision |  |
| `producing_day_frac` | numeric |  |
| `is_latest_reported` | boolean | Well's newest posted production month (often incomplete under reporting lag). EXCLUDE from aggregates. |

### `curated.intel_formation_blueox` (materialized view)

Blue Ox formation code per Novi Intelligence stick (curated.intel_locations), keyed on stick_id. Four-tier: PDP api10-join -> spatial+TVD inference (off curated.bench_reference) for coarse parents that split (Delaware Avalon/WolfcampA/WolfcampB, Midland WolfcampB) -> ref.formation_crosswalk -> NULL. Inference v1 = TVD-aware k=1 (12-lateral horizontal neighbourhood, then TVD-nearest; ~84.5% leave-one-out). formation_blueox_source in (pdp_join, inferred, crosswalk, NULL). Refresh with the biannual Novi Intelligence load, not nightly.

~317,748 rows | quarterly (Novi intel reload chain) | reads: `curated.bench_reference`, `curated.formation_blueox`, `curated.intel_locations`, `ref.formation_crosswalk`

| column | type | description |
|---|---|---|
| `stick_id` | bigint | Novi Intelligence stick id (curated.intel_locations.stick_id); unique key. |
| `formation_blueox_raw` | text | Novi formation string as shipped (free text), before mapping to Blue Ox nomenclature. |
| `basin_blueox` | text | Basin slug used for the crosswalk: delaware or midland. |
| `formation_blueox` | text | Blue Ox canonical bench code (e.g. WCA_1, WCB_2, AVA_1) -- the grouping field of record for intel sticks. NULL = unmapped tail (empty today). |
| `formation_blueox_source` | text | Assignment tier: pdp_join (api10 join to curated.formation_blueox), inferred (spatial + TVD k=1 sub-bench inference, ~84.5% LOO), crosswalk (ref.formation_crosswalk), or NULL. |
| `formation_blueox_confidence` | real | NULL today; reserved for the planned k>1 weighted-vote confidence pass to route ambiguous inferred picks to review. |

### `curated.intel_locations` (materialized view)

Novi Intelligence sticks (PDP/PUD/RES) for erebor deal valuation, sourced from the INTEL Snowflake share mirror (raw_intel, sql/27). Same output contract as the retired sql/12 version: irr_pct in percent, pad NPV rollup (SUM of member sticks), api10 crosswalk to curated.wells (PDP), gunbarrel points (all classes), GIST-indexed wellstick_geom, stable stick_id via raw_intel.stick_id_map. Latest report per basin family only (superseded vintage slices stay in raw_intel). Economics are Novi pre-computed on a flat deck — a screen, not the authoritative deal value.

~317,758 rows | nightly (etl.refresh, 12/16) (also DROP+recreated by the quarterly intel reload) | reads: `curated.wells`, `raw_intel.econ_price_assumption`, `raw_intel.stick_id_map`, `raw_intel.well`, `raw_intel.well_completion`, `raw_intel.well_cost_summary`, `raw_intel.well_economics_summary`, `raw_intel.well_master`, `raw_intel.well_ml_score`, `raw_intel.well_rock_quality`, `raw_intel.wellbore` | consumers: erebor BOX pad workup + single-well lookup (stick names, Novi-vs-BOX cross-check); Novi tags/NPV no longer read by erebor

| column | type | description |
|---|---|---|
| `stick_id` | bigint | Stable unique id for this location. Always positive here (assigned from raw_intel.stick_id_map, so it survives quarterly Novi reloads). In erebor_locations, producing (PDP) rows instead use the negative of their API10. |
| `basin` | text | Basin slug: delaware or midland. |
| `report_version` | text | Novi Intelligence report vintage in share format, e.g. 2025Q3 (the old file-drop wrote 3Q25). |
| `category` | text | Location class: PDP = producing well, PUD = Novi base-case undrilled location, RES = emerging/resource (more speculative) location. |
| `src_layer` | text | Source report name in the Novi Snowflake share (e.g. basin_research__Delaware Basin__2025Q3); lineage only. |
| `unique_id` | text | Row identifier for joins/exports: 10-digit API number for PDP rows, Novi well name for PUD/RES rows. |
| `api10` | text | 10-digit API well number; populated for PDP rows only (undrilled PUD/RES have no API). Universal well key across the suite. |
| `pdp_in_warehouse` | boolean | TRUE when this PDP api10 also exists in curated.wells (the warehouse well header); FALSE/NULL means Novi lists a well the warehouse does not carry. |
| `phase` | text | Target phase label; constant Oil for this inventory (carried from the legacy layer). |
| `operator` | text | Operator name as reported by Novi (vendor spelling, not entity-normalized). |
| `formation` | text | Novi target formation name (vendor free text, UPPERCASE-ish). For grouping/filtering use curated.intel_formation_blueox, not this. |
| `county` | text | County name from the Novi share. |
| `pad_name` | text | Novi DSU pad name. Share gap: populated only for Delaware PUD (BASE_CASE) as of 2025Q3; NULL elsewhere. |
| `fp_year` | integer | First-production year for PDP wells; 2050 placeholder for undrilled PUD/RES (the share has no planned TIL dates). |
| `tvd` | double precision | True vertical depth at total depth, ft. |
| `md` | double precision | Measured depth at total depth, ft. |
| `ll_ft` | double precision | Lateral length, ft. |
| `prop_load` | double precision | Planned proppant loading, lb per lateral ft. NULL for PDP (the share carries completion data for planned wells only). |
| `spacing_s` | double precision | Novi ML spacing sensitivity SCORE (signed, unitless) -- NOT a spacing footage. Per-bench spacing footage is user-set in the apps. |
| `spacing_t` | text | Novi ML spacing tier LABEL (Tier-1..Tier-4) -- NOT footage. Tier-1 = least spacing-degraded. |
| `deplet_s` | double precision | Novi ML prior-depletion score (signed, unitless); how much offset production has drained this location. |
| `deplet_t` | text | Novi depletion tier: Tier-1..Tier-4 where Tier-4 = most depleted (drained by offsets); also No Depletion. Drives the erebor depletion filter. |
| `complet_s` | double precision | Novi ML completion-design score (signed, unitless). |
| `complet_t` | text | Novi ML completion tier label (Tier-1..Tier-4). |
| `rqs` | double precision | Novi ML rock-quality score (signed, unitless), oil stream. |
| `rqt` | text | Novi ML rock-quality tier label (Tier-1..Tier-4). |
| `oil_eur` | double precision | Novi 30-yr oil EUR, bbl (30-yr is the only horizon in the share). Vendor forecast, not the suite's 50-yr technical EUR. |
| `gas_eur` | double precision | Novi 30-yr wet-gas EUR, Mcf. |
| `dgas_eur` | double precision | Novi 30-yr dry (residue) gas EUR, Mcf. |
| `ngl_eur` | double precision | Novi 30-yr NGL EUR, bbl. |
| `water_eur` | double precision | Novi 30-yr produced-water volume, bbl. |
| `oil_ip` | double precision | Novi initial oil rate, bbl/d. |
| `gas_ip` | double precision | Novi initial wet-gas rate, Mcf/d. |
| `dgas_ip` | double precision | Novi initial dry-gas rate, Mcf/d. |
| `ngl_ip` | double precision | Novi initial NGL rate, bbl/d. |
| `water_ip` | double precision | Novi initial water rate, bbl/d. |
| `ngl_yield` | double precision | Novi NGL yield assumption, bbl NGL per MMcf gas (basin-typical 100-150; an input, not derived from the EUR columns). |
| `ngl_shrink` | double precision | Novi gas shrink assumption (fraction of wet gas lost to processing). |
| `npv5` | double precision | Novi pre-computed NPV at 5% discount, USD, flat price deck. Vendor SCREEN only -- never authoritative economics (economics live downstream of the export). |
| `npv10` | double precision | Novi pre-computed NPV at 10% discount, USD, flat deck. Vendor screen, not authoritative. |
| `npv15` | double precision | Novi pre-computed NPV at 15% discount, USD, flat deck. Vendor screen, not authoritative. |
| `npv20` | double precision | Novi pre-computed NPV at 20% discount, USD, flat deck. Vendor screen, not authoritative. |
| `npv25` | double precision | Novi pre-computed NPV at 25% discount, USD, flat deck. Vendor screen, not authoritative. |
| `pv5` | double precision | Novi pre-computed present value at 5% discount, USD (companion to npv5). Vendor screen, not authoritative. |
| `pv10` | double precision | Novi pre-computed present value at 10% discount, USD. Vendor screen, not authoritative. |
| `pv15` | double precision | Novi pre-computed present value at 15% discount, USD. Vendor screen, not authoritative. |
| `pv20` | double precision | Novi pre-computed present value at 20% discount, USD. Vendor screen, not authoritative. |
| `pv25` | double precision | Novi pre-computed present value at 25% discount, USD. Vendor screen, not authoritative. |
| `npv5_be` | double precision | Novi breakeven flat oil price at which NPV-5 = 0, USD/bbl. Vendor screen. |
| `npv10_be` | double precision | Novi breakeven flat oil price at which NPV-10 = 0, USD/bbl. Vendor screen. |
| `npv15_be` | double precision | Novi breakeven flat oil price at which NPV-15 = 0, USD/bbl. Vendor screen. |
| `npv20_be` | double precision | Novi breakeven flat oil price at which NPV-20 = 0, USD/bbl. Vendor screen. |
| `npv25_be` | double precision | Novi breakeven flat oil price at which NPV-25 = 0, USD/bbl. Vendor screen. |
| `be_1yr` | double precision | Novi 1-yr breakeven oil price (flat WTI needed for payout within 1 yr), USD/bbl. Vendor screen. |
| `be_2yr` | double precision | Novi 2-yr breakeven oil price (flat WTI needed for payout within 2 yr), USD/bbl. Vendor screen. |
| `be_3yr` | double precision | Novi 3-yr breakeven oil price (flat WTI needed for payout within 3 yr), USD/bbl. Vendor screen. |
| `irr_pct` | double precision | Novi IRR normalized to PERCENT. The share's IRR unit is inconsistent by (basin, category) slice, so a per-slice median calibration applies x10000 (slice median \|irr\| < 0.05) or x100. Vendor screen; see irr_pct_raw for the source value. |
| `irr_pct_raw` | double precision | IRR exactly as delivered in the Snowflake share (fraction on some slices, fraction/100 on others -- raised with Novi). Audit trail behind the calibrated irr_pct. |
| `pp_months` | double precision | Novi payback period, months. Vendor screen. |
| `ttpt` | double precision | Novi time to double payback (2x payout), months (share double_payback_months). Vendor screen. |
| `dc_cost` | double precision | Novi total drill + complete cost, USD. Vendor screen. |
| `dcet_cost` | double precision | Novi total drill, complete, equip + tie-in cost, USD. Vendor screen. |
| `norm_dc` | double precision | Novi drill + complete cost normalized per lateral ft, USD/ft. Vendor screen. |
| `norm_dcet` | double precision | Novi DCET cost normalized per lateral ft, USD/ft. Vendor screen. |
| `wti_price` | double precision | Flat WTI oil price behind the Novi economics, USD/bbl (from the report price deck). |
| `hh_price` | double precision | Flat Henry Hub gas price behind the Novi economics, USD/MMBtu. |
| `ngl_price` | double precision | Flat NGL price behind the Novi economics, USD/bbl. |
| `wti_diff` | double precision | Oil price differential vs WTI in the Novi deck, USD/bbl. |
| `hh_diff` | double precision | Gas price differential vs Henry Hub in the Novi deck, USD/MMBtu. |
| `has_econ` | text | Yes/No: whether a Novi economics row exists for this location. |
| `conf_int` | double precision | Always NULL: the Snowflake share has no confidence-interval source. Column retained so the sql/12 output contract is unchanged. |
| `pad_npv25` | numeric | Pad-level NPV-25 rollup, USD: SUM of member-stick npv25 per (report, pad_name). Delaware PUD pads only as of 2025Q3 (pad_name share gap). Vendor screen. |
| `subbasin` | text | Novi subbasin name (e.g. Delaware, Midland). |
| `heel_lat` | double precision | Heel point latitude, WGS84 decimal degrees (gunbarrel endpoint). |
| `heel_lon` | double precision | Heel point longitude, WGS84 decimal degrees. |
| `midpoint_lat` | double precision | Lateral midpoint latitude, WGS84 decimal degrees. |
| `midpoint_lon` | double precision | Lateral midpoint longitude, WGS84 decimal degrees. |
| `bh_lat` | double precision | Bottom-hole latitude, WGS84 decimal degrees. |
| `bh_lon` | double precision | Bottom-hole longitude, WGS84 decimal degrees. |
| `wellstick_geom` | geometry(Geometry,4326) | Lateral stick geometry (LINESTRING, EPSG:4326) from the share WKT. GIST-indexed; the map/selection geometry. |

### `curated.intel_pad_geom` (materialized view)

Novi Intelligence pad/DSU polygons, one row per (basin, pad_key) from curated.intel_pad_member. In-polygon pads carry Novi's own drawn DSU polygon (raw_novi_intel.pads, same vintage; geom_source novi_polygon); stray groups and names without a polygon carry the member-stick convex hull + 330 ft geodesic (stick_hull_330ft, sql/45 calibration: median area ratio 1.02 vs legacy Novi polygons). Novi stacks pads per bench set over shared acreage, so polygons overlap by design. Only pads with at least one stick — every Novi DSU polygon, stick or not, stays in raw_novi_intel.pads. Quarterly only; DROP-CASCADEs with intel_locations and with a sql/11 rebuild; rebuilt by scripts.apply_intel_pad_geom. sql/67 (supersedes sql/46).

~13,313 rows | quarterly (Novi intel reload chain) | reads: `curated.intel_locations`, `curated.intel_pad_member`, `raw_novi_intel.pads` | consumers: erebor Highgrade choropleth + per-DSU gunbarrel (pad polygons)

| column | type | description |
|---|---|---|
| `basin` | text |  |
| `pad_key` | text | Pad identifier (see curated.intel_pad_member.pad_key). Unique per basin. |
| `pad_name` | text |  |
| `pad_part` | integer |  |
| `n_parts` | integer |  |
| `n_sticks` | bigint | Member sticks (PUD + RES) with geometry; n_pud + n_res. |
| `n_pud` | bigint |  |
| `n_res` | bigint |  |
| `acres` | double precision | Geodesic area of geom in acres (Novi's polygon, or the derived hull + 330 ft) — erebor Highgrade per-acre values divide by this. |
| `geom_source` | text | Provenance of geom: novi_polygon (Novi-drawn DSU polygon of report_version) or stick_hull_330ft (derived: member-stick hull + 330 ft). |
| `report_version` | text | Novi vintage of the member sticks (and of the polygon when geom_source = novi_polygon). |
| `geom` | geometry |  |

### `curated.intel_pad_member` (materialized view)

Padded Novi Intelligence sticks (latest vintage, PUD + RES with geometry) mapped to a pad. Rule (sql/67, Michael 2026-10-20): a stick whose midpoint lies within its named Novi DSU polygon of the same vintage (raw_novi_intel.pads, +330 ft geodesic) -> pad_key = pad_name; same-name sticks outside it (Novi reuses Delaware names, mostly WDFD groups) -> 1-mile single-linkage groups keyed pad_name || ' [stray k/n]'; names with no polygon in the vintage -> sql/46 keys (pad_name, or pad_name || ' [k/n]'). Quarterly only; DROP-CASCADEs with intel_locations and with a sql/11 rebuild; rebuilt by scripts.apply_intel_pad_geom. sql/67 (supersedes sql/46).

~187,128 rows | quarterly (Novi intel reload chain) | reads: `curated.intel_locations`, `raw_novi_intel.pads` | consumers: erebor Highgrade per-pad BOX aggregation + pad workup (stick_id -> pad_key)

| column | type | description |
|---|---|---|
| `stick_id` | bigint |  |
| `basin` | text |  |
| `pad_name` | text |  |
| `pad_key` | text | Pad identifier, unique per basin: pad_name for sticks inside Novi's polygon; pad_name \|\| ' [stray k/n]' for same-name sticks outside it; sql/46 keys when the name has no polygon. Join key to curated.intel_pad_geom (basin, pad_key). |
| `pad_part` | integer | Group number within pad_name: 1 = the in-polygon pad when there is one, then stray groups by size (ties -> lowest stick_id). |
| `n_parts` | integer | Number of separate groups Novi's pad_name spans (in-polygon pad + stray groups); > 1 means Novi reused the name. |
| `member_rule` | text | in_novi_polygon \| stray_cluster (name has a polygon, stick outside it) \| no_polygon_cluster (no polygon for the name in this vintage — sql/46 fallback). |

### `curated.producing_reference` (materialized view)

Producing curated wells (first_production_date NOT NULL, delaware/midland, mapped bench), one row per api10, pre-buffered into a +/-150 ft corridor and GiST-indexed. The spatial system of record for PUD reconciliation (curated.reconciled_inventory) and the sql/23 TVD audit: realized = co-extent overlap in-corridor, same bench, TVD-guarded. Refreshed nightly by etl.refresh / curated.refresh_all().

~61,948 rows | nightly (etl.refresh, 5/16) | reads: `curated.formation_blueox`, `curated.wells`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | Universal well key (Novi 10-digit API); unique index supports REFRESH CONCURRENTLY. |
| `geom` | geometry | Wellstick LINESTRING (4326) from curated.wells; GiST-indexed to drive the <-> KNN depth profile in sql/23. |
| `corridor` | geometry | Lateral buffered +/-150 ft (46 m on the geography, stored as geometry), GiST-indexed. Realization is co-extent OVERLAP of a PUD inside this corridor - never min distance, which false-positives on toe-to-heel laterals. |
| `basin` | text | Blue Ox basin token (delaware or midland) from curated.formation_blueox. |
| `code` | text | Blue Ox bench code from curated.formation_blueox (pre-TVD-correction); NOT NULL by filter - same-bench is required for a reconciliation match. |
| `tvd` | integer | True vertical depth, ft (curated.wells.tvd_ft); input to the sql/21 TVD guard and the sql/23 depth bands. |
| `survey_planned` | boolean | TRUE = directional survey on file is the pre-drill plan, so tvd is provisional and will move when the actual survey lands; ~44% of NM producers, ~0% TX. Flags matches resting on permit depths. |
| `first_production_date` | date | First production date (Novi preferred, Enverus fallback); NOT NULL by definition - this matview is the producing population. |
| `operator` | character varying(64) | Current operator (curated.wells.current_operator). |
| `ll_ft` | integer | Completed lateral length, ft (curated.wells.lateral_length_ft); denominator context for overlap fractions. |

### `curated.production` (materialized view)

Well-month production actuals from raw_novi.WellMonths (soft-deleted rows excluded), ~5M rows. Grain: one row per well-month; key (api10, prod_year, prod_month). Refreshed nightly by etl.refresh via curated.refresh_all(), per-view with settle().

~5,296,780 rows | nightly (etl.refresh, 8/16) | reads: `raw_novi.WellMonths`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id (Novi convention) - the universal well key across the suite. Joins curated.wells.api10; Novi-Enverus join is LEFT(api14,10) = api10. |
| `prod_year` | integer | Calendar year of the production month; part of the composite key (api10, prod_year, prod_month). |
| `prod_month` | integer | Calendar month (1-12) of the production month; part of the composite key. |
| `prod_date` | date | First day of the production month (date form of prod_year/prod_month). |
| `operator` | character varying(64) | Operator of record for THIS month. Novi tracks operator per-month, so a well's operator changes mid-history when it is sold. |
| `operator_entity` | character varying(64) | Novi parent-entity roll-up of the monthly operator (aggregates subsidiaries to the corporate parent). |
| `months_on_production` | integer | Months since first production, 1-indexed (MoP 1 = first-production month). The type-curve alignment axis - wells align on MoP, not calendar date. |
| `producing_days` | integer | Days the well actually produced in the month. Month-1 exception: the partial first-prod month uses producing_days as the rate denominator; later months use calendar days. |
| `cumulative_producing_days` | integer | Running total of producing_days since first production, days. |
| `oil_per_day_bbl` | double precision | Oil rate, bbl/d, CALENDAR-day denominator (Novi OilPerDay) - the fitting/aggregation convention; month-1 exception uses producing_days for the partial first month. |
| `oil_per_month_bbl` | integer | Oil volume produced in the month, bbl. |
| `cumulative_oil_bbl` | integer | Cumulative oil from first production through this month, bbl. |
| `gas_per_day_mcf` | double precision | Gas rate, Mcf/d, calendar-day denominator (month-1 exception: producing_days). Gas commonly peaks ~4 months after oil - anchor gas fits on the gas peak, not the oil peak. |
| `gas_per_month_mcf` | integer | Gas volume produced in the month, Mcf. |
| `cumulative_gas_mcf` | integer | Cumulative gas from first production through this month, Mcf. |
| `water_per_day_bbl` | double precision | Water rate, bbl/d, calendar-day denominator (month-1 exception: producing_days). Water typically peaks in flowback - anchor water fits on its own peak. |
| `water_per_month_bbl` | integer | Water volume produced in the month, bbl. |
| `cumulative_water_bbl` | integer | Cumulative water from first production through this month, bbl. |
| `flared_gas_per_day_mcf` | double precision | Flared gas rate, Mcf/d, calendar-day denominator (Novi FlaredGasPerDay). |
| `flared_gas_per_month_mcf` | integer | Flared gas volume in the month, Mcf. |
| `cumulative_flared_gas_mcf` | integer | Cumulative flared gas from first production through this month, Mcf. |
| `basin` | character varying(36) | Novi basin label carried from WellMonths for filter-without-join (duplicated on curated.wells). |
| `subbasin` | character varying(36) | Novi sub-basin label (e.g. DELAWARE, MIDLAND, CENTRAL BASIN PLATFORM) carried from WellMonths. |
| `is_oil_proprietary` | boolean | TRUE when the month's oil volume came from Novi's proprietary production-sharing source rather than state filings. |
| `is_gas_proprietary` | boolean | TRUE when the month's gas volume came from Novi's proprietary production-sharing source rather than state filings. |
| `is_gas_flared_proprietary` | boolean | TRUE when the month's flared-gas volume came from Novi's proprietary production-sharing source rather than state filings. |
| `is_water_proprietary` | boolean | TRUE when the month's water volume came from Novi's proprietary production-sharing source rather than state filings. |

### `curated.production_combined` (view)

Regular VIEW (no storage, always fresh): production_normalized actuals UNION ALL production_forecast (Novi ML P50 tail) with an is_forecast flag - one continuous per-well well-month timeline. Key (api10, prod_year, prod_month); actual and forecast months are disjoint per well.

~0 rows | n/a (plain view, always current) | reads: `curated.production_forecast`, `curated.production_normalized`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id - universal well key; joins curated.wells.api10. |
| `prod_year` | integer | Calendar year of the production/forecast month; part of the composite key. |
| `prod_month` | integer | Calendar month (1-12); part of the composite key. |
| `prod_date` | date | First day of the month; per well, actuals then forecast form one contiguous date series. |
| `months_on_production` | integer | Months since first production, 1-indexed; contiguous across the actual-to-forecast seam (forecast rows continue the actuals MoP count). |
| `producing_days` | integer | Days actually produced in the month; populated on actual rows only, NULL on forecast rows. |
| `oil_per_day_bbl` | double precision | Oil rate, bbl/d, calendar-day basis; actual when is_forecast=FALSE (month-1 exception uses producing_days), Novi ML P50 projection when TRUE. |
| `gas_per_day_mcf` | double precision | Gas rate, Mcf/d, calendar-day basis; actual when is_forecast=FALSE, Novi ML P50 projection when TRUE. |
| `water_per_day_bbl` | double precision | Water rate, bbl/d, calendar-day basis; actual when is_forecast=FALSE, Novi ML P50 projection when TRUE. |
| `oil_per_month_bbl` | integer | Oil volume in the month, bbl (actual or Novi ML P50 forecast per is_forecast). |
| `gas_per_month_mcf` | integer | Gas volume in the month, Mcf (actual or Novi ML P50 forecast per is_forecast). |
| `water_per_month_bbl` | integer | Water volume in the month, bbl (actual or Novi ML P50 forecast per is_forecast). |
| `cumulative_oil_bbl` | integer | Cumulative oil through this month, bbl; forecast rows continue the actuals cumulative. |
| `cumulative_gas_mcf` | integer | Cumulative gas through this month, Mcf; forecast rows continue the actuals cumulative. |
| `cumulative_water_bbl` | integer | Cumulative water through this month, bbl; forecast rows continue the actuals cumulative. |
| `boe_per_day_bbl` | double precision | Synthetic BOE rate, bbl/d: oil + gas/6 (6:1 basis; water excluded); actual or forecast per is_forecast. |
| `boe_per_month_bbl` | numeric | Synthetic BOE volume in the month, bbl (oil + gas/6). |
| `cumulative_boe_bbl` | numeric | Cumulative synthetic BOE through this month, bbl (cum oil + cum gas/6). |
| `oil_per_day_per_1000ft` | double precision | Oil rate normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `gas_per_day_per_1000ft` | double precision | Gas rate normalized per lateral length, Mcf/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `water_per_day_per_1000ft` | double precision | Water rate normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `boe_per_day_per_1000ft` | double precision | BOE rate (oil + gas/6) per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_oil_per_1000ft` | numeric | Cumulative oil per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_gas_per_1000ft` | numeric | Cumulative gas per lateral length, Mcf per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_water_per_1000ft` | numeric | Cumulative water per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_boe_per_1000ft` | numeric | Cumulative BOE (oil + gas/6) per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `state_code` | integer | State FIPS code, carried from curated.wells. |
| `county_code` | character varying(5) | County FIPS code (5-char state+county), carried from curated.wells. |
| `county` | character varying(32) | County name, carried from curated.wells. |
| `basin` | character varying(36) | Novi basin label, carried from curated.wells. |
| `subbasin` | character varying(36) | Novi sub-basin label (DELAWARE / MIDLAND / CENTRAL BASIN PLATFORM), carried from curated.wells. |
| `formation` | character varying(64) | RAW Novi formation string (free-text UPPERCASE). For grouping/filtering use formation_blueox (via curated.wells_enriched), never this column. |
| `lateral_length_ft` | integer | Completed lateral length, ft, from curated.wells; denominator of every per-1,000-ft column. |
| `first_production_date` | date | Well-level first production date, from curated.wells. |
| `first_completion_date` | date | Well-level first completion date, from curated.wells; basis for the vintage columns. |
| `first_completion_year` | integer | Calendar year of first_completion_date. |
| `completion_vintage_bucket` | text | Completion vintage cohort bucket: pre-2017 / 2017-2019 / 2020-2022 / 2023+; NULL when first_completion_date is NULL. |
| `lateral_length_class` | text | Lateral length bucket, ft: <5000 / 5000-7499 / 7500-9999 / 10000-14999 / 15000+; NULL when lateral_length_ft is missing or <= 0. |
| `is_forecast` | boolean | FALSE = actual (production_normalized, from Novi WellMonths); TRUE = Novi ML P50 projection (production_forecast). Forecast rows begin the month after the well's last actual. |

### `curated.production_forecast` (materialized view)

Novi ML P50 forecast tail (raw_novi.ForecastWellMonths, IsForecasted=TRUE, ~17M rows) JOINed to curated.wells and normalized per 1,000 ft; column-identical to production_normalized for clean UNION. Key (api10, prod_year, prod_month); MoP 1-600. Nightly refresh is gated on ForecastWellMonths source change and runs LAST.

~17,308,022 rows | nightly (etl.refresh, 16/16) — refresh gated on source change | reads: `curated.wells`, `raw_novi.ForecastWellMonths` | consumers: anduin (Novi ML forecast overlay)

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id - universal well key; joins curated.wells.api10. |
| `prod_year` | integer | Calendar year of the forecast month, derived from ForecastWellMonths Date; part of the composite key. |
| `prod_month` | integer | Calendar month (1-12) of the forecast month, derived from Date; part of the composite key. |
| `prod_date` | date | First day of the forecast month. |
| `months_on_production` | integer | Months since first production, 1-indexed, continuing the actuals count; forecast rows start the month AFTER the well's last actual, so low-MoP forecast population is sparse. |
| `producing_days` | integer | Always NULL - ForecastWellMonths has no producing-days analog; column kept for parity with production_normalized so the UNION in production_combined stays clean. |
| `oil_per_day_bbl` | double precision | Forecast oil rate, bbl/d, calendar-day basis - Novi ML P50 projection, not an actual. |
| `gas_per_day_mcf` | double precision | Forecast gas rate, Mcf/d, calendar-day basis - Novi ML P50 projection. |
| `water_per_day_bbl` | double precision | Forecast water rate, bbl/d, calendar-day basis - Novi ML P50 projection. |
| `oil_per_month_bbl` | integer | Forecast oil volume in the month, bbl (integer-truncated in the Novi source). |
| `gas_per_month_mcf` | integer | Forecast gas volume in the month, Mcf (integer-truncated in the Novi source). |
| `water_per_month_bbl` | integer | Forecast water volume in the month, bbl (integer-truncated in the Novi source). |
| `cumulative_oil_bbl` | integer | Forecast cumulative oil through this month, bbl, continuing from the actuals history. |
| `cumulative_gas_mcf` | integer | Forecast cumulative gas through this month, Mcf, continuing from the actuals history. |
| `cumulative_water_bbl` | integer | Forecast cumulative water through this month, bbl, continuing from the actuals history. |
| `boe_per_day_bbl` | double precision | Forecast synthetic BOE rate, bbl/d: oil + gas/6 (6:1 basis; water excluded). |
| `boe_per_month_bbl` | numeric | Forecast synthetic BOE volume in the month, bbl (oil + gas/6). |
| `cumulative_boe_bbl` | numeric | Forecast cumulative synthetic BOE, bbl (cum oil + cum gas/6). |
| `oil_per_day_per_1000ft` | double precision | Forecast oil rate normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `gas_per_day_per_1000ft` | double precision | Forecast gas rate normalized per lateral length, Mcf/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `water_per_day_per_1000ft` | double precision | Forecast water rate normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `boe_per_day_per_1000ft` | double precision | Forecast BOE rate (oil + gas/6) per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_oil_per_1000ft` | numeric | Forecast cumulative oil per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_gas_per_1000ft` | numeric | Forecast cumulative gas per lateral length, Mcf per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_water_per_1000ft` | numeric | Forecast cumulative water per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_boe_per_1000ft` | numeric | Forecast cumulative BOE (oil + gas/6) per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `state_code` | integer | State FIPS code, carried from curated.wells (identical derivation to production_normalized for cohort alignment). |
| `county_code` | character varying(5) | County FIPS code (5-char state+county), carried from curated.wells. |
| `county` | character varying(32) | County name, carried from curated.wells. |
| `basin` | character varying(36) | Novi basin label, carried from curated.wells. |
| `subbasin` | character varying(36) | Novi sub-basin label (DELAWARE / MIDLAND / CENTRAL BASIN PLATFORM), carried from curated.wells. |
| `formation` | character varying(64) | RAW Novi formation string (free-text UPPERCASE). For grouping/filtering use formation_blueox (via curated.wells_enriched), never this column. |
| `lateral_length_ft` | integer | Completed lateral length, ft, from curated.wells; denominator of every per-1,000-ft column. |
| `first_production_date` | date | Well-level first production date, from curated.wells. |
| `first_completion_date` | date | Well-level first completion date, from curated.wells; basis for the vintage columns. |
| `first_completion_year` | integer | Calendar year of first_completion_date. |
| `completion_vintage_bucket` | text | Completion vintage cohort bucket: pre-2017 / 2017-2019 / 2020-2022 / 2023+; NULL when first_completion_date is NULL. |
| `lateral_length_class` | text | Lateral length bucket, ft: <5000 / 5000-7499 / 7500-9999 / 10000-14999 / 15000+; NULL when lateral_length_ft is missing or <= 0. |

### `curated.production_normalized` (materialized view)

Actuals well-months: curated.production INNER JOIN curated.wells, adding BOE (oil + gas/6) and per-1,000-ft normalized rates plus cohort keys. Grain well-month; key (api10, prod_year, prod_month); MoP filtered 1-600. Refreshed nightly by etl.refresh after wells and production.

~5,307,841 rows | nightly (etl.refresh, 10/16) | reads: `curated.production`, `curated.wells` | consumers: anduin type-curve fitting

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id - universal well key; joins curated.wells.api10. |
| `prod_year` | integer | Calendar year of the production month; part of the composite key. |
| `prod_month` | integer | Calendar month (1-12) of the production month; part of the composite key. |
| `prod_date` | date | First day of the production month. |
| `months_on_production` | integer | Months since first production, 1-indexed (MoP 1 = first-prod month); the type-curve alignment axis. Rows restricted to MoP 1-600. |
| `producing_days` | integer | Days actually produced in the month. Month-1 exception: partial first-prod month uses producing_days as the rate denominator. |
| `oil_per_day_bbl` | double precision | Oil rate, bbl/d, calendar-day denominator (pass-through from curated.production; month-1 exception uses producing_days). |
| `gas_per_day_mcf` | double precision | Gas rate, Mcf/d, calendar-day denominator (pass-through; month-1 exception uses producing_days). |
| `water_per_day_bbl` | double precision | Water rate, bbl/d, calendar-day denominator (pass-through; month-1 exception uses producing_days). |
| `oil_per_month_bbl` | integer | Oil volume in the month, bbl. |
| `gas_per_month_mcf` | integer | Gas volume in the month, Mcf. |
| `water_per_month_bbl` | integer | Water volume in the month, bbl. |
| `cumulative_oil_bbl` | integer | Cumulative oil through this month, bbl. |
| `cumulative_gas_mcf` | integer | Cumulative gas through this month, Mcf. |
| `cumulative_water_bbl` | integer | Cumulative water through this month, bbl. |
| `boe_per_day_bbl` | double precision | Synthetic BOE rate, bbl/d: oil_per_day_bbl + gas_per_day_mcf/6 (6:1 Mcf:bbl basis; water excluded). |
| `boe_per_month_bbl` | numeric | Synthetic BOE volume in the month, bbl (oil + gas/6). |
| `cumulative_boe_bbl` | numeric | Cumulative synthetic BOE through this month, bbl (cum oil + cum gas/6). |
| `oil_per_day_per_1000ft` | double precision | Oil rate normalized per lateral length, bbl/d per 1,000 ft (rate x 1000 / lateral_length_ft); NULL when lateral_length_ft is missing or <= 0. |
| `gas_per_day_per_1000ft` | double precision | Gas rate normalized per lateral length, Mcf/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `water_per_day_per_1000ft` | double precision | Water rate normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `boe_per_day_per_1000ft` | double precision | BOE rate (oil + gas/6) normalized per lateral length, bbl/d per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_oil_per_1000ft` | numeric | Cumulative oil normalized per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_gas_per_1000ft` | numeric | Cumulative gas normalized per lateral length, Mcf per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_water_per_1000ft` | numeric | Cumulative water normalized per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `cumulative_boe_per_1000ft` | numeric | Cumulative BOE (oil + gas/6) normalized per lateral length, bbl per 1,000 ft; NULL when lateral_length_ft is missing or <= 0. |
| `state_code` | integer | State FIPS code - cohort key carried from curated.wells so aggregations avoid a re-JOIN. |
| `county_code` | character varying(5) | County FIPS code (5-char state+county), carried from curated.wells. |
| `county` | character varying(32) | County name, carried from curated.wells. |
| `basin` | character varying(36) | Novi basin label, carried from curated.wells. |
| `subbasin` | character varying(36) | Novi sub-basin label (DELAWARE / MIDLAND / CENTRAL BASIN PLATFORM), carried from curated.wells. |
| `formation` | character varying(64) | RAW Novi formation string (free-text UPPERCASE, e.g. SPRABERRY - no Y). For grouping/filtering use formation_blueox (via curated.wells_enriched), never this column. |
| `lateral_length_ft` | integer | Completed lateral length, ft, from curated.wells; the denominator of every per-1,000-ft column. |
| `first_production_date` | date | Well-level first production date, from curated.wells. |
| `first_completion_date` | date | Well-level first completion date, from curated.wells; basis for the vintage columns. |
| `first_completion_year` | integer | Calendar year of first_completion_date. |
| `completion_vintage_bucket` | text | Completion vintage cohort bucket: pre-2017 / 2017-2019 / 2020-2022 / 2023+; NULL when first_completion_date is NULL. |
| `lateral_length_class` | text | Lateral length bucket, ft: <5000 / 5000-7499 / 7500-9999 / 10000-14999 / 15000+; NULL when lateral_length_ft is missing or <= 0. |

### `curated.reconciled_inventory` (materialized view)

Every Novi stick (PUD = BASE_CASE and RES = EMERGING; D117, sql/68 supersedes sql/21) reconciled against producing curated wells by co-extent overlap + same (corrected) formation_blueox-or-depth + TVD consistency. status in (realized_drift, realized_phantom, remaining_pud, conflict): realized is split by the realizing well's vintage — drift = online after the vintage (real stick->PDP), phantom = online before it (Novi listed an already-drilled slot). remaining_pud is the legacy label for "unrealized" and applies to RES sticks too. matched_api10 / match_overlap / matched_first_prod record the realizing well; matched_survey_planned flags realizations resting on a provisional permit survey (mostly NM). category = Novi's tag, carried for audit splits only (D117: it decides nothing). Keyed on stick_id; one row per mapped Novi stick with geometry. The reverse pass (producing wells with no stick, formerly curated.net_new_pdp, sql/25) is retired. Refresh as wells come online.

~252,131 rows | quarterly (Novi intel reload chain) | reads: `curated.formation_blueox_tvd`, `curated.intel_formation_blueox`, `curated.intel_locations`, `curated.producing_reference` | consumers: Novi comparison only: the Novi accuracy matviews (sql/38, sql/43) and erebor's Accuracy tab (which Novi stick a well realized). Locations are BOX sticks; their status is curated.box_location_status

| column | type | description |
|---|---|---|
| `stick_id` | bigint | Novi stick id (curated.intel_locations.stick_id, PUD and RES — D117, sql/68); unique key. |
| `basin_blueox` | text | Basin slug: delaware or midland. |
| `formation_blueox` | text | Blue Ox bench code of the PUD (from curated.intel_formation_blueox); the same-bench test of the match. |
| `matched_api10` | character varying | api10 of the best-overlap producing well realizing this stick; NULL when no producing lateral covers > 5%. |
| `matched_survey_planned` | boolean | TRUE = the realizing well is still on a pre-drill (permit) directional survey, so the TVD confirmation is provisional (mostly NM); recheck when the actual survey files. |
| `match_overlap` | numeric | Fraction (0-1) of the PUD lateral lying inside the best producing well's +/-150 ft corridor -- co-extent overlap, NOT min-distance. >= 0.5 realizes the PUD. |
| `n_overlapping` | bigint | Count of producing wells each covering >= 50% of the PUD; >= 2 forces status = conflict (re-frac / ambiguous). |
| `matched_first_prod` | date | First production date of the realizing well; splits realized into drift (after the Novi vintage) vs phantom (before it). |
| `status` | text | Reconciliation status (any Novi stick, D117; remaining_pud is the legacy label for unrealized): remaining_pud + conflict = the DRILLABLE remaining inventory; realized_drift (drilled since the Novi vintage) and realized_phantom (already drilled before it) are NOT drillable. The reverse pass (producers Novi missed, formerly curated.net_new_pdp) is retired. |
| `category` | text | Novi's tag of the stick (PUD = BASE_CASE, RES = EMERGING), for audit splits only. D117: BOX and the apps do not key on it. |

### `curated.type_curve_cohorts` (materialized view)

Pre-aggregated type-curve cohorts over production_normalized: one row per (state_code, county_code, formation, completion_vintage_bucket, months_on_production), MoP 1-240. SPE percentile orientation (P10 = HIGH case, P90 = LOW; flipped 2026-07-10). Nightly etl.refresh.

~190,083 rows | nightly (etl.refresh, 11/16) | reads: `curated.production_normalized` | consumers: legacy delaware_basin_eval

| column | type | description |
|---|---|---|
| `state_code` | integer | Cohort key: state FIPS code. |
| `county_code` | character varying(5) | Cohort key: county FIPS code (5-char state+county). |
| `formation` | character varying(64) | Cohort key: RAW Novi formation string (free-text) - NOT formation_blueox; blueox-grain cohorts must be computed upstream via wells_enriched. |
| `completion_vintage_bucket` | text | Cohort key: completion vintage bucket (pre-2017 / 2017-2019 / 2020-2022 / 2023+). |
| `months_on_production` | integer | Cohort key: months since first production, 1-indexed; capped at 1-240 (20 yr) - beyond that samples are too sparse for fitting. |
| `well_months` | bigint | Sample size: count of well-month rows aggregated in this cohort x MoP cell. |
| `well_count` | bigint | Sample size: distinct wells contributing at this MoP. Filter on this for a statistical floor (e.g. >= 10) before treating the cell as a type curve. |
| `p10_oil_per_day_per_1000ft` | double precision | P10 oil rate (SPE: HIGH case, 10% chance of exceeding), bbl/d per 1,000 ft. |
| `p25_oil_per_day_per_1000ft` | double precision | P25 oil rate (SPE: upper quartile), bbl/d per 1,000 ft. |
| `p50_oil_per_day_per_1000ft` | double precision | Median oil rate, bbl/d per 1,000 ft - the primary type-curve series. |
| `p75_oil_per_day_per_1000ft` | double precision | P75 oil rate (SPE: lower quartile), bbl/d per 1,000 ft. |
| `p90_oil_per_day_per_1000ft` | double precision | P90 oil rate (SPE: LOW case, 90% chance of exceeding), bbl/d per 1,000 ft. |
| `mean_oil_per_day_per_1000ft` | double precision | Arithmetic mean oil rate, bbl/d per 1,000 ft; skews above p50 in right-tailed cohorts. |
| `p10_boe_per_day_per_1000ft` | double precision | P10 BOE rate (oil + gas/6; SPE: HIGH case), bbl/d per 1,000 ft. |
| `p25_boe_per_day_per_1000ft` | double precision | P25 BOE rate (SPE: upper quartile), bbl/d per 1,000 ft. |
| `p50_boe_per_day_per_1000ft` | double precision | Median BOE rate (oil + gas/6), bbl/d per 1,000 ft - secondary series for gas-weighted cohorts. |
| `p75_boe_per_day_per_1000ft` | double precision | P75 BOE rate (SPE: lower quartile), bbl/d per 1,000 ft. |
| `p90_boe_per_day_per_1000ft` | double precision | P90 BOE rate (SPE: LOW case), bbl/d per 1,000 ft. |
| `mean_boe_per_day_per_1000ft` | double precision | Arithmetic mean BOE rate (oil + gas/6), bbl/d per 1,000 ft. |
| `p50_gas_per_day_per_1000ft` | double precision | Median gas rate, Mcf/d per 1,000 ft. Median only by design; other gas percentiles compute on the fly from production_normalized. |
| `p50_water_per_day_per_1000ft` | double precision | Median water rate, bbl/d per 1,000 ft. Median only by design. |
| `p50_cum_oil_per_1000ft` | double precision | Median cumulative oil at this MoP, bbl per 1,000 ft - cohort EUR sanity check (raw technical integral; no economic limit anywhere). |
| `p50_cum_boe_per_1000ft` | double precision | Median cumulative BOE (oil + gas/6) at this MoP, bbl per 1,000 ft. |

### `curated.water_data_quality` (materialized view)

Per-well water-stream provenance: measured vs vendor-calculated water, one row per api10 in curated.production. TX RRC has no monthly well-level water -- vendors backfill a static WOR from an initial filing (water = k*oil; 83.6% of TX public-water horizontals FP>=2019 have WOR CV < 2% over mop 1-24), while operator-share months (production.is_water_proprietary) and NM C-115 water are real. Signals: water_prop_share + wor_cv over mop 1-24 (oil>0 AND water>0 months). Labels, in this order: insufficient (<6 usable months) / measured (prop_share>=0.9) / calculated (prop_share<=0.1 AND wor_cv<0.05: water tied to oil) / calculated (prop_share<=0.1 AND n_wgr_months>=6 AND wgr_cv<0.01: water tied to GAS, v2 2026-12-25) / measured (wor_cv>=0.15) / indeterminate. water_calc_basis says which test called it calculated. wor_total_24 (v3 2026-12-28) = total water / total oil over the same months, the number BOX and deal-intake cap their water analogs on (15); information only here, no label reads it. Convention 2026-08-17: FLAG-ONLY surfacing -- apps badge and filter, nothing excluded by default. Piecewise-flat re-filed WORs can escape to indeterminate/measured (known v1 limit). No state column by design -- join wells_enriched. Nightly refresh after curated.production. sql/41.

~66,807 rows | nightly (etl.refresh, 9/16) | reads: `curated.production` | consumers: anduin water-provenance badge / filter (synced to its wells); BOX and deal-intake water apply the same rule themselves (box/water11)

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API well key; one row per distinct api10 in curated.production. PK / unique index. |
| `n_prod_months` | bigint | All production months on file for the well (any mop, any volumes) -- context only. |
| `n_wor_months` | bigint | Months usable for WOR stats: months_on_production 1-24 with oil>0 AND water>0. <6 => water_source=insufficient. |
| `water_prop_share` | numeric | Share of usable months flagged is_water_proprietary (Novi operator production share = real measured water). NULL when n_wor_months=0. |
| `wor_mean` | double precision | Mean monthly WOR (water_per_month_bbl / oil_per_month_bbl) over usable months, bbl/bbl. |
| `wor_median` | double precision | Median monthly WOR over usable months, bbl/bbl. |
| `wor_cv` | double precision | Coefficient of variation of monthly WOR (stddev/mean) over usable months. ~0 = water is a fixed multiple of oil (vendor-calculated); measured water runs ~0.4-0.5. |
| `water_source` | text | Classification of record (2026-08-17; v2 2026-12-25 adds water tied to gas as calculated): insufficient \| measured \| calculated \| indeterminate. Flag-only convention -- consumers badge/filter, never auto-exclude. |
| `n_wgr_months` | bigint | Months usable for the water / gas test: months_on_production 1-24 with gas >= 500 mcf AND water > 0. |
| `wgr_mean` | double precision | Mean monthly water / gas (water_per_month_bbl / gas_per_month_mcf) over those months, bbl/mcf. 0.970 = the vendor allocation on most Texas Delaware wells. |
| `wgr_cv` | double precision | Coefficient of variation of monthly water / gas (stddev/mean) over those months. ~0 = water is a fixed multiple of gas (vendor-calculated); with n_wgr_months >= 6 and water_prop_share <= 0.1, below 0.01 => water_source=calculated. |
| `water_calc_basis` | text | Which test called the water calculated: oil (flat water / oil) \| gas (flat water / gas). NULL unless water_source=calculated. |
| `wor_total_24` | double precision | Total water / total oil over the usable WOR months (months_on_production 1-24 with oil>0 AND water>0), bbl/bbl: SUM(water) / SUM(oil), not the mean of the monthly ratio. Same number as box/water11 wor_total; BOX and deal-intake leave a well above 15 out of their water analogs. Information only in this matview: no label reads it and nothing is excluded by it. NULL when n_wor_months=0. |

### `curated.well_lateral_survey` (materialized view)

One row per surveyed well (api10, Permian-wide): the lateral's TVD path from raw_novi.DirectionalSurveys — heel / mid / toe TVD, station TVD p10/p50/p90 and range, KB elevation, and the station path as a LINESTRING Z (lon, lat, TVD ft). Lateral span = perforation top -> bottom when Novi ships both (lateral_basis perfs), else landing point -> bottom hole (lp_bhl). Source-faithful: planned surveys (wells_enriched.directional_survey_is_planned) carry the PLAN and stay rule-15 suspect — join the flag downstream. Nightly, gated on DirectionalSurveys loads. sql/64.

~73,318 rows | nightly (etl.refresh, 3/16) — refresh gated on source change | reads: `raw_novi.DirectionalSurveys` | consumers: BOX tops-vs-tag QC (box/tops_qc.py): station-level grid sampling, KB datum check

| column | type | description |
|---|---|---|
| `api10` | character varying(32) |  |
| `subbasin` | text |  |
| `lateral_basis` | text | perfs = perforation top (LocationType 5) -> perforation bottom (6), the completed lateral; lp_bhl = landing point (4) -> bottom hole (2) when perfs are absent; NULL = no span (lateral columns NULL). |
| `lat_start_md_ft` | integer |  |
| `lat_end_md_ft` | integer |  |
| `lat_md_ft` | integer |  |
| `kb_elev_ft` | integer | KB elevation above sea level, ft = TVD - SubSeaTVD (constant per well). Converts any TVD here to subsea: subsea = TVD - kb_elev_ft. |
| `kop_md_ft` | integer |  |
| `lp_md_ft` | integer |  |
| `lp_tvd_ft` | integer |  |
| `perf_top_md_ft` | integer |  |
| `perf_btm_md_ft` | integer |  |
| `bhl_md_ft` | integer |  |
| `bhl_tvd_ft` | integer |  |
| `md_max_ft` | integer |  |
| `tvd_max_ft` | integer |  |
| `heel_tvd_ft` | integer | TVD of the first station in the lateral span (by Path), ft below KB. |
| `mid_tvd_ft` | integer | TVD of the station nearest the span's MD midpoint, ft below KB. |
| `toe_tvd_ft` | integer | TVD of the last station in the lateral span, ft below KB. |
| `toe_minus_heel_tvd_ft` | integer | toe_tvd_ft - heel_tvd_ft: + = toe-down, - = toe-up. |
| `lat_tvd_min_ft` | integer |  |
| `lat_tvd_max_ft` | integer |  |
| `lat_tvd_range_ft` | integer | Max - min station TVD over the lateral span, ft (porpoising + structure). Delaware actual surveys median 80 ft, P95 252 ft (2026-10-20). |
| `lat_tvd_p10_ft` | double precision |  |
| `lat_tvd_p50_ft` | double precision | Median station TVD over the lateral span (station-weighted; stations ~94 ft MD apart so ~MD-weighted). wells_enriched.tvd_ft sits a median ~32 ft deeper in the Delaware. |
| `lat_tvd_p90_ft` | double precision |  |
| `n_stations` | bigint |  |
| `n_lat_stations` | bigint |  |
| `lat_interp_share` | numeric | Share of lateral-span stations Novi flags Interpolated (vs measured). ~3 % of all stations are interpolated; treat > 0.5 as a weak survey. |
| `is_uturn` | boolean | TRUE when Novi ships a U-turn far point (LocationType -1): the span covers both legs. |
| `survey_modified_at` | timestamp without time zone |  |
| `lateral_geom` | geometry | LINESTRING Z, SRID 4326: X/Y = lon/lat degrees, Z = TVD in FEET below KB, stations in Path order over the lateral span. Mixed units by design — never ST_3DLength it. NULL when < 2 stations in span. |

### `curated.wells` (materialized view)

One row per wellbore, keyed api10 (unique). Novi Wells + WellDetails + WellSpacing LEFT JOINed to the latest Enverus completion event via LEFT(api14, 10) = api10; per-column source precedence is Novi preferred, Enverus fallback unless noted. Permian-wide (~90k rows). Refreshed nightly by etl.refresh / curated.refresh_all() after the vendor loads.

~96,761 rows | nightly (etl.refresh, 2/16) | reads: `raw_enverus.wells`, `raw_novi.WellDetails`, `raw_novi.WellSpacing`, `raw_novi.Wells`

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id (Novi); the universal well key across the suite. PK / unique index. Novi-Enverus join convention: LEFT(api14, 10) = api10. |
| `api14` | text | Formatted 14-digit API/UWI from the latest Enverus completion row; legacy cross-reference only (api10 is the key). NULL when no Enverus match. |
| `api14_unformatted` | text | Digits-only Enverus 14-digit API; LEFT(api14_unformatted, 10) is the join key back to api10. |
| `enverus_wellid` | bigint | Enverus WellID of the matched wellbore; NULL when the well has no Enverus row. |
| `enverus_latest_completionid` | bigint | Enverus CompletionID of the latest completion event per wellbore (DISTINCT ON api10 ordered by completiondate DESC). |
| `well_name` | character varying | Well name; Novi WellDetails preferred, then Novi Wells, then Enverus. |
| `well_pad_id` | text | Enverus WellPadID grouping wells drilled from a shared pad; NULL without an Enverus match. |
| `current_operator` | character varying(64) | Current operator (Novi authoritative; tracks operator changes across A&D). |
| `original_operator` | character varying(64) | Operator at drill time (Novi). |
| `operator_entity` | character varying(64) | Parent operator entity (Novi CurrentOperatorEntity) for corporate-level rollups across subsidiary names. |
| `state` | character varying(16) | State (Novi WellDetails preferred, Novi Wells fallback). |
| `state_code` | integer | State FIPS code (Novi); 42 = TX, 30 = NM. |
| `county` | character varying(32) | County name, title-cased per Novi convention (e.g. Reeves) - note Enverus filter values are UPPERCASE (LOVING), so do not reuse these strings in Enverus API filters. |
| `county_unique` | character varying(32) | County name disambiguated across states (Novi CountyUnique). |
| `county_code` | character varying(5) | 5-digit county FIPS code (Novi); a primary cohort key downstream. |
| `basin` | character varying(36) | Novi basin classification (Novi WellDetails preferred). Vendor taxonomy; the standardized token is basin_blueox in wells_enriched. |
| `subbasin` | character varying(36) | Novi sub-basin (Delaware / Midland / Central Basin Platform ...); the primary input for resolving basin_blueox. |
| `env_region` | text | Enverus ENVRegion (warehouse scope filter is envregion = PERMIAN). |
| `env_basin` | text | Enverus ENVBasin - sub-basin grain (DELAWARE / MIDLAND / PERMIAN OTHER; no umbrella PERMIAN value). Fallback for basin_blueox resolution. |
| `env_play` | text | Enverus ENVPlay classification (vendor taxonomy, UPPERCASE). |
| `env_sub_play` | text | Enverus ENVSubPlay classification (vendor taxonomy, UPPERCASE). |
| `env_interval` | text | Enverus ENVInterval landing-interval call from their structure model (UPPERCASE); the substitute source for formation_blueox when the Novi formation is coarse/unreliable. |
| `section` | integer | Land-survey section number (Novi WellDetails); populated for both NM PLSS and TX survey systems. |
| `township` | character varying(5) | PLSS Township (Novi WellDetails); NM-style land subdivision, empty in TX. |
| `range_` | character varying(5) | PLSS Range (NM-style land subdivision). Trailing underscore avoids the contextually-reserved SQL keyword. Populated only for PLSS states; ~0% in TX, ~20% Permian-wide. |
| `tx_block` | character varying(36) | TX Spanish-grant land system: Block (Novi WellDetails); NULL for NM/PLSS wells. |
| `tx_survey` | character varying(36) | TX Spanish-grant land system: Survey name (Novi WellDetails); NULL for NM/PLSS wells. |
| `tx_abstract` | character varying(36) | TX Spanish-grant land system: Abstract number (Novi WellDetails); NULL for NM/PLSS wells. |
| `surface_lat` | double precision | Surface hole latitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `surface_lon` | double precision | Surface hole longitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `bhl_lat` | double precision | Bottom hole latitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `bhl_lon` | double precision | Bottom hole longitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `landing_point_lat` | double precision | Landing point latitude, WGS84 deg (Novi WellDetails only; Enverus has no LP). |
| `landing_point_lon` | double precision | Landing point longitude, WGS84 deg (Novi WellDetails only). |
| `midpoint_lat` | double precision | Lateral midpoint latitude, WGS84 deg (Novi WellDetails only). |
| `midpoint_lon` | double precision | Lateral midpoint longitude, WGS84 deg (Novi WellDetails only). |
| `wellstick_geom` | geometry | LINESTRING (4326) through Surface Hole -> Landing Point -> Midpoint -> Bottom Hole, natural traverse order. Vertex precedence Novi WellDetails -> Novi Wells -> Enverus (SHL/BHL); a Novi BHL/MP exactly equal to the Novi SHL is a vendor placeholder (skipped; BHL falls to Enverus). NULL when fewer than two DISTINCT vertices remain - guaranteed non-degenerate since sql/32 (2026-07). Cast to geography only via the sql/26 expression GiST indexes. |
| `formation` | character varying(64) | Novi formation call (WellDetails preferred, Wells fallback). RAW FREE-TEXT, inconsistent granularity - never group or filter on this; use formation_blueox (wells_enriched). |
| `reported_formation` | character varying(64) | Operator-reported formation from the regulatory filing (Novi); free-text, often coarser than the model call. |
| `grid_formation` | character varying(64) | Formation implied by Novi structure grids at the landing depth (Novi); free-text, model-derived. |
| `directional_survey_is_planned` | boolean | TRUE = the directional survey is the operator's pre-drill PLAN, not the actual post-drill survey. Both Novi and Enverus land the well off that plan, so formation / env_interval are likely misassigned; ~46% of NM wells. Self-corrects when the actual survey is filed. |
| `tvd_ft` | integer | True vertical depth, ft (Novi WellDetails > Novi Wells > Enverus). Exact multiples of 100 ft are usually permit/plan depths, not real landings - see curated.formation_blueox_tvd. |
| `md_ft` | integer | Measured depth, ft (Novi preferred, Enverus fallback). |
| `lateral_length_ft` | integer | Completed lateral length, ft (Novi preferred, Enverus fallback); the denominator for every per-1000-ft normalization downstream. |
| `wellbore_lateral_length_ft` | integer | Novi WellboreLateralLength, ft - geometric wellbore lateral, as distinct from the completed lateral_length_ft. |
| `enverus_trajectory` | text | Enverus Trajectory string (e.g. HORIZONTAL); fallback source for wells_enriched.is_horizontal. |
| `novi_slant_calculated` | character varying(32) | Novi SlantCalculated slant string (H... = horizontal); preferred source for wells_enriched.is_horizontal. |
| `spud_date` | date | Spud date (Novi preferred, Enverus fallback). |
| `drilling_end_date` | date | Drilling end (rig release) date (Novi preferred, Enverus fallback). |
| `first_completion_date` | date | First completion date (Novi preferred, Enverus fallback); drives completion_vintage_bucket. |
| `first_production_date` | date | First production date (Novi-calculated preferred, Enverus fallback). NULL = not yet producing; the producing_reference / reconciliation population keys on NOT NULL here. |
| `has_accurate_first_prod_date` | boolean | Novi confidence flag that first_production_date is accurate rather than inferred. |
| `last_reported_month` | date | Most recent month with reported production (Novi preferred, Enverus fallback). |
| `plugged_date` | date | Plug date (Novi preferred, Enverus fallback); NULL = not plugged. |
| `proppant_lbs` | bigint | Total proppant placed, lbs (Enverus preferred; Novi FirstCompletionProppantMass fallback). |
| `fluid_bbl` | bigint | Total frac fluid pumped, bbl (Enverus preferred; Novi FirstCompletionFluidVolume reported in gallons is divided by 42 in the fallback). |
| `frac_stages` | integer | Frac stage count (Enverus preferred, Novi FirstCompletionStages fallback). |
| `proppant_lbs_per_ft` | real | Proppant intensity, lbs per lateral ft (Enverus only; no Novi fallback). |
| `fluid_bbl_per_ft` | real | Fluid intensity, bbl per lateral ft (Enverus only; no Novi fallback). |
| `proppant_lbs_per_gal` | real | Proppant loading, lbs per gallon of fluid (Enverus preferred, Novi fallback). |
| `avg_stage_spacing_ft` | integer | Average frac stage spacing, ft (Enverus preferred, Novi fallback). |
| `clusters_per_stage` | integer | Perforation clusters per frac stage (Enverus). |
| `clusters_per_1000ft` | integer | Perforation clusters per 1000 ft of lateral (Enverus). |
| `soak_time_days` | integer | Soak time, days, between stimulation and turn-in-line (Novi WellDetails SoakTimeDays). |
| `cum_12m_oil_bbl` | integer | Cumulative oil through production month 12, bbl (Novi WellDetails pass-through). |
| `cum_12m_gas_mcf` | integer | Cumulative gas through production month 12, Mcf (Novi WellDetails pass-through). |
| `cum_12m_water_bbl` | integer | Cumulative water through production month 12, bbl (Novi WellDetails pass-through). |
| `cum_12m_boe` | integer | Cumulative BOE through production month 12, bbl at 6:1 gas conversion (Novi WellDetails pass-through). |
| `cum_24m_oil_bbl` | integer | Cumulative oil through production month 24, bbl (Novi WellDetails pass-through). |
| `cum_24m_gas_mcf` | integer | Cumulative gas through production month 24, Mcf (Novi WellDetails pass-through). |
| `cum_24m_water_bbl` | integer | Cumulative water through production month 24, bbl (Novi WellDetails pass-through). |
| `cum_24m_boe` | integer | Cumulative BOE through production month 24, bbl at 6:1 (Novi WellDetails pass-through). |
| `cum_life_oil_bbl` | integer | Life-to-date cumulative oil, bbl (Novi WellDetails pass-through). |
| `cum_life_gas_mcf` | integer | Life-to-date cumulative gas, Mcf (Novi WellDetails pass-through). |
| `cum_life_water_bbl` | integer | Life-to-date cumulative water, bbl (Novi WellDetails pass-through). |
| `cum_life_boe` | integer | Life-to-date cumulative BOE, bbl at 6:1 (Novi WellDetails pass-through). |
| `cum_life_gor` | double precision | Life-to-date gas-oil ratio, Mcf/bbl (= cum_life_gas_mcf / cum_life_oil_bbl; multiply by 1000 for scf/bbl). Novi WellDetails CumLifeGOR pass-through. |
| `eur_20yr_oil_bbl` | integer | Novi-forecast oil EUR at a 20-yr horizon, bbl (WellDetails pass-through). Vendor screen; the suite's EUR of record is the raw 50-yr integral fit in anduin. |
| `eur_20yr_gas_mcf` | integer | Novi-forecast gas EUR at a 20-yr horizon, Mcf (WellDetails pass-through); vendor screen. |
| `eur_20yr_water_bbl` | integer | Novi-forecast water EUR at a 20-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_20yr_boe` | integer | Novi-forecast BOE EUR at a 20-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor screen. |
| `eur_30yr_oil_bbl` | integer | Novi-forecast oil EUR at a 30-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_30yr_gas_mcf` | integer | Novi-forecast gas EUR at a 30-yr horizon, Mcf (WellDetails pass-through); vendor screen. |
| `eur_30yr_water_bbl` | integer | Novi-forecast water EUR at a 30-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_30yr_boe` | integer | Novi-forecast BOE EUR at a 30-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor screen. |
| `eur_50yr_oil_bbl` | integer | Novi-forecast oil EUR at a 50-yr horizon, bbl (WellDetails pass-through). Same horizon as the suite convention, but this is Novi's number, not the anduin fit. |
| `eur_50yr_gas_mcf` | integer | Novi-forecast gas EUR at a 50-yr horizon, Mcf (WellDetails pass-through); vendor number, not the anduin fit. |
| `eur_50yr_water_bbl` | integer | Novi-forecast water EUR at a 50-yr horizon, bbl (WellDetails pass-through); vendor number, not the anduin fit. |
| `eur_50yr_boe` | integer | Novi-forecast BOE EUR at a 50-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor number, not the anduin fit. |
| `peak_month_oil` | integer | Month-on-production index of the peak OIL month (Novi). Streams peak independently - gas typically ~4 months after oil, water in flowback - so each stream anchors on its own peak. |
| `peak_month_gas` | integer | Month-on-production index of the peak GAS month (Novi); commonly ~4 months after the oil peak - never force gas to the oil peak. |
| `peak_month_water` | integer | Month-on-production index of the peak WATER month (Novi); typically month 1 (flowback). |
| `peak_month_boe` | integer | Month-on-production index of the peak BOE month (Novi). |
| `peak_oil_rate_bblpd` | integer | Oil rate in the peak oil month, bbl/d (Novi PeakMonthOilRate pass-through). |
| `peak_gas_rate_mcfpd` | integer | Gas rate in the peak gas month, Mcf/d (Novi PeakMonthGasRate pass-through). |
| `peak_water_rate_bblpd` | integer | Water rate in the peak water month, bbl/d (Novi PeakMonthWaterRate pass-through). |
| `peak_boe_rate_boepd` | integer | BOE rate in the peak BOE month, BOE/d at 6:1 (Novi PeakMonthBOERate pass-through). |
| `months_to_peak_production` | bigint | Months from first production to peak production (Enverus MonthsToPeakProduction). |
| `closest_well_xy_ft` | double precision | Horizontal (XY) distance to the closest neighbouring well, ft (Novi WellSpacing). |
| `wells_in_radius` | integer | Count of wells inside Novi WellSpacing's neighbourhood search radius. |
| `closest_two_avg_xy_ft` | double precision | Mean XY distance to the two closest neighbouring wells, ft (Novi WellSpacing). |
| `is_child` | boolean | Novi WellSpacing flag: TRUE = child well, offset to at least one pre-existing (parent) producer at drill time. |
| `parent_count` | integer | Number of parent wells already producing in the neighbourhood when this well came online (Novi WellSpacing). |
| `boundedness_score` | bigint | Novi WellSpacing boundedness score - vendor score of how bounded the well is by neighbours; a rank, not footage. |
| `well_status` | text | Well status (Novi preferred, Enverus ENVWellStatus fallback); vendor strings, not standardized. |
| `well_type` | character varying | Well type, e.g. OIL / GAS (Novi preferred, Enverus ENVWellType fallback). |
| `has_production_sharing` | boolean | Novi flag: TRUE = production is shared/allocated across wells (allocation reporting), so per-well monthly volumes are allocated estimates, not measured. |
| `novi_synthetic_api` | boolean | TRUE = Novi minted a synthetic api10 (no state-assigned API on file yet); the key can change when the real API is assigned. |

### `curated.wells_enriched` (view)

Analytics view over curated.wells (one row per api10): joins the Blue Ox formation mapping (curated.formation_blueox) with the sql/23 TVD correction applied on top, and adds vintage, lateral-length-class, horizontal-flag and per-stage intensity derivations. Regular view - no refresh; current as of the nightly matview refreshes it reads.

~0 rows | n/a (plain view, always current) | reads: `curated.formation_blueox`, `curated.formation_blueox_tvd`, `curated.wells`, `raw_novi.WellSpacing` | consumers: anduin sync, erebor, narvi, ad-hoc analysis

| column | type | description |
|---|---|---|
| `api10` | character varying(32) | 10-digit API wellbore id (Novi); the universal well key across the suite. PK / unique index. Novi-Enverus join convention: LEFT(api14, 10) = api10. |
| `api14` | text | Formatted 14-digit API/UWI from the latest Enverus completion row; legacy cross-reference only (api10 is the key). NULL when no Enverus match. |
| `api14_unformatted` | text | Digits-only Enverus 14-digit API; LEFT(api14_unformatted, 10) is the join key back to api10. |
| `enverus_wellid` | bigint | Enverus WellID of the matched wellbore; NULL when the well has no Enverus row. |
| `enverus_latest_completionid` | bigint | Enverus CompletionID of the latest completion event per wellbore (DISTINCT ON api10 ordered by completiondate DESC). |
| `well_name` | character varying | Well name; Novi WellDetails preferred, then Novi Wells, then Enverus. |
| `well_pad_id` | text | Enverus WellPadID grouping wells drilled from a shared pad; NULL without an Enverus match. |
| `current_operator` | character varying(64) | Current operator (Novi authoritative; tracks operator changes across A&D). |
| `original_operator` | character varying(64) | Operator at drill time (Novi). |
| `operator_entity` | character varying(64) | Parent operator entity (Novi CurrentOperatorEntity) for corporate-level rollups across subsidiary names. |
| `state` | character varying(16) | State (Novi WellDetails preferred, Novi Wells fallback). |
| `state_code` | integer | State FIPS code (Novi); 42 = TX, 30 = NM. |
| `county` | character varying(32) | County name, title-cased per Novi convention (e.g. Reeves) - note Enverus filter values are UPPERCASE (LOVING), so do not reuse these strings in Enverus API filters. |
| `county_unique` | character varying(32) | County name disambiguated across states (Novi CountyUnique). |
| `county_code` | character varying(5) | 5-digit county FIPS code (Novi); a primary cohort key downstream. |
| `basin` | character varying(36) | Novi basin classification (Novi WellDetails preferred). Vendor taxonomy; the standardized token is basin_blueox in wells_enriched. |
| `subbasin` | character varying(36) | Novi sub-basin (Delaware / Midland / Central Basin Platform ...); the primary input for resolving basin_blueox. |
| `env_region` | text | Enverus ENVRegion (warehouse scope filter is envregion = PERMIAN). |
| `env_basin` | text | Enverus ENVBasin - sub-basin grain (DELAWARE / MIDLAND / PERMIAN OTHER; no umbrella PERMIAN value). Fallback for basin_blueox resolution. |
| `env_play` | text | Enverus ENVPlay classification (vendor taxonomy, UPPERCASE). |
| `env_sub_play` | text | Enverus ENVSubPlay classification (vendor taxonomy, UPPERCASE). |
| `env_interval` | text | Enverus ENVInterval landing-interval call from their structure model (UPPERCASE); the substitute source for formation_blueox when the Novi formation is coarse/unreliable. |
| `section` | integer | Land-survey section number (Novi WellDetails); populated for both NM PLSS and TX survey systems. |
| `township` | character varying(5) | PLSS Township (Novi WellDetails); NM-style land subdivision, empty in TX. |
| `range_` | character varying(5) | PLSS Range (NM-style land subdivision). Trailing underscore avoids the contextually-reserved SQL keyword. Populated only for PLSS states; ~0% in TX, ~20% Permian-wide. |
| `tx_block` | character varying(36) | TX Spanish-grant land system: Block (Novi WellDetails); NULL for NM/PLSS wells. |
| `tx_survey` | character varying(36) | TX Spanish-grant land system: Survey name (Novi WellDetails); NULL for NM/PLSS wells. |
| `tx_abstract` | character varying(36) | TX Spanish-grant land system: Abstract number (Novi WellDetails); NULL for NM/PLSS wells. |
| `surface_lat` | double precision | Surface hole latitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `surface_lon` | double precision | Surface hole longitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `bhl_lat` | double precision | Bottom hole latitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `bhl_lon` | double precision | Bottom hole longitude, WGS84 deg (Novi preferred, Enverus fallback). |
| `landing_point_lat` | double precision | Landing point latitude, WGS84 deg (Novi WellDetails only; Enverus has no LP). |
| `landing_point_lon` | double precision | Landing point longitude, WGS84 deg (Novi WellDetails only). |
| `midpoint_lat` | double precision | Lateral midpoint latitude, WGS84 deg (Novi WellDetails only). |
| `midpoint_lon` | double precision | Lateral midpoint longitude, WGS84 deg (Novi WellDetails only). |
| `wellstick_geom` | geometry | LINESTRING (4326) through Surface Hole -> Landing Point -> Midpoint -> Bottom Hole, natural traverse order. Vertex precedence Novi WellDetails -> Novi Wells -> Enverus (SHL/BHL); a Novi BHL/MP exactly equal to the Novi SHL is a vendor placeholder (skipped; BHL falls to Enverus). NULL when fewer than two DISTINCT vertices remain - guaranteed non-degenerate since sql/32 (2026-07). Cast to geography only via the sql/26 expression GiST indexes. |
| `formation` | character varying(64) | Novi formation call (WellDetails preferred, Wells fallback). RAW FREE-TEXT, inconsistent granularity - never group or filter on this; use formation_blueox (wells_enriched). |
| `reported_formation` | character varying(64) | Operator-reported formation from the regulatory filing (Novi); free-text, often coarser than the model call. |
| `grid_formation` | character varying(64) | Formation implied by Novi structure grids at the landing depth (Novi); free-text, model-derived. |
| `directional_survey_is_planned` | boolean | TRUE = the directional survey is the operator's pre-drill PLAN, not the actual post-drill survey. Both Novi and Enverus land the well off that plan, so formation / env_interval are likely misassigned; ~46% of NM wells. Self-corrects when the actual survey is filed. |
| `tvd_ft` | integer | True vertical depth, ft (Novi WellDetails > Novi Wells > Enverus). Exact multiples of 100 ft are usually permit/plan depths, not real landings - see curated.formation_blueox_tvd. |
| `md_ft` | integer | Measured depth, ft (Novi preferred, Enverus fallback). |
| `lateral_length_ft` | integer | Completed lateral length, ft (Novi preferred, Enverus fallback); the denominator for every per-1000-ft normalization downstream. |
| `wellbore_lateral_length_ft` | integer | Novi WellboreLateralLength, ft - geometric wellbore lateral, as distinct from the completed lateral_length_ft. |
| `enverus_trajectory` | text | Enverus Trajectory string (e.g. HORIZONTAL); fallback source for wells_enriched.is_horizontal. |
| `novi_slant_calculated` | character varying(32) | Novi SlantCalculated slant string (H... = horizontal); preferred source for wells_enriched.is_horizontal. |
| `spud_date` | date | Spud date (Novi preferred, Enverus fallback). |
| `drilling_end_date` | date | Drilling end (rig release) date (Novi preferred, Enverus fallback). |
| `first_completion_date` | date | First completion date (Novi preferred, Enverus fallback); drives completion_vintage_bucket. |
| `first_production_date` | date | First production date (Novi-calculated preferred, Enverus fallback). NULL = not yet producing; the producing_reference / reconciliation population keys on NOT NULL here. |
| `has_accurate_first_prod_date` | boolean | Novi confidence flag that first_production_date is accurate rather than inferred. |
| `last_reported_month` | date | Most recent month with reported production (Novi preferred, Enverus fallback). |
| `plugged_date` | date | Plug date (Novi preferred, Enverus fallback); NULL = not plugged. |
| `proppant_lbs` | bigint | Total proppant placed, lbs (Enverus preferred; Novi FirstCompletionProppantMass fallback). |
| `fluid_bbl` | bigint | Total frac fluid pumped, bbl (Enverus preferred; Novi FirstCompletionFluidVolume reported in gallons is divided by 42 in the fallback). |
| `frac_stages` | integer | Frac stage count (Enverus preferred, Novi FirstCompletionStages fallback). |
| `proppant_lbs_per_ft` | real | Proppant intensity, lbs per lateral ft (Enverus only; no Novi fallback). |
| `fluid_bbl_per_ft` | real | Fluid intensity, bbl per lateral ft (Enverus only; no Novi fallback). |
| `proppant_lbs_per_gal` | real | Proppant loading, lbs per gallon of fluid (Enverus preferred, Novi fallback). |
| `avg_stage_spacing_ft` | integer | Average frac stage spacing, ft (Enverus preferred, Novi fallback). |
| `clusters_per_stage` | integer | Perforation clusters per frac stage (Enverus). |
| `clusters_per_1000ft` | integer | Perforation clusters per 1000 ft of lateral (Enverus). |
| `soak_time_days` | integer | Soak time, days, between stimulation and turn-in-line (Novi WellDetails SoakTimeDays). |
| `cum_12m_oil_bbl` | integer | Cumulative oil through production month 12, bbl (Novi WellDetails pass-through). |
| `cum_12m_gas_mcf` | integer | Cumulative gas through production month 12, Mcf (Novi WellDetails pass-through). |
| `cum_12m_water_bbl` | integer | Cumulative water through production month 12, bbl (Novi WellDetails pass-through). |
| `cum_12m_boe` | integer | Cumulative BOE through production month 12, bbl at 6:1 gas conversion (Novi WellDetails pass-through). |
| `cum_24m_oil_bbl` | integer | Cumulative oil through production month 24, bbl (Novi WellDetails pass-through). |
| `cum_24m_gas_mcf` | integer | Cumulative gas through production month 24, Mcf (Novi WellDetails pass-through). |
| `cum_24m_water_bbl` | integer | Cumulative water through production month 24, bbl (Novi WellDetails pass-through). |
| `cum_24m_boe` | integer | Cumulative BOE through production month 24, bbl at 6:1 (Novi WellDetails pass-through). |
| `cum_life_oil_bbl` | integer | Life-to-date cumulative oil, bbl (Novi WellDetails pass-through). |
| `cum_life_gas_mcf` | integer | Life-to-date cumulative gas, Mcf (Novi WellDetails pass-through). |
| `cum_life_water_bbl` | integer | Life-to-date cumulative water, bbl (Novi WellDetails pass-through). |
| `cum_life_boe` | integer | Life-to-date cumulative BOE, bbl at 6:1 (Novi WellDetails pass-through). |
| `cum_life_gor` | double precision | Life-to-date gas-oil ratio, Mcf/bbl (= cum_life_gas_mcf / cum_life_oil_bbl; multiply by 1000 for scf/bbl). Novi WellDetails CumLifeGOR pass-through. |
| `eur_20yr_oil_bbl` | integer | Novi-forecast oil EUR at a 20-yr horizon, bbl (WellDetails pass-through). Vendor screen; the suite's EUR of record is the raw 50-yr integral fit in anduin. |
| `eur_20yr_gas_mcf` | integer | Novi-forecast gas EUR at a 20-yr horizon, Mcf (WellDetails pass-through); vendor screen. |
| `eur_20yr_water_bbl` | integer | Novi-forecast water EUR at a 20-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_20yr_boe` | integer | Novi-forecast BOE EUR at a 20-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor screen. |
| `eur_30yr_oil_bbl` | integer | Novi-forecast oil EUR at a 30-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_30yr_gas_mcf` | integer | Novi-forecast gas EUR at a 30-yr horizon, Mcf (WellDetails pass-through); vendor screen. |
| `eur_30yr_water_bbl` | integer | Novi-forecast water EUR at a 30-yr horizon, bbl (WellDetails pass-through); vendor screen. |
| `eur_30yr_boe` | integer | Novi-forecast BOE EUR at a 30-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor screen. |
| `eur_50yr_oil_bbl` | integer | Novi-forecast oil EUR at a 50-yr horizon, bbl (WellDetails pass-through). Same horizon as the suite convention, but this is Novi's number, not the anduin fit. |
| `eur_50yr_gas_mcf` | integer | Novi-forecast gas EUR at a 50-yr horizon, Mcf (WellDetails pass-through); vendor number, not the anduin fit. |
| `eur_50yr_water_bbl` | integer | Novi-forecast water EUR at a 50-yr horizon, bbl (WellDetails pass-through); vendor number, not the anduin fit. |
| `eur_50yr_boe` | integer | Novi-forecast BOE EUR at a 50-yr horizon, bbl at 6:1 (WellDetails pass-through); vendor number, not the anduin fit. |
| `peak_month_oil` | integer | Month-on-production index of the peak OIL month (Novi). Streams peak independently - gas typically ~4 months after oil, water in flowback - so each stream anchors on its own peak. |
| `peak_month_gas` | integer | Month-on-production index of the peak GAS month (Novi); commonly ~4 months after the oil peak - never force gas to the oil peak. |
| `peak_month_water` | integer | Month-on-production index of the peak WATER month (Novi); typically month 1 (flowback). |
| `peak_month_boe` | integer | Month-on-production index of the peak BOE month (Novi). |
| `peak_oil_rate_bblpd` | integer | Oil rate in the peak oil month, bbl/d (Novi PeakMonthOilRate pass-through). |
| `peak_gas_rate_mcfpd` | integer | Gas rate in the peak gas month, Mcf/d (Novi PeakMonthGasRate pass-through). |
| `peak_water_rate_bblpd` | integer | Water rate in the peak water month, bbl/d (Novi PeakMonthWaterRate pass-through). |
| `peak_boe_rate_boepd` | integer | BOE rate in the peak BOE month, BOE/d at 6:1 (Novi PeakMonthBOERate pass-through). |
| `months_to_peak_production` | bigint | Months from first production to peak production (Enverus MonthsToPeakProduction). |
| `closest_well_xy_ft` | double precision | Horizontal (XY) distance to the closest neighbouring well, ft (Novi WellSpacing). |
| `wells_in_radius` | integer | Count of wells inside Novi WellSpacing's neighbourhood search radius. |
| `closest_two_avg_xy_ft` | double precision | Mean XY distance to the two closest neighbouring wells, ft (Novi WellSpacing). |
| `is_child` | boolean | Novi WellSpacing flag: TRUE = child well, offset to at least one pre-existing (parent) producer at drill time. |
| `parent_count` | integer | Number of parent wells already producing in the neighbourhood when this well came online (Novi WellSpacing). |
| `boundedness_score` | bigint | Novi WellSpacing boundedness score - vendor score of how bounded the well is by neighbours; a rank, not footage. |
| `well_status` | text | Well status (Novi preferred, Enverus ENVWellStatus fallback); vendor strings, not standardized. |
| `well_type` | character varying | Well type, e.g. OIL / GAS (Novi preferred, Enverus ENVWellType fallback). |
| `has_production_sharing` | boolean | Novi flag: TRUE = production is shared/allocated across wells (allocation reporting), so per-well monthly volumes are allocated estimates, not measured. |
| `novi_synthetic_api` | boolean | TRUE = Novi minted a synthetic api10 (no state-assigned API on file yet); the key can change when the real API is assigned. |
| `formation_blueox` | text | Blue Ox canonical bench code WITH the TVD-outlier correction applied (sql/23 flips gross depth outliers). THE grouping/filter key - never raw formation. NULL = unmapped (report as (unmapped)); OTHER = CBP conventional shelf by design. |
| `formation_blueox_base` | text | Pre-correction Blue Ox code straight from curated.formation_blueox; kept for audit of TVD-corrected flips. Differs from formation_blueox only when formation_blueox_tvd_corrected. |
| `formation_blueox_raw` | character varying | Raw formation string that fed the crosswalk (Novi formation or Enverus ENVInterval, per the sql/16 precedence rule). |
| `formation_blueox_source` | text | Winning source for the bench code: ratified_override (human call), rule_step1 / rule_step3 (nightly tag rule, sql/72), novi, enverus, or tvd_corrected when the legacy sql/23 depth audit overrode them (only while the tag rule switch is off). |
| `basin_blueox` | text | Blue Ox basin token: delaware, midland or cbp (from Novi Subbasin, Enverus ENVBasin fallback); NULL when the well is outside all three. |
| `formation_blueox_is_mapped` | boolean | TRUE = the raw string matched ref.formation_crosswalk. FALSE = genuine crosswalk gap in delaware/midland, but intentional OTHER bucketing in cbp (not a gap). |
| `formation_blueox_tvd_corrected` | boolean | TRUE = curated.formation_blueox_tvd flipped the bench because the well is a gross local depth outlier (~0.4% of producers); base value preserved in formation_blueox_base. |
| `first_completion_year` | integer | Calendar year of first_completion_date. |
| `first_completion_quarter` | integer | Calendar quarter (1-4) of first_completion_date. |
| `first_production_year` | integer | Calendar year of first_production_date. |
| `completion_vintage_bucket` | text | Completion vintage cohort: pre-2017 / 2017-2019 / 2020-2022 / 2023+ (from first_completion_date); a standard type-curve cohort key. |
| `lateral_length_class` | text | Lateral length bin, ft: <5000 / 5000-7499 / 7500-9999 / 10000-14999 / 15000+; NULL when lateral_length_ft is missing or non-positive. |
| `is_horizontal` | boolean | TRUE when the slant string contains "horizontal" (Novi SlantCalculated preferred, Enverus trajectory fallback) - substring, not prefix, so Novi's U-Turn (Horizontal) horseshoe code qualifies (sql/40 fix, 2026-08). NULL when both sources are missing. |
| `stages_per_1000ft` | numeric | Frac stages per 1000 ft of lateral (frac_stages * 1000 / lateral_length_ft); NULL when either input is missing/non-positive. |
| `proppant_lbs_per_stage` | numeric | Proppant per frac stage, lbs (proppant_lbs / frac_stages). |
| `fluid_bbl_per_stage` | numeric | Frac fluid per stage, bbl (fluid_bbl / frac_stages). |
| `has_completion_intensity` | boolean | TRUE when proppant_lbs, fluid_bbl, frac_stages and a positive lateral_length_ft are all populated - the cohort filter for completion-intensity studies. |
| `lateral_closer_xy_ft` | double precision | Novi WellSpacing LateralCloserXY: XY distance (ft) to the closest same-zone lateral, AS-OF-FIRST-PRODUCTION (Novi-confirmed 2026-07-14) - the spacing when this well came online, not current infill state. SENTINEL: exactly 2800.0 (also the column max, ~12% of rows) = no same-zone neighbor at first production, NOT a measurement; NULL = absent from WellSpacing. NULL and 2800 together form the standalone/unbounded class. Classified tight/standalone at runtime against a deal's planned spacing (deal-intake Gate 5.2), never precomputed. |
| `wellspacing_vintage` | timestamp with time zone | ingested_at of the raw_novi.WellSpacing nightly TRUNCATE+COPY snapshot this row came from (uniform per load). Stamp it beside any spacing-based selection for re-runnability. |
| `stack_closer_z_ft` | bigint | Novi WellSpacing StackCloserZ: vertical distance (ft) to the closest stacked well, AS-OF-FIRST-PRODUCTION. SENTINEL: exactly 1000 (~72% of rows; real max 999) = no stacked neighbor within Novi's range, NOT a measurement. Corroborating signal only - curated.codev_context (sql/47) is the primary co-development record. sql/49. |
| `stagger_closer_tangent_ft` | double precision | Novi WellSpacing StaggerCloserTangent: lateral (tangent) stagger distance (ft) to the closest stacked neighbor, AS-OF-FIRST-PRODUCTION. SENTINEL: exactly 2973.21 (~17% of rows; real max ~2,639) = no stacked neighbor, NOT a measurement. sql/49. |
| `parent_days_online` | double precision | Novi WellSpacing ParentDaysOnline: days the parent well(s) had been producing when this well came online. -1 exactly on the IsChild = FALSE / parent_count = 0 rows (verified 2026-09-18) - a flag value, not a duration. sql/49. |

## Schema `vdr`

### `vdr.daily` (table)

Seller daily wellhead production (ARIES AC_DAILY), AS REPORTED: negatives (allocation corrections) kept, no downtime cleaning. hours_on is often empty — infer downtime from volumes. file_name = the file that supplied the surviving row.

~22,403 rows | on demand per data room (scripts.load_vdr) | consumers: anduin daily-production PDP forecasting (planned)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `propnum` | text |  |
| `prod_date` | date |  |
| `oil_bbl` | double precision |  |
| `gas_mcf` | double precision |  |
| `water_bbl` | double precision |  |
| `hours_on` | double precision |  |
| `tbg_psi` | double precision |  |
| `csg_psi` | double precision |  |
| `choke` | double precision | Choke as reported by the seller (ARIES CHOKE; typically 64ths of an inch). |
| `bhp_psi` | double precision |  |
| `file_name` | text |  |

### `vdr.load_file` (table)

Every file loaded for a vdr_id, in load_order (later files win on overlapping keys), with sha256, per-table row counts and the last production date the file carries.

~0 rows | on demand per data room (scripts.load_vdr)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `file_name` | text |  |
| `file_role` | text |  |
| `load_order` | integer |  |
| `file_sha256` | text |  |
| `row_counts` | jsonb |  |
| `data_through` | date |  |
| `loaded_at` | timestamp with time zone |  |

### `vdr.monthly` (table)

Seller monthly production (ARIES AC_PRODUCT). prod_month normalized to the first of the month (ARIES stores month-end dates).

~697 rows | on demand per data room (scripts.load_vdr)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `propnum` | text |  |
| `prod_month` | date |  |
| `oil_bbl` | double precision |  |
| `gas_mcf` | double precision |  |
| `water_bbl` | double precision |  |
| `days_on` | integer |  |
| `well_count` | double precision |  |
| `file_name` | text |  |

### `vdr.property` (table)

Seller property list (ARIES AC_PROPERTY), one row per seller propnum. api10 = suite well key (NULL for seller PUD placeholders). raw = the full source row minus commercial columns (WI/NRI/payout/LOS group are excluded by the loader).

~52 rows | on demand per data room (scripts.load_vdr)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `propnum` | text |  |
| `api14` | text |  |
| `api10` | text |  |
| `well_name` | text |  |
| `lease` | text |  |
| `well_num` | text |  |
| `reserve_category` | text | Seller reserve category verbatim (ARIES RSV_CAT, e.g. 1PDP / 2PDNP / 4PUD). Seller opinion, not ours. |
| `status` | text |  |
| `land_zone` | text |  |
| `county` | text |  |
| `state` | text |  |
| `operator` | text |  |
| `hole_direction` | text |  |
| `lateral_length_ft` | double precision |  |
| `measured_depth_ft` | double precision |  |
| `tvd_ft` | double precision |  |
| `upper_perf_ft` | double precision |  |
| `lower_perf_ft` | double precision |  |
| `surface_lat` | double precision |  |
| `surface_lon` | double precision |  |
| `bh_lat` | double precision |  |
| `bh_lon` | double precision |  |
| `spud_date` | date |  |
| `frac_date` | date |  |
| `first_prod_date` | date |  |
| `seller_type_curve` | text | Seller type-curve sidefile name (ARIES TYPE_CURVE); joins vdr.seller_forecast_line owner_kind=sidefile. |
| `raw` | jsonb |  |

### `vdr.seller_forecast_line` (table)

Seller ARIES production-forecast lines verbatim: section 4 of AC_ECONOMIC (owner_kind=property, owner_key=propnum) and of AR_SIDEFILE (owner_kind=sidefile, owner_key=sidefile name). ARIES syntax, unparsed. A comparison basis only — never an input to our forecasts.

~443 rows | on demand per data room (scripts.load_vdr)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `owner_kind` | text |  |
| `owner_key` | text |  |
| `qualifier` | text |  |
| `sequence` | integer |  |
| `keyword` | text |  |
| `expression` | text |  |
| `file_name` | text |  |

### `vdr.source` (table)

One row per data room (vdr_id). deal = Blue Ox codename; vendor_format = loader adapter used.

~0 rows | on demand per data room (scripts.load_vdr)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `deal` | text |  |
| `vendor_format` | text |  |
| `root_path` | text |  |
| `loaded_at` | timestamp with time zone |  |
| `notes` | text |  |

### `vdr.well_daily` (view)

vdr.daily joined to vdr.property on the suite well key (api10 NOT NULL rows only).

~0 rows | on demand per data room (scripts.load_vdr) | reads: `vdr.daily`, `vdr.property` | consumers: anduin daily-production PDP forecasting (planned)

| column | type | description |
|---|---|---|
| `vdr_id` | text |  |
| `api10` | text |  |
| `propnum` | text |  |
| `well_name` | text |  |
| `reserve_category` | text |  |
| `prod_date` | date |  |
| `oil_bbl` | double precision |  |
| `gas_mcf` | double precision |  |
| `water_bbl` | double precision |  |
| `hours_on` | double precision |  |
| `tbg_psi` | double precision |  |
| `csg_psi` | double precision |  |
| `choke` | double precision |  |
| `bhp_psi` | double precision |  |

## Schema `box`

### `box.bench_scope` (table)

Basin x bench in/out of BOX scope (plan D2). member_benches = the formation_blueox codes pooled into the bench (WCA = WCA_1 + WCA_2, with WCXY as one-way evidence, D19/D20). Michael-owned: sql/54 seeds with ON CONFLICT DO NOTHING.

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX batch (box/extent_report.py); Michael-owned scope list (plan D2)

| column | type | description |
|---|---|---|
| `basin` | text |  |
| `bench` | text |  |
| `in_scope` | boolean |  |
| `member_benches` | text[] |  |
| `reason` | text |  |
| `decided_on` | date |  |
| `decision_ref` | text |  |
| `validation` | text | D105: validated = the frozen analog workup passed its own D53 tuning view and one-time D52 / D99 holdout on this bench; provisional = too little development history for the out-of-time test, forecast anyway (raw box_v2, no haircut, no holdout) with the pooled in-sample tuning bias + range disclosed. A provisional bench's covered PUDs carry coverage = covered_provisional. Michael-owned. See sql/63. |

### `box.extent` (table)

BOX bench extents, one row per version x source. generated = lateral lines + variable buffer (D21, box/extent.py); geology_edited = the geologist's shapefile edit of a generated version (D7, parent_extent_id), with diff_stats. is_record marks the single version of record per basin x bench. geom EPSG:4326; area_sqmi planar (UTM 13N ft).

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX TC areas + PUD forecasts (plan steps 4-7); geology round-trip (scripts/box_extents_import.py)

| column | type | description |
|---|---|---|
| `extent_id` | bigint |  |
| `basin` | text |  |
| `bench` | text |  |
| `version` | integer |  |
| `source` | text |  |
| `geom` | geometry(MultiPolygon,4326) |  |
| `area_sqmi` | double precision |  |
| `params` | jsonb |  |
| `edge_gap_stats` | jsonb |  |
| `generated_from_run` | text |  |
| `parent_extent_id` | bigint |  |
| `diff_stats` | jsonb |  |
| `is_record` | boolean |  |
| `superseded_by` | bigint |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |

### `box.extent_edge` (table)

Boundary of a generated extent split by the walked step-2 ring segment whose sector it lies in: edge_class pinned/gap/hole, or bridge where the D27 development envelope bridged a gap between development trends; perf_class (12-mo oil/ft of the edge wells vs the interior median, >=0.85 strong, <0.70 rolled), buffer_ft and the rule that set it, explanation = the geology flag text. seg_no = -1 for hole rings. See sql/54, sql/56.

~2,948 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: geology review of the extent edge (rule + flag per boundary piece)

| column | type | description |
|---|---|---|
| `extent_id` | bigint |  |
| `edge_no` | integer |  |
| `seg_no` | integer |  |
| `geom` | geometry(LineString,4326) |  |
| `side` | text |  |
| `gap_ft` | double precision |  |
| `buffer_ft` | double precision |  |
| `edge_class` | text |  |
| `perf_class` | text |  |
| `perf_ratio` | double precision |  |
| `rule` | text |  |
| `explanation` | text |  |

### `box.forecast_run` (table)

BOX production runs, one record per basin (is_record; D130). code_sha / engine_sha / dealintake_config / report_version (the DSU polygon vintage for a run on BOX sticks) / data_through say what it was built from. REFRESH RUNS (December 2026 on, sql/83; disclosure carries method_26 + calibration_26): forecast = analog cohort P50 x lateral x proximity x one calibration per bench; haircut reads "none" with factors 1; disclosure -> calibration_26 = the factor per bench and stream with what it was measured on, calendar_factor_paired_26 = the F(k) of the folds it was measured with (quote the two together), store_26 = the files, stick set, density step and status the run was stored from. EARLIER RUNS (D58 / D59 / D62 / D69): haircut = D62 walk-forward factors per stream and horizon, disclosure = hindcast_bias + radius_ranges. calendar_factor = F(k) PUBLISHED, NOT APPLIED on every run (D63: volumes are uptime-free). See sql/60, sql/70, sql/83.

~2 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX production run provenance; one record run per basin (D130, sql/70). Refresh runs (sql/83): method_26 + calibration_26 + paired F(k) in disclosure; earlier runs: D62 haircut / D69 disclosure. erebor reads the request basin's record

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `spec` | text |  |
| `code_sha` | text |  |
| `engine_sha` | text |  |
| `dealintake_config` | integer |  |
| `report_version` | text |  |
| `data_through` | date |  |
| `volumes_basis` | text |  |
| `horizon_months` | smallint |  |
| `haircut` | jsonb |  |
| `calendar_factor` | jsonb |  |
| `disclosure` | jsonb |  |
| `extents` | jsonb |  |
| `counts` | jsonb |  |
| `notes` | text |  |
| `is_record` | boolean | The record run of its basin (at most one per basin, sql/70 / D130); readers name the basin or take one record per basin. |
| `superseded_by` | bigint |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |
| `basin` | text | The basin this run forecasts (D130): one record run per basin (box_forecast_run_record_basin_uq). A run's pud_forecast rows are its basin's universe (run 19, built before step 19, also carries 4,154 Midland not_covered_emerging rows). See sql/70. |

### `box.location` (table)

BOX location ids (plan step 7, D67): one row per drillable location, outliving Novi stick ids (which do not carry across vintages). geom / lateral_ft = the stick as last seen; formation_blueox is part of identity (a re-benched stick becomes a new location). box_econ (Steven) keys on location_id. See sql/60.

~347,230 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX location ids (plan step 7, D67): key for box.pud_forecast and Steven's box_econ (step 7d); since sql/73 also our own generated sticks (source = 'box_sticks')

| column | type | description |
|---|---|---|
| `location_id` | bigint |  |
| `basin` | text |  |
| `formation_blueox` | text |  |
| `geom` | geometry(Geometry,4326) |  |
| `lateral_ft` | double precision |  |
| `first_seen_vintage` | text |  |
| `last_seen_vintage` | text |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |
| `source` | text | novi = a Novi Intelligence stick carried by vintage (box.location_source, D73 / D83). box_sticks = our own generated location: identity is (dsu_vintage, pad_id, formation_blueox, slot_no), carried between sets by co-extent overlap (>= 50 % of the shorter stick within 220 ft, 1:1). Depth is not part of identity; bench is. |
| `dsu_vintage` | text |  |
| `pad_id` | bigint | BOX sticks only: raw_novi_intel.pads.pad_id of dsu_vintage (the DSU polygon the stick was generated in). |
| `slot_no` | integer | BOX sticks only: the slot of this location inside its DSU x bench. Assigned once, never reused; not the position in the row. |
| `first_seen_set` | bigint |  |
| `last_seen_set` | bigint | BOX sticks only: the latest box.location_set this location was generated in. Behind the basin's record set = the location has stopped. |

### `box.location_analog` (table)

The named analog wells behind each covered location (the workup's provenance, D54): rank in selection order, distance (ellipse distance on a strike search), lateral, first production, transfer = carried by the short-history transfer. See sql/60.

~1,055,478 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX workup provenance (D54): per-pad workup pages (step 7c), erebor pad workup (named analogs)

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `api10` | text |  |
| `rank` | smallint |  |
| `dist_ft` | double precision |  |
| `lateral_ft` | double precision |  |
| `first_production` | date |  |
| `transfer` | boolean |  |
| `coverage` | text |  |

### `box.location_set` (table)

BOX sticks generation runs: one row per basin per run of box.sticks. is_record = the set downstream reads (at most one per basin). inputs = what was read and its digests; cfg = every threshold; backtest = the bars as written with each verdict, failures included. A set stored with a density step (December 2026 on, sql/83): counts -> candidates = what the generator placed, counts -> sticks = the survivors stored in box.location_stick, the dropped candidates in box.location_set_dropped with the step's log in box.location_set_density. A set is rebuilt exactly from box.location_set_dsu / _bench / _well + the DSU polygons of dsu_vintage (stored sticks + dropped candidates); read the float8 columns with SET extra_float_digits = 1 (the Supabase pooler default of 0 returns 15 digits, not the stored value).

~8 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks generation runs (sql/73): scripts.box_sticks_run store; one record set per basin. Read by the nightly reconciliation (etl/box_recon.py, sql/74) once that is applied; no app reads it before phases 6-7

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `basin` | text |  |
| `generator_version` | text |  |
| `code_sha` | text |  |
| `narvi_sha` | text |  |
| `dsu_vintage` | text |  |
| `pulled_at` | timestamp with time zone |  |
| `tag_run_id` | bigint |  |
| `tag_policy_digest` | text |  |
| `cfg` | jsonb |  |
| `inputs` | jsonb |  |
| `counts` | jsonb |  |
| `backtest` | jsonb |  |
| `prev_set_id` | bigint |  |
| `crosswalk` | jsonb |  |
| `notes` | text |  |
| `is_record` | boolean |  |
| `superseded_by` | bigint |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |

### `box.location_set_bench` (table)

Per set and DSU x bench: what the generator was given (depth before stack reconciliation, rung, anchors, expected error, spacing basis) and what it did (no_row_reason, target TVD after reconciliation, rows culled by reason, sticks). A bench with no stick is a row here with its reason, never an absence. tvd_err_* on a direct rung is the reported hold-out; the reconciliation does not use it. See sql/73.

~49,554 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks generator input + outcome per DSU x bench (sql/73): why a bench has no stick; scripts.box_sticks_run

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `pad_id` | bigint |  |
| `formation_blueox` | text |  |
| `inside_frac` | double precision |  |
| `tvd_in_ft` | double precision |  |
| `tvd_rung` | text |  |
| `tvd_anchor` | text[] |  |
| `tvd_err_median_ft` | double precision |  |
| `tvd_err_p90_ft` | double precision |  |
| `second_level_tvd_ft` | double precision |  |
| `two_landings` | double precision[] |  |
| `spacing_map_ft` | double precision |  |
| `spacing_basis` | jsonb |  |
| `bench_rank` | integer |  |
| `no_row_reason` | text |  |
| `target_tvd_ft` | double precision |  |
| `reconciled_shift_ft` | double precision |  |
| `spacing_final_ft` | double precision |  |
| `grid` | text |  |
| `pinned` | boolean |  |
| `rows_considered` | integer |  |
| `legs_placed` | integer |  |
| `rows_culled` | jsonb |  |
| `sticks` | integer |  |

### `box.location_set_density` (table)

The density step of a record stick set (box/sticks/density_step.py, sql/83; rules settled 2026-12-16): one row per bench row that gave way in an over-dense window of a DSU, in order, with the window that decided it. put_back = a later drop made it unnecessary and the row is in the set. Windows, caps and tolerance are flow_unit_3's. Oil EUR per ft and offset wells decide; no economics, no tier.

~986 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: Density step of a record stick set (sql/83): the bench rows that gave way per DSU, in order, with the window that decided it; review + deal work

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `pad_id` | bigint |  |
| `step_no` | integer |  |
| `formation_blueox` | text |  |
| `why` | text |  |
| `window_benches` | text |  |
| `top_tvd_ft` | double precision |  |
| `laterals` | integer |  |
| `per_section` | double precision |  |
| `cap_per_section` | double precision |  |
| `laterals_over` | double precision |  |
| `oil_eur_ft` | double precision |  |
| `wells_5mi` | integer |  |
| `put_back` | boolean |  |
| `sticks_dropped` | integer |  |

### `box.location_set_dropped` (table)

Candidates the generator placed and the density step dropped (sql/83). NOT sticks of the set: no box.location_stick row, no new box.location, no forecast in the record run, and nothing downstream reads this table as inventory. Kept so a DSU regenerates exactly (stored sticks + these) and a reviewer can see what gave way. prev_location_id = the location it was in the previous record set (that location stops).

~3,677 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: Candidates the density step dropped (sql/83): NOT sticks and never inventory; kept so a DSU regenerates exactly and a reviewer sees what gave way

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `pad_id` | bigint |  |
| `formation_blueox` | text |  |
| `slot_no` | integer |  |
| `well_name` | text |  |
| `prev_location_id` | bigint |  |
| `n_legs` | smallint |  |
| `completed_lateral_ft` | double precision |  |
| `target_tvd_ft` | double precision |  |
| `legs_geom` | geometry(MultiLineString,4326) |  |
| `oil_eur` | double precision |  |
| `gas_eur` | double precision |  |
| `detail` | jsonb |  |

### `box.location_set_dsu` (table)

Per set and DSU: the azimuth the rows were laid on and its basis, the WCA class, the well type, and the wells the generator read (well_api10 / well_member, parallel arrays). With box.location_set_bench and box.location_set_well it is the generator's exact input. See sql/73.

~9,457 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks generator input per DSU (sql/73): scripts.box_sticks_run regenerates a stored set from it

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `pad_id` | bigint |  |
| `azimuth_deg` | double precision |  |
| `azimuth_grid_deg` | double precision |  |
| `azimuth_basis` | text |  |
| `wca_class` | text |  |
| `wca_dominant` | text |  |
| `well_type` | text |  |
| `straight_ft` | double precision |  |
| `clear_width_ft` | double precision |  |
| `long_wells` | integer |  |
| `drilled_across` | boolean |  |
| `turn_at_high` | boolean |  |
| `wells_read` | integer |  |
| `well_api10` | text[] |  |
| `well_member` | boolean[] |  |
| `sticks` | integer |  |
| `legs` | integer |  |

### `box.location_set_well` (table)

Per set: every existing well the generator read (producers at any age + spud / DUC / completed), with the tag and the depth evidence used at the pull. depth_ft NULL = no depth evidence (planned survey, permit-round depth, screened out); such a well still pins rows. See sql/73.

~64,427 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks generator input per well (sql/73): tag and depth evidence at the pull; scripts.box_sticks_run

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `api10` | text |  |
| `formation_blueox` | text |  |
| `depth_ft` | double precision |  |
| `status` | text |  |
| `planned` | boolean |  |
| `screen` | text |  |
| `geom` | geometry(LineString,4326) |  |

### `box.location_source` (table)

Quarterly crosswalk: the Novi stick (report_version, stick_id) a BOX location was in each vintage. match_method seed = first load; overlap = carried from the previous vintage by co-extent overlap (rule 9; match_overlap = the share of the shorter stick); new = no predecessor. One location per stick per vintage (unique). See sql/60.

~252,925 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX quarterly Novi stick crosswalk (step 7c writer; quarterly-reload skill)

| column | type | description |
|---|---|---|
| `location_id` | bigint |  |
| `report_version` | text |  |
| `stick_id` | bigint |  |
| `match_method` | text |  |
| `match_overlap` | double precision |  |
| `pad_name` | text |  |

### `box.location_stick` (table)

BOX sticks as generated, one row per (set, location): the stick of box.location.location_id in that generation run. App-facing stick_id = location_id (positive, >= 10,000,001). legs_geom = producing legs heel to toe; turn_geom = the non-producing arc of a U-turn. completed_lateral_ft = sum of legs (the EUR driver, D56); drilled_lateral_ft adds the turn. azimuth_deg is a TRUE axial bearing in [0,180), azimuth_grid_deg the UTM 13N grid bearing the rows were laid on; gunbarrel_x_ft follows sign rule v2 with the DSU centroid as origin. The generator does not forecast and holds no economics. Rows of different benches are never tested against each other: sticks are what is possible per bench, so counts in developed DSUs overstate practical inventory. See sql/73.

~74,658 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks as generated, per set (sql/73): the future source of undrilled locations for BOX forecasts and the apps (plan phases 6-7); no reader yet

| column | type | description |
|---|---|---|
| `set_id` | bigint |  |
| `location_id` | bigint |  |
| `basin` | text |  |
| `pad_id` | bigint |  |
| `formation_blueox` | text |  |
| `slot_no` | integer |  |
| `well_name` | text |  |
| `well_type` | text |  |
| `n_legs` | smallint |  |
| `legs_geom` | geometry(MultiLineString,4326) |  |
| `turn_geom` | geometry(LineString,4326) |  |
| `completed_lateral_ft` | double precision |  |
| `drilled_lateral_ft` | double precision |  |
| `turn_radius_ft` | double precision |  |
| `turn_dls_deg_per_100ft` | double precision |  |
| `turn_arc_ft` | double precision |  |
| `azimuth_deg` | double precision |  |
| `azimuth_grid_deg` | double precision |  |
| `azimuth_basis` | text |  |
| `gunbarrel_x_ft` | double precision[] |  |
| `setback_ft` | double precision |  |
| `target_tvd_ft` | double precision |  |
| `tvd_rung` | text | How the landing depth was set: direct (the bench's own wells within a mile), thickness / bracket / offset (carried from other benches), or grid (generator 0.13: the geologist's structure grids, in place of the offset rung or as a bound on a carried landing; Delaware only). |
| `tvd_anchor` | text[] | Anchor set(s) a carried depth came from: one for thickness and offset, above + below for bracket. A name is a bench code or a pooled set (WCA = the Delaware WCA family surface). Empty on the direct rung. |
| `tvd_err_median_ft` | double precision | Held-out median error (ft) of this rung for this bench. Read it with the 2023-01-01 back-test (707 hidden producers, pull 2026-11-17): carried depths missed by more than their held-out median: thickness 1.56x (221 pairs), bracket 1.71x (25), offset 1.16x (38). Thickness and bracket fail the 1.5x bar; stated, the bar stands. Direct rung: 55.1 ft median, 82.6 % within 150 ft (121 pairs). tvd_err_p90_ft = the same hold-out at P90. |
| `tvd_err_p90_ft` | double precision |  |
| `tvd_reconciled_shift_ft` | double precision |  |
| `second_level_tvd_ft` | double precision | Thickness rung only: the neighbouring same-bench wells sit at two levels and this is the other one (flag second_level_nearby). Trust the depth less: flagged depths miss 87.1 ft (Delaware) / 74.1 ft (Midland) median on the hold-out against 50.0 / 39.2 ft unflagged. It does not say the other level is right. NULL on the bracket and offset rungs means NOT MEASURED, not "one level". |
| `spacing_ft` | double precision | Row spacing as placed (ft). spacing_map_ft = the blended per-bench spacing surface before the U-turn floor (1,200 ft) and the setback fit; clamped 440 to 1,320 ft. spacing_grid says how the rows were laid: pinned (by existing same-bench wells), map_spacing, staggered, offset, tightened, row_dropped, no_clear_band. |
| `spacing_map_ft` | double precision |  |
| `spacing_grid` | text |  |
| `spacing_n_eff` | double precision |  |
| `spacing_weighted_median_ft` | double precision |  |
| `spacing_band` | text |  |
| `spacing_band_ft` | double precision |  |
| `flags` | text[] | pinned: rows fixed by existing same-bench wells. two_landings_observed: the DSU's own wells of this bench land at two levels (one landing is placed). second_level_nearby: see second_level_tvd_ft. dsu_drilled_across: a U-turn DSU whose own wells run >= 1.3x its longest row (a shapefile artifact; the stick is kept). |
| `match_method` | text | How this stick got its location_id: seed (first set of the basin), overlap (carried from the previous set: match_share of the shorter stick alongside, match_offset_ft sideways), new (no predecessor). |
| `match_share` | double precision |  |
| `match_offset_ft` | double precision |  |
| `detail` | jsonb |  |

### `box.location_water_analog` (table)

Named analogs behind each location's WATER (sql/62, D107): same-bench wells whose water is MEASURED (sql/41 measured; NM unless insufficient; seller VDR daily water), selected with box_v2's first-ring rules on circles over 5 / 7.5 / 10 / 15 / 20 mi then 30 / 40 / 50 mi until 10 eligible. water_label = the label used; a calculated-fallback cohort (fewer than 3 measured at 50 mi) lists its non-measured wells and the stream row's params say so. Different from box.location_analog (the oil / gas cohort).

~1,093,551 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX water workup provenance (D107, sql/62): named measured-water analogs per location; Steven

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `api10` | text |  |
| `rank` | smallint |  |
| `dist_ft` | double precision |  |
| `state_code` | text |  |
| `water_label` | text |  |
| `first_production` | date |  |
| `coverage` | text |  |

### `box.pud_forecast` (table)

One row per (run, location). A run on BOX sticks (since 2026-11-24): every non-producing stick of the record stick set it was stored on; recon_status = the stick's status at the store (open / permitted / pending / conflict / crowded). coverage: covered = carries a forecast; covered_provisional = the same on a provisional bench (D105) - ONLY on runs before the December 2026 refresh, which retired the tier (a refresh run stores every forecast as covered); not_covered_no_precedent = searched, but its proximity configuration has no drilled precedent near it (search provenance kept, no forecast); not_covered_conflict = the stick is conflict or crowded (not drillable); not_covered_no_analogs = fewer than 3 analogs. The remaining classes (emerging, wcxy, unvalidated, outside_extent) belong to runs on Novi sticks. Not-covered rows carry no forecast and no volumes. Every forecast: coverage IN (covered, covered_provisional). See sql/60, sql/63, sql/65, sql/71, sql/79, sql/83.

~74,522 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX coverage-classed PUD forecasts (step 7): erebor map / selection / Highgrade coverage class per location (not covered = a class, never a zero); Steven

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `stick_id` | bigint | The location's stick id as the apps know it (UNIQUE per run). Run on Novi sticks: the Novi stick_id. Run on BOX sticks: the same number as location_id (10,000,001 and up). |
| `basin` | text |  |
| `bench` | text |  |
| `formation_blueox` | text |  |
| `recon_status` | text | Reconciliation status of the location when the run was built. Run on Novi sticks (through runs 30 / 32): remaining_pud / conflict / not_reconciled (curated.reconciled_inventory, sql/68). Run on BOX sticks: the nightly status of the stick (curated.box_location_status, sql/74): open / permitted / pending / conflict, crowded when the crowded flag was set, not_reconciled when the nightly had not judged it. conflict and crowded BOX sticks are not_covered_conflict; a producing stick is not in the run. |
| `coverage` | text |  |
| `inside_extent` | boolean |  |
| `extent_id` | bigint |  |
| `pad_name` | text |  |
| `lateral_ft` | double precision |  |
| `completed_lateral_ft` | double precision |  |
| `planned_spacing_ft` | double precision | D64: in-bench perpendicular gap to the nearest same-bench sticks (PUD or PDP) in the as-planned inventory; spacing_source default_880 when none. Feeds the deal-intake representative-spacing analog filter. |
| `spacing_source` | text | Where planned_spacing_ft comes from. neighbour_gap / default_880: the D64 nearest same-bench neighbour of a Novi stick, or 880 ft when it has none. generator: the spacing a BOX stick was placed at (box.location_stick.spacing_ft). |
| `search_mode` | text |  |
| `radius_mi` | double precision |  |
| `radius_class` | text | D69: 5 mi ring (analogs found within the first 5-mi ring) or past 5 mi (search expanded; D55 strike ellipse where local strike is trusted). The workup states the measured package range of the class (box.forecast_run.disclosure). |
| `n_analogs` | integer |  |
| `short_lateral` | boolean |  |
| `flags` | text[] |  |
| `workup_ref` | text | D65: the per-pad workup page this location is rendered on. |

### `box.pud_forecast_month` (table)

Monthly volumes per forecast location x stream, months 1-600: exact per-month integrals (D39) of params x lateral_mult, times the stream's multipliers (a refresh run: proximity x bench calibration, one flat factor on every month; earlier runs: the D62 haircut by month and the oil proximity factor). UPTIME-FREE (D63): apply F(k) OR a downtime factor, never both. Sum of months = eur within 0.1 %. See sql/60, sql/83.

~120,231,784 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX monthly volumes, uptime-free (D63): Steven's econ (box_econ, step 7d); erebor AOI BOX profile (mean per 1,000 ft + sum)

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `stream` | text |  |
| `month_no` | smallint |  |
| `volume` | double precision |  |

### `box.pud_forecast_stream` (table)

Per (run, forecast location, stream): params = the analog cohort P50 curve per 1,000 ft (oil, gas; Di NOMINAL per year) or the WOR ratio (water, D107, on the raw cohort x lateral oil, D108); lateral_mult; and the EUR as the product it is: eur = eur_raw x eur_haircut x prox_factor x calibration. A refresh run (December 2026 on) stores eur_haircut = 1 and carries the bench calibration; earlier runs carry the walk-forward haircut and calibration = 1. eur_per_kft, cum12, cum24 are delivered values, uptime-free. tier = the WATER stream's own tier (D110). See sql/60, sql/62, sql/65, sql/83.

~201,400 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX per-stream EUR + analog P50 params (step 7): erebor map tiles / selection / Highgrade EUR and EUR/ft, Blue Ox drop overlay; Steven

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `stream` | text |  |
| `params` | jsonb |  |
| `lateral_mult` | double precision |  |
| `eur_haircut` | double precision | Walk-forward EUR haircut of the stream (D62 / D92; eur_raw x eur_haircut). 1 on a refresh run (December 2026 on: no haircut; the bench calibration column carries the adjustment) and on streams that never had one (water; D97 / D122 groups). |
| `eur_raw` | double precision |  |
| `eur` | double precision |  |
| `eur_per_kft` | double precision |  |
| `cum12` | double precision |  |
| `cum24` | double precision |  |
| `coverage` | text |  |
| `tier` | text | Acceptance tier of the WATER stream (sql/62, D107-D110): validated where its group passed the D109 rule, else provisional. NULL on oil / gas rows. Runs before the December 2026 refresh: an oil / gas tier is pud_forecast.coverage (covered = validated, covered_provisional = provisional, D105). Refresh runs have no oil / gas tier: one calibration per bench (column calibration). |
| `prox_factor` | double precision | Multiplier of the PDP-proximity layer. D113 runs (11-25): oil only, the table factor <= 1. D150 runs (step 23, runs 30-38): oil only, level x F_rule. Refresh runs (sql/83): F_rule with NO level on oil; on gas F_rule ^ 0.5 in the Delaware and 1 in the Midland; 1 on water. eur = eur_raw x eur_haircut x prox_factor x calibration. See sql/65, sql/71, sql/83. |
| `calibration` | double precision | Bench calibration of the stream (sql/83, refresh of December 2026): recent wells' actual / (cohort x lateral x F(k) x proximity), one flat multiplier on every month; per basin, bench and stream in box.forecast_run.disclosure -> calibration_26. 1 on water and on every run before the refresh. eur = eur_raw x eur_haircut x prox_factor x calibration. |

### `box.pud_proximity` (table)

D112-D116 (study docs/box/prox-2026-10-19): one row per forecast-universe PUD of a run that measured PDP proximity. Parents = existing producing horizontals >= 12 months on production at the run's data date, >= 30 % alongside the PUD stick, inside the class envelope (same pool 1,400 ft hz; topfill 800 ft vt / 1,400 ft hz; underfill 500 ft vt / 1,400 ft hz); no shielding exemption; permit-round producer TVDs counted and flagged. outcome: as_is_unexposed / as_is_single_parent (BOX as-is, factor 1); haircut (multi-parent with drilled precedent: oil x factor, label validated_with_exception - the pre-registered walk-forward failed as written, multi-parent cells held within +-5 %, to be confirmed on the 2026 prospective cohort); no_forecast_precedent (< 30 drilled multi-parent wells of the bench pair) and no_forecast_package (factor <= 0.80 and < 30 drilled packages) -> coverage not_covered_no_precedent. factor = what the configuration's cum-24 table gives (stored on no-forecast rows too). table_ref = sha256 of the haircut table + the pre-registration commit. See sql/65.

~74,282 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX PDP-proximity configuration / haircut / precedent per PUD (D112-D116, sql/65): erebor proximity filter + tiles + pad workup; Steven

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `coverage` | text |  |
| `config_class` | text |  |
| `n_same` | smallint |  |
| `n_topfill` | smallint |  |
| `n_underfill` | smallint |  |
| `n_parents_total` | smallint |  |
| `flanked_same` | boolean |  |
| `flanked_topfill` | boolean |  |
| `flanked_underfill` | boolean |  |
| `outcome` | text | D113 (runs 11-25): as_is_unexposed / as_is_single_parent / haircut / no_forecast_precedent / no_forecast_package. D150 (step 23 on): level_unexposed / factor_single_parent / factor_multi_parent (by the D150 counting parents) and the no_forecast_* gates (D114 precedent + package; Midland also pattern + spacing, 21a revisions 1 / 5). See sql/65, sql/71. |
| `factor` | double precision |  |
| `haircut_key` | text |  |
| `pair_key` | text |  |
| `prec_multi` | integer |  |
| `prec_package` | integer |  |
| `label` | text |  |
| `n_permit_parents` | smallint |  |
| `n_recent_producers` | smallint |  |
| `table_ref` | text |  |
| `far_parents_only` | boolean | Refresh runs (sql/83): TRUE = the precedent / package / pattern / spacing gate would have refused this stick for producers farther than the near envelope only; it is forecast (Michael 2026-12-17). NULL on earlier runs. |
| `precedent` | text | Local drilled-precedent FLAG of the stick's setup (box/precedent_flag.py; sql/83): not_in_zone / tested (wells drilled into the same setup nearby: precedent_wells) / untested_here. A flag only: it never changes a forecast or an outcome. zone_parents / zone_side = the setup read. |
| `precedent_wells` | integer |  |
| `zone_parents` | integer |  |
| `zone_side` | text |  |

### `box.pud_proximity_parent` (table)

The named parents behind box.pud_proximity: one row per counted parent (class, bench, vertical / horizontal gap ft, signed offset ft + = left of the PUD stick's heading, share of the PUD stick alongside, age at the data date, permit-round TVD flag). See sql/65.

~297,955 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX PDP-proximity provenance (sql/65): named depleted parents per PUD; erebor pad workup

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `api10` | text |  |
| `cls` | text |  |
| `parent_bench` | text |  |
| `dv_ft` | double precision |  |
| `dh_ft` | double precision |  |
| `dxy_ft` | double precision |  |
| `overlap` | double precision |  |
| `age_days` | integer | Days on production at the run's data date. Delaware: >= 365 (D115). Midland stick side: every existing producer counts (21a revision 4), so >= 0. See sql/71. |
| `permit` | boolean |  |

### `box.risk_factor` (table)

SUPERSEDED (D54/D57/D66, 2026-10-14): record of the retired area-curve + factor-chain method; the production forecast is box.pud_forecast (sql/60). Kept, never read by apps. BOX development-scenario factors of record (D41-D47). Estimator Poisson PML (ratio of arithmetic means), location FE (TC area; 5-mi block where a bench has no areas) + first-prod-year FE, reference = codev_stack with no same-bench parent (level reference, factor 1), 90 % cluster-bootstrap CI over 3-mi blocks. estimate = the term's own estimate; factor = the factor of record after the D45 ladder (rung 1 pair n >= 30, 2 class in bench, 3 class across benches; n_basis = wells behind the factor used). Oil / water metric = cum-12 per 1,000 ft, applied as a uniform scale of the reference curve (D43, applies_to both). Gas metric = 12-mo GOR / the D30 local level, applied through alpha on top of the oil factor (D46). Factors combine: pair x infill. pud_applicable = false for standalone (scoring actual wells only; an unparented PUD gets the reference, D44). bench '*' = pooled across benches. See sql/58.

~108 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: SUPERSEDED (D66): factors of the retired factor chain; step-6 hindcast scoring only

| column | type | description |
|---|---|---|
| `risk_factor_id` | bigint |  |
| `version` | integer |  |
| `basin` | text |  |
| `bench` | text |  |
| `stream` | text |  |
| `metric` | text |  |
| `level` | text |  |
| `term` | text |  |
| `dev_scenario` | text |  |
| `parent_bench` | text |  |
| `estimate` | double precision |  |
| `ci_lo` | double precision |  |
| `ci_hi` | double precision |  |
| `n_pairs` | integer |  |
| `n_clusters` | integer |  |
| `factor` | double precision |  |
| `rung` | smallint |  |
| `rung_label` | text |  |
| `n_basis` | integer |  |
| `applies_to` | text |  |
| `estimator` | text |  |
| `pud_applicable` | boolean |  |
| `params` | jsonb |  |
| `generated_from_run` | text |  |
| `is_record` | boolean |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |

### `box.stick_screen` (table)

BOX sticks flow-unit screen, one scoring run per basin (sql/81; scripts.box_stick_screen_store, explicit go). The screen asks whether a 300 ft TVD window of a DSU plans more laterals than anyone has drilled in those benches nearby; it flags whole bench rows and changes no stick, forecast, econ or inventory row. is_record = the screen apps read (one per basin).

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: BOX sticks flow-unit screen, one scoring run per basin (sql/81): scripts.box_stick_screen_store, explicit go; one record screen per basin

| column | type | description |
|---|---|---|
| `screen_id` | bigint |  |
| `set_id` | bigint |  |
| `basin` | text |  |
| `rule` | text |  |
| `rule_cfg` | jsonb |  |
| `code_sha` | text |  |
| `pulled_at` | timestamp with time zone |  |
| `created_at` | timestamp with time zone |  |
| `counts` | jsonb | At the pull: inventory_sticks, flagged_sticks, dsus_flagged, windows. |
| `is_record` | boolean |  |

### `box.stick_screen_record` (view)

The flagged sticks of the record flow-unit screens with their window (sql/81). EMPTY since 2026-12-23: the record stick sets of the December 2026 refresh hold only the bench rows that survive the density step (box.location_set_density / _dropped, sql/83), so no screen is stored on them and nothing is flagged; the screens of the earlier sets are kept in box.stick_screen with is_record false. Join on (set_id, location_id); a stick with no row is not flagged.

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | reads: `box.stick_screen`, `box.stick_screen_stick`, `box.stick_screen_window` | consumers: Flow-unit screen as apps read it (sql/81): EMPTY since the December 2026 refresh (density runs before the record; no screen on the record sets); deal-intake, erebor and narvi still join it

| column | type | description |
|---|---|---|
| `location_id` | bigint |  |
| `set_id` | bigint |  |
| `basin` | text |  |
| `pad_id` | bigint |  |
| `screen_id` | bigint |  |
| `rule` | text |  |
| `pulled_at` | timestamp with time zone |  |
| `pass_no` | smallint |  |
| `flagged_bench` | text |  |
| `benches` | text[] |  |
| `laterals` | smallint |  |
| `per_section` | numeric(6,2) |  |
| `cap_per_section` | numeric(6,2) |  |
| `laterals_over` | numeric(6,2) |  |
| `cap_pad_id` | bigint |  |
| `alternate_benches` | text[] |  |
| `alternate_clears` | boolean |  |
| `choice` | text |  |
| `reason` | text |  |

### `box.stick_screen_stick` (table)

One flagged stick of a screen (sql/81). A stick not listed is not flagged. A U-turn stick is flagged whole. Flagged sticks still count as inventory and keep their forecast and econ rows: apply the flag only to sticks that count as inventory in curated.box_location_status.

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: Flow-unit screen, one flagged stick (sql/81): a stick not listed is not flagged; flagged sticks still count as inventory

| column | type | description |
|---|---|---|
| `screen_id` | bigint |  |
| `location_id` | bigint |  |
| `set_id` | bigint |  |
| `pad_id` | bigint |  |
| `pass_no` | smallint |  |

### `box.stick_screen_window` (table)

One flagged window of a DSU (sql/81): its benches, the laterals planned and drilled in it per 5,280 ft of developed width, the cap read from drilled DSUs nearby, and the bench row that gives way. Densities are laterals per section of DEVELOPED width, a U-turn = 2 laterals.

~0 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: Flow-unit screen, one flagged 300 ft window per DSU (sql/81): the density arithmetic, the bench row that gives way, the alternate row

| column | type | description |
|---|---|---|
| `screen_id` | bigint |  |
| `pad_id` | bigint |  |
| `pass_no` | smallint |  |
| `benches` | text[] |  |
| `top_tvd_ft` | numeric(7,1) |  |
| `laterals` | smallint |  |
| `per_section` | numeric(6,2) |  |
| `cap_per_section` | numeric(6,2) |  |
| `laterals_over` | numeric(6,2) | Laterals in the window above the cap. A reviewer may thin rows by this many in place of dropping the flagged row; thinning re-spaces a row and needs a forecast run. |
| `cap_pad_id` | bigint |  |
| `cap_dsus` | smallint |  |
| `cap_radius_mi` | numeric(4,1) |  |
| `flagged_bench` | text |  |
| `flagged_sticks` | smallint |  |
| `alternate_benches` | text[] |  |
| `alternate_clears` | boolean |  |
| `choice` | text | row = the rule picked the row with the least drilled precedent. either = a substitute bench could give way in its place (alternate_benches). reviewer = BS3_S or WCXY: no order holds between them, the reviewer chooses from local offsets; the flag sits on flagged_bench only so that counts are defined. |
| `reason` | text |  |

### `box.tc_area` (table)

SUPERSEDED (D54/D57/D66, 2026-10-14): record of the retired area-curve + factor-chain method; the production forecast is box.pud_forecast (sql/60). Kept, never read by apps. BOX type-curve areas (plan step 4, D9): contiguous pieces of an extent of record, built by box/tc_area.py (contiguity-constrained Ward agglomeration of 1-mi hex cells on log 12-mo oil/ft of the D9 cohort, k by 5-fold CV on 3-mi blocks, paired 1-SE rule). The areas of one (extent_id, version) tile the extent. is_record marks the area set of record per extent. n_wells = 12-mo D9 cohort wells (fp >= 2016, lateral 6,000-13,000 ft, 12 full months) inside the area. Vintage normalized by filter only; operator/completion confounding accepted for v1. See sql/57.

~35 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: SUPERSEDED (D66): record of the retired area-curve method; step-6 hindcast comparison only

| column | type | description |
|---|---|---|
| `area_id` | bigint |  |
| `extent_id` | bigint |  |
| `version` | integer |  |
| `area_no` | integer |  |
| `geom` | geometry(MultiPolygon,4326) |  |
| `area_sqmi` | double precision |  |
| `n_wells` | integer |  |
| `response` | text |  |
| `cohort_stats` | jsonb | Per-area responses in bbl per lateral ft: 12-mo / 24-mo oil P50 (SPE: P10 = HIGH) with their own n, Novi 30-yr oil EUR/ft (vendor horizon, a screen), member tags (WCA_1 / WCA_2 / WCXY one-way, D19/D20), median first-prod year, top operator share, D1 PUD counts. |
| `params` | jsonb | Method knobs (cell size, field kNN, D9 floor, CV folds/blocks/seed), the CV pick (k_1se, k_min, held-out R2) and the input well set. |
| `generated_from_run` | text |  |
| `is_record` | boolean |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |

### `box.tc_member` (table)

SUPERSEDED (D54/D57/D66, 2026-10-14): record of the retired area-curve + factor-chain method; the production forecast is box.pud_forecast (sql/60). Kept, never read by apps. Wells behind each BOX type curve (one row per curve x well). included = the well has a fit for the curve's stream; n_wells on box.type_curve = included rows. dev_scenario / parent_bench / infill = the BOX pooled-bench scenario (D42: same-pool vertical parents count as lateral infill); factor = the risk factor of record used for ref_mult; weight = actual cum-12 per 1,000 ft. See sql/58.

~22,581 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: SUPERSEDED (D66): provenance of the retired area curves

| column | type | description |
|---|---|---|
| `tc_id` | bigint |  |
| `api10` | text |  |
| `included` | boolean |  |
| `drop_reason` | text |  |
| `lateral_ft` | double precision |  |
| `dev_scenario` | text |  |
| `parent_bench` | text |  |
| `infill` | boolean |  |
| `factor` | double precision |  |
| `weight` | double precision |  |

### `box.type_curve` (table)

SUPERSEDED (D54/D57/D66, 2026-10-14): record of the retired area-curve + factor-chain method; the production forecast is box.pud_forecast (sql/60). Kept, never read by apps. BOX type curves (plan step 5, D10/D15/D30/D32/D38-D40): one row per TC area of record x stream x version. Curve of record = the cohort MEAN per 1,000 ft of lateral (labelled mean, never P50) of the members' peak_ramp-aligned per-well forecasts, fitted by blueox-boxfit @ engine_sha. Oil / water: ramp + modified-hyperbolic Arps, Di NOMINAL per year, own Di cap per stream (oil 4.0, water 12.0), Df 0.08 (Delaware). Gas: ratio mode ln R = alpha + beta * Np (R mcf/bbl, Np cumulative oil bbl per 1,000 ft) on the oil curve; a location's local 12-mo GOR shifts alpha (D30). params = the AS-BUILT mixed-scenario cohort curve; reference-scenario curve = qo and qi x ref_mult (D43 uniform scale). EUR = raw 50-yr integral (no economic limit). Monthly volumes are exact per-month integrals of params (D39). See sql/58.

~105 rows | on demand (BOX batch: scripts.box_extents_export / box_extents_import / box_tc_areas --store / the step-7c production run; app-owned, ETL never touches) | consumers: SUPERSEDED (D66): record of the retired area-curve method; step-6 hindcast comparison only

| column | type | description |
|---|---|---|
| `tc_id` | bigint |  |
| `area_id` | bigint |  |
| `version` | integer |  |
| `stream` | text |  |
| `statistic` | text |  |
| `mode` | text |  |
| `relaxation_step` | smallint | D10 ladder rung that built the curve: 1 strict, 2 relax lateral, 4 borrow neighbouring areas, 5 parent bench. 3 (relax vintage) is retired (D37) and refused. |
| `relaxation_label` | text |  |
| `thin` | boolean |  |
| `n_wells` | integer |  |
| `anchors` | jsonb |  |
| `params` | jsonb | Arps rows: qo / qi (calendar-day rate per 1,000 ft at the ramp start / peak), peak_index_months, Di_nominal (/yr), Di_eff_1yr, b, Df. Ratio row (gas): alpha, beta (per bbl/kft of cumulative oil), sub_mode, ratio units mcf/bbl. |
| `eur_per_kft` | double precision |  |
| `cum12_kft` | double precision |  |
| `ref_mult` | double precision | Reference-scenario multiplier (D43): sum(w/f)/sum(w) over the included members, w = actual cum-12 per 1,000 ft, f = the member's factor of record (box.risk_factor, same stream). NULL for gas: the gas level is set per location (D30 local GOR + D46 factor). |
| `fit_meta` | jsonb | Fit diagnostics: r2, rule-6 reconcile (exact months vs stored), trapezoid gap, cum-6/12/24 per kft, P50 fit (diagnostic), curve vs actual cohort mean cum-12/24. |
| `engine_sha` | text |  |
| `data_asof` | date |  |
| `generated_from_run` | text |  |
| `is_record` | boolean |  |
| `created_at` | timestamp with time zone |  |
| `created_by` | text |  |

## Schema `box_econ`

### `box_econ.box_pud_econ` (table)

Steven's economics on BOX forecasts (contract table, plan step 7d; D13 display-only, never flows back). One row per (box.forecast_run, box.location, deck, assumption set); only covered locations of a run can be priced; a priced run cannot be deleted. Metric names and provenance mirror his sandbox box_econ.pud_econ (schema_version 1.0.0). downtime_basis states which downtime treatment priced the uptime-free BOX volumes (D63 / D81: his own factor or BOX's published F(k), never both). oil_eur / gas_eur / ll_ft = what he priced, echoed for the tie-out view. A screen like Novi's NPV columns, not authoritative economics inside this stack. See sql/61.

~1,008,111 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches) | consumers: Steven's econ on BOX locations (contract, sql/61): erebor map / selection / Highgrade econ screen, record run + one deck, with provenance (display only, D13); never read by box

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `coverage` | text |  |
| `deck_id` | text |  |
| `assumption_set_id` | text |  |
| `downtime_basis` | text | Which downtime treatment priced the uptime-free BOX volumes. steven_downtime_factor = his own flat downtime factor. box_calendar_factor = the published BOX F(k): on a run of the December 2026 refresh (sql/83) the paired F(k) at month 24 (Fk24_pair in box.forecast_run.disclosure, key calendar_factor_paired_26), one flat factor per basin, formation_blueox and stream applied to every month (not a monthly curve), oil and gas separate, water following oil, uncapped; on an earlier run box.forecast_run.calendar_factor. Required: D63 forbids applying two treatments and the row must say which. |
| `wti` | double precision |  |
| `hh` | double precision |  |
| `pv0_mm` | double precision |  |
| `pv10_mm` | double precision |  |
| `pv15_mm` | double precision |  |
| `pv20_mm` | double precision |  |
| `pv25_mm` | double precision |  |
| `pv30_mm` | double precision |  |
| `irr_pct` | double precision |  |
| `roi` | double precision |  |
| `payback_months` | double precision |  |
| `capex_mm` | double precision |  |
| `breakeven_wti_pv20` | double precision |  |
| `breakeven_reason` | text |  |
| `unpriced_reason` | text |  |
| `oil_eur` | double precision | The oil EUR (bbl) of the BOX curve as LOADED, before any downtime factor (a downtime factor scales volumes, not the curve); the tie-out view compares it with box.pud_forecast_stream.eur. Same for gas_eur (mcf). |
| `gas_eur` | double precision |  |
| `ll_ft` | double precision |  |
| `screen_pass` | boolean |  |
| `rejection_step` | text |  |
| `build_id` | text |  |
| `schema_version` | text |  |
| `git_sha` | text |  |
| `built_at` | timestamp with time zone |  |
| `pushed_at` | timestamp with time zone |  |
| `pushed_by` | text |  |

### `box_econ.box_pud_econ_attrs` (table)

~63,340 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `recon_status` | text |  |
| `u_turn` | boolean |  |
| `operator` | text |  |
| `drilled_lateral_ft` | double precision |  |
| `drill_capex_mm` | double precision |  |
| `completion_capex_mm` | double precision |  |
| `facility_capex_mm` | double precision |  |
| `pad_wells` | integer |  |

### `box_econ.box_pud_econ_full` (view)

~0 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches) | reads: `box_econ.box_pud_econ`, `box_econ.box_pud_econ_attrs`

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `coverage` | text |  |
| `deck_id` | text |  |
| `assumption_set_id` | text |  |
| `downtime_basis` | text |  |
| `wti` | double precision |  |
| `hh` | double precision |  |
| `pv0_mm` | double precision |  |
| `pv10_mm` | double precision |  |
| `pv15_mm` | double precision |  |
| `pv20_mm` | double precision |  |
| `pv25_mm` | double precision |  |
| `pv30_mm` | double precision |  |
| `irr_pct` | double precision |  |
| `roi` | double precision |  |
| `payback_months` | double precision |  |
| `capex_mm` | double precision |  |
| `breakeven_wti_pv20` | double precision |  |
| `breakeven_reason` | text |  |
| `unpriced_reason` | text |  |
| `oil_eur` | double precision |  |
| `gas_eur` | double precision |  |
| `ll_ft` | double precision |  |
| `screen_pass` | boolean |  |
| `rejection_step` | text |  |
| `build_id` | text |  |
| `schema_version` | text |  |
| `git_sha` | text |  |
| `built_at` | timestamp with time zone |  |
| `pushed_at` | timestamp with time zone |  |
| `pushed_by` | text |  |
| `recon_status` | text |  |
| `u_turn` | boolean |  |
| `operator` | text |  |
| `drilled_lateral_ft` | double precision |  |
| `drill_capex_mm` | double precision |  |
| `completion_capex_mm` | double precision |  |
| `facility_capex_mm` | double precision |  |
| `pad_wells` | integer |  |

### `box_econ.box_pud_econ_tie` (view)

Tie-out: the EUR Steven priced vs the BOX stream EUR of the same run + location (gap = priced / box - 1; eur_tie_fail beyond +-0.5 %). See sql/61.

~0 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches) | reads: `box.pud_forecast_stream`, `box_econ.box_pud_econ` | consumers: tie-out of the EUR Steven priced vs the BOX EUR: QC before any screen (step 8)

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `location_id` | bigint |  |
| `deck_id` | text |  |
| `assumption_set_id` | text |  |
| `priced_oil_eur` | double precision |  |
| `box_oil_eur` | double precision |  |
| `oil_eur_gap` | double precision |  |
| `priced_gas_eur` | double precision |  |
| `box_gas_eur` | double precision |  |
| `gas_eur_gap` | double precision |  |
| `eur_tie_fail` | boolean |  |

### `box_econ.box_pud_runs` (table)

~3 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `box_run_id` | text |  |
| `schema_version` | text |  |
| `code_sha` | text |  |
| `forecast_run` | bigint |  |
| `horizon_months` | integer |  |
| `deck_file_sha256` | text |  |
| `downtime_factor` | double precision |  |
| `values_digest` | text |  |
| `gpkg_digest` | text |  |
| `report_version` | text |  |
| `box_ii_spatial_tree` | text |  |
| `store_build_id` | text |  |
| `built_at` | timestamp with time zone |  |
| `econ_run_id` | text |  |
| `n_locations` | bigint |  |
| `n_priced` | bigint |  |
| `n_rows` | bigint |  |
| `basin` | text |  |
| `superseded_at` | timestamp with time zone |  |
| `location_defaults` | text |  |

### `box_econ.decks` (table)

~16 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `deck_id` | text |  |
| `run_id` | text |  |
| `wti` | double precision |  |
| `hh` | double precision |  |
| `oil_diff` | double precision |  |
| `gas_diff` | double precision |  |
| `ngl_pct_wti` | double precision |  |
| `nri` | double precision |  |
| `assumption_set_id` | text |  |

### `box_econ.runs` (table)

~0 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `schema_version` | text |  |
| `code_sha` | text |  |
| `box_ii_spatial_pin` | text |  |
| `box_ii_spatial_tree` | text |  |
| `deck_grid` | jsonb |  |
| `vintage_report_version` | text |  |
| `store_build_id` | text |  |
| `curve_cache_digest` | text |  |
| `values_digest` | text |  |
| `gpkg_digest` | text |  |
| `report_version` | text |  |
| `conventions_tag` | text |  |
| `built_at` | timestamp with time zone |  |
| `n_sticks` | bigint |  |
| `n_priced` | bigint |  |
| `n_parked` | bigint |  |
| `n_rows` | bigint |  |
| `seconds_engine` | double precision |  |
| `seconds_write` | double precision |  |
| `deck_file_sha256` | text |  |
| `box_forecast_run` | bigint |  |
| `box_horizon_months` | integer |  |
| `downtime_factor` | double precision |  |

### `box_econ.stick_deck_metrics` (table)

~2,672,217 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `stick_id` | bigint |  |
| `deck_id` | text |  |
| `irr_pct` | double precision |  |
| `roi` | double precision |  |
| `payback_months` | double precision |  |

### `box_econ.stick_econ` (view)

~0 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches) | reads: `box_econ.decks`, `box_econ.stick_deck_metrics`, `box_econ.stick_inputs`, `box_econ.stick_pv_coeffs`

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `stick_id` | bigint |  |
| `deck_id` | text |  |
| `vintage_report_version` | text |  |
| `assumption_set_id` | text |  |
| `wti` | double precision |  |
| `hh` | double precision |  |
| `pv0_mm` | double precision |  |
| `pv10_mm` | double precision |  |
| `pv15_mm` | double precision |  |
| `pv20_mm` | double precision |  |
| `pv25_mm` | double precision |  |
| `pv30_mm` | double precision |  |
| `irr_pct` | double precision |  |
| `roi` | double precision |  |
| `payback_months` | double precision |  |
| `capex_mm` | double precision |  |
| `breakeven_wti_pv20` | double precision |  |
| `breakeven_reason` | text |  |
| `bo_per_ft` | double precision |  |
| `oil_cut` | double precision |  |
| `ll_ft` | double precision |  |
| `county` | text |  |
| `cost_basin` | text |  |
| `oil_eur` | double precision |  |
| `gas_eur` | double precision |  |
| `eur_tie_fail` | boolean |  |
| `screen_pass` | boolean |  |
| `rejection_step` | text |  |
| `deplet_t` | text |  |
| `recon_status` | text |  |
| `inflation_ratio` | double precision |  |
| `pdp_count_3mi` | double precision |  |
| `offset_median_eur_ft` | double precision |  |
| `operator` | text |  |
| `zone` | text |  |
| `unique_id` | text |  |
| `unpriced_reason` | text |  |

### `box_econ.stick_inputs` (table)

~167,015 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `stick_id` | bigint |  |
| `vintage_report_version` | text |  |
| `assumption_set_id` | text |  |
| `capex_mm` | double precision |  |
| `bo_per_ft` | double precision |  |
| `oil_cut` | double precision |  |
| `ll_ft` | double precision |  |
| `county` | text |  |
| `cost_basin` | text |  |
| `oil_eur` | double precision |  |
| `gas_eur` | double precision |  |
| `eur_tie_fail` | boolean |  |
| `screen_pass` | boolean |  |
| `rejection_step` | text |  |
| `deplet_t` | text |  |
| `recon_status` | text |  |
| `inflation_ratio` | double precision |  |
| `pdp_count_3mi` | double precision |  |
| `offset_median_eur_ft` | double precision |  |
| `operator` | text |  |
| `zone` | text |  |
| `unique_id` | text |  |

### `box_econ.stick_pv_by_deck` (view)

~0 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches) | reads: `box_econ.decks`, `box_econ.stick_pv_coeffs`

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `stick_id` | bigint |  |
| `vintage_report_version` | text |  |
| `deck_id` | text |  |
| `wti` | double precision |  |
| `hh` | double precision |  |
| `pv0_mm` | double precision |  |
| `pv10_mm` | double precision |  |
| `pv15_mm` | double precision |  |
| `pv20_mm` | double precision |  |
| `pv25_mm` | double precision |  |
| `pv30_mm` | double precision |  |

### `box_econ.stick_pv_coeffs` (table)

~167,015 rows | on demand (Steven pushes; contract table sql/61 owned by postgres, writer box_econ_writer; ETL never touches)

| column | type | description |
|---|---|---|
| `run_id` | text |  |
| `stick_id` | bigint |  |
| `vintage_report_version` | text |  |
| `a_pv0` | double precision |  |
| `b_pv0` | double precision |  |
| `c_pv0` | double precision |  |
| `a_pv10` | double precision |  |
| `b_pv10` | double precision |  |
| `c_pv10` | double precision |  |
| `a_pv15` | double precision |  |
| `b_pv15` | double precision |  |
| `c_pv15` | double precision |  |
| `a_pv20` | double precision |  |
| `b_pv20` | double precision |  |
| `c_pv20` | double precision |  |
| `a_pv25` | double precision |  |
| `b_pv25` | double precision |  |
| `c_pv25` | double precision |  |
| `a_pv30` | double precision |  |
| `b_pv30` | double precision |  |
| `c_pv30` | double precision |  |

## Schema `meta`

### `meta.box_recon_run` (table)

Nightly BOX sticks reconciliation run log (etl/box_recon.py, sql/74): one row per run. status written = the status and stale tables were replaced; breaker = more than max(200, 1 %) of locations changed with the same record sets and rule version, so nothing was written; failed = the step errored and the previous tables stand. counts = per basin: sticks, each status, crowded, inventory.

~26 rows | continuous (ETL bookkeeping) | consumers: nightly BOX sticks reconciliation run log + circuit breaker (etl/box_recon.py); shadow review (gate 5d)

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `started_at` | timestamp with time zone |  |
| `finished_at` | timestamp with time zone |  |
| `status` | text |  |
| `wrote` | boolean |  |
| `predicate_version` | text |  |
| `set_ids` | bigint[] |  |
| `wells_read` | integer |  |
| `counts` | jsonb |  |
| `changed` | integer |  |
| `breaker_limit` | integer |  |
| `stale_dsu_bench` | integer |  |
| `seconds` | double precision |  |
| `error` | text |  |

### `meta.etl_log` (table)

One row per ETL step run (source x table_name), written by etl/db.py log_etl_run: status running/success/failed, row counts, timings. Doubles as the incremental cursor for Enverus pulls (updateddate > last success) and the curated refresh gate.

~3,989 rows | continuous (ETL bookkeeping)

| column | type | description |
|---|---|---|
| `etl_log_id` | bigint |  |
| `source` | text |  |
| `table_name` | text |  |
| `run_started_at` | timestamp with time zone |  |
| `run_finished_at` | timestamp with time zone |  |
| `status` | text |  |
| `rows_inserted` | bigint |  |
| `rows_updated` | bigint |  |
| `rows_deleted` | bigint |  |
| `bytes_downloaded` | bigint |  |
| `export_date` | text |  |
| `error_message` | text |  |

### `meta.formation_tag_run` (table)

One row per tag-rule run: status (written / tripped / dry_run / failed), counts, circuit-breaker result, policy version + digest, rule git sha, and a summary (card queue, policy drift, lapsed exclusions, human calls whose inputs moved). sql/72.

~51 rows | continuous (ETL bookkeeping) | consumers: nightly tag-rule run log + circuit breaker (etl/tag_rule.py); W4 shadow review

| column | type | description |
|---|---|---|
| `run_id` | bigint |  |
| `started_at` | timestamp with time zone |  |
| `finished_at` | timestamp with time zone |  |
| `status` | text |  |
| `wrote` | boolean |  |
| `judged` | integer |  |
| `applied` | integer |  |
| `changed_vs_prev` | integer |  |
| `breaker_limit` | integer |  |
| `policy_version` | integer |  |
| `policy_digest` | text |  |
| `rule_sha` | text |  |
| `summary` | jsonb |  |

### `meta.intel_report_watermark` (table)

Collections seen in the Novi INTEL share (NOVI_INTEL.SOURCE). NULL acknowledged_at = new report awaiting the manual quarterly reload. Written by etl/intel_sf/detect.py (nightly) and scripts/load_intel_sf.py.

~0 rows | continuous (ETL bookkeeping)

| column | type | description |
|---|---|---|
| `report_name` | text |  |
| `report_family` | text |  |
| `first_seen_at` | timestamp with time zone |  |
| `acknowledged_at` | timestamp with time zone |  |

