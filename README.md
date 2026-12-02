# CLMU single-point workflow

This folder contains the visible Bash/Python-script workflow. It does not import or recreate the retired `pyclmuapp` package.

## Per-point workflow

1. Check that the reusable CLM maps, U-Surf layers, templates, and CLM 5.1 ancillary files are present at the paths in [INPUT_DATA_REFERENCE.md](INPUT_DATA_REFERENCE.md). The required shared files for the current workflow are now in `raw_data/`; the scripts do not download these global datasets.
2. Run `prepare_inputs.sh` for the selected point and requested dates. It follows the old `/query` then `/simulate` data flow: reads the nearest `c170724` urban cell, nearest valid soil profiles, and nearest U-Surf values; writes `urban_params.json`; builds `surfdata.nc` and `domain.nc`; and downloads/converts the selected point's ERA5-Land series into `forcing.nc`.
3. Run `run_single_point.sh` with the same `CASE_NAME`, point, and period. It pulls the published model image, mounts the shared ancillary directory without asking CIME to download missing files, and runs the model. The CIME case is reused for later runs with that name. Each run's history output, log, plot, and CSV is retained under a UTC timestamp.

`prepare_inputs.sh`, the date/archiving helpers, and `plot_single_point.py` run with the Python environment inside the Docker image. The direct dependency versions are pinned in `clmulcz-image/dockerfile/requirements.txt`; the same package versions are installed for both `linux/amd64` and `linux/arm64`. No host Python installation or `PYTHON` override is needed. CDS credentials are mounted read-only from `CDSAPI_RC` or `~/.cdsapirc`; they are not copied into the image.

The old field-by-field source map and every reusable file's URL/name/local path are in [INPUT_DATA_REFERENCE.md](INPUT_DATA_REFERENCE.md). CDS credentials are read from `CDSAPI_RC` or `~/.cdsapirc` for the point-specific ERA5 request.

## Example

After the reusable data listed in `INPUT_DATA_REFERENCE.md` are present, use the same case name and matching point/date settings for both commands:

```bash
cd /Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-model-run-prep

CASE_NAME=clmu-central-london-20120101-legacy-baseline \
LAT=51.5074 LON=-0.1278 START_DATE=2012-01-01 DURATION=15 \
  bash prepare_inputs.sh

CASE_NAME=clmu-central-london-20120101-legacy-baseline \
POINT_LAT=51.5074 POINT_LON=-0.1278 SIM_STARTDATE=2012-01-01 DURATION=15 \
  bash run_single_point.sh
```

Change the coordinate and period variables to the point selected on the map. Keep the same `CASE_NAME` when rerunning or changing the point/date; each run's archived history is stored as `clm2.h0.<model-time>.run-<UTC-timestamp>.nc`, with its log and plot/CSV in matching timestamped locations. The point inputs and query snapshot are written to `work/<CASE_NAME>/clmuapp/usp/`; raw point-period ERA5 is cached under `raw_data/era5_data/`. Shared ancillary files stay under `raw_data/ancillary/ctsm5.1/inputdata/` and are reused.

## Existing case status

`clmu-central-london-20120101-20261126-hubtest` was an earlier image smoke test. It used `c120601` without the old website's U-Surf overlay. Its case files, point-specific inputs, logs, and outputs have been deleted; only this historical note remains. The project is reset for a first run using `c170724` and the 13 local U-Surf layers. See [PREPARATION_STATUS.md](PREPARATION_STATUS.md).

## LCZ-enabled simulation

The separate LCZ path uses the ten-class LCZ surface and `tbuildmax` datasets, sets `use_lcz=.true.`, and records per-LCZ history output. See [LCZ_WORKFLOW.md](LCZ_WORKFLOW.md) for the point mapping, data caveats, commands, and first completed Central London run. Use `prepare_lcz_inputs.sh` followed by `run_lcz_single_point.sh`; the non-LCZ scripts remain separate.
