# Contributing to FLARE-ELN

Thank you for your interest in FLARE-ELN. Bug reports, ideas, documentation fixes and code are all welcome, whether or not you write code.

## Ways to help

- **Report a bug** or **suggest a feature** using the [issue forms](https://github.com/fedeceri85/flare-eln/issues/new/choose).
- **Tell us how your lab works.** Labs differ in species, licences, checks and terminology. An issue that describes your workflow helps us make FLARE fit more labs.
- **Improve the documentation**, including the in-app guide that the AI assistant reads (`flare_ai/user_guide.md`).
- **Pick up an issue** labelled [`good first issue`](https://github.com/fedeceri85/flare-eln/labels/good%20first%20issue) or [`help wanted`](https://github.com/fedeceri85/flare-eln/labels/help%20wanted).

For anything larger than a small fix, please open an issue first so we can agree on the approach before you spend time on it.

**Never put real lab data in an issue, screenshot or pull request**: no real animal IDs, licence numbers, names or recordings. Use made-up examples or the demo data below.

## Setting up

You need Python 3.11, PostgreSQL and Node 18 or later (for the JavaScript tests).

```bash
git clone https://github.com/<your-account>/flare-eln.git
cd flare-eln
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root (settings read it automatically):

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

Open <http://localhost:8000>. If you prefer Docker, see *Quick start* in the [README](README.md).

### Demo data

To work with realistic records instead of an empty database, fill a separate database with the fictional demo data:

```bash
DB_NAME=flare_demo python manage.py migrate --noinput
DB_NAME=flare_demo python scripts/demo/seed_demo_data.py
DB_NAME=flare_demo python manage.py runserver
```

The script only runs on a database whose name contains "demo". Sign in as `maya` (a lab manager) or as the superuser `demo`; every demo account's password is `flare-demo-password`.

## Making a change

1. Fork the repository and create a branch from **`dev_branch`** (not `main`): `feature/<short-name>` or `fix/<short-name>`.
2. Make your change, with tests (see below).
3. If users will notice the change, add a line under `## Unreleased` at the top of [CHANGELOG.md](CHANGELOG.md), written for users, and update `flare_ai/user_guide.md`.
4. Run the checks below.
5. Open a pull request **into `dev_branch`**. Describe what changes for users and how you tested it.

`main` only holds releases. The maintainer releases `dev_branch` to `main`; see [docs/releasing.md](docs/releasing.md).

## Checks

GitHub Actions runs these on every pull request and every push to a branch other than `main`. Please run them before you open a pull request:

```bash
python manage.py test                                    # Django tests (needs a PostgreSQL user that can create databases)
python manage.py makemigrations --check --dry-run        # no missing migrations
node --test lab/tests/js/*.cjs flare_ai/tests/js/*.cjs   # JavaScript tests
ruff check .                                             # lint (pip install ruff)
```

To run one test module: `python manage.py test lab.tests.test_<name>`.

## Code conventions

- **Permissions** go through `lab/access.py`. Do not check groups or `is_staff` directly.
- **People** are shown through the helpers in `lab/user_display.py` (name tags, initials, full names).
- **Date inputs** use `html_date_input()` from `lab/forms/common.py`. A plain `DateInput` renders a format the browser's date picker shows as empty, and the date is lost on save.
- **Migrations** run automatically on production servers during updates. A data migration must be safe on existing data and should not need manual steps.
- **The `lab` app never imports `flare_ai`.** The AI assistant is optional and can be switched off.
- Ruff only checks for likely bugs, not style (see `ruff.toml`).

## Reporting a security problem

Please do not open a public issue for a security vulnerability. Use [private vulnerability reporting](https://github.com/fedeceri85/flare-eln/security/advisories/new) instead.

## Licence

FLARE-ELN is released under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). By contributing, you agree that your contribution is released under the same licence.
