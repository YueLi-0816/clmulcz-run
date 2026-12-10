# LCZ point workflow

LCZ mode is a separate workflow for simulating the selected 0.05° grid cell's actual LCZ mixture. It uses the LCZ-enabled model image and LCZ-specific surface and building-temperature data. It is not a port of the old website's LCZ-area endpoint.

## Inputs and mapping

- Surface: `raw_data/lcz-param2d/urban_built_lcz-hybrid_75pct_param2d-usurf_005degree.nc`.
- Building-temperature stream: `raw_data/lcz-param2d/tbuildmax_simyr1980-2028_lcz_param2d_005degree.nc`.
- Schema: `raw_data/templates/surfdata_1x1_clm51_schema.nc`.
- Ten-level urban layers: `SourceMods/src.clm/clm_varpar.F90` sets `nlevurb=10` to match the LCZ surface input.
- The requested point is matched to the nearest 0.05° cell. `surfdata.nc` stores the requested point coordinates; `PCT_URBAN` supplies the ten LCZ fractions, and `REGION_ID` selects the regional urban parameters. Packed `ALB_*` fields are split into CLM direct and diffuse albedo fields. The selected fractions and parameters are recorded in `lcz_params.json`.
- CTSM 5.3 source data has more crop functional types than the CTSM 5.1 image schema. The preparation script maps the crop fraction to the first available CTSM 5.1 crop slot. This compatibility approximation affects crop slots, not the LCZ classes.
- ERA5-Land is fetched/cached for the requested point and period, then converted to the model forcing as part of preparation.

## Run

The recommended entry point is `run_point_simulation.sh` with `LCZ=1`; see the examples in [README.md](README.md). To run preparation and simulation separately, use `prepare_lcz_inputs.sh` followed by `run_lcz_single_point.sh` with the same case name, point, and dates.

The preparation script clears the current case's `clmuapp/usp/` directory before writing new point inputs. The run script enables `use_lcz=.true.`, supplies the LCZ `tbuildmax` stream, and writes per-landunit history output for the LCZ diagnostics. The plot compares the ten classes for each metric and includes ERA5-Land temperature in the TSA panel.

