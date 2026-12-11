#!/usr/bin/env bash
# Restore FLARE-ELN from a backup bundle, replacing the live database and media.
#
#   restore_flare.sh <bundle> [--with-env] [--no-safety-backup] [--yes]
#
#   <bundle>             a bundle folder, or its name inside BACKUP_DIR
#   --with-env           also restore the .env configuration (the current one is
#                        kept as .env.pre_restore_<time>)
#   --no-safety-backup   skip the backup of the current state taken first; only
#                        when the site cannot run (e.g. rebuilding after a disaster)
#   --yes                do not ask for confirmation (for scripted restore drills)
#
# Steps:
#   1. check the bundle's checksums;
#   2. back up the current state (unless --no-safety-backup);
#   3. stop the web container;
#   4. restore the database into a new database, then swap it in by renaming. The
#      previous database is KEPT as <name>_pre_restore_<time>, so you can switch
#      back; drop it yourself once you are happy;
#   5. replace the media folder with the bundle's media;
#   6. optionally restore .env;
#   7. apply migrations (the bundle may come from an older version), start web
#      and run Django's checks.
# If anything fails before the swap, the live database is untouched and web is
# restarted. Settings: see flare_backup_common.sh.
set -euo pipefail
umask 077
. "$(cd "$(dirname "$0")" && pwd)/flare_backup_common.sh"
run_locked "$0" "$@"

WITH_ENV=0
SAFETY_BACKUP=1
ASSUME_YES=0
BUNDLE_ARG=""
for argument in "$@"; do
  case "$argument" in
    --with-env) WITH_ENV=1 ;;
    --no-safety-backup) SAFETY_BACKUP=0 ;;
    --yes) ASSUME_YES=1 ;;
    -*) fail "Unknown option: $argument" ;;
    *) [ -z "$BUNDLE_ARG" ] || fail "Give a single bundle."; BUNDLE_ARG="$argument" ;;
  esac
done
[ -n "$BUNDLE_ARG" ] || fail "Usage: $0 <bundle> [--with-env] [--no-safety-backup] [--yes]"
BUNDLE="$(resolve_bundle "$BUNDLE_ARG")"
find_containers
if ! is_running "$DB_ID"; then
  log "Starting the db container..."
  docker start "$DB_ID" > /dev/null
  for _ in $(seq 1 30); do
    docker exec "$DB_ID" sh -c 'pg_isready -U "$POSTGRES_USER" -d postgres' > /dev/null 2>&1 && break
    sleep 2
  done
fi

log "Checking the bundle..."
"$SCRIPT_DIR/verify_flare_backup.sh" --quick "$BUNDLE" > /dev/null \
  || fail "The bundle failed its checksum check; run verify_flare_backup.sh --quick $BUNDLE for details."
SUMMARY_PY='import json, sys
m = json.load(sys.stdin)
counts = m["database"]["row_counts"]
print("  Created:  " + m["created"])
print("  Version:  " + (m.get("image_version") or m.get("app_version") or "unknown"))
print("  Animals:  %s   Recordings: %s   Media files: %s" % (counts.get("lab_mouse", "?"), counts.get("lab_recording", "?"), m["media"]["files"]))'
echo "Restoring from $BUNDLE"
pyrun -c "$SUMMARY_PY" < "$BUNDLE/manifest.json"

if [ "$ASSUME_YES" = 0 ]; then
  echo
  echo "This REPLACES the live database and uploaded media with this backup."
  echo "Records and files added since the backup will no longer be in FLARE-ELN."
  if [ "$SAFETY_BACKUP" = 1 ]; then
    echo "A backup of the current state is taken first."
  else
    echo "WARNING: no safety backup will be taken; the current media will be deleted."
  fi
  [ "$WITH_ENV" = 1 ] && echo "The .env configuration is also replaced."
  printf 'Type RESTORE to continue: '
  read -r answer
  [ "$answer" = RESTORE ] || fail "Cancelled; nothing was changed."
fi

if [ "$SAFETY_BACKUP" = 1 ]; then
  is_running "$WEB_ID" || fail "The web container is not running, so no safety backup can be taken. Start it, or use --no-safety-backup."
  log "Backing up the current state first..."
  "$SCRIPT_DIR/backup_flare.sh"
