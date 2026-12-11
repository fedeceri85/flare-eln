#!/usr/bin/env bash
# Check that a FLARE-ELN backup bundle is intact and restorable.
#
#   verify_flare_backup.sh <bundle>           full check
#   verify_flare_backup.sh --quick <bundle>   checksums and sizes only
#   verify_flare_backup.sh --latest           full check of the newest bundle
#
# <bundle> is a bundle folder or its name inside BACKUP_DIR. The full check:
#   1. compares every file's size and SHA-256 with manifest.json;
#   2. restores db.dump into a scratch database, compares each table's row
#      count with the manifest, then drops the scratch database;
#   3. reads the whole media archive and compares its file count with the manifest.
# The live database and media are never touched. Prints PASS, WARN (row counts
# differ slightly, e.g. records changed during the backup) or FAIL; exits 1 on FAIL.
# Settings: see flare_backup_common.sh.
set -euo pipefail
umask 077
. "$(cd "$(dirname "$0")" && pwd)/flare_backup_common.sh"

QUICK=0
case "${1:-}" in
  --quick) QUICK=1; shift ;;
  --latest)
    latest="$(cd "$BACKUP_DIR" 2>/dev/null && ls -1d flare_* 2>/dev/null | grep -E "$BUNDLE_NAME_RE" | sort | tail -n 1 || true)"
    [ -n "$latest" ] || fail "No backup bundles found in $BACKUP_DIR."
    set -- "$latest" ;;
esac
[ "$#" -eq 1 ] || fail "Usage: $0 [--quick] <bundle> | --latest"
BUNDLE="$(resolve_bundle "$1")"
find_containers
# The quick check works with the site stopped; the full check needs it running.
[ "$QUICK" = 1 ] || require_running

PROBLEMS=0
WARNINGS=0
problem() { echo "  FAIL: $*"; PROBLEMS=$((PROBLEMS + 1)); }
warning() { echo "  WARN: $*"; WARNINGS=$((WARNINGS + 1)); }

log "Verifying $BUNDLE"

# Manifest → "name bytes sha256" lines, plus the media file count.
MANIFEST_PY='import json, sys
manifest = json.load(sys.stdin)
if manifest.get("format") != "flare-backup":
    raise SystemExit("not a FLARE backup manifest")
for name, info in manifest["files"].items():
    print("file", name, info["bytes"], info["sha256"])
print("media", manifest.get("media", {}).get("files", -1))'
MANIFEST_LINES="$(pyrun -c "$MANIFEST_PY" < "$BUNDLE/manifest.json")" \
  || fail "manifest.json could not be read."

log "Checking file sizes and checksums..."
MEDIA_EXPECTED=-1
while read -r kind name size sha; do
  if [ "$kind" = media ]; then
    MEDIA_EXPECTED="$name"
    continue
  fi
  if [ ! -f "$BUNDLE/$name" ]; then
    problem "$name is missing"
    continue
  fi
  actual_size="$(wc -c < "$BUNDLE/$name" | tr -d ' ')"
  if [ "$actual_size" != "$size" ]; then
    problem "$name is $actual_size bytes, the manifest says $size"
    continue
  fi
  actual_sha="$(pyrun -c "$HASH_PY" < "$BUNDLE/$name")"
  [ "$actual_sha" = "$sha" ] || problem "$name checksum does not match the manifest"
done <<< "$MANIFEST_LINES"
[ "$PROBLEMS" -eq 0 ] && echo "  OK: all files match the manifest"

if [ "$QUICK" = 0 ] && [ "$PROBLEMS" -eq 0 ]; then
  SCRATCH_DB="flare_verify_$$"
  drop_scratch() {
    docker exec "$DB_ID" sh -c "dropdb -U \"\$POSTGRES_USER\" --if-exists $SCRATCH_DB" >/dev/null 2>&1 || true
  }
  trap drop_scratch EXIT

  log "Restoring the database into a scratch database ($SCRATCH_DB)..."
  docker exec "$DB_ID" sh -c "createdb -U \"\$POSTGRES_USER\" $SCRATCH_DB"
  if docker exec -i "$DB_ID" sh -c "pg_restore -U \"\$POSTGRES_USER\" -d $SCRATCH_DB --no-owner --exit-on-error" \
      < "$BUNDLE/db.dump" > /dev/null; then
    echo "  OK: the database dump restores"
    log "Comparing row counts with the manifest..."
    # Connects to the scratch database with the app's own credentials.
    COUNT_PY='import json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labdb.settings")
import django
django.setup()
import psycopg2
from psycopg2 import sql
from django.conf import settings
db = settings.DATABASES["default"]
expected = json.load(sys.stdin)["database"]["row_counts"]
conn = psycopg2.connect(host=db["HOST"], port=db["PORT"] or 5432, user=db["USER"], password=db["PASSWORD"], dbname=sys.argv[1])
conn.autocommit = True
with conn.cursor() as cursor:
    for table, count in sorted(expected.items()):
        try:
            cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table)))
            actual = cursor.fetchone()[0]
        except psycopg2.Error:
            print("FAIL", table, "is missing from the restored database")
            continue
        if actual == count:
            continue
        if count and not actual:
            print("FAIL", table, f"is empty after restoring, the manifest says {count} rows")
        else:
            print("WARN", table, f"has {actual} rows, the manifest says {count}")
conn.close()
print("DONE", len(expected))'
    while read -r level table message; do
      case "$level" in
        FAIL) problem "$table $message" ;;
        WARN) warning "$table $message" ;;
        DONE) echo "  Checked $table tables" ;;
      esac
    done < <(docker exec -i "$WEB_ID" python -c "$COUNT_PY" "$SCRATCH_DB" < "$BUNDLE/manifest.json" || echo "FAIL row-counts could not be checked")
  else
    problem "db.dump does not restore cleanly"
  fi
  drop_scratch
  trap - EXIT

  log "Reading the media archive..."
  TAR_PY='import sys, tarfile
files = 0
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|gz") as archive:
    for member in archive:
        if member.isfile():
            files += 1
print(files)'
  if MEDIA_FOUND="$(docker exec -i "$WEB_ID" python -c "$TAR_PY" < "$BUNDLE/media.tar.gz")"; then
    if [ "$MEDIA_EXPECTED" -ge 0 ] && [ "$MEDIA_FOUND" != "$MEDIA_EXPECTED" ]; then
      warning "the media archive holds $MEDIA_FOUND files, the manifest says $MEDIA_EXPECTED"
    else
      echo "  OK: the media archive reads completely ($MEDIA_FOUND files)"
    fi
  else
    problem "media.tar.gz is unreadable"
  fi
fi

if [ "$PROBLEMS" -gt 0 ]; then
  log "FAIL: $PROBLEMS problem(s) in $(basename "$BUNDLE")"
  exit 1
elif [ "$WARNINGS" -gt 0 ]; then
  log "WARN: $(basename "$BUNDLE") restores, with $WARNINGS difference(s) from the manifest"
else
  log "PASS: $(basename "$BUNDLE")"
fi
