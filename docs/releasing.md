# Versions and releases

Every stable release is installed automatically by NAS updaters that follow the latest release (see [automatic Synology updates](automatic-synology-updates.md)). The version number and the release notes tell administrators whether an upgrade needs anything from them.

## What the version number promises

| Bump | Example | Promise to administrators |
| --- | --- | --- |
| **Patch** `x.y.Z` | 0.11.1 → 0.11.2 | Bug fixes. No action needed. Migrations only if small and automatic. |
| **Minor** `x.Y.0` | 0.11 → 0.12 | New features. No action needed. May include larger migrations; the updater backs up the database first. Existing data, settings and links keep working. |
| **Major** `X.0.0` | 1.x → 2.0 | Something breaks or needs a manual step. Read the release notes before upgrading. |

These count as breaking, and need a major release from 1.0 onwards:

- a new required `.env` setting, or a removed or renamed one;
- a change to the compose file that administrators must copy;
- scripts that must be copied again to the NAS `automation/` folder;
- a migration that cannot run automatically or needs downtime;
- removed features, or changed export or backup formats;
- dropping support for a PostgreSQL version.

**Before 1.0:** a minor release may also contain breaking changes, provided the release notes list them under *Upgrade notes*. Patch releases never do.

## Release notes

Use these four headings in every GitHub release. Write "None." rather than leaving a section out, so "nothing to do" is never confused with "forgot to fill in".

```markdown
## What's new
- (the CHANGELOG.md entries for this version, written for users)

## Upgrade notes
None.

## Database migrations
None.

## Compatibility
PostgreSQL 16. Upgrading from any 0.11.x release is supported.
```

Examples of filled-in sections:

```markdown
## Upgrade notes
- New optional `.env` setting `FLARE_EXAMPLE` (default: off).
- Copy the new `scripts/backup_flare.sh` to `automation/` again.

## Database migrations
lab 0099–0100. 0100 is a data migration that rewrites genotype fields;
it cannot be undone without the pre-update backup.
```

To list the migrations added since the previous release:

```bash
git diff --name-only --diff-filter=A v0.11.1..HEAD -- '*/migrations/0*.py'
```

`CHANGELOG.md` stays the user-facing record. The other three sections are for whoever runs the server.

## Making a release

1. On `dev_branch`: check the CHANGELOG entries, and that the **Tests** workflow passed on the latest push.
2. Choose the version number from the table above.
3. Fast-forward `main` and tag it:
   ```bash
   git switch main
   git merge --ff-only dev_branch
   git tag vX.Y.Z
   git push origin main vX.Y.Z
   git switch dev_branch
   ```
4. On GitHub, open **Releases → Draft a new release** and choose the tag. Fill in the four sections above.
5. **Publish release.** This deploys it: the *Publish release image* workflow runs all the tests and the image smoke test on the tag, and only then builds and publishes the image. NAS updaters install it at their next run.

If the publish workflow fails, no image is published and NAS installations stay on the previous version. Fix the problem on `dev_branch` and release the next patch version. Do not reuse a tag.
