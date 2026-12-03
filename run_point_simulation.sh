#!/usr/bin/env bash
# Prepare inputs and run one point simulation with LCZ enabled or disabled.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

POINT_LAT="${POINT_LAT:?Required: set POINT_LAT}"
POINT_LON="${POINT_LON:?Required: set POINT_LON}"
START_DATE="${START_DATE:?Required: set START_DATE (YYYY-MM-DD)}"
DURATION="${DURATION:?Required: set DURATION in days}"
LCZ="${LCZ:?Required: set LCZ to 1 (enabled) or 0 (disabled)}"

if [[ ! "$START_DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
  printf 'START_DATE must use YYYY-MM-DD format.\n' >&2
  exit 2
fi
if [[ ! "$DURATION" =~ ^[0-9]+$ ]] || (( DURATION < 1 )); then
  printf 'DURATION must be a positive whole number of days.\n' >&2
  exit 2
fi
if [[ "$LCZ" != 0 && "$LCZ" != 1 ]]; then
  printf 'LCZ must be 0 (disabled) or 1 (enabled).\n' >&2
  exit 2
fi

MODEL_IMAGE="${MODEL_IMAGE:-uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1.1}"
LAT_CASE="${POINT_LAT//./p}"
LON_CASE="${POINT_LON//./p}"
CASE_NAME_BASE="${CASE_NAME:-point-${LAT_CASE}-${LON_CASE}-${START_DATE//-/}}"
CASE_NAME_NONLCZ="${CASE_NAME_BASE}-nonlcz"
CASE_NAME_LCZ="${CASE_NAME_BASE}-lcz"

# Forward an explicit platform only when the caller supplied one. Otherwise,
# the preparation and run scripts select the Docker engine's native platform.
COMMON_ENV=("MODEL_IMAGE=$MODEL_IMAGE")
if [[ -n "${MODEL_PLATFORM:-}" ]]; then
  COMMON_ENV+=("MODEL_PLATFORM=$MODEL_PLATFORM")
fi

run_case() {
  local mode="$1"
  local case_name="$2"
  local prepare_script run_script

  if [[ "$mode" == lcz ]]; then
    prepare_script=prepare_lcz_inputs.sh
    run_script=run_lcz_single_point.sh
  else
    prepare_script=prepare_inputs.sh
    run_script=run_single_point.sh
  fi

  printf '\n=== Preparing %s case: %s ===\n' "$mode" "$case_name"
  env "${COMMON_ENV[@]}" \
    "CASE_NAME=$case_name" "LAT=$POINT_LAT" "LON=$POINT_LON" \
    "START_DATE=$START_DATE" "DURATION=$DURATION" \
    bash "$SCRIPT_DIR/$prepare_script"

  printf '\n=== Running %s case: %s ===\n' "$mode" "$case_name"
  env "${COMMON_ENV[@]}" \
    "CASE_NAME=$case_name" "SIM_STARTDATE=$START_DATE" "DURATION=$DURATION" \
    "POINT_LAT=$POINT_LAT" "POINT_LON=$POINT_LON" \
    bash "$SCRIPT_DIR/$run_script"
}

printf 'Point: %s, %s\nDate: %s; duration: %s days\nImage: %s\n' \
  "$POINT_LAT" "$POINT_LON" "$START_DATE" "$DURATION" "$MODEL_IMAGE"
if [[ -n "${MODEL_PLATFORM:-}" ]]; then
  printf 'Platform: %s (explicit)\n' "$MODEL_PLATFORM"
else
  printf 'Platform: selected automatically by the preparation and run scripts\n'
fi

if [[ "$LCZ" == 1 ]]; then
  run_case lcz "$CASE_NAME_LCZ"
else
  run_case nonlcz "$CASE_NAME_NONLCZ"
fi
