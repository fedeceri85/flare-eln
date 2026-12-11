# FLARE-ELN

[![Latest release](https://img.shields.io/github/v/release/fedeceri85/flare-eln)](https://github.com/fedeceri85/flare-eln/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/fedeceri85/flare-eln/tests.yml?branch=main&label=tests)](https://github.com/fedeceri85/flare-eln/actions/workflows/tests.yml)
[![Release image](https://img.shields.io/github/actions/workflow/status/fedeceri85/flare-eln/publish-image.yml?label=release%20image)](https://github.com/fedeceri85/flare-eln/actions/workflows/publish-image.yml)
[![Licence](https://img.shields.io/github/license/fedeceri85/flare-eln)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25093219.svg)](https://doi.org/10.5281/zenodo.25093219)

**FAIR Lab Animal Records & Experiments**: an electronic lab notebook (ELN)

FLARE-ELN is an electronic lab notebook for laboratory animal records, regulated procedure tracking and experimental recordings. It follows FAIR data-management principles (**F**indable, **A**ccessible, **I**nteroperable, **R**eusable) and supports the record-keeping that UK Home Office regulation of animal research requires.

It is a Django application built for small research groups. A typical deployment runs as a Docker stack on a local server or a Synology NAS, and lab members use it from their browsers. FLARE stores structured records in PostgreSQL and keeps references to where the raw experimental data lives.

![Procedures](docs/images/procedures.png)

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Roles and access](#roles-and-access)
- [Quick start (Docker, local)](#quick-start-docker-local)
- [Development without Docker](#development-without-docker)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Optional AI assistant](#optional-ai-assistant)
- [Running the tests](#running-the-tests)
- [Project layout](#project-layout)
- [Further documentation](#further-documentation)
- [Citing FLARE-ELN](#citing-flare-eln)
- [Acknowledgements](#acknowledgements)
- [License](#license)

## Features

**Animals and genetics**
- Animal records with IDs, local identifiers (tattoo, ear clip), sex, date of birth, status and notes.
- Litters and bulk creation or editing of many animals at once.
- Lines and crossings catalogue, structured genotypes, and parentage (mother/father) with family views.
- Archiving instead of deleting: archived animals leave normal workflows but keep their IDs, procedures, recordings and history, and can be restored.

**Regulated procedures**
- Procedures linked to Home Office licences and protocols, with severity, dates and the authenticated person who performed them.
- Bulk procedure entry, cancellation with history, and data for Home Office returns.
- Animal reports exported as PDF or Excel.

**Projects, experiments and recordings**
- Projects contain experiments, and experiments contain recordings. Each experiment type defines its own recording fields.
- Membership-based collaboration: project members can work on every experiment in the project, and each project has a transferable owner who manages its members.
- Recording attachments (images and PDFs) and data paths pointing to raw files.
- Spreadsheet import (CSV/XLSX) with column mapping, reusable templates, animal matching and a review step before anything is saved.
- A Services area for shared lab workflows. Everyone can view it; accounts with the Services permission add and edit its records.

**Accountability**
- An append-only audit history recording who changed what, when, from where, and the previous and new values.
- Visible history for each animal and recording.
- Sign-in events and access changes are logged.

**Sharing**
- Short share codes and links that open a selection of animals for a colleague.

## Screenshots

| | |
| --- | --- |
| ![Home](docs/images/home.png) | ![Projects](docs/images/projects.png) |

![AI assistant](docs/images/ai-assistant.png)

## Roles and access

Every account has exactly one workspace role:

| Role | In short |
| --- | --- |
| **Administrator** | Everything, including all user management, AI provider settings and workspace-wide settings. |
| **Lab manager** | Can edit any record regardless of membership, and manages lines and crossings, genotype categories, maintenance and memberships. Can create and edit Researcher and Read-only accounts. Always has the AI assistant. |
| **Researcher** | Creates projects and works on the projects and experiments they belong to. Shared animal and procedure records are editable by every researcher. |
| **Read-only** | Can view, export and share, but not change anything. |

Three optional permissions can be granted to any account: **AI Assistant**, **Lines & Crossings manager** and **Services**. Lab managers and administrators have all three automatically, and Services is on by default for new accounts. Django superusers are a technical override and are managed only in Django admin.

The full model is described in [docs/roles-and-permissions.md](docs/roles-and-permissions.md).

## Quick start (Docker, local)

This is the fastest way to try FLARE on a laptop. You need Docker with Compose.

```bash
cp .env.example .env
# edit .env and set LABDB_STACK_DB_PASSWORD
docker compose -f compose.local-stack.yml up -d db
docker compose -f compose.local-stack.yml run --rm web python manage.py migrate --noinput
docker compose -f compose.local-stack.yml run --rm web python manage.py createsuperuser
docker compose -f compose.local-stack.yml up web
```

Then open <http://localhost:8000> and sign in with the superuser you created. Go to **Settings → User access** to create accounts for the rest of the lab.

To throw away all local test data, run `docker compose -f compose.local-stack.yml down -v`.

## Development without Docker

You need Python 3.11 and PostgreSQL.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a database and a `.env` file in the project root. Settings read it automatically:

```text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=flare_dev
DB_USER=postgres
DB_PASSWORD=change-me
DJANGO_DEBUG=1
```

Then:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Configuration

Settings come from environment variables, or from `.env` in the project root.

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL connection. The Compose files set these from their own `LABDB_*` variables. |
| `DJANGO_SECRET_KEY` | Required in production. |
| `DJANGO_DEBUG` | `1` for development only. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names and IPs the site is served on. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Exact `https://` origins when HTTPS terminates at a reverse proxy. |
| `FLARE_MEDIA_ROOT` | Where uploaded images and PDFs are stored. |
| `FLARE_AI_ENABLED` | `1` turns on the optional AI assistant (default `0`). |
| `FLARE_AI_GROUP_NAME` | Name of the default group that grants AI access (default `FLARE AI users`). |

See [.env.example](.env.example) and [.env.synology.example](.env.synology.example) for complete templates.

## Deployment

Three Docker Compose targets are included:

- [`compose.local-stack.yml`](compose.local-stack.yml) for laptop or local testing.
- [`compose.synology.yml`](compose.synology.yml) for Synology deployment with an image built from source on the NAS.
- [`compose.synology.images.yml`](compose.synology.images.yml) for Synology deployment using prebuilt release images from GitHub Container Registry.

[DOCKER-INSTRUCTIONS](DOCKER-INSTRUCTIONS) covers a first Synology deployment step by step, plus manual updates (`scripts/update_synology_web.sh`).

[Backup and recovery](docs/backup-and-recovery.md) covers nightly backups of the database, uploaded media and configuration, with a nightly restore check and retention (`scripts/scheduled_backup.sh`). It also covers restoring a backup, rebuilding on a new server and rolling back a failed upgrade. The scripts work on any Docker host, not only Synology.

**Every deployment of a new version must run database migrations** (`python manage.py migrate`). The automatic updater below does this for you.

### Automatic Synology updates with prebuilt images

Follow the [step-by-step setup guide](docs/automatic-synology-updates.md) to configure image publishing and automatic NAS updates.

Publishing a stable GitHub Release in the public repository triggers GitHub Actions to build Intel/AMD64 and ARM64 images, tagged with the release version:

```text
ghcr.io/fedeceri85/flare-eln:YOUR_RELEASE_TAG
```

The image-based Compose file reads the image reference from `FLARE_IMAGE` in the NAS `.env`. Keep production passwords and other deployment settings in that local file. Make the container package public once so the NAS can download images without a GitHub login.

The header displays the release tag baked into each published image. It updates automatically with the image; local development builds display `dev`.

The scheduled updater checks for the latest stable release, downloads its image, checks it, briefly stops the website, backs up PostgreSQL, runs migrations, and restarts the application. After successful HTTP and database checks, it saves the exact image digest for subsequent restarts. The NAS does not need to pull Git or build the application.

For an existing deployment, follow the guide to install the image-based configuration under the existing Compose filename and retain the existing project name, database mount, and settings. After conversion, use the scheduled updater instead of the manual build-from-source update script.

## Optional AI assistant

FLARE includes an optional assistant (`flare_ai`) that answers questions about lab records, helps draft forms (it never saves records on its own) and can read attached spreadsheets, images and PDFs, for example to transcribe handwritten notes. It works with any OpenAI-compatible endpoint, including a locally hosted model.

1. Set `FLARE_AI_ENABLED=1` and restart the app.
2. As an administrator, open **Settings → AI Assistant** and enter the provider's base URL, API key and model.
3. Give access to other users: lab managers and administrators have it automatically. For researchers and read-only users, tick **AI Assistant user** under **Permissions** in **Settings → User access**.

Details are in [flare_ai/README.md](flare_ai/README.md).

## Running the tests

```bash
python manage.py test               # Django tests (needs a PostgreSQL user that can create test databases)
node --test lab/tests/js/*.cjs      # JavaScript tests (Node 18 or later)
```

## Project layout

```text
labdb/       Django project: settings, URLs, WSGI
lab/         Main application: models, views, forms, templates, static files, tests
flare_ai/    Optional AI assistant app (the lab app never imports it)
docs/        Design notes and deployment guides
scripts/     Backup, restore and Synology update scripts
compose.*.yml, Dockerfile
```

## Further documentation

- [Roles and permissions](docs/roles-and-permissions.md)
- [Automatic Synology updates](docs/automatic-synology-updates.md)
- [Versions and releases](docs/releasing.md): what version numbers promise, release notes, release steps
- [Demo site](docs/demo.md): running a demo with fictional data, internally or on free hosting
- [Docker instructions](DOCKER-INSTRUCTIONS)
- [AI assistant](flare_ai/README.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md): setting up, checks and how to propose changes

## Citing FLARE-ELN

If you use FLARE-ELN in your research, please cite it. Every release is archived on Zenodo; this DOI always points to the latest one:

> Ceriani, F. *FLARE-ELN: FAIR Lab Animal Records & Experiments*. Zenodo. https://doi.org/10.5281/zenodo.25093219

To cite the exact version you used, open the DOI link and pick that version's own DOI from the **Versions** list. [CITATION.cff](CITATION.cff) has the full metadata, and GitHub's **Cite this repository** button (in the sidebar) gives it as APA or BibTeX.

## Acknowledgements

Thanks to Catherine Gennery, Elli Hartig, Matt Hool, Sarah Hool, Niovi Vulgari and Katherine Wood for testing FLARE-ELN early on, using it and giving feedback.

## License

FLARE-ELN is released under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). See [LICENSE](LICENSE).