fi

TS="$(date +%Y%m%d_%H%M%S)"
LIVE_DB="$(docker exec "$DB_ID" sh -c 'printf "%s" "$POSTGRES_DB"')"
NEW_DB="${LIVE_DB}_restore_$TS"
OLD_DB="${LIVE_DB}_pre_restore_$TS"
WEB_IMAGE_ID="$(docker inspect --format '{{.Image}}' "$WEB_ID")"
MEDIA_PATH="$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$WEB_ID" | sed -n 's/^FLARE_MEDIA_ROOT=//p' | tail -n 1)"
MEDIA_PATH="${MEDIA_PATH:-/media}"
psql_admin() { docker exec "$DB_ID" sh -c "psql -U \"\$POSTGRES_USER\" -d postgres -v ON_ERROR_STOP=1 -qAt -c \"$1\""; }

SWAPPED=0
on_exit() {
  local result=$?
  trap - EXIT
  if [ "$result" -ne 0 ]; then
    if [ "$SWAPPED" = 0 ]; then
      docker exec "$DB_ID" sh -c "dropdb -U \"\$POSTGRES_USER\" --if-exists $NEW_DB" > /dev/null 2>&1 || true
      echo "ERROR: restore stopped before the database was replaced; the live data is unchanged." >&2
      docker start "$WEB_ID" > /dev/null 2>&1 && echo "The web container was restarted." >&2
    else
      echo "ERROR: restore stopped after the database was replaced." >&2
      echo "The previous database is kept as $OLD_DB; see docs/backup-and-recovery.md to switch back." >&2
    fi
  fi
  exit "$result"
}
trap on_exit EXIT

log "Stopping the web container..."
docker stop "$WEB_ID" > /dev/null

log "Restoring the database into $NEW_DB..."
docker exec "$DB_ID" sh -c "createdb -U \"\$POSTGRES_USER\" $NEW_DB"
docker exec -i "$DB_ID" sh -c "pg_restore -U \"\$POSTGRES_USER\" -d $NEW_DB --no-owner --exit-on-error" \
  < "$BUNDLE/db.dump" > /dev/null

log "Swapping it in (the current database is kept as $OLD_DB)..."
psql_admin "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$LIVE_DB' AND pid <> pg_backend_pid();" > /dev/null
psql_admin "ALTER DATABASE \\\"$LIVE_DB\\\" RENAME TO \\\"$OLD_DB\\\";"
if ! psql_admin "ALTER DATABASE \\\"$NEW_DB\\\" RENAME TO \\\"$LIVE_DB\\\";"; then
  psql_admin "ALTER DATABASE \\\"$OLD_DB\\\" RENAME TO \\\"$LIVE_DB\\\";" || true
  fail "Could not swap in the restored database; the original was put back."
fi
SWAPPED=1

log "Replacing uploaded media in $MEDIA_PATH..."
docker run --rm -i --network none --volumes-from "$WEB_ID" -e MEDIA_PATH="$MEDIA_PATH" "$WEB_IMAGE_ID" \
  sh -c 'cd "$MEDIA_PATH" && find . -mindepth 1 -delete && tar -xzf -' < "$BUNDLE/media.tar.gz"

if [ "$WITH_ENV" = 1 ]; then
  log "Restoring the configuration (the current one is kept as $(basename "$ENV_FILE").pre_restore_$TS)..."
  cp "$ENV_FILE" "$ENV_FILE.pre_restore_$TS"
  cp "$BUNDLE/env.backup" "$ENV_FILE"
  chmod 600 "$ENV_FILE" "$ENV_FILE.pre_restore_$TS"
fi

log "Applying migrations..."
compose run --rm --no-deps -T web python manage.py migrate --noinput
log "Starting the web container..."
compose up -d --no-deps --no-build web
WEB_ID="$(compose ps -q web)"
docker exec "$WEB_ID" python manage.py check
trap - EXIT

log "Restore complete from $(basename "$BUNDLE")."
echo "The previous database is kept as $OLD_DB. Once you are happy with the restored data, remove it with:"
echo "  docker exec $(docker inspect --format '{{.Name}}' "$DB_ID" | sed 's#^/##') sh -c 'dropdb -U \"\$POSTGRES_USER\" $OLD_DB'"
