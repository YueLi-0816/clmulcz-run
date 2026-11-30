# Legacy point workflow: data lineage and local data reference

This document records the data sources and transformations used by the old local website (`clmulcz-web/container_local`) and the reusable model data needed by the published CLM 5.1 image. It is a reference for manually obtaining shared datasets; **no script in this project downloads CLM maps, U-Surf layers, templates, or ancillary data**. `prepare_inputs.sh` only reads these local shared files and retrieves the point/date-specific ERA5-Land time series.

## 1. `/query` to `/simulate`: surface field lineage

The local website uses `c170724` and U-Surf for different jobs. The flow is not “choose one of them”:

| Stage / field | Source and lookup | What the old website writes |
| --- | --- | --- |
| Base surface | In the old website/package, `pyclmuapp/usp/surfdata.nc` (the CLM 5.0 Vancouver one-cell file) was the actual starting dataset. In the new standalone preparation script, `surfdata_1x1_clm51_schema.nc` is the actual output scaffold; `surfdata_1x1_clm50_legacy_base.nc` is opened only as a source of old values. | The script initializes the CLM 5.1 scaffold, copies over legacy values only when a variable has the same name, dimensions, and shape, then applies the point's CLM urban, soil, and U-Surf values. The two template files are not alternatives, and the legacy CLM 5.0 file is not passed to the model run. |
| CLM urban map | `mksrf_urban_0.05x0.05_simyr2000.c170724.nc`; nearest cell to the request using `LAT/LON`. | `get_urban_params` copies same-named CLM urban fields into the base surface and writes `REGION_ID` to `URBAN_REGION_ID`. It also derives `*_ALB_DIR` and `*_ALB_DIF` from the source `numsolar` dimension. The website then forces `PCT_URBAN=[0,0,100]` (medium-density class). It does **not** use the map's urban fraction as `PCT_URBAN`. |
| Soil texture | `mksrf_soitex.10level.c010119.nc`; the old lookup searches nearest cells/map units, expanding in 1/120° steps until it finds nonzero sand and clay profiles. | The selected ten-layer `PCT_SAND` and `PCT_CLAY` profiles replace those fields in `surfdata.nc`. This source is global; only the selected map unit changes with the requested point. |
| U-Surf urban parameters | Thirteen 1 km layers; nearest `lat/lon` cell for the requested point. See the exact filenames below. | `/query` first forms the CLM parameter response from the base surface, then replaces selected values with U-Surf values. A U-Surf albedo value is returned for both CLM `*_DIF` and `*_DIR`. The response configuration is the input to `/simulate`. |
| Final urban override | The `/simulate` request regenerates the CLM/soil base surface, sets `LATIXY/LONGXY` to the requested coordinates, and applies the submitted parameter configuration to `numurbl=2` (medium-density urban class). | The resulting `surfdata.nc` retains the CLM base fields outside the submitted configuration and contains the U-Surf overrides for the listed variables. This is the behavior reproduced by `prepare_point_inputs.py`; it also writes `urban_params.json` as the inspectable `/query` configuration snapshot. |
| Model domain and forcing | The requested point and simulation period. | The point script creates the 1×1 0.1° domain and downloads/converts ERA5-Land for the requested point and dates. Forcing height follows the old `/simulate` rule `HT_ROOF + 10 m` (fallback 40 m if roof height is absent). These are point-dependent, unlike the shared maps above. |

The U-Surf variables used by `/query` are `ALB_ROOF`, `EM_ROOF`, `ALB_IMPROAD`, `EM_IMPROAD`, `ALB_PERROAD`, `EM_PERROAD`, `ALB_WALL`, `EM_WALL`, `HT_ROOF`, `CANYON_HWR`, `WTLUNIT_ROOF`, `WTROAD_PERV`, and `WIND_HGT_CANYON`. The old local website uses gap-filled files for all except `WTLUNIT_ROOF` and `WTROAD_PERV`, which use the non-gap-filled masked files.

Evidence: [`container_local/app/app.py` `/query` and `/simulate`](</Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-web/container_local/app/app.py:57>), [`pyclmuapp/input_data.py` `get_urban_params` and soil lookup](</Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-python/pyclmuapp/input_data.py:13>), and [`pyclmuapp/usp.py` urban-class replacement](</Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-python/pyclmuapp/usp.py:35>).

## 2. Shared surface source files

These are global spatial datasets, reused for any requested point. The scripts select the appropriate cells; they do not download these files.

| Dataset | Reference URL / repository source | Required local path |
| --- | --- | --- |
| CLM urban map `c170724` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/rawdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc`; also present in the old website's `s3://pyclmuapp/surface/` data area. | `raw_data/surfdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc` |
| CLM soil texture `c010119` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/rawdata/mksrf_soitex.10level.c010119.nc`; also present in `s3://pyclmuapp/surface/`. | `raw_data/surfdata/mksrf_soitex.10level.c010119.nc` |
| U-Surf global 1 km product v1.1 | Old workflow download reference: `https://zenodo.org/records/14695837/files/USurf_1km_netcdf_v1.1.zip`. The old local website deployment also staged `s3://pyclmuapp/surface/`. | Extract the required NetCDF layers into `raw_data/usurf/USurf_1km_netcdf_v1.1/`. |

