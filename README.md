# CLMU single-point workflow

This directory contains the visible Bash/Python workflow for running a single point with LCZ disabled or enabled. The workflow uses the published Docker image and does not import the retired `pyclmuapp` package.

## Quick start

Run from this directory. These five variables are required:

```bash
cd /Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-model-run-prep

POINT_LAT=51.551981460883 \
POINT_LON=-0.111931618044 \
START_DATE=2012-06-01 \
DURATION=15 \
LCZ=1 \
bash ./run_point_simulation.sh
```

`LCZ=1` runs the LCZ workflow; `LCZ=0` runs the non-LCZ workflow. Each invocation prepares inputs and then runs that mode.

Optional variables:

- `CASE_NAME`: base name for the case. The wrapper appends `-lcz` or `-nonlcz`. If omitted, it derives a name from the point and start date.
- `MODEL_IMAGE`: defaults to `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.2.1`.
- `MODEL_PLATFORM`: defaults to the Docker engine's native architecture. Set `linux/amd64` or `linux/arm64` to override it.

For example:

```bash
MODEL_PLATFORM=linux/amd64 \
POINT_LAT=51.551981460883 \
POINT_LON=-0.111931618044 \
START_DATE=2012-06-01 \
DURATION=15 \
LCZ=0 \
bash ./run_point_simulation.sh
```

## What the wrapper runs

- `LCZ=0`: `prepare_inputs.sh` then `run_single_point.sh`. This follows the old website's point-data behavior using the `c170724` CLM urban map, CLM soil map, and U-Surf parameters.
- `LCZ=1`: `prepare_lcz_inputs.sh` then `run_lcz_single_point.sh`. Preparation selects the requested cell from both LCZ source grids and writes point-level `surfdata.nc` and `tbuildmax_point.nc`; CIME still uses the configured `urbantvmapalgo='nn'`. It does not reproduce the old website's LCZ endpoint.

The preparation and plotting code uses the pinned Python environment inside the Docker image. The six shared CTSM/DATM ancillary files come from the 1.2 model image at `/p/scratch/CESMDATAROOT/inputdata`; the run scripts no longer mount or read them from `raw_data/ancillary/`. CDS credentials are read from `CDSAPI_RC` or `~/.cdsapirc`; they are mounted for the ERA5-Land request and are not included in the image. Point-specific source maps, templates, and LCZ inputs remain under `raw_data/`; their URLs and paths are in [INPUT_DATA_REFERENCE.md](INPUT_DATA_REFERENCE.md).

## Cases and outputs

A case is stored under `work/<CASE_NAME>/`. Reusing a case name clears and regenerates only its point inputs in `clmuapp/usp/`; the run scripts reuse the CIME case and cold-start each requested run. Successful runs are archived by UTC timestamp, so prior timestamped history and plots remain available.

- Prepared inputs: `work/<CASE_NAME>/clmuapp/usp/`
- CIME build/run directories: `work/<CASE_NAME>/CaseOutputs/`
- Archived history, logs, restart files and figures: `work/<CASE_NAME>/Archive/`

For LCZ mode, the Terminal workflow reads the source NetCDF files under `raw_data/lcz-param2d/`. It writes the selected `tbuildmax` cell as `work/<CASE_NAME>/clmuapp/usp/tbuildmax_point.nc` with its original time dimension and LCZ fields; the model still reads NetCDF and retains the same nearest-neighbor namelist setting. The AWS website workflow reads its Zarr sources directly from S3 before producing this point-level NetCDF.
