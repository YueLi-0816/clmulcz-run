# Input data sources and lineage

This is the shared reference for the data used by the point workflows. Global point maps, templates, and LCZ inputs are read from `raw_data/`; shared CTSM/DATM ancillary files are supplied by the 1.2 model image. Only point/date-specific ERA5-Land data is requested and cached during preparation.

## Non-LCZ surface inputs

The non-LCZ workflow follows the old local website's `/query` then `/simulate` data flow. The source datasets have separate roles:

| Source | Shared local path | Use for a selected point |
| --- | --- | --- |
| CLM urban map `mksrf_urban_0.05x0.05_simyr2000.c170724.nc` | `raw_data/surfdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc` | Select nearest urban cell; copy CLM urban fields and region ID. |
| CLM soil map `mksrf_soitex.10level.c010119.nc` | `raw_data/surfdata/mksrf_soitex.10level.c010119.nc` | Select nearest valid ten-layer sand/clay profiles. |
| U-Surf 1 km v1.1 layers | `raw_data/usurf/USurf_1km_netcdf_v1.1/` | Select nearest point values for 13 urban parameters used by the old website. |
| CLM 5.1 one-cell schema | `raw_data/templates/surfdata_1x1_clm51_schema.nc` | Output scaffold accepted by the current image. |
| Legacy CLM 5.0 one-cell base | `raw_data/templates/surfdata_1x1_clm50_legacy_base.nc` | Source of compatible legacy field values; it is not passed to the model. |

The legacy web flow starts with the Vancouver one-cell CLM surface file, uses `c170724` for CLM urban fields, replaces sand/clay from the nearest valid soil map unit, and applies the submitted U-Surf configuration to the medium-density class. The website sets `PCT_URBAN=[0,0,100]`; this is a CLM class assignment and does not mean that U-Surf itself provides those class fractions. The current standalone generator writes the equivalent mapped parameters into the CLM 5.1 schema and records them in `urban_params.json`.

Official source locations:

- CLM urban and soil maps: [NCAR inputdata repository](https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/rawdata/)
- U-Surf 1 km v1.1: [Zenodo record 14695837](https://zenodo.org/records/14695837)

The 13 U-Surf files required by the non-LCZ preparation script are:

- `global_ALB_ROOF_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_EM_ROOF_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_ALB_IMPROAD_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_EM_IMPROAD_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_ALB_PERROAD_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_EM_PERROAD_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_ALB_WALL_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_EM_WALL_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_HT_ROOF_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_CANYON_HWR_1km_masked_gapfilled_QC_lon360_v1.1.nc`
- `global_WTLUNIT_ROOF_1km_masked_QC_lon360_v1.1.nc`
- `global_WTROAD_PERV_1km_masked_QC_lon360_v1.1.nc`
- `global_WIND_HGT_CANYON_1km_masked_gapfilled_QC_lon360_v1.1.nc`

The website uses gap-filled files for all listed U-Surf variables except `WTLUNIT_ROOF` and `WTROAD_PERV`, which use the non-gap-filled files.

## LCZ surface inputs

LCZ mode uses different model-specific inputs; it does not use the non-LCZ `c170724`/U-Surf surface flow:

- LCZ surface: `raw_data/lcz-param2d/urban_built_lcz-hybrid_75pct_param2d-usurf_005degree.nc` (0.05°)
- LCZ building-temperature stream: `raw_data/lcz-param2d/tbuildmax_simyr1980-2028_lcz_param2d_005degree.nc` (0.05°, generated from the surface file’s `T_BUILDING_MAX` values)
- CLM 5.1 schema: `raw_data/templates/surfdata_1x1_clm51_schema.nc`

For AWS upload, sibling Zarr v2 stores are created as `urban_built_lcz-hybrid_75pct_param2d-usurf_005degree.zarr/` and `tbuildmax_simyr1980-2028_lcz_param2d_005degree.zarr/`. The surface store uses `latitude` and `longitude` for the 1-D geographic coordinates to avoid `LAT`/`lat` and `LON`/`lon` filename collisions on case-insensitive macOS filesystems; coordinate values and grid dimensions are unchanged. Website preparation accepts these normalized coordinate names. Terminal preparation continues to use the original NetCDF sources.

For a requested point, the preparation script selects the nearest 0.05° LCZ surface cell, resolves its `REGION_ID` parameter row, and writes its class fractions and parameters to `lcz_params.json`. It selects the corresponding `tbuildmax` grid cell and writes the ten LCZ temperature series for all 49 years to `work/<CASE_NAME>/clmuapp/usp/tbuildmax_point.nc`, retaining a 1×1 spatial grid. `run_lcz_single_point.sh` supplies that point file to the model. The script still sets `urbantvmapalgo='nn'`; model source, compset, and mapping algorithm are unchanged. `SourceMods/src.clm/clm_varpar.F90` sets ten urban levels to retain the source's ten urban material layers.

## Shared CLM 5.1 ancillary files

The 1.2 model image includes these reusable CIME inputs at `/p/scratch/CESMDATAROOT/inputdata/`. The run scripts set `CSMDATA` to that path and do not mount the local `raw_data/ancillary/` directory. Their official source URLs can be formed by appending each listed relative inputdata path to `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/`.

| Relative inputdata path | Purpose / note |
| --- | --- |
| `lnd/clm2/paramdata/ctsm51_params.c240105.nc` | CTSM 5.1 parameter file. |
| `lnd/clm2/snicardata/snicar_drdt_bst_fit_60_c070416.nc` | SNICAR aging data. |
| `lnd/clm2/snicardata/snicar_optics_5bnd_c013122.nc` | SNICAR optical data. |
| `lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1.25_simyr1849-2106_c160923.nc` | Standard CLM urban temperature stream. |
| `lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1_ESMFmesh_cdf5_100621.nc` | Mesh paired with that standard stream. |
| `atm/cam/chem/trop_mozart/emis/megan21_emis_factors_78pft_c20161108.nc` | MEGAN emission factors requested by the current CIME input list. |

These files are shared by cases for this model version/configuration. They are not point-specific. The LCZ source `tbuildmax` listed above is read during point preparation, which writes the selected cell to the job's `tbuildmax_point.nc`; CIME reads that point-level NetCDF.

## Point-specific ERA5-Land

Both modes request CDS `reanalysis-era5-land-timeseries` data for the selected point and dates. The location is rounded to 0.1 degrees following the workflow; downloads are cached in `raw_data/era5_data/`. The converted model forcing is `forcing.nc` under `work/<CASE_NAME>/clmuapp/usp/`. The requested run starts one day earlier for spin-up. The non-LCZ forcing height follows the website's `HT_ROOF + 10 m` rule, with 40 m as the missing-height fallback; LCZ mode uses its own preparation path.

CDS credentials are read from `CDSAPI_RC` or `~/.cdsapirc`. They should remain local and must not be committed.

## Legacy source evidence

The field flow above was audited against the old local website and package:

- `clmulcz-web/container_local/app/app.py`: `/query` and `/simulate` handlers.
- `clmulcz-python/pyclmuapp/input_data.py`: CLM urban and soil lookups.
- `clmulcz-python/pyclmuapp/usp.py`: medium-density surface parameter replacement.

The old package's `/api/run_simulation` LCZ route is not the basis for the current LCZ mode; the current LCZ functionality is implemented for the LCZ-enabled model image.
