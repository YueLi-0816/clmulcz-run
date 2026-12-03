#!/usr/bin/env bash
# Pull and run one CLMU point case from Docker Hub in a case-scoped directory layout.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CASE_NAME="${CASE_NAME:?Use the same CASE_NAME that was used by prepare_inputs.sh}"
PERSIST_RUN_ROOT="${MODEL_RUN_ROOT:-${SCRIPT_DIR}/work/${CASE_NAME}}"
mkdir -p "$PERSIST_RUN_ROOT"
PERSIST_RUN_ROOT="$(cd -- "$PERSIST_RUN_ROOT" && pwd)"
# CIME and NetCDF write many small files during startup and history output.
# Run on local scratch to avoid sync-client locking on OneDrive-backed folders,
# then copy the complete case, logs, and outputs back to the requested project path.
RUN_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/${CASE_NAME}.localrun.XXXXXX")"
cp -a "$PERSIST_RUN_ROOT"/. "$RUN_ROOT"/
sync_run_root_back() {
  local rc=$?
  trap - EXIT
  if ! cp -a "$RUN_ROOT"/. "$PERSIST_RUN_ROOT"/; then
    printf 'Could not copy local run artifacts back to %s\n' "$PERSIST_RUN_ROOT" >&2
    rc=1
  fi
  rm -rf "$RUN_ROOT"
  exit "$rc"
}
trap sync_run_root_back EXIT
INPUT_DIR="${RUN_ROOT}/clmuapp/usp"
ANCILLARY_DIR="${SCRIPT_DIR}/raw_data/ancillary/ctsm5.1/inputdata"
IMAGE="${MODEL_IMAGE:-uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.1}"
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
CONTAINER_PYTHON=/opt/clmu/bin/python
SIM_STARTDATE="${SIM_STARTDATE:?Set SIM_STARTDATE to the requested date}"
DURATION="${DURATION:?Set DURATION in days}"
POINT_LAT="${POINT_LAT:?Set POINT_LAT to the selected map latitude}"
POINT_LON="${POINT_LON:?Set POINT_LON to the selected map longitude}"
if [[ ! "$SIM_STARTDATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || (( DURATION < 1 )); then
  printf 'SIM_STARTDATE must be YYYY-MM-DD and DURATION must be positive.\n' >&2
  exit 2
fi
for input in "${INPUT_DIR}/surfdata.nc" "${INPUT_DIR}/domain.nc" "${INPUT_DIR}/forcing.nc" "${INPUT_DIR}/urban_params.json"; do
  if [[ ! -s "$input" ]]; then
    printf 'Missing required input: %s\nRun prepare_inputs.sh first.\n' "$input" >&2
    exit 2
  fi
done
for relative in \
  lnd/clm2/paramdata/ctsm51_params.c240105.nc \
  lnd/clm2/snicardata/snicar_drdt_bst_fit_60_c070416.nc \
  lnd/clm2/snicardata/snicar_optics_5bnd_c013122.nc \
  lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1.25_simyr1849-2106_c160923.nc \
  lnd/clm2/urbandata/CLM50_tbuildmax_Oleson_2016_0.9x1_ESMFmesh_cdf5_100621.nc \
  atm/cam/chem/trop_mozart/emis/megan21_emis_factors_78pft_c20161108.nc; do
  if [[ ! -s "${ANCILLARY_DIR}/${relative}" ]]; then
    printf 'Required shared model input is missing: %s\nSee %s/INPUT_DATA_REFERENCE.md.\n' \
      "${ANCILLARY_DIR}/${relative}" "$SCRIPT_DIR" >&2
    exit 2
  fi
done
if [[ "${MODEL_IMAGE_PULL:-1}" == "1" ]]; then
  printf 'Pulling model image: %s\n' "$IMAGE"
  docker pull --platform "$IMAGE_PLATFORM" "$IMAGE"
else
  printf 'Using local model image: %s\n' "$IMAGE"
  docker image inspect "$IMAGE" >/dev/null
fi
RUN_VALUES="$(docker run --rm -i --platform "$IMAGE_PLATFORM" \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" - \
  "$SIM_STARTDATE" "$DURATION" "$POINT_LAT" "$POINT_LON" <<'PY'
from datetime import date, datetime, timedelta, timezone
import sys

start = date.fromisoformat(sys.argv[1])
duration = int(sys.argv[2])
lat, lon = float(sys.argv[3]), float(sys.argv[4])
run_start = start - timedelta(days=1)
end = start + timedelta(days=duration)
values = (
    datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'),
    run_start.isoformat(),
    str(run_start.year),
    str(end.year),
    end.isoformat(),
    f'{round(lat, 1)}_{round(lon, 1)}',
    str(lon if lon >= 0 else lon + 360),
)
print('\t'.join(values))
PY
)"
IFS=$'\t' read -r RUN_TIMESTAMP RUN_STARTDATE FORCING_YEAR FORCING_LAST_YEAR \
  FORCING_ENDDATE ERA5_POINT POINT_LON_360 <<< "$RUN_VALUES"
STOP_N=$((DURATION + 1))
if [[ ! "$CASE_NAME" =~ ^[A-Za-z0-9_.-]+$ ]]; then
  printf 'CASE_NAME may contain only letters, digits, dot, underscore, and hyphen.\n' >&2
  exit 2
fi

# Keep CIME files and model outputs inside this case root.
mkdir -p "$RUN_ROOT/CaseOutputs" "$RUN_ROOT/Archive" "$RUN_ROOT/scripts" "$RUN_ROOT/logs"
LOG_FILE="$RUN_ROOT/logs/${CASE_NAME}_${RUN_TIMESTAMP}.log"
printf 'Image: %s (%s)\nCase: %s\nRequested start: %s (model starts %s)\nDuration: %s days + 1 spin-up day\n' \
  "$IMAGE" "$IMAGE_PLATFORM" "$CASE_NAME" "$SIM_STARTDATE" "$RUN_STARTDATE" "$DURATION"
printf 'Persistent case root: %s\nLocal execution root: %s\nCase scripts: %s/scripts\nInputs: %s/clmuapp/usp\nRun/output root: %s/CaseOutputs\nArchive: %s/Archive/lnd/hist\n' \
  "$PERSIST_RUN_ROOT" "$RUN_ROOT" "$RUN_ROOT" "$RUN_ROOT" "$RUN_ROOT" "$RUN_ROOT"

TEMP_LOG="$(mktemp "${TMPDIR:-/tmp}/${CASE_NAME}.${RUN_TIMESTAMP}.XXXXXX.log")"
if docker run --rm --ulimit core=-1 --platform "$IMAGE_PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/p/scratch/CESMDATAROOT" \
  --mount "type=bind,src=${ANCILLARY_DIR},dst=/p/scratch/CESMDATAROOT/inputdata" \
  --mount "type=bind,src=${RUN_ROOT}/scripts,dst=/p/scripts" \
  --mount "type=bind,src=${RUN_ROOT}/clmuapp,dst=/p/clmuapp" \
  --mount "type=bind,src=${SCRIPT_DIR}/SourceMods,dst=/p/clmuapp/SourceMods,readonly" \
  --env CASE_NAME="$CASE_NAME" \
  --env RUN_TIMESTAMP="$RUN_TIMESTAMP" \
  --env SIM_STARTDATE="$SIM_STARTDATE" \
  --env RUN_STARTDATE="$RUN_STARTDATE" \
  --env STOP_N="$STOP_N" \
  --env FORCING_YEAR="$FORCING_YEAR" \
  --env FORCING_LAST_YEAR="$FORCING_LAST_YEAR" \
  --env POINT_LAT="$POINT_LAT" \
  --env POINT_LON="$POINT_LON_360" \
  --env CIME_OUTPUT_ROOT=/p/scratch/CESMDATAROOT/CaseOutputs \
  --env CESMDATAROOT=/p/scratch/CESMDATAROOT \
  --env CSMDATA=/p/scratch/CESMDATAROOT/inputdata \
  --env HDF5_USE_FILE_LOCKING=FALSE \
  --env PROJECT=/p/project \
  --env SCRATCH=/p/scratch \
  --env OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1 \
  --env OMPI_ALLOW_RUN_AS_ROOT=1 \
  --entrypoint /bin/bash \
  "$IMAGE" -lc '
set -Eeuo pipefail
ulimit -c unlimited
MODEL_ROOT=/p/project/ctsm5.1.dev166-LCZ
CASE_DIR="/p/scripts/${CASE_NAME}"
INPUT_ROOT=/p/clmuapp/usp
SQ=$(printf "\\047")
cd "$MODEL_ROOT"
NEW_CASE=0
if [[ -f "$CASE_DIR/env_case.xml" ]]; then
  echo "Reusing existing CIME case: $CASE_DIR"
elif [[ ! -e "$CASE_DIR" ]] || [[ -d "$CASE_DIR" && -z "$(find "$CASE_DIR" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  ./cime/scripts/create_newcase \
    --case "$CASE_DIR" \
    --compset I1PtClm51SpRs \
    --res CLM_USRDAT \
    --machine clmu-app \
    --compiler gnu \
    --mpilib openmpi \
    --run-unsupported
  NEW_CASE=1
else
  echo "Case directory exists but is not a complete CIME case: $CASE_DIR" >&2
  exit 2
fi
cd "$CASE_DIR"
mkdir -p SourceMods/src.clm
SOURCE_MODS_CHANGED=0
shopt -s nullglob
for source_mod in /p/clmuapp/SourceMods/src.clm/*.F90; do
  destination_mod="SourceMods/src.clm/$(basename "$source_mod")"
  if [[ ! -f "$destination_mod" ]] || ! cmp -s "$source_mod" "$destination_mod"; then
    cp "$source_mod" "$destination_mod"
    SOURCE_MODS_CHANGED=1
    echo "Installed model SourceMod: $destination_mod"
  fi
done
shopt -u nullglob
cat > user_nl_clm <<EOF
fsurdat="${INPUT_ROOT}/surfdata.nc"
use_lcz=.false.
hist_avgflag_pertape="A"
hist_nhtfrq=1
hist_mfilt=1000000
hist_empty_htapes=.true.
hist_fincl1="TSA","HIA","SWBGT","WBT","HUMIDEX","Tair"
urban_hac=${SQ}ON_WASTEHEAT${SQ}
EOF
# Do not carry stale settings from an earlier CIME case into a reused case.
: > user_nl_cpl
: > user_nl_datm
./xmlchange DATM_MODE=1PT
./xmlchange CLM_USRDAT_NAME=UNSET
./xmlchange DATM_PRESAERO=none
./xmlchange DATM_PRESNDEP=none
./xmlchange DATM_PRESO3=none
./xmlchange DATM_TOPO=none
./xmlchange PTS_LAT="$POINT_LAT"
./xmlchange PTS_LON="$POINT_LON"
./xmlchange NTASKS=1
./xmlchange CALENDAR=GREGORIAN
./xmlchange LND_DOMAIN_FILE=domain.nc
./xmlchange PTS_DOMAINFILE=UNSET
./xmlchange LND_DOMAIN_PATH="$INPUT_ROOT"
./xmlchange RUN_STARTDATE="$RUN_STARTDATE"
./xmlchange STOP_OPTION=ndays
./xmlchange STOP_N="$STOP_N"
./xmlchange CONTINUE_RUN=FALSE
./xmlchange CLM_FORCE_COLDSTART=on
# Keep CIME defaults: CaseOutputs/<CASE_NAME>/bld and CaseOutputs/<CASE_NAME>/run.
./xmlchange DOUT_S_ROOT="/p/scratch/CESMDATAROOT/Archive/${RUN_TIMESTAMP}"
cat > user_nl_datm_streams <<EOF
CLM_USRDAT.UNSET:datafiles = ${INPUT_ROOT}/forcing.nc
CLM_USRDAT.UNSET:year_first = ${FORCING_YEAR}
CLM_USRDAT.UNSET:year_last = ${FORCING_LAST_YEAR}
CLM_USRDAT.UNSET:year_align = ${FORCING_YEAR}
CLM_USRDAT.UNSET:taxmode = limit
EOF
if [[ "$NEW_CASE" == 1 ]]; then
  ./case.setup
  ./case.build
elif [[ "$SOURCE_MODS_CHANGED" == 1 ]]; then
  echo "SourceMods changed; rebuilding the existing CIME case."
  ./case.build --clean-all
  ./case.build
fi
./check_input_data
# Let CIME create, populate, and manage its own per-case RUNDIR.
./case.submit
if tail -n 25 CaseStatus | grep -q "case.run error"; then
  echo "The model run failed; inspect CaseStatus and the archived run logs." >&2
  exit 1
fi
' > "$TEMP_LOG" 2>&1; then
  CONTAINER_RC=0
else
  CONTAINER_RC=$?
fi
cat "$TEMP_LOG"
cp "$TEMP_LOG" "$LOG_FILE"
rm -f "$TEMP_LOG"
if (( CONTAINER_RC != 0 )); then
  exit "$CONTAINER_RC"
fi

STAMPED_ARCHIVE="$RUN_ROOT/Archive/$RUN_TIMESTAMP"
ARCHIVE_DIR="$RUN_ROOT/Archive/lnd/hist"
PLOT_DIR="$RUN_ROOT/Archive/plots/$RUN_TIMESTAMP"
mkdir -p "$PLOT_DIR"
# CIME archives each run under its own timestamp. Keep restarts isolated there,
# while returning history and logs to their stable case-level directories.
docker run --rm -i --platform "$IMAGE_PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/work" \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" - \
  /work/Archive "/work/Archive/${RUN_TIMESTAMP}" "$CASE_NAME" "$RUN_TIMESTAMP" <<PYRENAME
from pathlib import Path
import sys
archive, stamped, case, run_timestamp = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
history_dir = archive / 'lnd' / 'hist'
logs_dir = archive / 'logs'
restart_dir = archive / 'rest' / run_timestamp
stamped_history = stamped / 'lnd' / 'hist'
stamped_logs = stamped / 'logs'
stamped_restarts = stamped / 'rest'
history_dir.mkdir(parents=True, exist_ok=True)
logs_dir.mkdir(parents=True, exist_ok=True)
restart_dir.mkdir(parents=True, exist_ok=True)

for path in list(stamped.rglob('*')):
    if not path.is_file():
        continue
    if path.name.startswith(case + '.'):
        clean_name = path.name[len(case) + 1:]
        if path.parent == stamped_history and clean_name.startswith('clm2.h0.') and clean_name.endswith('.nc'):
            clean_name = clean_name[:-3] + f'.run-{run_timestamp}.nc'
        path.rename(path.with_name(clean_name))
for path in stamped.rglob('rpointer.*'):
    path.write_text(path.read_text(errors='replace').replace(case + '.', ''))

for source_dir, destination_dir in ((stamped_history, history_dir), (stamped_logs, logs_dir)):
    if source_dir.exists():
        for source in source_dir.iterdir():
            destination = destination_dir / source.name
            if destination.exists():
                raise FileExistsError(f'Will not overwrite archived output: {destination}')
            source.rename(destination)
if stamped_restarts.exists():
    for source in stamped_restarts.iterdir():
        destination = restart_dir / source.name
        if destination.exists():
            raise FileExistsError(f'Will not overwrite restart archive: {destination}')
        source.rename(destination)
for directory in sorted((p for p in stamped.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
    try:
        directory.rmdir()
    except OSError:
        pass
try:
    stamped.rmdir()
except OSError:
    pass
PYRENAME
HISTORY_FILE="$(find "$ARCHIVE_DIR" -maxdepth 1 -type f -name "clm2.h0.*.run-${RUN_TIMESTAMP}.nc" -print | sort | tail -n 1)"
if [[ -z "$HISTORY_FILE" ]]; then
  printf 'Model run ended without an archived CLM history file. See %s\n' "$LOG_FILE" >&2
  exit 1
fi
ERA5_RAW="${SCRIPT_DIR}/raw_data/era5_data/era5_land_timeseries_${ERA5_POINT}_${RUN_STARTDATE}_${FORCING_ENDDATE}.nc"
if [[ ! -s "$ERA5_RAW" ]]; then
  printf 'Could not find the raw ERA5-Land series for this point and date range: %s\n' "$ERA5_RAW" >&2
  exit 1
fi
docker run --rm --platform "$IMAGE_PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/work" \
  --mount "type=bind,src=${SCRIPT_DIR}/raw_data/era5_data,dst=/forcing,readonly" \
  --mount "type=bind,src=${SCRIPT_DIR}/plot_single_point.py,dst=/opt/clmu/scripts/plot_single_point.py,readonly" \
  --env MPLBACKEND=Agg \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" \
  /opt/clmu/scripts/plot_single_point.py \
  --history "/work/Archive/lnd/hist/$(basename "$HISTORY_FILE")" \
  --era5 "/forcing/$(basename "$ERA5_RAW")" \
  --start-date "$SIM_STARTDATE" --duration "$DURATION" \
  --output-dir "/work/Archive/plots/${RUN_TIMESTAMP}"
printf '\nCompleted case: %s\nRun timestamp (UTC): %s\nArchived history: %s\nPlots and CSV: %s\n' \
  "$CASE_NAME" "$RUN_TIMESTAMP" \
  "$PERSIST_RUN_ROOT/Archive/lnd/hist/$(basename "$HISTORY_FILE")" \
  "$PERSIST_RUN_ROOT/Archive/plots/$RUN_TIMESTAMP"
