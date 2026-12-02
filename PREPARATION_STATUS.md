# Preparation and run status

## Corrected legacy-baseline workflow

- `INPUT_DATA_REFERENCE.md` records how the old local website combines the CLM urban map `c170724`, the CLM soil map `c010119`, and nearest-cell U-Surf values from `/query` through final `surfdata.nc` generation in `/simulate`.
- `prepare_inputs.sh` now requires the reusable source datasets to be present locally, writes the old `/query` parameter snapshot to `urban_params.json`, and creates point-specific `surfdata.nc`, `domain.nc`, and ERA5-Land `forcing.nc`. It contains no download commands for CLM maps, U-Surf, templates, or ancillary files. Only the selected point/period ERA5-Land request is downloaded/cached by the point preparation code.
- ERA5 forcing height now follows the old `/simulate` rule, `HT_ROOF + 10 m` (40 m only as a missing-height fallback); `ZBOT` remains an optional explicit override.
- Six ancillary files from the prior case are stored in the shared `raw_data/ancillary/ctsm5.1/inputdata/` tree. `run_single_point.sh` mounts that directory and calls CIME's input check without `--download`.
- The legacy CLM 5.0 one-cell base template from `clmulcz-python/pyclmuapp/usp/surfdata.nc` was copied to `raw_data/templates/surfdata_1x1_clm50_legacy_base.nc`. The CLM 5.1 image schema remains at `raw_data/templates/surfdata_1x1_clm51_schema.nc`.
- The official `c170724` urban map is now present at `raw_data/surfdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc`. The superseded `c120601` source map was removed.
- The 13 U-Surf layers used by the legacy `/query` endpoint are now present under `raw_data/usurf/USurf_1km_netcdf_v1.1/`. They were selectively read from the official 4.8 GB ZIP using HTTP byte ranges; each extracted file passed ZIP CRC and uncompressed-size checks. The full ZIP was not retained.
- `run_single_point.sh` keeps one CIME case for the same `CASE_NAME`; each invocation cold-starts the requested simulation and stores its history NetCDF, log, plot, and CSV under a unique UTC run timestamp.

The corrected per-point input flow has **not** been run. No point-specific inputs were prepared and no simulation was run in this update.

## Earlier image smoke test

- Case `clmu-central-london-20120101-20261126-hubtest` completed on 2026-11-26 using `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.0`, selecting `linux/arm64`. It produced 769 half-hourly records, output variables `TSA`, `HIA`, `SWBGT`, `WBT`, `HUMIDEX`, and `Tair`, plus the six-series plot and CSV.
- That case used `mksrf_urban_0.05x0.05_simyr2000.c120601.nc` and did not apply the old website's U-Surf `/query` → `/simulate` parameter flow. Its case directory, point inputs, logs, and outputs have now been deleted; this historical note is not evidence of the corrected legacy-baseline run.
- The six reusable ancillary files remain under `raw_data/ancillary/ctsm5.1/inputdata/`; the generic `fv0.9x1.25...` mesh is not part of the shared data set.

## Clean first-run state

The point-specific ERA5-Land file and the full `work/` tree were removed. Only reusable CLM maps, U-Surf layers, templates, and the six required ancillary files remain under `raw_data/`. Scripts and reference documentation are retained. No point has been prepared and no simulation case currently exists.

## LCZ-enabled Central London case (2026-12-01)

- Added a separate preparation, model-run, and plotting path documented in `LCZ_WORKFLOW.md`.
- Case `clmu-central-london-lcz-20120101-image-1.1.1-arm64` completed on `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1.1` (`linux/arm64`, digest `sha256:78faa970c3065ca0f78ba615a65dbd33c2f0081b40d500ba6f32921ab2429bf5`).
- `use_lcz=.true.` was confirmed in generated `CaseDocs/lnd_in`; the generated h1 history contains TSA, HIA, SWBGT, WBT, and HUMIDEX on the `landunit` dimension and retains distinct LCZ landunits.
- The selected coarse cell is `51.3612565 N, 0.0 E`, about 18.5 km from the requested point. Its 10 LCZ percentages are recorded in `work/clmu-central-london-lcz-20120101-image-1.1.1-arm64/clmuapp/usp/lcz_params.json`.
- Model output and plots are under `work/clmu-central-london-lcz-20120101-image-1.1.1-arm64/Archive/`; see `LCZ_WORKFLOW.md` for exact paths and the CTSM 5.3-to-5.1 crop-slot compatibility approximation.
