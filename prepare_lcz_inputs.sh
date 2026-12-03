#!/usr/bin/env bash
# Prepare Central London (or any selected point) for a 10-class LCZ run.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LAT="${LAT:?Set LAT to the selected point latitude}"
LON="${LON:?Set LON to the selected point longitude}"
START_DATE="${START_DATE:?Set START_DATE (YYYY-MM-DD)}"
DURATION="${DURATION:?Set DURATION in days}"
CASE_NAME="${CASE_NAME:?Set CASE_NAME}"
IMAGE="${MODEL_IMAGE:-uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1.1}"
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

SURFDATA="$RAW/lcz-param2d/surfdata_0.9x1.25_hist_2000_78pfts_c240908_LCZ-PARAM2D_02062026.nc"
TBUILDMAX="$RAW/lcz-param2d/tbuildmax_simyr1980-2028_c260406_lcz_param2d.nc"
SCHEMA="$RAW/templates/surfdata_1x1_clm51_schema.nc"
LEGACY="$RAW/templates/surfdata_1x1_clm50_legacy_base.nc"
for path in "$SURFDATA" "$TBUILDMAX" "$SCHEMA" "$LEGACY" "$PREP_SCRIPT"; do
  [[ -s "$path" ]] || { echo "Missing required LCZ input: $path" >&2; exit 2; }
done

mkdir -p "$RAW/era5_data" "$OUTPUT"
MOUNTS=(
  --mount "type=bind,src=${SCRIPT_DIR},dst=/project,readonly"
  --mount "type=bind,src=${OUTPUT},dst=/point_output"
  --mount "type=bind,src=${RAW}/era5_data,dst=/era5_data"
  --mount "type=bind,src=${SURFDATA},dst=/lcz/surfdata.nc,readonly"
  --mount "type=bind,src=${TBUILDMAX},dst=/lcz/tbuildmax.nc,readonly"
  --mount "type=bind,src=${SCHEMA},dst=/lcz/schema.nc,readonly"
  --mount "type=bind,src=${LEGACY},dst=/lcz/legacy.nc,readonly"
)
if [[ -s "$CDS_CONFIG" ]]; then
  MOUNTS+=(--mount "type=bind,src=${CDS_CONFIG},dst=/root/.cdsapirc,readonly")
fi
docker pull --platform "$PLATFORM" "$IMAGE"
# A reused case name must not leave inputs from an earlier point or period.
find "$OUTPUT" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
docker run --rm --platform "$PLATFORM" \
  "${MOUNTS[@]}" \
  --env HOME=/root --env MPLBACKEND=Agg \
  --entrypoint "$PYTHON" "$IMAGE" /project/prepare_lcz_point_inputs.py \
  --surfdata /lcz/surfdata.nc --tbuildmax /lcz/tbuildmax.nc \
  --schema /lcz/schema.nc --legacy-template /lcz/legacy.nc \
  --era5-dir /era5_data --output-dir /point_output \
  --lat "$LAT" --lon "$LON" --start-date "$START_DATE" --duration "$DURATION"

echo "LCZ point inputs and per-class parameter JSON: $OUTPUT"
