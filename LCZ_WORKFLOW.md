# LCZ-enabled Central London point case

This is a separate path from the non-LCZ `prepare_inputs.sh` / `run_single_point.sh` workflow. It does not call the retired Python package, the legacy `c170724` urban map, or U-Surf. Preparation and plotting run with `/opt/clmu/bin/python` inside the published Docker image.

## Inputs and mapping

- LCZ surface source: `raw_data/lcz-param2d/surfdata_0.9x1.25_hist_2000_78pfts_c240908_LCZ-PARAM2D_02062026.nc`.
- LCZ building-temperature stream: `raw_data/lcz-param2d/tbuildmax_simyr1980-2028_c260406_lcz_param2d.nc`.
- Model schema: `raw_data/templates/surfdata_1x1_clm51_schema.nc`; the case also installs `SourceMods/src.clm/clm_varpar.F90`, setting `nlevurb=10` so all source material layers are retained.
- The requested point is `51.5074, -0.1278`. The nearest LCZ source grid cell is `51.3612565, 0.0`, about 18.5 km away. The generated single-point `surfdata.nc` stores the requested point in `LATIXY/LONGXY`, while the selected source cell supplies its LCZ class fractions and urban properties.
- The source grid cell's `PCT_URBAN` is copied as the ten LCZ fractions (percentage points of the whole grid cell), without renormalizing the urban classes. At this point LCZ7 is 0%; its landunit is absent from model history and its CSV series is blank. The remaining area is retained as source natural vegetation and crop fractions.
- CTSM 5.3's source has 64 crop functional types while the CTSM 5.1 image schema has two. Since these source crop slots cannot be mapped by matching dimensions, the preparation script uses the existing fallback of assigning 100% of the crop fraction to the first CTSM 5.1 crop slot. This is a cross-version compatibility approximation outside the LCZ classes and should be revisited if crop output is required.
- ERA5-Land uses the same point time-series product and conversion helper as the non-LCZ workflow. The existing cached 51.5, -0.1 time series was reused for this case.

## Run commands

Run from the `clmulcz-model-run-prep` directory:

```bash
CASE_NAME=clmu-central-london-lcz-20120101-image-1.1.1-arm64 \
LAT=51.5074 LON=-0.1278 START_DATE=2012-01-01 DURATION=15 \
  bash prepare_lcz_inputs.sh

CASE_NAME=clmu-central-london-lcz-20120101-image-1.1.1-arm64 \
POINT_LAT=51.5074 POINT_LON=-0.1278 \
SIM_STARTDATE=2012-01-01 DURATION=15 \
  bash run_lcz_single_point.sh
```

The preparation command makes `surfdata.nc`, `domain.nc`, `forcing.nc`, and `lcz_params.json` under `work/<CASE_NAME>/clmuapp/usp/`. `lcz_params.json` records each class fraction and its urban parameters. The run command pulls `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1.1`, sets `use_lcz=.true.`, points `urbantv_streams` at the LCZ `tbuildmax` file, and requests a second history tape with `LAND` output for TSA/HIA/SWBGT/WBT/HUMIDEX. The local runner chooses the host's native Docker platform; on this ARM Mac that is `linux/arm64`.

## First completed run

- Case: `clmu-central-london-lcz-20120101-image-1.1.1-arm64`.
- Image: `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1.1`, ARM64; image digest `sha256:78faa970c3065ca0f78ba615a65dbd33c2f0081b40d500ba6f32921ab2429bf5`.
- CIME build and model run succeeded; model history contains 769 half-hourly timestamps from the spin-up start through 2012-01-16.
- The final script run also succeeded after moving CIME outputs to the case-scoped flat layout (`CaseOutputs/bld` and `CaseOutputs/run`). Its run timestamp is `20261201T173205Z`.
- Final outputs are under `work/clmu-central-london-lcz-20120101-image-1.1.1-arm64/Archive/`: `lnd/hist/clm2.h0.2011-12-31-00000.run-20261201T173205Z.nc`, `lnd/hist/clm2.h1.2011-12-31-00000.run-20261201T173205Z.nc`, and `plots/20261201T173205Z/lcz_timeseries.png` plus `lcz_timeseries.csv`.

The h1 tape uses landunit names from the model file metadata to keep each active LCZ class separate. The h0 tape retains the usual grid-averaged output. The LCZ figure shows the ten classes on the same axis for each metric and includes ERA5-Land in the TSA panel.
