#!/usr/bin/env bash
# Nightly FLARE-ELN backup for a scheduler (DSM Task Scheduler, cron, systemd timer).
#
#   1. makes a backup bundle and applies the retention policy (backup_flare.sh --prune);
#   2. fully verifies the new bundle (verify_flare_backup.sh --latest);
#   3. appends everything to STATE_DIR/backup.log.
#
# On failure it writes STATE_DIR/BACKUP_FAILED (with the time and reason) and exits
# non-zero, so the scheduler can email you. The next successful run removes the
# marker; unlike the updater, a failed backup does not block later backups.
# Settings: see flare_backup_common.sh.
set -euo pipefail
umask 077
. "$(cd "$(dirname "$0")" && pwd)/flare_backup_common.sh"

mkdir -p "$STATE_DIR"
LOG_FILE="$STATE_DIR/backup.log"
MARKER="$STATE_DIR/BACKUP_FAILED"

if [ "${FLARE_BACKUP_LOGGING:-0}" != 1 ]; then
  set +e
  FLARE_BACKUP_LOGGING=1 bash "$0" "$@" 2>&1 | tee -a "$LOG_FILE"
  result="${PIPESTATUS[0]}"
  exit "$result"
fi

LOCK="$STATE_DIR/backup.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "ERROR: $LOCK exists; another backup may be running. Remove it only if no backup is running." >&2
  exit 1
fi
STAGE="starting"
finish() {
  local result=$?
  trap - EXIT
  rmdir "$LOCK" 2>/dev/null || true
  if [ "$result" -ne 0 ]; then
    printf '%s backup failed while %s; see %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$STAGE" "$LOG_FILE" > "$MARKER"
    log "FAILED while $STAGE. Marker written: $MARKER"
  else
    rm -f "$MARKER"
  fi
  exit "$result"
}
trap finish EXIT

log "=== Scheduled backup ==="
STAGE="making the backup"
"$SCRIPT_DIR/backup_flare.sh" --prune
STAGE="verifying the backup"
"$SCRIPT_DIR/verify_flare_backup.sh" --latest
log "=== Scheduled backup finished ==="
