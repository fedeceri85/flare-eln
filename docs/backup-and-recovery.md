# Backup and recovery

This guide covers backing up FLARE-ELN, checking that backups restore, and recovering after data loss, a broken upgrade or a lost server. The scripts run on any Docker host. Synology steps are marked; other hosts use cron or a systemd timer instead of DSM Task Scheduler.

## What gets backed up

Each backup is one folder, `backups/flare_<YYYYmmdd_HHMMSS>/`:

| File | Contents |
| --- | --- |
| `db.dump` | The whole database (`pg_dump` custom format, compressed) |
| `media.tar.gz` | Uploaded recording images and documents |
| `env.backup` | The `.env` configuration: secret key, database password, AI keys. Keep backups private. |
| `manifest.json` | Time, app version and image, latest migrations, row count of every table, media totals, and a SHA-256 checksum for each file |

The bundle is written to a hidden `.partial` folder and renamed only when complete. Each file is read back before it is accepted.

> **Backups are not encrypted.** Bundles, including the secrets in `env.backup`, are stored as plain files, readable only by their owner (root on the NAS). Anyone who can read `BACKUP_DIR` can read all FLARE-ELN data. Keep the folder private. If copies leave the server, encrypt them in the copying tool, for example Hyper Backup's client-side encryption, and keep its password and recovery key where others in the lab can find them.

### Why Hyper Backup alone is not enough

Hyper Backup (or any file-level copy) copies the database's `postgres-data` folder while Postgres is running. That copy may not restore. The dumps in `backups/` are consistent. Hyper Backup should carry the `backups/` folder off the NAS; it is the off-site copy and its encryption, if enabled, covers the bundles.

## Scripts

All in `scripts/`. Copy them together, into one folder; they share `flare_backup_common.sh` and call each other from the folder they are in. Always run them from that folder (on Synology `automation/`), also when testing against another stack with `FLARE_BACKUP_CONFIG`.

