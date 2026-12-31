#!/usr/bin/env bash
# Boots Echo Assistant the way umbrelOS would and checks that Home Assistant accepts
# the configuration, the dashboard's sensors work, and a backup can be restored.
# Doesn't check Gemini or YouTube Music: they need accounts.
# Needs Docker, yq (mikefarah), jq and passwordless sudo.
#
# Usage: scripts/smoke-test-echo-assistant.sh simaky-echo-assistant
set -euo pipefail

app="${1:?usage: $0 <app-dir>}"
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)

export APP_DATA_DIR="$work/$app"
export UMBREL_ROOT="$work/umbrel"
cp -r "$root/$app" "$APP_DATA_DIR"
backups="$UMBREL_ROOT/data/storage/downloads/echo-assistant-backups"

# umbrelOS names containers <app-id>_<service>_1.
compose_file="$APP_DATA_DIR/docker-compose.test.yml"
yq ".services |= with_entries(.value.container_name = \"${app}_\" + .key + \"_1\")" \
  "$APP_DATA_DIR/docker-compose.yml" > "$compose_file"
compose() { docker compose --project-name "$app" --file "$compose_file" "$@"; }

ha=http://127.0.0.1:8123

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

wait_for() {
  for _ in $(seq 1 90); do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  echo "Timed out: $*"
  return 1
}
api() { curl -fsS -H "Authorization: Bearer $token" -H 'Content-Type: application/json' "$@"; }
state() { api "$ha/api/states/$1" | jq -r .state; }
state_is() { [ "$(state "$1")" = "$2" ]; }
has_backup() { sudo find "$backups" -name 'echo-*.tar.gz' -newer "$1" | grep -q .; }

echo "Checking the voice commands, backup and restore scripts."
image=$(yq '.services.homeassistant.image' "$compose_file")
for test in test_echo_sentences test_echo_language test_echo_backup test_echo_fallback test_echo_usage; do
  docker run --rm --entrypoint python3 -v "$root:/repo:ro" "$image" "/repo/scripts/$test.py"
done

compose up --detach

echo "Checking Home Assistant accepts the configuration."
wait_for curl -fsS "$ha/manifest.json"
docker exec "${app}_homeassistant_1" python3 -m homeassistant --script check_config --config /config | tee "$work/check"
if grep -qiE 'failed config|incorrect config|error' "$work/check"; then exit 1; fi

echo "Checking the dashboard's sensors."
code=$(curl -fsS -H 'Content-Type: application/json' "$ha/api/onboarding/users" \
  --data "{\"client_id\":\"$ha/\",\"name\":\"Test\",\"username\":\"test\",\"password\":\"smoke-test-password\",\"language\":\"uk\"}" | jq -r .auth_code)
token=$(curl -fsS "$ha/auth/token" --data "grant_type=authorization_code&code=$code&client_id=$ha/" | jq -r .access_token)
for service in voice piper speech music_assistant youtube_tokens search; do wait_for state_is "binary_sensor.echo_$service" on; done
# Every echo_* entity the dashboard shows must exist
for entity in $(grep -ohE '(binary_sensor|sensor|media_player)\.echo_[a-z_]+' "$APP_DATA_DIR/hooks/assistant/homeassistant/dashboard.yaml" | sort -u); do
  echo "$entity: $(state "$entity")"
done
for number in memory load disk disk_free gemini_requests gemini_tokens ollama_requests; do state "sensor.echo_$number" | grep -qE '^[0-9]+$'; done
state_is sensor.echo_gemini_limit 0.0
# There is no graphics card and no Ollama here, until a file says there is
state_is sensor.echo_gpu unavailable
state_is sensor.echo_ollama_model unavailable
echo '{"name":"Test card","load":7,"temperature":46,"memory_percent":77}' | sudo tee "$APP_DATA_DIR/data/control/gpu.json" >/dev/null
wait_for state_is sensor.echo_gpu 7

