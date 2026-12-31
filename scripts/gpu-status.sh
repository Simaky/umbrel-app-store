#!/usr/bin/env bash
# Writes the state of an NVIDIA card for the dashboard of Echo Assistant, every 30 seconds.
# Runs on the Umbrel itself, not in the app. Only the first card is shown.
control="${1:-/home/umbrel/umbrel/app-data/simaky-echo-assistant/data/control}"
fields=name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw
nvidia-smi --id=0 --query-gpu="$fields" --format=csv,noheader,nounits --loop=30 |
  while IFS=, read -r name load temperature used total power; do
    [ -d "$control" ] || continue
    # Some cards can't tell everything: then the value is [N/A]
    number() { case "${1// /}" in *[!0-9.]* | '') echo null ;; *) echo "${1// /}" ;; esac; }
    used=$(number "$used") total=$(number "$total")
    percent=null
    if [ "$used" != null ] && [ "${total%%.*}" -gt 0 ] 2>/dev/null; then percent=$((100 * used / total)); fi
    printf '{"name":"%s","load":%s,"temperature":%s,"memory_used_mb":%s,"memory_total_mb":%s,"memory_percent":%s,"power":%s}\n' \
      "$name" "$(number "$load")" "$(number "$temperature")" "$used" "$total" "$percent" "$(number "$power")" > "$control/gpu.json.partial" &&
      mv "$control/gpu.json.partial" "$control/gpu.json"
  done
