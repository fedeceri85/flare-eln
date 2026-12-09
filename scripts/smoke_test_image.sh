#!/usr/bin/env bash
# Installation smoke test: start a FLARE image the way a NAS runs it and check
# that it answers.
#
#   scripts/smoke_test_image.sh <image>      e.g. ghcr.io/fedeceri85/flare-eln:v1.2.0
#
# Uses compose.synology.images.yml (the production compose file) with
# PostgreSQL, gunicorn and DEBUG off, in a throwaway folder and Compose project.
# Applies the migrations as the updater does, starts web, then checks:
#   - the login page returns 200 and is FLARE's,
#   - a stylesheet it links to is served (collectstatic and WhiteNoise work),
#   - a page that needs login redirects to the login page.
# Always removes the containers, volumes and folder afterwards.
set -euo pipefail

IMAGE="${1:?Usage: $0 <image>}"
PORT="${SMOKE_PORT:-18080}"
PROJECT="flare-smoke-$$"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE_FILE="$REPO_DIR/compose.synology.images.yml"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/flare-smoke.XXXXXX")"
BASE="http://127.0.0.1:$PORT"

if docker compose version >/dev/null 2>&1; then
    COMPOSE=(docker compose)
else
    COMPOSE=(docker-compose)
fi
compose() { "${COMPOSE[@]}" -p "$PROJECT" --env-file "$WORK/.env" -f "$COMPOSE_FILE" "$@"; }

cat > "$WORK/.env" <<EOF
FLARE_IMAGE=$IMAGE
LABDB_SYNOLOGY_ROOT=$WORK
LABDB_WEB_PORT=$PORT
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=smoke-test-only-$$-not-secret
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
LABDB_PROD_DB_NAME=flare_smoke
LABDB_PROD_DB_USER=flare_smoke
LABDB_PROD_DB_PASSWORD=smoke-test-only
GUNICORN_WORKERS=2
EOF
mkdir -p "$WORK/media" "$WORK/external-imports"

failed=1
cleanup() {
    if [ "$failed" = 1 ]; then
        echo "--- web logs ---"
        compose logs --no-color --tail 80 web 2>/dev/null || true
    fi
    compose down -v --remove-orphans >/dev/null 2>&1 || true
    # PostgreSQL's files belong to the container's user; remove them from a container.
    docker run --rm -v "$WORK:/work" postgres:16 rm -rf /work/postgres-data >/dev/null 2>&1 || true
    rm -rf "$WORK"
}
trap cleanup EXIT

fail() { echo "SMOKE TEST FAILED: $*" >&2; exit 1; }

echo "Image: $IMAGE"
echo "Starting the database..."
compose up -d db
for _ in $(seq 1 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q db)")" = healthy ] && break
    sleep 1
done

echo "Applying migrations..."
compose run --rm --no-deps -T web python manage.py migrate --noinput --verbosity 0

echo "Starting web..."
compose up -d --no-deps web

status=""
for _ in $(seq 1 60); do
    status="$(curl -s -o /dev/null -w '%{http_code}' "$BASE/login/" || true)"
    [ "$status" = 200 ] && break
    sleep 1
done
[ "$status" = 200 ] || fail "login page returned '${status:-no answer}' after 60 s"

login_html="$(curl -sf "$BASE/login/")"
grep -q "FLARE" <<<"$login_html" || fail "login page does not mention FLARE"
echo "ok  login page answers"

css="$(grep -oE 'href="/static/[^"?]+\.css[^"]*"' <<<"$login_html" | head -n 1 | cut -d'"' -f2 || true)"
[ -n "$css" ] || fail "login page links no stylesheet"
css_status="$(curl -s -o /dev/null -w '%{http_code}' "$BASE$css")"
[ "$css_status" = 200 ] || fail "stylesheet $css returned $css_status"
echo "ok  static files are served ($css)"

home_redirect="$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "$BASE/")"
case "$home_redirect" in
    30[0-9]\ *"/login/"*) echo "ok  pages need login" ;;
    *) fail "home page without login gave '$home_redirect', expected a redirect to /login/" ;;
esac

failed=0
echo "SMOKE TEST PASSED"
