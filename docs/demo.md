# Demo site

A demo site runs FLARE-ELN with fictional data so people can look around without installing anything. It uses the normal release image with **demo mode** switched on.

## What demo mode does

Set `FLARE_DEMO_MODE=1` and FLARE-ELN:

- shows a banner on every page: *Public demo with fictional data. Changes are switched off.*;
- replaces the login form with a **Try the demo** button that signs visitors in as one Read-only account (`FLARE_DEMO_USERNAME`, default `ines` from the demo data). The button only works if that account is Read-only;
- refuses every change, whoever is signed in. Only signing in to the demo, signing out and downloading reports are allowed;
- closes Django admin, and signs out anyone who is not the demo account;
- switches the AI assistant off, whatever `FLARE_AI_ENABLED` says.

The demo passwords are published in `scripts/demo/seed_demo_data.py`, which is why demo mode does not rely on roles alone.

**Never switch demo mode on for an installation with real data.** The Try the demo button would show that data to anyone who can reach the site.

## The demo data

`scripts/demo/seed_demo_data.py` fills a database with a fictional hearing research lab: people, licences, protocols, animals, procedures, projects and recordings. It refuses to run unless the database name contains `demo`, and it can be run again: it clears its own records first.

Use the same FLARE-ELN version for the database and the site, so the migrations match.

## Option 1: an internal demo on the Synology NAS

A second Compose project next to the real one, reachable only inside your network. Besides showing FLARE to colleagues, it is a place to look at a new release with demo data before your lab uses it.

It shares nothing with the real installation except the image: it has its own database container, folders and port.

1. Create the folders and copy the project files:
   ```bash
   sudo mkdir -p /volume1/docker/flare-eln-demo
   sudo cp -a /volume1/docker/flare-eln/project /volume1/docker/flare-eln-demo/project
   ```
2. In `/volume1/docker/flare-eln-demo/project/.env`, change these settings (keep the rest):
   ```text
   LABDB_SYNOLOGY_ROOT=/volume1/docker/flare-eln-demo
   LABDB_WEB_PORT=8002
   LABDB_PROD_DB_NAME=flare_demo
   LABDB_PROD_DB_PASSWORD=<a new password>
   DJANGO_SECRET_KEY=<a new random value>
   FLARE_DEMO_MODE=1
   FLARE_AI_ENABLED=0
   ```
   `FLARE_IMAGE` must be a release that includes demo mode. Use a new database password and secret key, not the live ones.
3. Use a Compose file from the same release (`compose.synology.images.yml`), which passes `FLARE_DEMO_MODE` to the web container.
4. Start the database, create the tables and load the demo data:
   ```bash
   cd /volume1/docker/flare-eln-demo/project
   sudo docker-compose -p flare-demo --env-file .env -f compose.synology.yml up -d db
   sudo docker-compose -p flare-demo --env-file .env -f compose.synology.yml run --rm --no-deps web python manage.py migrate --noinput
   sudo docker-compose -p flare-demo --env-file .env -f compose.synology.yml run --rm --no-deps web python scripts/demo/seed_demo_data.py
   sudo docker-compose -p flare-demo --env-file .env -f compose.synology.yml up -d web
   ```
5. Open `http://<nas>:8002` from inside the network.

**Keep it internal.** Do not forward port 8002 on a router or expose it through a reverse proxy or tunnel: a public demo on the same machine as the real lab book would put that machine on the internet. Use Option 2 for a public demo.

The automatic updater only updates the live installation. To update the demo, set `FLARE_IMAGE` in the demo `.env` to the new release, run the `migrate` and `seed_demo_data.py` lines again, then `up -d web`.

To remove it: `sudo docker-compose -p flare-demo --env-file .env -f compose.synology.yml down`, then delete `/volume1/docker/flare-eln-demo`.

## Option 2: a public demo on free hosting

A free web host runs the image and a free PostgreSQL service holds the data. Below, [Render](https://render.com) and [Neon](https://neon.tech). Both have free plans and can be signed into with GitHub; check their current limits when you sign up, as free plans change. Menu names may differ slightly from this description.

On Render's free plan the site sleeps after about 15 minutes without visitors, so the first visit after a quiet spell takes 30–60 seconds. Say so where you link to the demo.

### 1. Database (Neon)

1. Create a project in a European region and a database called `flare_demo`.
2. Note the connection details: host, user and password.

### 2. Load the demo data (from your computer)

Run the release image locally with Docker, pointing at Neon, so the tables match the version the site will run. Replace `vX.Y.Z` with the release:

```bash
export DEMO_DB="-e DB_HOST=<neon host> -e DB_PORT=5432 -e DB_NAME=flare_demo -e DB_USER=<user> -e DB_PASSWORD=<password> -e PGSSLMODE=require -e DJANGO_SECRET_KEY=seed-only"
docker run --rm $DEMO_DB ghcr.io/fedeceri85/flare-eln:vX.Y.Z python manage.py migrate --noinput
docker run --rm $DEMO_DB ghcr.io/fedeceri85/flare-eln:vX.Y.Z python scripts/demo/seed_demo_data.py
```

`PGSSLMODE=require` makes the connection encrypted, which Neon requires.

### 3. Web site (Render)

1. **New → Web Service → Existing image**, image `ghcr.io/fedeceri85/flare-eln:vX.Y.Z`, the **Free** instance type.
2. **Docker command:**
   ```text
   gunicorn labdb.wsgi:application --bind 0.0.0.0:8000 --workers 2
   ```
3. **Environment variables:**

   | Variable | Value |
   | --- | --- |
   | `PORT` | `8000` |
   | `FLARE_DEMO_MODE` | `1` |
   | `DJANGO_DEBUG` | `0` |
   | `DJANGO_SECRET_KEY` | a long random value |
   | `DJANGO_ALLOWED_HOSTS` | `<name>.onrender.com` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<name>.onrender.com` |
   | `DB_HOST`, `DB_USER`, `DB_PASSWORD` | from Neon |
   | `DB_PORT` | `5432` |
   | `DB_NAME` | `flare_demo` |
   | `PGSSLMODE` | `require` |

4. Deploy, open `https://<name>.onrender.com` and click **Try the demo**.

### Updating

Run the two `docker run` lines from step 2 with the new release, then change the image tag in Render and deploy.

## Turning demo mode off

Remove `FLARE_DEMO_MODE` or set it to `0`. Since the demo database only holds fictional data, there is normally no reason to: delete the demo instead.
