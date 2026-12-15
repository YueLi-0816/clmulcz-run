#!/usr/bin/env bash
# Prepare point inputs with the pinned Python environment in the public model image.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LAT="${LAT:?Set LAT to the selected map latitude}"
LON="${LON:?Set LON to the selected map longitude}"
START_DATE="${START_DATE:?Set START_DATE to the requested simulation start date}"
DURATION="${DURATION:?Set DURATION in days}"
CASE_NAME="${CASE_NAME:?Use the same CASE_NAME for preparation and simulation}"
IMAGE="${MODEL_IMAGE:-uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.2.1}"
if [[ -n "${MODEL_PLATFORM:-}" ]]; then
  IMAGE_PLATFORM="$MODEL_PLATFORM"
else
  NATIVE_PLATFORM="$(docker info --format '{{.OSType}}/{{.Architecture}}')"
  case "$NATIVE_PLATFORM" in
    linux/aarch64|linux/arm64) IMAGE_PLATFORM=linux/arm64 ;;
    linux/x86_64|linux/amd64) IMAGE_PLATFORM=linux/amd64 ;;
    *) IMAGE_PLATFORM="$NATIVE_PLATFORM" ;;
  esac
fi

RAW_DIR="${SCRIPT_DIR}/raw_data"
ERA5_DIR="${RAW_DIR}/era5_data"
OUTPUT_DIR="${SCRIPT_DIR}/work/${CASE_NAME}/clmuapp/usp"
CDS_CONFIG="${CDSAPI_RC:-${HOME}/.cdsapirc}"
PREP_SCRIPT="${SCRIPT_DIR}/prepare_point_inputs.py"
CONTAINER_PYTHON=/opt/clmu/bin/python

if [[ ! "$CASE_NAME" =~ ^[A-Za-z0-9_.-]+$ ]]; then
  printf 'CASE_NAME may contain only letters, digits, dot, underscore, and hyphen.\n' >&2
  exit 2
fi
if [[ ! "$START_DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || (( DURATION < 1 )); then
  printf 'START_DATE must be YYYY-MM-DD and DURATION must be positive.\n' >&2
  exit 2
fi

URBAN_MAP="${RAW_DIR}/surfdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc"
SOIL_MAP="${RAW_DIR}/surfdata/mksrf_soitex.10level.c010119.nc"
LEGACY_TEMPLATE="${RAW_DIR}/templates/surfdata_1x1_clm50_legacy_base.nc"
CLM51_SCHEMA="${RAW_DIR}/templates/surfdata_1x1_clm51_schema.nc"
USURF_DIR="${RAW_DIR}/usurf/USurf_1km_netcdf_v1.1"
for data_file in "$URBAN_MAP" "$SOIL_MAP" "$LEGACY_TEMPLATE" "$CLM51_SCHEMA" "$PREP_SCRIPT"; do
  if [[ ! -s "$data_file" ]]; then
    printf 'Required input or script is missing: %s\nSee %s/INPUT_DATA_REFERENCE.md.\n' \
      "$data_file" "$SCRIPT_DIR" >&2
    exit 2
  fi
done
if [[ ! -s "$CDS_CONFIG" ]]; then
  printf 'CDS API config not found: %s\nPoint-specific ERA5-Land data requires valid CDS credentials.\n' \
    "$CDS_CONFIG" >&2
  exit 2
fi
CDS_CONFIG="$(cd -- "$(dirname -- "$CDS_CONFIG")" && pwd)/$(basename -- "$CDS_CONFIG")"

# Fail before clearing old point inputs if any U-Surf layer is missing.
for variable in ALB_ROOF EM_ROOF ALB_IMPROAD EM_IMPROAD ALB_PERROAD EM_PERROAD \
  ALB_WALL EM_WALL HT_ROOF CANYON_HWR WTLUNIT_ROOF WTROAD_PERV WIND_HGT_CANYON; do
  if [[ "$variable" == WTLUNIT_ROOF || "$variable" == WTROAD_PERV ]]; then
    suffix=masked_QC
  else
    suffix=masked_gapfilled_QC
  fi
  data_file="${USURF_DIR}/global_${variable}_1km_${suffix}_lon360_v1.1.nc"
  if [[ ! -s "$data_file" ]]; then
    printf 'Required U-Surf layer is missing: %s\nSee %s/INPUT_DATA_REFERENCE.md.\n' \
      "$data_file" "$SCRIPT_DIR" >&2
    exit 2
  fi
done

printf 'Pulling workflow/model image: %s (%s)\n' "$IMAGE" "$IMAGE_PLATFORM"
docker pull --platform "$IMAGE_PLATFORM" "$IMAGE"
docker run --rm --platform "$IMAGE_PLATFORM" \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" -c \
  'import cdsapi, netCDF4, numpy, xarray; print("Pinned point-preparation environment is available")'

mkdir -p "$ERA5_DIR" "$OUTPUT_DIR"
find "$OUTPUT_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf {} +

PREP_ARGS=(
  --urban /data/raw_data/surfdata/mksrf_urban_0.05x0.05_simyr2000.c170724.nc
  --soil /data/raw_data/surfdata/mksrf_soitex.10level.c010119.nc
  --legacy-template /data/raw_data/templates/surfdata_1x1_clm50_legacy_base.nc
  --schema /data/raw_data/templates/surfdata_1x1_clm51_schema.nc
  --usurf-dir /data/raw_data/usurf/USurf_1km_netcdf_v1.1
  --era5-dir /data/raw_data/era5_data
  --output-dir /data/point_output
  --lat "$LAT" --lon "$LON"
  --start-date "$START_DATE" --duration "$DURATION"
)
if [[ -n "${ZBOT:-}" ]]; then
  PREP_ARGS+=(--zbot "$ZBOT")
fi

docker run --rm --platform "$IMAGE_PLATFORM" \
  --mount "type=bind,src=${RAW_DIR},dst=/data/raw_data" \
  --mount "type=bind,src=${OUTPUT_DIR},dst=/data/point_output" \
  --mount "type=bind,src=${PREP_SCRIPT},dst=/opt/clmu/scripts/prepare_point_inputs.py,readonly" \
  --mount "type=bind,src=${CDS_CONFIG},dst=/root/.cdsapirc,readonly" \
  --env HOME=/root \
  --env MPLBACKEND=Agg \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" \
  /opt/clmu/scripts/prepare_point_inputs.py "${PREP_ARGS[@]}"

printf '\nPoint inputs and the /query parameter snapshot are in %s\n' "$OUTPUT_DIR"
printf 'Generated surfdata.nc, domain.nc, forcing.nc, and urban_params.json.\n'
printf 'Python execution used the pinned Docker image environment; no model simulation was started.\n'
