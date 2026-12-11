# Shared settings and helpers for the FLARE-ELN backup scripts. Sourced, not run.
# Keep this file next to backup_flare.sh, verify_flare_backup.sh,
# restore_flare.sh, rollback_upgrade.sh and scheduled_backup.sh.
#
# Settings come from the environment or from an optional config file
# (FLARE_BACKUP_CONFIG, default: backup.conf next to the scripts):
#   PROJECT_DIR           folder holding the Compose file and .env
#   COMPOSE_FILE          Compose filename inside PROJECT_DIR
#   ENV_FILE              configuration file (default PROJECT_DIR/.env)
#   BACKUP_DIR            where bundles are written
#   STATE_DIR             backup.log, BACKUP_FAILED and the locks; must be the
#                         updater's automation folder, so the two can see each other
#   COMPOSE_PROJECT_NAME  Compose project name, if it differs from the folder name
#   MIN_FREE_MB           free space required in BACKUP_DIR (default 1024)
#   KEEP_RECENT_HOURS     keep every bundle younger than this (default 48)
#   KEEP_DAILY / KEEP_WEEKLY / KEEP_MONTHLY / KEEP_PRE_UPDATE   retention (7/4/12/5)
#   UPDATE_WAIT_MINUTES   how long to wait for a running automatic update (default 60)
# The defaults are the Synology layout; set the paths for any other host.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONFIG_FILE="${FLARE_BACKUP_CONFIG:-$SCRIPT_DIR/backup.conf}"
if [ -f "$CONFIG_FILE" ]; then
  # shellcheck source=/dev/null
  . "$CONFIG_FILE"
fi

PROJECT_DIR="${PROJECT_DIR:-/volume1/docker/flare-eln/project}"
COMPOSE_FILE="${COMPOSE_FILE:-compose.synology.yml}"
ENV_FILE="${ENV_FILE:-$PROJECT_DIR/.env}"
BACKUP_DIR="${BACKUP_DIR:-/volume1/docker/flare-eln/backups}"
STATE_DIR="${STATE_DIR:-/volume1/docker/flare-eln/automation}"
MIN_FREE_MB="${MIN_FREE_MB:-1024}"
KEEP_RECENT_HOURS="${KEEP_RECENT_HOURS:-48}"
KEEP_DAILY="${KEEP_DAILY:-7}"
KEEP_WEEKLY="${KEEP_WEEKLY:-4}"
KEEP_MONTHLY="${KEEP_MONTHLY:-12}"
KEEP_PRE_UPDATE="${KEEP_PRE_UPDATE:-5}"
UPDATE_WAIT_MINUTES="${UPDATE_WAIT_MINUTES:-60}"
if [ -n "${COMPOSE_PROJECT_NAME:-}" ]; then
  export COMPOSE_PROJECT_NAME
fi

fail() { echo "ERROR: $*" >&2; exit 1; }
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

[ -d "$PROJECT_DIR" ] || fail "Project folder not found: $PROJECT_DIR"
[ -f "$PROJECT_DIR/$COMPOSE_FILE" ] || fail "Compose file not found: $PROJECT_DIR/$COMPOSE_FILE"
[ -f "$ENV_FILE" ] || fail "Configuration file not found: $ENV_FILE"
for setting in MIN_FREE_MB KEEP_RECENT_HOURS KEEP_DAILY KEEP_WEEKLY KEEP_MONTHLY KEEP_PRE_UPDATE UPDATE_WAIT_MINUTES; do
  [[ "${!setting}" =~ ^[0-9]+$ ]] || fail "$setting must be a whole number."
done

if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE=(docker-compose)
else
  fail "Docker Compose is not available."