echo "Checking the dashboard's language can be changed."
in_dashboard() { sudo grep -q "title: $1" "$APP_DATA_DIR/data/homeassistant/echo_dashboard.yaml"; }
in_dashboard Home
api "$ha/api/services/input_select/select_option" --data '{"entity_id":"input_select.echo_language","option":"Українська"}' >/dev/null
wait_for in_dashboard Дім
# There is no Echo here
state_is binary_sensor.echo_speaker unavailable
state_is sensor.echo_speaker unavailable

echo "Checking the themes load."
docker exec "${app}_homeassistant_1" grep -c "^Catppuccin Auto Latte Mocha:\|^Graphite Auto:" /config/echo/themes/catppuccin.yaml /config/echo/themes/graphite-auto.yaml
if compose logs --no-color homeassistant | grep -E 'ERROR.*(theme|echo_usage|template)'; then exit 1; fi

echo "Checking a voice command runs."
api "$ha/api/conversation/process" --data '{"text":"Скасуй усі таймери","language":"uk","agent_id":"conversation.home_assistant"}' \
  | jq -e '.response.speech.plain.speech == "Активних таймерів немає"'

echo "Checking the web search tool answers."
# The search engines may refuse GitHub's addresses, so "nothing found" is fine too
docker exec "${app}_homeassistant_1" curl -fsS 'http://searxng:8080/search?format=json&q=test' | jq -e '.results | type == "array"'
api "$ha/api/services/script/web_search?return_response" --data '{"query":"як зварити борщ"}' \
  | jq -e '.service_response | has("results") or has("error")'

echo "Checking the weather for another town."
# The free services may refuse GitHub's addresses, so an error answer is fine too
for kind in daily hourly; do
  api "$ha/api/services/script/weather_forecast?return_response" --data "{\"kind\":\"$kind\",\"place\":\"Біла Церква\"}" \
    | jq -e '.service_response | (.forecast | length > 6) or has("error")'
done

echo "Checking the switch to a spare agent."
flow() { api "$ha/api/config/config_entries/flow$1" --data "$2"; }
id=$(flow "" '{"handler":"entity_fallback"}' | jq -r .flow_id)
flow "/$id" '{"next_step_id":"conversation"}' >/dev/null
flow "/$id" '{"name":"Test chain","engines":["conversation.missing","conversation.home_assistant"],"timeout":30,"cooldown":300,"per_engine":false}' \
  | jq -e '.type == "create_entry"'
wait_for state_is conversation.test_chain unknown
api "$ha/api/conversation/process" --data '{"text":"Скасуй усі таймери","language":"uk","agent_id":"conversation.test_chain"}' \
  | jq -e '.response.speech.plain.speech == "Активних таймерів немає"'
api "$ha/api/services/template/reload" --data '{}' >/dev/null
wait_for state_is sensor.echo_answered_by "Home Assistant"
api "$ha/api/states/sensor.echo_answered_by" | jq -e '.attributes.models | length == 2 and .[0].error != ""'
echo "Checking the switch to local models only."
api "$ha/api/services/input_boolean/turn_on" --data '{"entity_id":"input_boolean.echo_local_only"}' >/dev/null
api "$ha/api/conversation/process" --data '{"text":"Скасуй усі таймери","language":"uk","agent_id":"conversation.test_chain"}' \
  | jq -e '.response.speech.plain.speech == "Активних таймерів немає"'

echo "Checking the backup button."
touch "$work/before"
api "$ha/api/services/script/backup_now" --data '{}' >/dev/null
wait_for has_backup "$work/before"

echo "Checking the backup restores the login and the language on a new installation."
compose down
sudo rm -rf "$APP_DATA_DIR/data/homeassistant" "$APP_DATA_DIR/data/music-assistant"
sudo sh -c "cp \"\$(ls $backups/echo-*.tar.gz | tail -n 1)\" $APP_DATA_DIR/data/restore/"
compose up --detach
wait_for curl -fsS "$ha/manifest.json"
wait_for api "$ha/api/config"
in_dashboard Дім

echo "$app passed."
