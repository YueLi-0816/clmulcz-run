# CTSM 5.1 ten-urban-layer validation

Date: 2026-11-27

## Result

The selected legacy baseline with ten urban layers was built and run successfully on both Docker platforms:

- `linux/amd64`: `case.build success`, `case.run success`
- `linux/arm64`: `case.build success`, `case.run success`

Both runs used `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.0`, pulled from Docker Hub (manifest digest `sha256:e5df8ee3ffd214c5970d20d690ecd265971936640512b8125ead25477b28ff6f`). The image itself was not modified.

## Model and case

- Case name: `clmu-central-london-20120101-legacy-baseline`
- Point: 51.5074 N, 0.1278 W
- Requested simulation: 2012-01-01 for 15 days
- Model starts one day earlier for spin-up: 2011-12-31; final model date: 2012-01-16
- CIME compset: `I1PtClm51SpRs`, expanded by CIME as `2000_DATM%1PT_CLM51%SP_SICE_SOCN_SROF_SGLC_SWAV_SESP`
- Resolution: `CLM_USRDAT`, single point, 1 MPI task
- DATM mode: `1PT`

## Ten-layer implementation

The CTSM 5.1 source override in `SourceMods/src.clm/clm_varpar.F90` sets `nlevurb=10`. The generated `surfdata.nc` has `nlevurb=10` and preserves all ten c170724 urban thermal layers rather than averaging them into five. `NLEV_IMPROAD` remains the source values `[3, 2, 2]` for the three urban density classes. The `SurfaceAlbedoMod.F90` override also retains the legacy lower bound on nonpositive solar zenith cosine.

Both case directories contain the exact SourceMods from the project `SourceMods/src.clm/`, and both compiled successfully with them.

## Inputs

Each architecture used the same prepared point input files copied from `work/clmu-central-london-20120101-legacy-baseline/clmuapp/usp/`:

- `surfdata.nc`
- `domain.nc`
- `forcing.nc`
- `urban_params.json`

Shared CTSM 5.1 ancillary inputs were mounted from `raw_data/ancillary/ctsm5.1/inputdata/` by `run_single_point.sh`.

Preparation code: `prepare_inputs.sh` and `prepare_point_inputs.py`.
Run code: `run_single_point.sh`.
Plot code: `plot_single_point.py`.

## Outputs

AMD64 run timestamp: `20261127T135329847622Z`

- `work/clmu-central-london-20120101-legacy-baseline-amd64-10layer-probe/Archive/lnd/hist/clm2.h0.2011-12-31-00000.run-20261127T135329847622Z.nc`
- `work/clmu-central-london-20120101-legacy-baseline-amd64-10layer-probe/Archive/plots/20261127T135329847622Z/simulate_timeseries.csv`
- `work/clmu-central-london-20120101-legacy-baseline-amd64-10layer-probe/Archive/plots/20261127T135329847622Z/simulate_timeseries.png`
- Archived CIME logs and restart files are in the same probe's `Archive/logs/` and `Archive/rest/` directories.
- CIME status is in `work/clmu-central-london-20120101-legacy-baseline-amd64-10layer-probe/scripts/clmu-central-london-20120101-legacy-baseline/CaseStatus`.

ARM64 run timestamp: `20261127T140215487405Z`

- `work/clmu-central-london-20120101-legacy-baseline-arm64-10layer-probe/Archive/lnd/hist/clm2.h0.2011-12-31-00000.run-20261127T140215487405Z.nc`
- `work/clmu-central-london-20120101-legacy-baseline-arm64-10layer-probe/Archive/plots/20261127T140215487405Z/simulate_timeseries.csv`
- `work/clmu-central-london-20120101-legacy-baseline-arm64-10layer-probe/Archive/plots/20261127T140215487405Z/simulate_timeseries.png`
- Archived CIME logs and restart files are in the same probe's `Archive/logs/` and `Archive/rest/` directories.
- CIME status is in `work/clmu-central-london-20120101-legacy-baseline-arm64-10layer-probe/scripts/clmu-central-london-20120101-legacy-baseline/CaseStatus`.

Each history file contains 769 hourly records. The requested output variables `TSA`, `HIA`, `SWBGT`, `WBT`, `HUMIDEX`, and `Tair` are present and finite in all 769 records for both architectures.

## Scope of this validation

This validates that the ten-layer `c170724` input configuration compiles and completes the chosen 15-day point run on both image architectures. It does not yet establish scientific equivalence of all outputs against the old CLM 5.0 website. The separate SourceMods preserve the legacy albedo lower bound; other old CLM 5.0 source changes were not copied into CTSM 5.1 unless separately implemented and validated.