fi
compose() {
  (cd "$PROJECT_DIR" && "${COMPOSE[@]}" --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@")
}

# Locks shared with the automatic updater, both folders in STATE_DIR holding the
# owner's PID. Backups, restores and rollbacks hold backup.lock and wait while an
# update holds update.lock; the updater skips its run while backup.lock is held.
# So the site is never stopped or migrated under a backup, and a backup never
# copies a half-migrated database. Scripts started by a lock holder (a restore's
# safety backup) see FLARE_BACKUP_LOCK_HELD=1 and share its lock.
BACKUP_LOCK="$STATE_DIR/backup.lock"
UPDATE_LOCK="$STATE_DIR/update.lock"

# True while the lock folder exists and its owner runs. A folder without a PID is
# being created, or comes from an older script: treated as held.
lock_held() {
  local pid
  [ -d "$1" ] || return 1
  pid="$(cat "$1/pid" 2>/dev/null || true)"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 0
  kill -0 "$pid" 2>/dev/null
}

take_backup_lock() {
  [ "${FLARE_BACKUP_LOCK_HELD:-0}" = 1 ] && return 0
  mkdir -p "$STATE_DIR"
  [ ! -L "$BACKUP_LOCK" ] || fail "Refusing symbolic link: $BACKUP_LOCK"
  if ! mkdir "$BACKUP_LOCK" 2>/dev/null; then
    lock_held "$BACKUP_LOCK" \
      && fail "Another backup, restore or rollback is running ($BACKUP_LOCK). If none is, remove that folder."
    log "Taking over a lock left by a run that stopped: $BACKUP_LOCK"
    rm -f "$BACKUP_LOCK/pid"
  fi
  echo "$$" > "$BACKUP_LOCK/pid"
  BACKUP_LOCK_OWNED=1
  export FLARE_BACKUP_LOCK_HELD=1
}

release_backup_lock() {
  [ "${BACKUP_LOCK_OWNED:-0}" = 1 ] || return 0
  rm -f "$BACKUP_LOCK/pid"
  rmdir "$BACKUP_LOCK" 2>/dev/null || true
  BACKUP_LOCK_OWNED=0
}

wait_for_update() {
  local waited=0 limit=$(( UPDATE_WAIT_MINUTES * 60 ))
  while lock_held "$UPDATE_LOCK"; do
    [ "$waited" -eq 0 ] && log "An automatic update is running; waiting up to $UPDATE_WAIT_MINUTES minutes for it to finish..."
    [ "$waited" -lt "$limit" ] \
      || fail "An automatic update was still running after $UPDATE_WAIT_MINUTES minutes ($UPDATE_LOCK). Check update.log."
    sleep 15
    waited=$(( waited + 15 ))
  done
  if [ -d "$UPDATE_LOCK" ]; then
    log "Note: $UPDATE_LOCK was left by an update that stopped; see update.log and the updates guide."
  fi
}

# Re-runs the calling script while holding the lock: run_locked "$0" "$@".
# Returns at once when a parent script already holds it.
run_locked() {
  local script="$1" result
  shift
  [ "${FLARE_BACKUP_LOCK_HELD:-0}" = 1 ] && return 0
  take_backup_lock
  trap release_backup_lock EXIT
  wait_for_update
  set +e
  bash "$script" "$@"
  result=$?
  exit "$result"
}

# Sets DB_ID and WEB_ID. Compose only finds the containers; the work runs in them
# with `docker exec`, which pipes data reliably on every Compose version.
find_containers() {
  DB_ID="$(compose ps -q db)"
  WEB_ID="$(compose ps -q web)"
  [ -n "$DB_ID" ] || fail "No db container found. Check PROJECT_DIR, COMPOSE_FILE and COMPOSE_PROJECT_NAME."
  [ -n "$WEB_ID" ] || fail "No web container found. Check PROJECT_DIR, COMPOSE_FILE and COMPOSE_PROJECT_NAME."
}
is_running() { [ "$(docker inspect --format '{{.State.Running}}' "$1" 2>/dev/null)" = true ]; }
require_running() {
  is_running "$DB_ID" || fail "The db container is not running. Start FLARE-ELN first."
  is_running "$WEB_ID" || fail "The web container is not running. Start FLARE-ELN first."
}

# Runs Python from the web image: in the running web container if there is one,
# otherwise in a throwaway container from the same image (no network, no Django),
# so checksum checks still work while the site is down.
pyrun() {
  if is_running "$WEB_ID"; then
    docker exec -i "$WEB_ID" python "$@"
  else
    docker run --rm -i --network none "$(docker inspect --format '{{.Image}}' "$WEB_ID")" python "$@"
  fi
}

# A bundle folder must be a direct child of BACKUP_DIR named flare_YYYYmmdd_HHMMSS.
BUNDLE_NAME_RE='^flare_[0-9]{8}_[0-9]{6}$'
resolve_bundle() {
  local path="$1"
  [ -d "$path" ] || path="$BACKUP_DIR/$path"
  [ -d "$path" ] || fail "Backup bundle not found: $1"
  path="$(cd "$path" && pwd)"
  [[ "$(basename "$path")" =~ $BUNDLE_NAME_RE ]] || fail "Not a FLARE backup bundle: $path"
  [ -f "$path/manifest.json" ] || fail "The bundle has no manifest.json: $path"
  printf '%s\n' "$path"
}

HASH_PY='import hashlib, sys
digest = hashlib.sha256()
for chunk in iter(lambda: sys.stdin.buffer.read(1 << 20), b""):
    digest.update(chunk)
print(digest.hexdigest())'