| Script | Purpose |
| --- | --- |
| `backup_flare.sh` | Make a bundle. `--prune` also applies retention; `--prune-only` only applies retention. |
| `verify_flare_backup.sh` | Check a bundle: checksums, a full restore into a scratch database with row-count comparison, and a complete read of the media archive. `--quick` checks checksums only; `--latest` checks the newest bundle. Never touches live data. |
| `restore_flare.sh` | Replace the live database and media with a bundle (see [Restore](#restore-a-backup)). |
| `rollback_upgrade.sh` | Undo the last automatic upgrade: previous image plus the pre-update dump (see [Roll back](#roll-back-a-failed-upgrade)). |
| `scheduled_backup.sh` | For the scheduler: backup with retention, then full verify, logged to `backup.log`. |
| `flare_backup_common.sh` | Shared settings and helpers. Not run directly. |

The host needs only bash and Docker Compose (`docker compose` or the older `docker-compose`). The work runs inside the existing containers.

These scripts live outside the application image, so **releases do not update them**. When they change in the repository, copy the new versions to the server.

## Settings

Set these in the environment or in `backup.conf` next to the scripts. A different file can be named with `FLARE_BACKUP_CONFIG`. The defaults are the Synology layout.

| Setting | Default | Meaning |
| --- | --- | --- |
| `PROJECT_DIR` | `/volume1/docker/flare-eln/project` | Folder with the Compose file and `.env` |
| `COMPOSE_FILE` | `compose.synology.yml` | Compose filename in `PROJECT_DIR` |
| `ENV_FILE` | `$PROJECT_DIR/.env` | Configuration to back up |
| `BACKUP_DIR` | `/volume1/docker/flare-eln/backups` | Where bundles go |
| `STATE_DIR` | `/volume1/docker/flare-eln/automation` | `backup.log`, `BACKUP_FAILED` and `backup.lock`. Must be the updater's `STATE_DIR`, so the two see each other's locks (see [Backups and automatic updates](#backups-and-automatic-updates)). |
| `COMPOSE_PROJECT_NAME` | folder name | The Compose project name. On Synology this is the Container Manager project name, the same one the updater uses. |
| `MIN_FREE_MB` | `1024` | Free space required before backing up |
| `KEEP_RECENT_HOURS` | `48` | Every bundle younger than this is kept |
| `KEEP_DAILY` / `KEEP_WEEKLY` / `KEEP_MONTHLY` | `7` / `4` / `12` | Newest bundle kept for each of the last N days / ISO weeks / months |
| `KEEP_PRE_UPDATE` | `5` | Newest updater dumps (`pre_*.sql.gz`) kept |
| `UPDATE_WAIT_MINUTES` | `60` | How long a backup, restore or rollback waits for a running automatic update before giving up |

Retention only deletes `flare_*` bundles and `pre_*.sql.gz` updater dumps inside `BACKUP_DIR`. Other files, including older `labdb_*.sql.gz` manual dumps, are never touched. The newest bundle is never deleted.

Example `backup.conf`:

```bash
COMPOSE_PROJECT_NAME=flare-eln
```

## Backups and automatic updates

The hourly [automatic updater](automatic-synology-updates.md) stops the site and migrates the database, so it must never run at the same time as a backup, restore or rollback. They keep out of each other's way with two lock folders in `automation/`:

- `backup_flare.sh`, `scheduled_backup.sh`, `restore_flare.sh` and `rollback_upgrade.sh` hold `backup.lock` while they run. If the updater holds `update.lock`, they wait for it to finish, for up to `UPDATE_WAIT_MINUTES`, then give up with an error (a nightly run then writes `BACKUP_FAILED`).
- The updater skips its run while `backup.lock` is held and logs "skipping this run" in `update.log`. The next hourly run tries again.

Both sides need the current scripts: copy the new `auto_update_synology_release.sh` together with the backup scripts. A lock whose process has stopped (after a power cut, say) is ignored or taken over, so it never blocks later runs.

## Set up nightly backups (Synology)

1. Copy the six scripts to `/volume1/docker/flare-eln/automation/`, and replace `auto_update_synology_release.sh` there with the current version (see [Backups and automatic updates](#backups-and-automatic-updates)). Protect the scripts over SSH:
   ```bash
   cd /volume1/docker/flare-eln/automation
   sudo chown root:root backup_flare.sh verify_flare_backup.sh restore_flare.sh rollback_upgrade.sh scheduled_backup.sh flare_backup_common.sh
   sudo chmod 700 backup_flare.sh verify_flare_backup.sh restore_flare.sh rollback_upgrade.sh scheduled_backup.sh
   sudo chmod 600 flare_backup_common.sh
   ```
   Give the updater the same owner and `chmod 700` (see [automatic Synology updates](automatic-synology-updates.md)). Create `backup.conf` there with your `COMPOSE_PROJECT_NAME`, the same value as `COMPOSE_PROJECT_NAME` in the updater task's command, then run `sudo chmod 600 backup.conf`.
2. Run one backup and one full check by hand:
   ```bash
   sudo /volume1/docker/flare-eln/automation/backup_flare.sh
   sudo /volume1/docker/flare-eln/automation/verify_flare_backup.sh --latest
   ```
   The check should end with `PASS`. Make sure the new `backups/flare_<time>/` holds `db.dump`, `media.tar.gz`, `env.backup` and `manifest.json`, and that `media.tar.gz` is roughly the size of the `media/` folder.
3. Check that the updater skips while a backup runs. Fake a running backup with your SSH shell's process number:
   ```bash
   sudo mkdir /volume1/docker/flare-eln/automation/backup.lock
   echo $$ | sudo tee /volume1/docker/flare-eln/automation/backup.lock/pid
   ```
   Add ` --check-only` to the end of the updater task's command and click **Run**. The end of `automation/update.log` should say "skipping this run". Remove ` --check-only` again, then the fake lock (`sudo rm .../backup.lock/pid` and `sudo rmdir .../backup.lock`). A forgotten fake lock is harmless: once that SSH shell is closed it counts as stale.
4. Before the first scheduled run: retention keeps only the newest 5 `pre_*.sql.gz` updater dumps. Move any older ones you want to keep out of `backups/`.
5. In DSM, open **Control Panel → Task Scheduler**. If a task already runs the old database-only `backup_synology_db.sh`, edit that task and replace its whole command (including any `cd` and `>> backup-task.log` redirect) as below; otherwise choose **Create → Scheduled Task → User-defined script**:
   - **General:** name it *FLARE-ELN backup*; user **root**.
   - **Schedule:** daily, at a quiet time *before* the Hyper Backup task and away from the top of the hour (e.g. 01:30).
   - **Task Settings:** tick **Send run details by email**, enter your address in **Email**, and tick **Send run details only when the script terminates abnormally**. Mail is sent through **Control Panel → Notification → Email**, which must be set up; its **Send a test email** checks it. Command (no redirect needed: the script logs to `automation/backup.log` itself):
     ```bash
     bash /volume1/docker/flare-eln/automation/scheduled_backup.sh
     ```
   Run the task once by hand. `automation/backup.log` should end with `PASS` and "Scheduled backup finished", with no `automation/BACKUP_FAILED`.
6. Once a few nightly bundles have passed, delete the old `labdb_*.sql.gz` dumps and `backup-task.log` from `backups/` by hand. Retention never deletes them.
7. In **Hyper Backup**, check that the backup task includes `docker/flare-eln/backups` (and `automation` for the logs) and runs after the FLARE task. Enable client-side encryption if the destination is off site.

## Other hosts

The same scripts work on any Linux host or NAS with Docker. Set the paths in `backup.conf`, then schedule `scheduled_backup.sh`:

```cron
30 1 * * * /opt/flare-eln/scripts/scheduled_backup.sh > /dev/null 2>&1 || echo "FLARE backup failed" | mail -s "FLARE backup" admin@example.org
```

or with a systemd service plus a timer (`OnCalendar=*-*-* 01:30`). Copy `BACKUP_DIR` to another machine or cloud storage with your usual tool, e.g. `rsync`, `restic` or `rclone`.

## Checking that backups work

- **Every night:** `scheduled_backup.sh` restores the new bundle into a scratch database and compares every table's row count.
  - `PASS`: all good.
  - `WARN`: the bundle restores, but some counts differ slightly, usually because someone was working during the backup.
  - `FAIL`: the run fails, writes `automation/BACKUP_FAILED` and DSM emails you.
- **Now and then:** read `automation/backup.log` and check that `backups/` holds recent bundles.
- **Once a year (restore drill):** restore a bundle on a [test stack](#practise-on-a-test-stack-synology), a spare machine or a test install (see [Rebuild on a new server](#rebuild-on-a-new-server)) and open a few records and images. Taking the bundle from the off-site copy also checks that it can be retrieved.

## Practise on a test stack (Synology)

A second FLARE stack on the same NAS, fully separate from the live one, for trying a restore or a rollback, and for checking new versions of these scripts before relying on them.

> **The copied `.env` points at the live folders.** Until `LABDB_SYNOLOGY_ROOT` is changed, starting the test stack would open the live database files with a second Postgres, which can corrupt them, and a test restore would overwrite live data and media. Do not start it until the check below passes.

1. Create the test folders (Synology's Docker does not create missing mount folders) and copy the project:
   ```bash
   sudo mkdir -p /volume1/docker/flare-eln-test/{backups,automation,postgres-data,media,external-imports}
   sudo cp -a /volume1/docker/flare-eln/project /volume1/docker/flare-eln-test/project
   cd /volume1/docker/flare-eln-test/project
   sudo sed -i -e '/^LABDB_SYNOLOGY_ROOT=/d' -e '/^LABDB_WEB_PORT=/d' .env
   printf 'LABDB_SYNOLOGY_ROOT=/volume1/docker/flare-eln-test\nLABDB_WEB_PORT=8002\n' | sudo tee -a .env
   grep -E '^LABDB_(SYNOLOGY_ROOT|WEB_PORT)=' .env
   ```
   The `grep` must print exactly `LABDB_SYNOLOGY_ROOT=/volume1/docker/flare-eln-test` and `LABDB_WEB_PORT=8002`; if not, fix `.env` first. Any free port works. If the site is normally reached by a domain name only, also add the NAS name or address to `DJANGO_ALLOWED_HOSTS` in this `.env`, or the test site shows "Bad Request (400)".
2. Start it. On the NAS `compose.synology.yml` uses the published image, so nothing is built; the database starts empty.
   ```bash
   sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml up -d
   ```
3. Create `/volume1/docker/flare-eln-test/automation/backup.conf`:
   ```bash
   PROJECT_DIR=/volume1/docker/flare-eln-test/project
   BACKUP_DIR=/volume1/docker/flare-eln-test/backups
   STATE_DIR=/volume1/docker/flare-eln-test/automation
   COMPOSE_PROJECT_NAME=flare-test
   ```
   Run the scripts from the live `automation/` folder with `FLARE_BACKUP_CONFIG=/volume1/docker/flare-eln-test/automation/backup.conf` in front (shortened to `FLARE_BACKUP_CONFIG=...` below). The separate `STATE_DIR` keeps test locks and markers away from the live updater.
4. **Restore:** copy a live bundle into the test `backups/`, then run `sudo FLARE_BACKUP_CONFIG=... ./restore_flare.sh flare_<time>`. Open `http://<nas>:8002` and check records and attachments. **Never use `--with-env` here:** it would bring back the live `.env`, which points at the live folders.
5. **Rollback:** copy a live `backups/pre_*.sql.gz` into the test `backups/`, write its full path into the test `automation/latest-backup`, then run `sudo FLARE_BACKUP_CONFIG=... ./rollback_upgrade.sh --database-only`. The site should show that dump's data. The `FAILED` marker it writes is in the test `automation/` only.
6. **Waiting for an update** (optional): fake a running update with `sudo mkdir /volume1/docker/flare-eln-test/automation/update.lock` and `echo $$ | sudo tee /volume1/docker/flare-eln-test/automation/update.lock/pid`, then run `sudo FLARE_BACKUP_CONFIG=... UPDATE_WAIT_MINUTES=1 ./backup_flare.sh`. It waits a minute, then fails with "An automatic update was still running after 1 minutes". Remove the fake lock (`rm` its `pid`, `rmdir` the folder).
7. **Clean up:**
   ```bash
   cd /volume1/docker/flare-eln-test/project
   sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml down
   sudo rm -rf /volume1/docker/flare-eln-test
   ```

If the test stack was ever started before `.env` was fixed, run the clean-up at once and check that the live site still works.

## Restore a backup

Use this when data was lost or damaged on a working server.

```bash
sudo /volume1/docker/flare-eln/automation/restore_flare.sh flare_20261209_013000
```

It shows the bundle's date, version and counts, then asks you to type `RESTORE`. Then it:
1. checks the bundle's checksums;
2. backs up the current state, so you can undo;
3. stops the web container;
4. restores the database into a new database and swaps it in by renaming. **The previous database is kept** as `<name>_pre_restore_<time>`;
5. replaces the media folder with the bundle's;
6. applies migrations, starts web and runs Django's checks.

If something fails before the swap, the live data is untouched and web is restarted.

Options:
- **`--with-env`:** also restore `.env`. The current file is kept as `.env.pre_restore_<time>`.
- **`--no-safety-backup`:** skip step 2, for when the site cannot run.
- **`--yes`:** skip the confirmation.

Records and files added after the backup are no longer in FLARE-ELN, but they remain in the safety backup and the kept database.

**Switch back to the previous database:**

```bash
docker stop <web-container>
docker exec <db-container> sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "ALTER DATABASE <name> RENAME TO <name>_unwanted;" -c "ALTER DATABASE <name>_pre_restore_<time> RENAME TO <name>;"'
docker start <web-container>
```

Then restore the media from the safety backup if needed: `restore_flare.sh` on that bundle restores both.

**Remove the kept database** once you are happy, using the command the script prints. The kept database uses disk space until it is removed.

## Rebuild on a new server

Use this after losing the server, or for the yearly drill. You need a bundle, copied off site by Hyper Backup or retrieved from it.

1. Install Docker and copy the FLARE-ELN project folder: the Compose file, as in the first-time setup in [DOCKER-INSTRUCTIONS](../DOCKER-INSTRUCTIONS) or [automatic Synology updates](automatic-synology-updates.md).
2. Copy the bundle's `env.backup` to the project folder as `.env` and run `chmod 600 .env`. This keeps the original secret key and passwords.
3. Start FLARE-ELN once (`docker compose up -d`, or the Container Manager project). It starts with an empty database.
4. Copy the scripts, set `backup.conf`, and restore without a safety backup, since there is nothing to keep:
   ```bash
   sudo ./restore_flare.sh /path/to/flare_20261209_013000 --no-safety-backup
   ```
5. Log in and check records and images, then set up nightly backups again.

## Roll back a failed upgrade

Before every release the updater saves `backups/pre_<version>_<time>.sql.gz` (database only, plain SQL) and records the previous image in `automation/previous-image`. That image stays on the NAS until the next update; older FLARE images are removed after each successful update, so a rollback can only go back one release. If an upgrade leaves FLARE-ELN broken and you need the previous version back:

```bash
sudo /volume1/docker/flare-eln/automation/rollback_upgrade.sh
```

By default it uses the dump in `automation/latest-backup` and the image in `automation/previous-image`. It shows what it will do and asks you to type `ROLLBACK`, then:

1. makes a safety backup bundle of the current state (skip with `--no-safety-backup`);
2. stops web and loads the dump into a new database. If the dump is damaged or fails to load, it stops here and nothing is changed;
3. swaps the new database in. The upgraded database is kept as `<db>_failed_upgrade_<time>`, and the script prints the command to drop it later;
4. sets `FLARE_IMAGE` in `.env` back to the previous image (the old file is kept as `.env.pre_rollback_<time>`), starts web and runs `manage.py check`;
5. writes `automation/FAILED`, so automatic updates pause until you remove it (see [automatic Synology updates](automatic-synology-updates.md#updater-failures)). Remove it once a fixed release is published.

Options: `--dump <file>` and `--image <ref>` pick another dump or image; `--database-only` restores only the database and leaves the image alone; `--yes` skips the prompt.

Any data entered since the upgrade is lost from the live database; it stays in the kept `_failed_upgrade_` database and the safety backup.

Media is not changed by upgrades, so it needs no rollback. Never start an older image against a database that newer migrations have already changed; restore the matching dump first, as above.

## Troubleshooting

- **`BACKUP_FAILED` exists:** read the end of `automation/backup.log`. The next successful run removes the marker; backups are not blocked.
- **`Another backup, restore or rollback is running`:** one is still in progress; wait for it. A lock left by a run that stopped (e.g. a power cut) is taken over automatically. If the message persists and no backup is running, remove the `automation/backup.lock` folder.
- **`An automatic update was still running after N minutes`:** read the end of `automation/update.log`. Raise `UPDATE_WAIT_MINUTES` if updates are just slow.
- **`update.log` says "skipping this run":** a backup, restore or rollback was running; the updater tries again at its next run. Nothing to do.
- **`No db/web container found`:** set `COMPOSE_PROJECT_NAME` (Synology: the Container Manager project name) and check `PROJECT_DIR` and `COMPOSE_FILE`.
- **`Less than N MB free`:** free space, or lower the retention settings.
- **Verify says `WARN`:** the bundle restores, but some row counts changed while the backup ran. If it happens every night, move the task to a quieter time.
