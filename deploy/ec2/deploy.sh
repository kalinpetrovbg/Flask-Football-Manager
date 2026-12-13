#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

root=/opt/pythonmanager
state="$root/.deploy"
releases="$state/releases"
mkdir -p "$releases"
exec 9>"$state/lock"
flock -n 9 || exit 0

# Only fetch the branch advanced by successful main CI. Never deploy arbitrary PRs.
if ! git -C "$root" ls-remote --exit-code origin refs/heads/deploy/staging >/dev/null; then
    echo "No published staging revision available (or GitHub is unreachable)."
    exit 0
fi
git -C "$root" fetch --no-tags origin refs/heads/deploy/staging
sha=$(git -C "$root" rev-parse FETCH_HEAD)
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
release="$releases/$sha"
previous=$(readlink -f "$state/current" 2>/dev/null || true)
if [[ "$previous" == "$release" ]]; then
    systemctl --user enable pythonmanager.service >/dev/null
    systemctl --user is-active --quiet pythonmanager.service || systemctl --user start pythonmanager.service
    exit 0
fi
if [[ -f "$state/failed" && "$(cat "$state/failed")" == "$sha" ]]; then
    echo "Revision $sha previously failed its health check; waiting for a new revision."
    exit 0
fi

test -f "$root/.env"
# Prepare a separate release without touching the currently running application.
rm -rf -- "$release"
mkdir "$release"
git -C "$root" archive "$sha" | tar -xf - -C "$release"
ln -s "$root/.env" "$release/.env"
python3.13 -m venv "$release/.venv"
"$release/.venv/bin/python" -m pip install --no-cache-dir -r "$release/requirements.txt"
(
    cd "$release"
    "$release/.venv/bin/python" - <<'PY'
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

env = dotenv_values(".env")
assert len(env.get("SECRET_KEY") or "") >= 32, "Configure a strong SECRET_KEY"
url = make_url(env.get("SQLALCHEMY_DATABASE_URI") or "")
assert url.drivername == "postgresql+psycopg", "PostgreSQL + psycopg is required"
assert url.host == "127.0.0.1" and url.database == "pythonmanager", "Unexpected database target"
assert url.username == "pythonmanager_app", "Unexpected database user"
PY
    if [[ ! -f "$state/database-initialized" ]]; then
        AUTO_INIT_DB=0 "$release/.venv/bin/python" -m flask --app wsgi init-db
        touch "$state/database-initialized"
    fi
)

switch_release() {
    ln -sfn "$1" "$state/current.next"
    mv -Tf "$state/current.next" "$state/current"
}
healthy() {
    for attempt in $(seq 1 20); do
        if systemctl --user is-active --quiet pythonmanager.service &&
           curl -fsS --max-time 2 http://127.0.0.1:8001/healthz >/dev/null &&
           curl -fsS --max-time 2 http://127.0.0.1:8001/ >/dev/null; then
            return 0
        fi
        sleep 1
    done
    return 1
}

switch_release "$release"
if systemctl --user restart pythonmanager.service && healthy; then
    systemctl --user enable pythonmanager.service
    rm -f "$state/failed"
    echo "Deployed $sha successfully."
    # Keep only the current and previous release.
    for old in "$releases"/*; do
        [[ -d "$old" && "$old" != "$release" && "$old" != "$previous" ]] || continue
        rm -rf -- "$old"
    done
else
    printf '%s\n' "$sha" > "$state/failed"
    echo "Deployment failed. Restoring previous code release." >&2
    if [[ -n "$previous" && -d "$previous" ]]; then
        switch_release "$previous"
        systemctl --user restart pythonmanager.service
        healthy || echo "Rollback health check also failed." >&2
    else
        systemctl --user stop pythonmanager.service || true
        rm -f "$state/current"
    fi
    exit 1
fi
