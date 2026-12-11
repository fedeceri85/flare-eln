#!/usr/bin/env bash
# Back up FLARE-ELN into one dated bundle: database, uploaded media and
# configuration, with a manifest of checksums and record counts.
#
#   backup_flare.sh              make a backup
#   backup_flare.sh --prune      make a backup, then apply the retention policy
#   backup_flare.sh --prune-only apply the retention policy without backing up
#
# Works on any Docker host: the host needs only bash and Docker Compose. The
# database dump runs in the db container, the media archive and checksums in
# the web container. Settings: see flare_backup_common.sh.
#
# Output: BACKUP_DIR/flare_<YYYYmmdd_HHMMSS>/ containing db.dump (pg_dump custom
# format), media.tar.gz, env.backup and manifest.json. The bundle is built in a
# hidden .partial folder and only renamed once complete, so a failed run never
# leaves something that looks like a finished backup.
#
# Retention keeps every bundle from the last KEEP_RECENT_HOURS hours, then the
# newest bundle of each of the last KEEP_DAILY days,
# KEEP_WEEKLY weeks and KEEP_MONTHLY months, and the newest KEEP_PRE_UPDATE
# pre-update dumps (pre_*.sql.gz) written by the updater. Other files in
# BACKUP_DIR are never touched.
set -euo pipefail
umask 077
. "$(cd "$(dirname "$0")" && pwd)/flare_backup_common.sh"

MODE=backup
case "${1:-}" in
  '') ;;
  --prune) MODE=backup+prune ;;
  --prune-only) MODE=prune ;;
  *) fail "Usage: $0 [--prune | --prune-only]" ;;
esac
run_locked "$0" "$@"

mkdir -p "$BACKUP_DIR"
BACKUP_DIR="$(cd "$BACKUP_DIR" && pwd)"
find_containers
require_running

make_backup() {
  local free_kb timestamp
  free_kb="$(df -Pk "$BACKUP_DIR" | awk 'NR > 1 { available = $4 } END { print available + 0 }')"
  (( free_kb >= MIN_FREE_MB * 1024 )) || fail "Less than $MIN_FREE_MB MB free in $BACKUP_DIR."

  timestamp="$(date +%Y%m%d_%H%M%S)"
  BUNDLE="$BACKUP_DIR/flare_$timestamp"
  PARTIAL="$BACKUP_DIR/.flare_$timestamp.partial"
  [ ! -e "$BUNDLE" ] && [ ! -e "$PARTIAL" ] || fail "A backup named flare_$timestamp already exists."
  trap 'result=$?; if [ "$result" -ne 0 ] && [ -d "$PARTIAL" ]; then rm -rf "$PARTIAL"; echo "ERROR: backup failed; the incomplete bundle was removed." >&2; fi' EXIT
  mkdir "$PARTIAL"

  log "Dumping the database..."
  docker exec "$DB_ID" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' \
    > "$PARTIAL/db.dump"
  # A truncated or corrupt dump fails to list.
  docker exec -i "$DB_ID" pg_restore --list < "$PARTIAL/db.dump" > /dev/null \
    || fail "The database dump could not be read back."

  log "Archiving uploaded media..."
  docker exec "$WEB_ID" sh -c 'cd "${FLARE_MEDIA_ROOT:-/media}" && tar -czf - .' > "$PARTIAL/media.tar.gz"
  docker exec -i "$WEB_ID" sh -c 'tar -tzf - > /dev/null' < "$PARTIAL/media.tar.gz" \
    || fail "The media archive could not be read back."

  log "Copying the configuration..."
  cp "$ENV_FILE" "$PARTIAL/env.backup"
  chmod 600 "$PARTIAL/env.backup"

  log "Writing the manifest..."
  local web_image image_version file_lines="" name size sha
  web_image="$(docker inspect --format '{{.Config.Image}}' "$WEB_ID")"
  image_version="$(docker inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$WEB_ID" 2>/dev/null || true)"
  for name in db.dump media.tar.gz env.backup; do
    size="$(wc -c < "$PARTIAL/$name" | tr -d ' ')"
    sha="$(docker exec -i "$WEB_ID" python -c "$HASH_PY" < "$PARTIAL/$name")"
    file_lines+="$name $size $sha"$'\n'
  done
  printf '%s' "$file_lines" \
    | docker exec -i "$WEB_ID" python -c "$MANIFEST_PY" "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$web_image" "$image_version" \
    > "$PARTIAL/manifest.json"

  mv "$PARTIAL" "$BUNDLE"
  trap - EXIT
  log "Backup complete: $BUNDLE"
  du -sh "$BUNDLE" 2>/dev/null | awk '{ print "Size: " $1 }'
}

MANIFEST_PY='import json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labdb.settings")
import django
django.setup()
from django.conf import settings
from django.db import connection

