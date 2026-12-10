#!/usr/bin/env bash
# Run and archive one LCZ-enabled CLMU case using the published multi-platform image.
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CASE_NAME="${CASE_NAME:?Set the CASE_NAME used by prepare_lcz_inputs.sh}"
SIM_STARTDATE="${SIM_STARTDATE:?Set SIM_STARTDATE (YYYY-MM-DD)}"
DURATION="${DURATION:?Set DURATION in days}"
POINT_LAT="${POINT_LAT:?Set POINT_LAT}"
POINT_LON="${POINT_LON:?Set POINT_LON}"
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
PERSIST_ROOT="${MODEL_RUN_ROOT:-${SCRIPT_DIR}/work/${CASE_NAME}}"
INPUT_DIR="${PERSIST_ROOT}/clmuapp/usp"
RAW_DIR="${SCRIPT_DIR}/raw_data"
ANCILLARY="${RAW_DIR}/ancillary/ctsm5.1/inputdata"
TBUILDMAX="${RAW_DIR}/lcz-param2d/tbuildmax_simyr1980-2028_lcz_param2d_005degree.nc"
CONTAINER_PYTHON=/opt/clmu/bin/python

[[ "$CASE_NAME" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo 'Invalid CASE_NAME' >&2; exit 2; }
[[ "$SIM_STARTDATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] && (( DURATION >= 1 )) || {
  echo 'SIM_STARTDATE must be YYYY-MM-DD and DURATION must be positive.' >&2; exit 2;
}
for file in surfdata.nc domain.nc forcing.nc lcz_params.json; do
  [[ -s "$INPUT_DIR/$file" ]] || { echo "Missing $INPUT_DIR/$file; run prepare_lcz_inputs.sh first." >&2; exit 2; }
done
[[ -s "$TBUILDMAX" ]] || { echo "Missing LCZ tbuildmax stream: $TBUILDMAX" >&2; exit 2; }

mkdir -p "$PERSIST_ROOT" "$ANCILLARY"
PERSIST_ROOT="$(cd "$PERSIST_ROOT" && pwd)"
RUN_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/${CASE_NAME}.lcz.XXXXXX")"
cp -a "$PERSIST_ROOT"/. "$RUN_ROOT"/
sync_back() {
  local rc=$?
  trap - EXIT
  if command -v rsync >/dev/null 2>&1; then
    rsync -rlt --no-perms --no-owner --no-group --omit-dir-times \
      "$RUN_ROOT"/ "$PERSIST_ROOT"/ || rc=1
  else
    cp -R "$RUN_ROOT"/. "$PERSIST_ROOT"/ || rc=1
  fi
  rm -rf "$RUN_ROOT"
  exit "$rc"
}
trap sync_back EXIT

mkdir -p "$RUN_ROOT/CaseOutputs" "$RUN_ROOT/Archive" "$RUN_ROOT/scripts" "$RUN_ROOT/logs"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$RUN_ROOT/logs/${CASE_NAME}_${STAMP}.log"
RUN_VALUES="$(docker run --rm -i --platform "$PLATFORM" --entrypoint "$CONTAINER_PYTHON" "$IMAGE" - \
  "$SIM_STARTDATE" "$DURATION" "$POINT_LAT" "$POINT_LON" <<'PY'
from datetime import date, timedelta
import sys
start = date.fromisoformat(sys.argv[1])
duration = int(sys.argv[2])
lat, lon = float(sys.argv[3]), float(sys.argv[4])
run_start = start - timedelta(days=1)
end = start + timedelta(days=duration)
era5_name = f'era5_land_timeseries_{round(lat, 1)}_{round(lon, 1)}_{run_start.isoformat()}_{end.isoformat()}.nc'
print(f'{run_start.isoformat()}\t{era5_name}')
PY
)"
IFS=$'\t' read -r RUN_STARTDATE ERA5_BASENAME <<< "$RUN_VALUES"
STOP_N=$((DURATION + 1))
POINT_LON_360="$(awk -v x="$POINT_LON" 'BEGIN { if (x < 0) x += 360; printf "%.10f", x }')"

echo "Image: $IMAGE ($PLATFORM)"
echo "LCZ enabled: use_lcz=.true.; 10 urban levels via SourceMods/src.clm/clm_varpar.F90"
echo "Case: $CASE_NAME; start=$SIM_STARTDATE; duration=$DURATION days; point=$POINT_LAT,$POINT_LON"
echo "Case root: $PERSIST_ROOT"

docker pull --platform "$PLATFORM" "$IMAGE"
docker run --rm --ulimit core=-1 --platform "$PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/p/scratch/CESMDATAROOT" \
  --mount "type=bind,src=${ANCILLARY},dst=/p/scratch/CESMDATAROOT/inputdata" \
  --mount "type=bind,src=${RUN_ROOT}/scripts,dst=/p/scripts" \
  --mount "type=bind,src=${RUN_ROOT}/clmuapp,dst=/p/clmuapp" \
  --mount "type=bind,src=${SCRIPT_DIR}/SourceMods,dst=/p/clmuapp/SourceMods,readonly" \
  --mount "type=bind,src=${TBUILDMAX},dst=/p/tbuildmax_lcz.nc,readonly" \
  --env CASE_NAME="$CASE_NAME" --env RUN_TIMESTAMP="$STAMP" \
  --env SIM_STARTDATE="$SIM_STARTDATE" --env RUN_STARTDATE="$RUN_STARTDATE" \
  --env STOP_N="$STOP_N" --env POINT_LAT="$POINT_LAT" --env POINT_LON="$POINT_LON_360" \
  --env CIME_OUTPUT_ROOT=/p/scratch/CESMDATAROOT/CaseOutputs \
  --env CESMDATAROOT=/p/scratch/CESMDATAROOT --env CSMDATA=/p/scratch/CESMDATAROOT/inputdata \
  --env HDF5_USE_FILE_LOCKING=FALSE --env PROJECT=/p/project --env SCRATCH=/p/scratch \
  --env OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1 --env OMPI_ALLOW_RUN_AS_ROOT=1 \
  --entrypoint /bin/bash "$IMAGE" -lc '
set -Eeuo pipefail
ulimit -c unlimited
MODEL_ROOT=/p/project/ctsm5.1.dev166-LCZ
CASE_DIR="/p/scripts/${CASE_NAME}"
INPUT_ROOT=/p/clmuapp/usp
CASE_OUTPUT_ROOT=/p/scratch/CESMDATAROOT/CaseOutputs
SQ=$(printf "\\047")
mkdir -p "$CASE_OUTPUT_ROOT"
# CIME default adds the case name beneath the already case-scoped work root.
# Move an earlier default layout up one level, then point CIME directly at bld/run.
if [[ -d "$CASE_OUTPUT_ROOT/${CASE_NAME}/bld" && ! -e "$CASE_OUTPUT_ROOT/bld" ]]; then
  mv "$CASE_OUTPUT_ROOT/${CASE_NAME}/bld" "$CASE_OUTPUT_ROOT/bld"
fi
if [[ -d "$CASE_OUTPUT_ROOT/${CASE_NAME}/run" && ! -e "$CASE_OUTPUT_ROOT/run" ]]; then
  mv "$CASE_OUTPUT_ROOT/${CASE_NAME}/run" "$CASE_OUTPUT_ROOT/run"
fi
if [[ -d "$CASE_OUTPUT_ROOT/${CASE_NAME}" && -d "$CASE_OUTPUT_ROOT/bld" && -d "$CASE_OUTPUT_ROOT/run" ]]; then
  rm -rf "$CASE_OUTPUT_ROOT/${CASE_NAME}"
fi
cd "$MODEL_ROOT"
NEW_CASE=0
if [[ -f "$CASE_DIR/env_case.xml" ]]; then
  echo "Reusing CIME case $CASE_DIR"
elif [[ ! -e "$CASE_DIR" ]] || [[ -d "$CASE_DIR" && -z "$(find "$CASE_DIR" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  ./cime/scripts/create_newcase --case "$CASE_DIR" --compset I1PtClm51SpRs \
    --res CLM_USRDAT --machine clmu-app --compiler gnu --mpilib openmpi --run-unsupported
  NEW_CASE=1
else
  echo "Incomplete CIME case directory: $CASE_DIR" >&2; exit 2
fi
cd "$CASE_DIR"
mkdir -p SourceMods/src.clm
MODS_CHANGED=0
shopt -s nullglob
for f in /p/clmuapp/SourceMods/src.clm/*.F90; do
  to="SourceMods/src.clm/$(basename "$f")"
  if [[ ! -f "$to" ]] || ! cmp -s "$f" "$to"; then cp "$f" "$to"; MODS_CHANGED=1; fi
done
shopt -u nullglob
cat > user_nl_clm <<EOF
fsurdat="${INPUT_ROOT}/surfdata.nc"
use_lcz=.true.
hist_avgflag_pertape="A","A"
hist_dov2xy=.true.,.false.
hist_type1d_pertape=${SQ} ${SQ},${SQ}LAND${SQ}
hist_nhtfrq=1,1
hist_mfilt=1000000,1000000
hist_empty_htapes=.true.
hist_fincl1="TSA","HIA","SWBGT","WBT","HUMIDEX","Tair"
hist_fincl2="TSA","HIA","SWBGT","WBT","HUMIDEX"
urban_hac=${SQ}ON_WASTEHEAT${SQ}
&urbantv_streams
 stream_year_first_urbantv=1980
 stream_year_last_urbantv=2028
 model_year_align_urbantv=1980
 urbantvmapalgo=${SQ}nn${SQ}
 stream_fldFileName_urbantv=${SQ}/p/tbuildmax_lcz.nc${SQ}
 urbantv_tintalgo=${SQ}linear${SQ}
/
EOF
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
./xmlchange DOUT_S_ROOT="/p/scratch/CESMDATAROOT/Archive/${RUN_TIMESTAMP}"
./xmlchange EXEROOT="${CASE_OUTPUT_ROOT}/bld"
./xmlchange RUNDIR="${CASE_OUTPUT_ROOT}/run"
cat > user_nl_datm_streams <<EOF
CLM_USRDAT.UNSET:datafiles = ${INPUT_ROOT}/forcing.nc
CLM_USRDAT.UNSET:year_first = ${RUN_STARTDATE%%-*}
CLM_USRDAT.UNSET:year_last = $((10#${RUN_STARTDATE%%-*} + 1))
CLM_USRDAT.UNSET:year_align = ${RUN_STARTDATE%%-*}
CLM_USRDAT.UNSET:taxmode = limit
EOF
if [[ "$NEW_CASE" == 1 ]]; then ./case.setup; fi
if [[ "$NEW_CASE" == 0 ]]; then
  BUILD_COMPLETE="$(./xmlquery BUILD_COMPLETE --value)"
  if [[ "$MODS_CHANGED" == 1 || "$BUILD_COMPLETE" != TRUE ]]; then
    ./case.build --clean-all
  fi
fi
./case.build
./check_input_data
./case.submit
if tail -n 30 CaseStatus | grep -q "case.run error"; then
  echo "Model run failed; inspect CaseStatus and archived logs." >&2; exit 1
fi
' 2>&1 | tee "$LOG"

# Archive the run outputs, renaming files to remove the case name prefix and add a run timestamp.
docker run --rm -i --platform "$PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/work" \
  --entrypoint "$CONTAINER_PYTHON" "$IMAGE" - \
  /work/Archive "/work/Archive/${STAMP}" "$CASE_NAME" "$STAMP" <<'PYRENAME'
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
    clean_name = path.name[len(case) + 1:] if path.name.startswith(case + '.') else path.name
    if path.parent == stamped_history and clean_name.startswith(('clm2.h0.', 'clm2.h1.')) and clean_name.endswith('.nc'):
        clean_name = clean_name[:-3] + f'.run-{run_timestamp}.nc'
    if clean_name != path.name:
        path.rename(path.with_name(clean_name))
for pointer in stamped.rglob('rpointer.*'):
    if pointer.is_file():
        pointer.write_text(pointer.read_text(errors='replace').replace(case + '.', ''))

for source_dir, destination_dir in ((stamped_history, history_dir), (stamped_logs, logs_dir)):
    if source_dir.exists():
        for source in source_dir.iterdir():
            destination = destination_dir / source.name
            if destination.exists():
                raise FileExistsError(f'Will not overwrite archived output: {destination}')
            source.rename(destination)
if stamped_restarts.exists():
    for source in list(stamped_restarts.rglob('*')):
        if not source.is_file():
            continue
        relative = source.relative_to(stamped_restarts)
        clean_name = relative.name[len(case) + 1:] if relative.name.startswith(case + '.') else relative.name
        destination = restart_dir / relative.parent / clean_name
        if destination.exists():
            raise FileExistsError(f'Will not overwrite restart archive: {destination}')
        destination.parent.mkdir(parents=True, exist_ok=True)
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

HISTORY="$(find "$RUN_ROOT/Archive/lnd/hist" -maxdepth 1 -type f -name 'clm2.h1.*.nc' | sort | tail -n 1)"
[[ -n "$HISTORY" ]] || { echo 'No landunit history output (clm2.h1) found.' >&2; exit 1; }

ERA5_FILE="${RAW_DIR}/era5_data/${ERA5_BASENAME}"
if [[ ! -s "$ERA5_FILE" ]]; then
  printf 'Expected ERA5-Land file for this point and period is missing: %s\nRun prepare_lcz_inputs.sh first.\n' \
    "$ERA5_FILE" >&2
  exit 1
fi
printf 'Plot comparison ERA5 file: %s\n' "$ERA5_FILE"
PLOT_DIR="$RUN_ROOT/Archive/plots/$STAMP"
mkdir -p "$PLOT_DIR"
docker run --rm --platform "$PLATFORM" \
  --mount "type=bind,src=${RUN_ROOT},dst=/work" \
  --mount "type=bind,src=${RAW_DIR}/era5_data,dst=/forcing,readonly" \
  --mount "type=bind,src=${SCRIPT_DIR}/plot_lcz_single_point.py,dst=/opt/clmu/scripts/plot_lcz_single_point.py,readonly" \
  --env MPLBACKEND=Agg --entrypoint "$CONTAINER_PYTHON" "$IMAGE" \
  /opt/clmu/scripts/plot_lcz_single_point.py \
  --history "/work/Archive/lnd/hist/$(basename "$HISTORY")" \
  --era5 "/forcing/$(basename "$ERA5_FILE")" \
  --lcz-params /work/clmuapp/usp/lcz_params.json \
  --start-date "$SIM_STARTDATE" \
  --duration "$DURATION" --output-dir "/work/Archive/plots/$STAMP"

echo "Completed LCZ case $CASE_NAME at $STAMP"
echo "Landunit history: $PERSIST_ROOT/Archive/lnd/hist/$(basename "$HISTORY")"
echo "Charts and CSV: $PERSIST_ROOT/Archive/plots/$STAMP"
