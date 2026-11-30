# Legacy simulation workflow audit

This note records what the retired website and `pyclmuapp` actually did. It is a behavioral reference, not a dependency: the new runner remains a shell-driven CIME workflow inside the locally built model image.

## Standard point simulation: `/simulate`

### Request and input selection

- Required form fields: `lat`, `lon`, `startDate`, `cdsapi`, and `duration`.
- Optional uploads: `configfile` (urban parameter overrides), `surfdatafile`, and `forcingfile`.
- In the local simulator version, `/query` and `/simulate` open CLM urban `c170724` and soil `c010119`; `/query` additionally selects nearest-cell U-Surf values for 13 urban variables. `/simulate` calls legacy `get_urban_params`, forces `PCT_URBAN=[0,0,100]`, rewrites `LATIXY/LONGXY`, and applies the submitted config to the medium-density urban class with `usp.modify_surf`. The field flow is detailed in `INPUT_DATA_REFERENCE.md`.
- The package default `pyclmuapp/usp/surfdata.nc` is a generic CLM 5.0 Vancouver one-cell template (`LATIXY=53.425`, `LONGXY=357.675`), not a London point input. It carries baseline values including zero natural-vegetation/crop areas, normalized inactive-class weights, `SOIL_COLOR=19`, and `mxsoil_color=20`. The website then forces `PCT_URBAN=[0,0,100]`; U-Surf does not replace these class fractions.
- Without an uploaded forcing, the endpoint starts the model one day before the requested date and requests through `requested date + duration`. It derives `zbot` as `int(config.get("HT_ROOF", 30)) + 10` (40 m when no config is supplied), then calls `workflow_era5s_to_forcing`.
- The old forcing downloader uses the CDS `reanalysis-era5-land-timeseries` dataset, rounded location coordinates to 0.1 degrees, and variables for 2 m temperature/dew point, surface pressure, precipitation, shortwave/longwave radiation, and 10 m wind. Its converter adjusts temperature and pressure to `zbot`, scales wind with `(zbot/10)^(1/7)`, calculates specific humidity, converts radiation from J m-2 hourly accumulations to W m-2, and precipitation to mm s-1. It writes `Tair`, `PSurf`, `Wind`, `Qair`, `Zbot`, `SWdown`, `LWdown`, and `Prectmms` on singleton `x/y` axes.
- An uploaded forcing is copied as-is after only a time-range check; the endpoint later expects its `Tair` variable for the forcing-temperature line in the chart.

### CIME run and storage

- The endpoint creates `usp_clmu` with `/p/clmuapp` as its input root, `/p/scratch/CESMDATAROOT/Archive` as the archive root, `/p/scratch/CESMDATAROOT/CaseOutputs` as the CIME output/log root, and `/p/scripts` as the case-script root.
- The package copies surface/domain/forcing and its `usp.sh` into `/p/clmuapp/usp`. For image `junjieyuuom/clmu-app:1.2`, `container.py` selects `scripts/usp_1.1.sh` and `config/scripts2.py`.
- `usp.py` names the CIME case `/p/scripts/<case_name>`. The shell script runs `create_newcase`, `case.setup`, `case.build`, and `case.submit`; requests 1-point CLM, Gregorian calendar, hourly history, and the legacy urban HAC setting; points CLM and DATM to the prepared surface, domain, and forcing; then `usp.py` finds the matching history file under `Archive/lnd/hist` and renames it with a timestamp.
- The web endpoint starts at `requested date - 1 day`, sets `STOP_N=duration+1`, then trims the spin-up day when constructing the response. It selects `TSA`, `HIA`, `SWBGT`, `WBT`, `HUMIDEX`, and `Tair` from the model history.
- The response figure has an urban-canyon air-temperature line (`TSA`, Celsius), an air-forcing line (`Tair`, Celsius) when the user uploaded forcing (otherwise ERA5 2 m temperature), plus HIA, SWBGT, WBT, and HUMIDEX lines. It returns the Plotly figure JSON and a NetCDF download name/URL. The production endpoint then uploads the NetCDF to S3 and deletes local run artifacts; the local workflow must keep artifacts for review instead.

## LCZ area simulation: `/api/run_simulation`

- The request contains a bounding box, start date, stop length, and stop option. The legacy workflow reads U-Surf for the ROI, computes per-LCZ mean and standard deviation parameters, creates one surface/forcing pair, and runs CLMU separately for each LCZ parameter set.
- It combines each grid-cell `LCZ_Class` with the corresponding run's `TSA` time series. The API computes per-cell `TSA_Mean`, `TSA_Max`, `TSA_Min`, three example timestamps, and returns grid data, bounds, selectable statistics, time options, and a 13-panel Plotly chart of LCZ parameter means with standard-deviation error bars.
- This route has hard-coded run dates/durations inside the loop that differ from request values, reuses a single case name across LCZ runs, and otherwise assumes the old model/package layout. Record those semantics for interface compatibility, but do not copy its implementation into the new-model point runner.

## Implications for the new local workflow

- Keep reusable maps, U-Surf layers, templates, and ancillary files in `raw_data/` as described in `INPUT_DATA_REFERENCE.md`. For each requested point, write generated inputs and a `/query` parameter snapshot under `work/<case>/clmuapp/usp/`.
- The container CIME case root remains `/p/scripts/<case_name>`; the host mounts `work/<case>/scripts/` directly at that container path. User inputs map from `/p/clmuapp/usp` to `work/<case>/clmuapp/usp`; shared CIME ancillary data is under `raw_data/ancillary/ctsm5.1/inputdata/`; build and run outputs are flattened to `work/<case>/CaseOutputs/{bld,run}`; archive history, restarts, component logs, plot and CSV are under `work/<case>/Archive/`. Archived model filenames omit the case prefix, with restart pointers updated to match.
- Preserve the one-day spin-up, endpoint variables, and six-line point chart. Keep all generated local files rather than applying the web endpoint's S3 upload and cleanup.
- `DATM_MODE=CLM1PT` belongs to the retired image. The current image accepts `DATM_MODE=1PT`; keep that image-specific value while preserving the same single-point forcing behavior.
- The new ARM image's BLIS failure is independent of legacy workflow behavior. A runtime OpenBLAS overlay is suitable as a temporary execution workaround; a stable reusable image should contain a working BLAS at build time.