created, image, image_version = sys.argv[1:4]
files = {}
for line in sys.stdin.read().splitlines():
    if line.strip():
        name, size, sha = line.split()
        files[name] = {"bytes": int(size), "sha256": sha}

with connection.cursor() as cursor:
    tables = sorted(connection.introspection.table_names(cursor))
    counts = {}
    for table in tables:
        cursor.execute("SELECT count(*) FROM " + connection.ops.quote_name(table))
        counts[table] = cursor.fetchone()[0]
    migrations = {}
    if "django_migrations" in tables:
        cursor.execute("SELECT app, name FROM django_migrations ORDER BY app, id")
        for app, name in cursor.fetchall():
            migrations[app] = name

media_root = str(getattr(settings, "RECORDING_MEDIA_ROOT", "/media"))
media_files = media_bytes = 0
for folder, _, names in os.walk(media_root):
    for name in names:
        try:
            media_bytes += os.path.getsize(os.path.join(folder, name))
            media_files += 1
        except OSError:
            pass

print(json.dumps({
    "format": "flare-backup",
    "format_version": 1,
    "created": created,
    "app_version": getattr(settings, "FLARE_VERSION", "") or "",
    "image": image,
    "image_version": image_version,
    "database": {"engine": "postgresql", "latest_migrations": migrations, "row_counts": counts},
    "media": {"files": media_files, "bytes": media_bytes},
    "files": files,
    "note": "Row counts are taken just after the dump; small differences mean records changed during the backup.",
}, indent=2))'

# Decides which bundles and pre-update dumps to delete. Reads names on stdin,
# prints the names to delete. Runs in the web container so the host needs no
# date arithmetic beyond POSIX.
PRUNE_PY='import datetime, re, sys
now = datetime.datetime.strptime(sys.argv[1], "%Y%m%d%H%M%S")
recent_hours, daily, weekly, monthly, pre_update = (int(value) for value in sys.argv[2:7])
bundles, dumps = [], []
for name in sys.stdin.read().split():
    match = re.fullmatch(r"flare_(\d{8})_(\d{6})", name)
    if match:
        bundles.append((datetime.datetime.strptime(match[1] + match[2], "%Y%m%d%H%M%S"), name))
        continue
    match = re.fullmatch(r"pre_[A-Za-z0-9._-]+_(\d{8})_(\d{6})_\d+\.sql\.gz", name)
    if match:
        dumps.append((match[1] + match[2], name))
bundles.sort(reverse=True)
# Every bundle from the last few hours is kept, so a manual or pre-restore
# backup is not pruned the same night just because another one ran that day.
keep = {name for when, name in bundles if now - when <= datetime.timedelta(hours=recent_hours)}
for limit, period in ((daily, lambda d: d.date()), (weekly, lambda d: d.isocalendar()[:2]), (monthly, lambda d: (d.year, d.month))):
    seen = []
    for when, name in bundles:
        key = period(when)
        if key in seen:
            continue
        if len(seen) == limit:
            break
        seen.append(key)
        keep.add(name)
if bundles:
    keep.add(bundles[0][1])  # Never delete the newest bundle.
dumps.sort(reverse=True)
keep.update(name for _, name in dumps[:pre_update])
for _, name in bundles + dumps:
    if name not in keep:
        print(name)'

prune() {
  local names to_delete name
  names="$(cd "$BACKUP_DIR" && ls -1)"
  to_delete="$(printf '%s\n' "$names" \
    | docker exec -i "$WEB_ID" python -c "$PRUNE_PY" "$(date +%Y%m%d%H%M%S)" \
        "$KEEP_RECENT_HOURS" "$KEEP_DAILY" "$KEEP_WEEKLY" "$KEEP_MONTHLY" "$KEEP_PRE_UPDATE")"
  if [ -z "$to_delete" ]; then
    log "Retention: nothing to delete."
    return
  fi
  while IFS= read -r name; do
    # Only delete names this script recognises, directly inside BACKUP_DIR.
    if [[ "$name" =~ $BUNDLE_NAME_RE ]] && [ -d "$BACKUP_DIR/$name" ] && [ ! -L "$BACKUP_DIR/$name" ]; then
      rm -rf "${BACKUP_DIR:?}/$name"
    elif [[ "$name" =~ ^pre_[A-Za-z0-9._-]+\.sql\.gz$ ]] && [ -f "$BACKUP_DIR/$name" ] && [ ! -L "$BACKUP_DIR/$name" ]; then
      rm -f "${BACKUP_DIR:?}/$name"
    else
      log "Retention: skipped unexpected name $name"
      continue
    fi
    log "Retention: deleted $name"
  done <<< "$to_delete"
}

case "$MODE" in
  backup) make_backup ;;
  backup+prune) make_backup; prune ;;
  prune) prune ;;
esac
