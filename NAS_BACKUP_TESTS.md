# Testing the backup scripts on the NAS

To do before merging `feature/backup-recovery`. Full details are in `docs/backup-and-recovery.md`.

Today the NAS runs two tasks: the hourly updater (an older `auto_update_synology_release.sh`) and a nightly `backup_synology_db.sh` (database only). This checklist replaces both with the current scripts.

## 0. Before starting
- Check that Hyper Backup ran recently.
- Work at a quiet time, not just before the hour (when the updater runs).
- Copy these seven files from this branch to `/volume1/docker/flare-eln/automation/`, then set owners and permissions as in the docs (Synology setup, step 1):
  - the six backup scripts: `backup_flare.sh`, `verify_flare_backup.sh`, `restore_flare.sh`, `rollback_upgrade.sh`, `scheduled_backup.sh`, `flare_backup_common.sh`;
  - `auto_update_synology_release.sh`, replacing the old one (same owner, `chmod 700`). The new one skips its run while a backup holds the lock, and removes old FLARE images after an update.
- Create `automation/backup.conf` with your Container Manager project name (the same `COMPOSE_PROJECT_NAME` as in the updater task), then `sudo chmod 600 backup.conf`:
  ```bash
  COMPOSE_PROJECT_NAME=<your project name>
  ```

## 1. Live system (safe: these only read live data)
```bash
cd /volume1/docker/flare-eln/automation
sudo ./backup_flare.sh                    # no --prune yet
sudo ./verify_flare_backup.sh --latest    # should print PASS
```
Check that `backups/flare_<time>/` contains `db.dump`, `media.tar.gz`, `env.backup` and `manifest.json`, and that `media.tar.gz` is roughly the size of the `media/` folder.

**The updater skips while a backup runs.** Pretend a backup is running, using your SSH shell's process number:
```bash
sudo mkdir /volume1/docker/flare-eln/automation/backup.lock
echo $$ | sudo tee /volume1/docker/flare-eln/automation/backup.lock/pid
```
Open the updater task in DSM Task Scheduler, add ` --check-only` to the end of its command and click **Run**. The end of `automation/update.log` should say "A backup, restore or rollback is running ... skipping this run". Then remove ` --check-only` from the task again, and the fake lock:
```bash
sudo rm /volume1/docker/flare-eln/automation/backup.lock/pid
sudo rmdir /volume1/docker/flare-eln/automation/backup.lock
```
A forgotten lock does no harm: once that SSH shell is closed, the updater and the backups treat it as stale.

## 2. Test stack (restore, rollback and the update wait; never run these on live first)
`LABDB_SYNOLOGY_ROOT` moves the database, media and import folders, so a second stack is fully separate. On the NAS `compose.synology.yml` uses the published image, so nothing is built.

```bash
sudo mkdir -p /volume1/docker/flare-eln-test/{backups,automation}
sudo cp -a /volume1/docker/flare-eln/project /volume1/docker/flare-eln-test/project
# In flare-eln-test/project/.env set:
#   LABDB_SYNOLOGY_ROOT=/volume1/docker/flare-eln-test
#   LABDB_WEB_PORT=8001
# If the site is normally reached by a domain name, also add the NAS address
# (e.g. 192.168.1.20) to DJANGO_ALLOWED_HOSTS, or port 8001 shows "Bad Request (400)".
cd /volume1/docker/flare-eln-test/project
sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml up -d
```
The test stack starts with an empty database; the restore below fills it.

Create `/volume1/docker/flare-eln-test/automation/backup.conf`:
```bash
PROJECT_DIR=/volume1/docker/flare-eln-test/project
BACKUP_DIR=/volume1/docker/flare-eln-test/backups
STATE_DIR=/volume1/docker/flare-eln-test/automation
COMPOSE_PROJECT_NAME=flare-test
```
Run every test command from `/volume1/docker/flare-eln/automation` with `FLARE_BACKUP_CONFIG=/volume1/docker/flare-eln-test/automation/backup.conf` in front (shortened to `FLARE_BACKUP_CONFIG=...` below). Its separate `STATE_DIR` keeps the test locks away from the live updater.

**Restore:** copy the bundle from step 1 into the test `backups/` folder, then:
```bash
sudo FLARE_BACKUP_CONFIG=... ./restore_flare.sh flare_<time>
```
Open `http://<nas>:8001` and check that live data and attachments are there.
**Never use `--with-env` on the test stack:** it would bring back the live `.env`, which points at the live folders.

**Rollback:**
1. Copy one live `backups/pre_*.sql.gz` into the test `backups/`.
2. Write its full path into the test `automation/latest-backup`.
3. Run:
```bash
sudo FLARE_BACKUP_CONFIG=... ./rollback_upgrade.sh --database-only
```
Check that the site shows the data from that dump. The rollback writes `FAILED` in the *test* `automation/` folder only; the live updater is not affected.

**A backup waits for a running update.** Pretend an update is running on the test stack, using your SSH shell's process number:
```bash
sudo mkdir /volume1/docker/flare-eln-test/automation/update.lock
echo $$ | sudo tee /volume1/docker/flare-eln-test/automation/update.lock/pid
sudo FLARE_BACKUP_CONFIG=... UPDATE_WAIT_MINUTES=1 ./backup_flare.sh
```
It should print "An automatic update is running; waiting up to 1 minutes", then after a minute fail with "An automatic update was still running after 1 minutes". Then remove the fake lock and check that a backup goes through:
```bash
sudo rm /volume1/docker/flare-eln-test/automation/update.lock/pid
sudo rmdir /volume1/docker/flare-eln-test/automation/update.lock
sudo FLARE_BACKUP_CONFIG=... ./backup_flare.sh
```

**Clean up:**
```bash
cd /volume1/docker/flare-eln-test/project
sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml down
sudo rm -rf /volume1/docker/flare-eln-test
```

## 3. Turn on the schedule
- `--prune` keeps only the newest 5 `pre_*.sql.gz` dumps. Move any older ones you want to keep out of `backups/` first.
- In DSM Task Scheduler, **edit the existing task** that runs `backup_synology_db.sh` rather than creating a second one: change its command to `bash /volume1/docker/flare-eln/automation/scheduled_backup.sh` and its time to a quiet one before Hyper Backup (e.g. 01:30). Keep user **root** and the email-on-failure setting.
- Run it once by hand. Check `automation/backup.log` and that no `automation/BACKUP_FAILED` was written.
- After a few nights of good bundles, delete the old `labdb_*.sql.gz` dumps from `backups/`. Retention never deletes them.

## 4. Old image clean-up (at the next release)
The new updater (copied in step 0) removes old FLARE images after a successful update, keeping the current and previous ones.
1. Before the release, list the images: `sudo docker image ls ghcr.io/fedeceri85/flare-eln`.
2. After the updater installs the release, check that `update.log` ends with "Old image clean-up done", and that the same list now shows only the new image and the one before it.

## 5. Done
Merge the branch and delete this file.
