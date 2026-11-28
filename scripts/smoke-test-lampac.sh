#!/usr/bin/env bash
# Boots the Lampac app the way umbrelOS would (without app_proxy) and checks that
# setup writes the configs, TorrServer caches in RAM only, and Lampac serves the
# Lampa plugin. Needs Docker, yq (mikefarah) and passwordless sudo.
#
# Usage: scripts/smoke-test-lampac.sh simaky-lampac
set -euo pipefail

app="${1:?usage: $0 <app-dir>}"
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)

export APP_DATA_DIR="$work/$app"
export APP_PASSWORD="smoke-test-password-0123456789"
export DEVICE_DOMAIN_NAME="umbrel.local"

cp -r "$root/$app" "$APP_DATA_DIR"
# Setup and Jackett run as 1000:1000, like the umbrel user owns app data.
chmod -R a+rwX "$APP_DATA_DIR/data"

# umbrelOS injects app_proxy and names containers <app-id>_<service>_1.
compose_file="$APP_DATA_DIR/docker-compose.test.yml"
yq "del(.services.app_proxy) | .services |= with_entries(.value.container_name = \"${app}_\" + .key + \"_1\")
  | .services.web.ports = [\"127.0.0.1:19118:9118\"]" \
  "$APP_DATA_DIR/docker-compose.yml" > "$compose_file"
compose() { docker compose --project-name "$app" --file "$compose_file" "$@"; }

conf="$APP_DATA_DIR/data/lampac/init.conf"

cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    compose ps -a || true
    compose logs --no-color --tail 100 || true
    tail_log=$(compose logs --no-color --tail 15 2>&1 | sed -e "s/%/%25/g" | awk '{printf "%s%%0A", $0}')
    echo "::error title=$app smoke test failed::$tail_log"
  fi
  compose down --volumes --remove-orphans || true
  sudo rm -rf "$work"
  exit "$status"
}
trap cleanup EXIT

echo "::group::Start $app"
compose up --detach
echo "::endgroup::"

echo "Checking the setup container output."
docker wait "${app}_setup_1" | grep -qx 0
compose logs setup 2>&1 | grep -q 'Setup finished'

echo "Checking setup wrote the configs."
sudo grep -qx "$APP_PASSWORD" "$APP_DATA_DIR/data/lampac/passwd"
sudo grep -q '"torrs": \["http://umbrel.local:8090"\]' "$conf"
sudo grep -q '"jackett": "http://simaky-lampac_jackett_1:9117"' "$conf"
if sudo grep -q '__' "$conf"; then
  echo "init.conf still has placeholders:" >&2
  sudo grep '__' "$conf" >&2
  exit 1
fi
# Lampac and Jackett both parse these as JSON.
sudo cat "$conf" | python3 -m json.tool >/dev/null

echo "Checking TorrServer caches in RAM only."
sets=$(curl -fsS -H 'Content-Type: application/json' -d '{"action":"get"}' http://127.0.0.1:8090/settings)
echo "$sets" | python3 -c 'import json, sys; s = json.load(sys.stdin); assert s["UseDisk"] is False, s; assert s["CacheSize"] == 512 * 1024 * 1024, s'

echo "Checking Jackett answers on port 9117."
curl -fsS -o /dev/null http://127.0.0.1:9117/UI/Login

echo "Checking Lampac serves the Lampa plugin."
# The first start downloads the Lampa web app and compiles modules.
for _ in $(seq 1 90); do
  curl -fsS -o /dev/null http://127.0.0.1:19118/online.js 2>/dev/null && break
  sleep 2
done
# Save to a file: piping into head would fail with SIGPIPE under pipefail.
curl -fsS -o "$work/online.js" http://127.0.0.1:19118/online.js
[ -s "$work/online.js" ]
curl -fsS "http://127.0.0.1:19118/version?type=hash"
echo

echo "Checking a restart keeps the existing configuration."
before=$(sudo sha256sum "$conf")
compose up --detach --force-recreate
docker wait "${app}_setup_1" | grep -qx 0
[ "$(sudo sha256sum "$conf")" = "$before" ]

echo "$app passed."
