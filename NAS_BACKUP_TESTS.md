# Testing the backup scripts on the NAS

To do before merging `feature/backup-recovery`. Full details are in `docs/backup-and-recovery.md`.

## 0. Before starting
- Check that Hyper Backup ran recently.
- Copy the six scripts to `/volume1/docker/flare-eln/automation/`, as described in the docs (Synology setup, step 1).
- Work at a quiet time.

## 1. Live system (safe: these only read live data)
```bash
cd /volume1/docker/flare-eln/automation
sudo ./backup_flare.sh                    # no --prune yet
sudo ./verify_flare_backup.sh --latest    # should print PASS
```
Check that `backups/flare_<time>/` contains `db.dump`, `media.tar.gz`, `env.backup` and `manifest.json`.

## 2. Test stack (restore and rollback; never run these on live first)
`LABDB_SYNOLOGY_ROOT` moves both the database folder and media, so a second stack is fully separate.

```bash
sudo mkdir -p /volume1/docker/flare-eln-test/{backups,automation}
sudo cp -a /volume1/docker/flare-eln/project /volume1/docker/flare-eln-test/project
# In flare-eln-test/project/.env set:
#   LABDB_SYNOLOGY_ROOT=/volume1/docker/flare-eln-test
#   LABDB_WEB_PORT=8001
cd /volume1/docker/flare-eln-test/project
sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml up -d
```

Create `/volume1/docker/flare-eln-test/automation/backup.conf`:
```bash
PROJECT_DIR=/volume1/docker/flare-eln-test/project
BACKUP_DIR=/volume1/docker/flare-eln-test/backups
STATE_DIR=/volume1/docker/flare-eln-test/automation
COMPOSE_PROJECT_NAME=flare-test
```
Run every test command with `FLARE_BACKUP_CONFIG=/volume1/docker/flare-eln-test/automation/backup.conf` in front.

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
Check that the site shows the data from that dump.

**Clean up:**
```bash
sudo docker-compose -p flare-test --env-file .env -f compose.synology.yml down
sudo rm -rf /volume1/docker/flare-eln-test
```

## 3. Turn on the schedule
- `--prune` keeps only the newest 5 `pre_*.sql.gz` dumps. Move any older ones you want to keep out of `backups/` first.
- Create the DSM Task Scheduler task (see the docs) and run it once by hand.
- Check `automation/backup.log`, and check that no `BACKUP_FAILED` marker was written.

## 4. Old image clean-up (at the next release)
The updater now removes old FLARE images after a successful update, keeping the current and previous ones.
1. Copy the new `scripts/auto_update_synology_release.sh` to `automation/` (same owner and `chmod 700` as before).
2. Before the release, list the images: `sudo docker image ls ghcr.io/fedeceri85/flare-eln`.
3. After the updater installs the release, check that `update.log` ends with "Old image clean-up done", and that the same list now shows only the new image and the one before it.

## 5. Done
Merge the branch and delete this file.
