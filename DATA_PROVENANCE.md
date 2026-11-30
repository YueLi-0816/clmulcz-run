# Point-input provenance

The old website's field-by-field path from source datasets to its final surface file is documented in [INPUT_DATA_REFERENCE.md](INPUT_DATA_REFERENCE.md).

## Point-specific data

For each request, the workflow reads the requested coordinates and selects:

- the nearest urban cell from CLM urban source `c170724`;
- the nearest valid 10-layer soil map unit from `c010119`;
- the nearest 1 km U-Surf values for the 13 variables used by the old website.

The old website uses the CLM urban map as the base for CLM fields and region ID, forces `PCT_URBAN=[0,0,100]`, then overlays the U-Surf parameter configuration onto the medium-density class. The soil map supplies `PCT_SAND` and `PCT_CLAY`. This is the legacy behavior the revised point preparation script follows.

ERA5-Land `reanalysis-era5-land-timeseries` is requested for the point rounded according to the old workflow's 0.1° selection. When a point is prepared, the raw time series is cached in `raw_data/era5_data/`; its CLM-converted `forcing.nc` is written with the other inputs under `work/<CASE_NAME>/clmuapp/usp/`. The model starts one day before the requested start for spin-up. ERA5 files are point/date-specific, unlike the global CLM maps and U-Surf layers.

## Earlier London smoke-test files

The earlier `hubtest` case predates the corrected data flow. Its `surfdata.nc` was generated from `c120601` and the run did not apply the old website's U-Surf flow. Its case files and point-specific outputs have been deleted to restore a clean first-run state. The old `reanalysis-era5-single-levels` files from an earlier attempt are not retained.
