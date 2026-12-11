#!/usr/bin/env bash
# Roll back a failed FLARE-ELN upgrade: the database goes back to the dump the
# updater took just before migrating, and the web container back to the image it
# was running before the upgrade.
#
#   rollback_upgrade.sh [--dump <file>] [--image <ref>] [--database-only]
#                       [--no-safety-backup] [--yes]
#
#   --dump <file>        pre-update dump to restore (default: automation/latest-backup)
#   --image <ref>        image to go back to (default: automation/previous-image)
#   --database-only      restore the database only and leave the image alone (for
#                        deployments that build from source: check out and rebuild
#                        the previous version yourself)
#   --no-safety-backup   skip the backup of the current state taken first
#   --yes                do not ask for confirmation
#
# Steps:
#   1. show what will be restored and what will be lost (everything entered since
#      the upgrade), then ask you to type ROLLBACK;
#   2. back up the current state with backup_flare.sh (unless --no-safety-backup);
#   3. stop web, load the dump into a new database and swap it in by renaming. The
#      upgraded database is KEPT as <name>_failed_upgrade_<time>;
#   4. set FLARE_IMAGE in .env back to the previous image (the current .env is kept
#      as .env.pre_rollback_<time>), recreate web and run Django's checks;
#   5. write automation/FAILED, so the updater does not install the same release
#      again. Remove it once a fixed release is published.
# Uploaded media is not changed by upgrades, so it is left as it is.
# Settings: see flare_backup_common.sh.
set -euo pipefail
umask 077
. "$(cd "$(dirname "$0")" && pwd)/flare_backup_common.sh"
run_locked "$0" "$@"

DUMP=""
IMAGE=""
DATABASE_ONLY=0
SAFETY_BACKUP=1
ASSUME_YES=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dump) [ "$#" -ge 2 ] || fail "--dump needs a file"; DUMP="$2"; shift ;;
    --image) [ "$#" -ge 2 ] || fail "--image needs an image reference"; IMAGE="$2"; shift ;;
    --database-only) DATABASE_ONLY=1 ;;
    --no-safety-backup) SAFETY_BACKUP=0 ;;
    --yes) ASSUME_YES=1 ;;
    *) fail "Usage: $0 [--dump <file>] [--image <ref>] [--database-only] [--no-safety-backup] [--yes]" ;;
  esac
  shift
done

# The dump: by default the one the updater recorded for the last upgrade.
if [ -z "$DUMP" ]; then
  [ -f "$STATE_DIR/latest-backup" ] || fail "No $STATE_DIR/latest-backup; give the dump with --dump."
  DUMP="$(head -n 1 "$STATE_DIR/latest-backup")"
fi
[ -f "$DUMP" ] || DUMP="$BACKUP_DIR/$DUMP"
[ -f "$DUMP" ] || fail "Pre-update dump not found: $DUMP"
DUMP="$(cd "$(dirname "$DUMP")" && pwd)/$(basename "$DUMP")"
[[ "$(basename "$DUMP")" =~ ^pre_[A-Za-z0-9._-]+\.sql\.gz$ ]] || fail "Not an updater dump (pre_*.sql.gz): $DUMP"
gzip -t "$DUMP" || fail "The dump is damaged: $DUMP"

# The image: by default the one web ran before the upgrade.
if [ "$DATABASE_ONLY" = 0 ]; then
  grep -q 'FLARE_IMAGE' "$PROJECT_DIR/$COMPOSE_FILE" \
    || fail "$COMPOSE_FILE does not take its image from FLARE_IMAGE (it builds from source). Use --database-only and rebuild the previous version yourself."
  if [ -z "$IMAGE" ]; then
    [ -f "$STATE_DIR/previous-image" ] || fail "No $STATE_DIR/previous-image; give the image with --image."
    IMAGE="$(head -n 1 "$STATE_DIR/previous-image")"
  fi
  [[ "$IMAGE" =~ ^[A-Za-z0-9][A-Za-z0-9._/:@-]*$ ]] || fail "Invalid image reference: $IMAGE"
fi

find_containers
if ! is_running "$DB_ID"; then
  log "Starting the db container..."
  docker start "$DB_ID" > /dev/null
  for _ in $(seq 1 30); do
    docker exec "$DB_ID" sh -c 'pg_isready -U "$POSTGRES_USER" -d postgres' > /dev/null 2>&1 && break
    sleep 2
  done
fi
CURRENT_IMAGE="$(docker inspect --format '{{.Config.Image}}' "$WEB_ID")"
if [ "$DATABASE_ONLY" = 0 ] && ! docker image inspect "$IMAGE" > /dev/null 2>&1; then
  log "Downloading the previous image $IMAGE..."
  docker pull "$IMAGE" || fail "The previous image is not available: $IMAGE"
fi

echo "Rolling back the last upgrade"
echo "  Database: back to $(basename "$DUMP") ($(date -r "$DUMP" '+%Y-%m-%d %H:%M' 2>/dev/null || echo 'date unknown'))"
if [ "$DATABASE_ONLY" = 0 ]; then
  echo "  Image:    $CURRENT_IMAGE"
  echo "        ->  $IMAGE"
