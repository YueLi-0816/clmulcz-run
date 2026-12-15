#!/usr/bin/env bash
# Prepare Central London (or any selected point) for a 10-class LCZ run.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LAT="${LAT:?Set LAT to the selected point latitude}"
LON="${LON:?Set LON to the selected point longitude}"
START_DATE="${START_DATE:?Set START_DATE (YYYY-MM-DD)}"
DURATION="${DURATION:?Set DURATION in days}"
CASE_NAME="${CASE_NAME:?Set CASE_NAME}"
IMAGE="${MODEL_IMAGE:-uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.2.1}"
if [[ -n "${MODEL_PLATFORM:-}" ]]; then
  PLATFORM="$MODEL_PLATFORM"
else
  NATIVE_PLATFORM="$(docker info --format '{{.OSType}}/{{.Architecture}}')"
  case "$NATIVE_PLATFORM" in
    linux/aarch64) PLATFORM=linux/arm64 ;;
    linux/x86_64) PLATFORM=linux/amd64 ;;
    *) PLATFORM="$NATIVE_PLATFORM" ;;
  esac
fi
PYTHON=/opt/clmu/bin/python
RAW="${SCRIPT_DIR}/raw_data"
OUTPUT="${SCRIPT_DIR}/work/${CASE_NAME}/clmuapp/usp"
PREP_SCRIPT="${SCRIPT_DIR}/prepare_lcz_point_inputs.py"
CDS_CONFIG="${CDSAPI_RC:-${HOME}/.cdsapirc}"

[[ "$CASE_NAME" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo 'Invalid CASE_NAME' >&2; exit 2; }
[[ "$START_DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] && (( DURATION >= 1 )) || {
  echo 'START_DATE must be YYYY-MM-DD and DURATION must be positive.' >&2; exit 2;
}

SURFDATA="$RAW/lcz-param2d/urban_built_lcz-hybrid_75pct_param2d-usurf_005degree.zarr"
TBUILDMAX="$RAW/lcz-param2d/tbuildmax_simyr1980-2028_lcz_param2d_005degree.zarr"
SCHEMA="$RAW/templates/surfdata_1x1_clm51_schema.nc"
LEGACY="$RAW/templates/surfdata_1x1_clm50_legacy_base.nc"
for path in "$SCHEMA" "$LEGACY" "$PREP_SCRIPT"; do
  [[ -s "$path" ]] || { echo "Missing required LCZ input: $path" >&2; exit 2; }
done
for path in "$SURFDATA" "$TBUILDMAX"; do
  [[ -d "$path" && -s "$path/.zgroup" ]] || {
    echo "Missing or invalid LCZ Zarr store: $path" >&2; exit 2;
  }
done

mkdir -p "$RAW/era5_data" "$OUTPUT"
MOUNTS=(
  --mount "type=bind,src=${SCRIPT_DIR},dst=/project,readonly"
  --mount "type=bind,src=${OUTPUT},dst=/point_output"
  --mount "type=bind,src=${RAW}/era5_data,dst=/era5_data"
  --mount "type=bind,src=${SURFDATA},dst=/lcz/surfdata.zarr,readonly"
  --mount "type=bind,src=${TBUILDMAX},dst=/lcz/tbuildmax.zarr,readonly"
  --mount "type=bind,src=${SCHEMA},dst=/lcz/schema.nc,readonly"
  --mount "type=bind,src=${LEGACY},dst=/lcz/legacy.nc,readonly"
)
if [[ -s "$CDS_CONFIG" ]]; then
  MOUNTS+=(--mount "type=bind,src=${CDS_CONFIG},dst=/root/.cdsapirc,readonly")
fi
docker pull --platform "$PLATFORM" "$IMAGE"
if ! docker run --rm --platform "$PLATFORM" --entrypoint "$PYTHON" "$IMAGE" \
  -c 'import zarr; assert zarr.__version__ == "2.18.3", zarr.__version__'; then
  echo "The model image must include zarr==2.18.3 to read the LCZ Zarr stores; rebuild it before preparing this case." >&2
  exit 2
fi
# A reused case name must not leave inputs from an earlier point or period.
find "$OUTPUT" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
docker run --rm --platform "$PLATFORM" \
  "${MOUNTS[@]}" \
  --env HOME=/root --env MPLBACKEND=Agg \
  --entrypoint "$PYTHON" "$IMAGE" /project/prepare_lcz_point_inputs.py \
  --surfdata /lcz/surfdata.zarr --tbuildmax /lcz/tbuildmax.zarr \
  --schema /lcz/schema.nc --legacy-template /lcz/legacy.nc \
  --era5-dir /era5_data --output-dir /point_output \
  --lat "$LAT" --lon "$LON" --start-date "$START_DATE" --duration "$DURATION"

echo "LCZ point inputs and per-class parameter JSON: $OUTPUT"