Required U-Surf filenames in the local directory:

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

The former package template has been copied from `clmulcz-python/pyclmuapp/usp/surfdata.nc` to `raw_data/templates/surfdata_1x1_clm50_legacy_base.nc`. It is a generic base template, not a London point input. The model-image schema file is `raw_data/templates/surfdata_1x1_clm51_schema.nc`.

## 3. Shared CLM 5.1 ancillary data

The old data-image Dockerfile copied a small set of ancillary files into a model image. It did not make them part of the Python wheel. That Dockerfile listed the four files below **plus** MEGAN factors, aerosol deposition, and atmospheric topography. The old point package separately fetched the CLM urban and soil maps when missing.

For the current CLM 5.1 image, the completed case's CIME input list requested the following six reusable files. They are stored under one shared `raw_data/` tree and mounted at the CIME `inputdata` location for each case. The parameter, SNICAR, and MEGAN files are reusable across points for this model version/configuration. The urban-temperature data and its ESMF mesh are a matched grid/stream pair. These are model-version/stream dependencies, not point-specific data.

| New case dependency | Reference URL | Current shared local path and old-image relation |
| --- | --- | --- |
| `ctsm51_params.c240105.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/paramdata/ctsm51_params.c240105.nc` | `raw_data/ancillary/ctsm5.1/inputdata/lnd/clm2/paramdata/ctsm51_params.c240105.nc` — CTSM 5.1 parameter file; old image packaged `clm5_params.c171117.nc`. |
| `snicar_drdt_bst_fit_60_c070416.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/snicardata/snicar_drdt_bst_fit_60_c070416.nc` | `raw_data/ancillary/ctsm5.1/inputdata/lnd/clm2/snicardata/snicar_drdt_bst_fit_60_c070416.nc` — same version as old image. |
| `snicar_optics_5bnd_c013122.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/snicardata/snicar_optics_5bnd_c013122.nc` | `raw_data/ancillary/ctsm5.1/inputdata/lnd/clm2/snicardata/snicar_optics_5bnd_c013122.nc` — newer than old image's `snicar_optics_5bnd_c090915.nc`. |
| `CLM50_tbuildmax_Oleson_2016_0.9x1.25_simyr1849-2106_c160923.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1.25_simyr1849-2106_c160923.nc` | `raw_data/ancillary/ctsm5.1/inputdata/lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1.25_simyr1849-2106_c160923.nc` — grid/stream-specific urban temperature data. |
| `CLM50_tbuildmax_Oleson_2016_0.9x1_ESMFmesh_cdf5_100621.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1_ESMFmesh_cdf5_100621.nc` | `raw_data/ancillary/ctsm5.1/inputdata/lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1_ESMFmesh_cdf5_100621.nc` — mesh paired with the urban-temperature stream. |
| `megan21_emis_factors_78pft_c20161108.nc` | `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/atm/cam/chem/trop_mozart/emis/megan21_emis_factors_78pft_c20161108.nc` | `raw_data/ancillary/ctsm5.1/inputdata/atm/cam/chem/trop_mozart/emis/megan21_emis_factors_78pft_c20161108.nc` — also present in the old data-image Dockerfile. |

The old image data Dockerfile and the current run script's explicit preflight list are the source records for these inventories: [`clmuapp_data/Dockerfile`](</Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-python/dockerfile/clmuapp_data/Dockerfile:29>) and [`run_single_point.sh`](</Users/user/Library/CloudStorage/OneDrive-TheUniversityofManchester/UofM/03CESM/AWS/clmulcz-model-run-prep/run_single_point.sh:58>). The earlier case's generated CIME list was inspected during the audit and removed during the clean-state reset; it did not include the generic `fv0.9x1.25...` mesh, which is not in the shared set.

## 4. Point-specific versus shared work

For every selected point, `prepare_inputs.sh` reads the shared maps/templates, performs the old `/query` point lookups and parameter merge, creates `surfdata.nc` and `domain.nc`, then downloads/converts the point/date-specific ERA5-Land series into `forcing.nc`. It writes the query parameter snapshot to `urban_params.json`. `run_single_point.sh` mounts the shared ancillary directory, checks for missing inputs without asking CIME to download them, and runs the Docker Hub model image.

Point-specific output goes under `work/<CASE_NAME>/clmuapp/usp/`. Raw ERA5-Land downloads are cached under `raw_data/era5_data/` after the first preparation. Changing the map point reruns the point lookup, ERA5 request/cache lookup, input generation, and simulation; it does not redownload the reusable CLM maps, U-Surf layers, templates, or ancillary files.