else
  echo "  Image:    unchanged (--database-only)"
fi
if [ "$ASSUME_YES" = 0 ]; then
  echo
  echo "Everything entered in FLARE-ELN since this dump was taken will no longer be there."
  [ "$SAFETY_BACKUP" = 1 ] && echo "A backup of the current state is taken first, and the current database is kept."
  printf 'Type ROLLBACK to continue: '
  read -r answer
  [ "$answer" = ROLLBACK ] || fail "Cancelled; nothing was changed."
fi

if [ "$SAFETY_BACKUP" = 1 ]; then
  if is_running "$WEB_ID"; then
    log "Backing up the current state first..."
    "$SCRIPT_DIR/backup_flare.sh"
  else
    log "The web container is not running, so no safety backup is taken; the current database is still kept."
  fi
fi

TS="$(date +%Y%m%d_%H%M%S)"
LIVE_DB="$(docker exec "$DB_ID" sh -c 'printf "%s" "$POSTGRES_DB"')"
NEW_DB="${LIVE_DB}_rollback_$TS"
OLD_DB="${LIVE_DB}_failed_upgrade_$TS"
psql_admin() { docker exec "$DB_ID" sh -c "psql -U \"\$POSTGRES_USER\" -d postgres -v ON_ERROR_STOP=1 -qAt -c \"$1\""; }

SWAPPED=0
on_exit() {
  local result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then
    if [ "$SWAPPED" = 0 ]; then
      docker exec "$DB_ID" sh -c "dropdb -U \"\$POSTGRES_USER\" --if-exists $NEW_DB" > /dev/null 2>&1 || true
      echo "ERROR: rollback stopped before the database was replaced; nothing was changed." >&2
      docker start "$WEB_ID" > /dev/null 2>&1 && echo "The web container was restarted." >&2
    else
      echo "ERROR: rollback stopped after the database was replaced." >&2
      echo "The upgraded database is kept as $OLD_DB; see docs/backup-and-recovery.md." >&2
    fi
  fi
  exit "$result"
}
trap on_exit EXIT

log "Stopping the web container..."
docker stop "$WEB_ID" > /dev/null

log "Loading the pre-update dump into $NEW_DB..."
docker exec "$DB_ID" sh -c "createdb -U \"\$POSTGRES_USER\" $NEW_DB"
gunzip -c "$DUMP" | docker exec -i "$DB_ID" sh -c "psql -U \"\$POSTGRES_USER\" -d $NEW_DB -v ON_ERROR_STOP=1 -q" > /dev/null

log "Swapping it in (the upgraded database is kept as $OLD_DB)..."
psql_admin "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$LIVE_DB' AND pid <> pg_backend_pid();" > /dev/null
psql_admin "ALTER DATABASE \\\"$LIVE_DB\\\" RENAME TO \\\"$OLD_DB\\\";"
if ! psql_admin "ALTER DATABASE \\\"$NEW_DB\\\" RENAME TO \\\"$LIVE_DB\\\";"; then
  psql_admin "ALTER DATABASE \\\"$OLD_DB\\\" RENAME TO \\\"$LIVE_DB\\\";" || true
  fail "Could not swap in the restored database; the original was put back."
fi
SWAPPED=1

if [ "$DATABASE_ONLY" = 0 ]; then
  log "Setting FLARE_IMAGE back to the previous image (the current .env is kept as $(basename "$ENV_FILE").pre_rollback_$TS)..."
  cp "$ENV_FILE" "$ENV_FILE.pre_rollback_$TS"
  chmod 600 "$ENV_FILE.pre_rollback_$TS"
  ENV_TEMP="$(mktemp "$ENV_FILE.rollback.XXXXXX")"
  awk -v image="$IMAGE" '
    /^[[:space:]]*(export[[:space:]]+)?FLARE_IMAGE[[:space:]]*=/ { next }
    { print }
    END { print "FLARE_IMAGE=" image }
  ' "$ENV_FILE" > "$ENV_TEMP"
  chmod 600 "$ENV_TEMP"
  mv "$ENV_TEMP" "$ENV_FILE"
fi

log "Starting the web container..."
compose up -d --no-deps --no-build web
WEB_ID="$(compose ps -q web)"
docker exec "$WEB_ID" python manage.py check
trap - EXIT

mkdir -p "$STATE_DIR"
printf '%s rolled back from %s to %s using %s. Remove this file once a fixed release is published, so automatic updates resume.\n' \
  "$(date '+%Y-%m-%d %H:%M:%S')" "$CURRENT_IMAGE" "${IMAGE:-the same image}" "$(basename "$DUMP")" >> "$STATE_DIR/FAILED"

log "Rollback complete."
echo "Automatic updates are paused by $STATE_DIR/FAILED until you remove it."
echo "The upgraded database is kept as $OLD_DB. Once you no longer need it, remove it with:"
echo "  docker exec $(docker inspect --format '{{.Name}}' "$DB_ID" | sed 's#^/##') sh -c 'dropdb -U \"\$POSTGRES_USER\" $OLD_DB'"
