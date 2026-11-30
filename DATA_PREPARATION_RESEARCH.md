# Data preparation research: old package to standalone workflow

## Data acquisition and paths

The old HPC example in `clmulcz-python/docs/notebooks/hpc/pyclmuapp_hpc` used `inputfolder/` for raw land data and a top-level `era5_data/` for ERA5 files. That is the historical layout only; the current prep project groups source files under `raw_data/` to reduce top-level clutter.

The package CLI help mentioned `c120601`, but the local website simulation code uses `c170724`; use the latter for the legacy website baseline. Raw land sources documented by the old package:

- `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/rawdata/mksrf_urban_0.05x0.05_simyr2000.c120601.nc`
- `https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata/lnd/clm2/rawdata/mksrf_soitex.10level.c010119.nc`

The old package's default `get_forcing` branch uses CDS `reanalysis-era5-single-levels`, requesting 9 variables for each month and a 0.5-degree box around the point. It unzips/merges to one monthly NetCDF, then combines months in time order. Its final data variables for CLM1PT are `Zbot`, `Prectmms`, `Wind`, `LWdown`, `PSurf`, `Qair`, `Tair`, and `SWdown`. The corresponding DATM stream names are `z`, `precn`, `wind`, `lwdn`, `pbot`, `shum`, `tbot`, and `swdn`.

## Surface and domain conversion performed by the old package

1. Open the one-cell CLM 5.0 Vancouver surface template bundled with the old package (`lsmlat=1`, `lsmlon=1`; this is array shape, not physical cell size).
2. Select the nearest urban grid point. Convert `REGION_ID` from one-based to zero-based for the urban dataset selection; map its variables to same-named template fields. Split roof/wall/road albedos into direct and diffuse slots.
3. Set `URBAN_REGION_ID` and force urban proportions to `[0, 0, 100]`. The website `/query` then overlays selected U-Surf values in its parameter response; `/simulate` applies that configuration to the medium-density urban class.
4. Select soil `PCT_SAND` and `PCT_CLAY` at the nearest valid map unit. If the nearest sample is all zero, expand the search in 1/120-degree increments until a valid point is found.
5. Save the generated surface NetCDF.
6. Copy the one-cell domain template; set centre coordinates from the surface file, longitude in 0–360 convention, vertices at ±0.05 degrees, and update area using the package's spherical polygon formula.

`clmulcz-web/container_local/app/app.py` additionally reads 13 nearest U-Surf layers in `/query`, forces surface centre `LATIXY`/`LONGXY` to the exact request coordinates in `/simulate`, applies the submitted parameter configuration, shifts the requested simulation start back by one day, and sets forcing height to `HT_ROOF + 10`.

## CLM 5.1 adaptation found in the local image

The old package's template is CLM 5.0. The local CLM 5.1 image contains a one-cell fixture (one `lsmlat` row × one `lsmlon` column) at:

`/p/project/ctsm5.1.dev166-LCZ/python/ctsm/test/testinputs/surfdata_1x1_mexicocityMEX_hist_16pfts_Irrig_CMIP6_simyr2000_c221206.nc`

Its schema was accepted by the 2026-11-26 CLM 5.1 smoke test. The revised standalone generator keeps this CLM 5.1 schema, seeds matching fields from the old package template, applies the `c170724` and soil mappings, then overlays U-Surf. It does not import the deprecated package.

The previous launcher is only the *last stage*: CIME case setup/build/submit. A complete Bash workflow needs an earlier preparation stage for downloads and generation of `surfdata.nc`, `domain.nc`, and `forcing.nc`. The initial preparation scripts mirrored those paths. The current layout stores reusable source and ancillary assets under `raw_data/`, including `raw_data/surfdata/`, `raw_data/usurf/`, `raw_data/templates/`, and `raw_data/ancillary/ctsm5.1/inputdata/`; point inputs are generated under `work/<case>/clmuapp/usp/`. This research step did not download anything, install dependencies, or run a simulation.

## Preconditions to make explicit in the eventual script

- CDS API credentials and account access for the selected dates.
- Python NetCDF/CDS dependencies for a standalone helper; they are not installed in the new model image at present.
- Confirmation of the new branch's surface/domain compatibility before model submission.
- A clear separation between a preparation-only mode and a simulation mode, so reviewing or preparing inputs never submits a model case implicitly.
