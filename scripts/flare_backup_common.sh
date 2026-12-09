# Shared settings and helpers for the FLARE-ELN backup scripts. Sourced, not run.
# Keep this file next to backup_flare.sh, verify_flare_backup.sh,
# restore_flare.sh and scheduled_backup.sh.
#
# Settings come from the environment or from an optional config file
# (FLARE_BACKUP_CONFIG, default: backup.conf next to the scripts):
#   PROJECT_DIR           folder holding the Compose file and .env
#   COMPOSE_FILE          Compose filename inside PROJECT_DIR
#   ENV_FILE              configuration file (default PROJECT_DIR/.env)
#   BACKUP_DIR            where bundles are written
#   STATE_DIR             where scheduled runs write backup.log and BACKUP_FAILED
#   COMPOSE_PROJECT_NAME  Compose project name, if it differs from the folder name
#   MIN_FREE_MB           free space required in BACKUP_DIR (default 1024)
#   KEEP_RECENT_HOURS     keep every bundle younger than this (default 48)
#   KEEP_DAILY / KEEP_WEEKLY / KEEP_MONTHLY / KEEP_PRE_UPDATE   retention (7/4/12/5)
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
if [ -n "${COMPOSE_PROJECT_NAME:-}" ]; then
  export COMPOSE_PROJECT_NAME
fi

fail() { echo "ERROR: $*" >&2; exit 1; }
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

[ -d "$PROJECT_DIR" ] || fail "Project folder not found: $PROJECT_DIR"
[ -f "$PROJECT_DIR/$COMPOSE_FILE" ] || fail "Compose file not found: $PROJECT_DIR/$COMPOSE_FILE"
[ -f "$ENV_FILE" ] || fail "Configuration file not found: $ENV_FILE"
for setting in MIN_FREE_MB KEEP_RECENT_HOURS KEEP_DAILY KEEP_WEEKLY KEEP_MONTHLY KEEP_PRE_UPDATE; do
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
