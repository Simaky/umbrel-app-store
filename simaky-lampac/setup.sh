#!/bin/sh
# Prepares Lampac on Umbrel. Runs in BusyBox before Lampac starts, then exits.
#
# - Creates init.conf from init.conf.template on the first start. Your later
#   changes to data/lampac/init.conf are kept.
# - Writes the Lampac root password from the app password.
# - Puts the Jackett API key into init.conf for the JackTor torrent source.
# - Sets TorrServer to cache in RAM only, so streaming doesn't wear the SSD.
#   Done once; your later changes in the TorrServer settings are kept.
set -eu

: "${APP_PASSWORD:?}" "${TORRSERVER_URL:?}" "${TORRSERVER_PUBLIC_URL:?}" "${JACKETT_URL:?}" "${TORRSERVER_CACHE_MB:?}"

CONF=/lampac/init.conf
JACKETT_CONFIG=/jackett/Jackett/ServerConfig.json
TS_MARKER=/torrserver/.umbrel-ram-cache

mkdir -p /lampac/cache /lampac/database

# Replaces the file atomically, so Lampac never reads a half-written config.
write_file() {
  cat > "$1.tmp"
  mv "$1.tmp" "$1"
}

if [ ! -s /lampac/passwd ]; then
  echo "Writing the Lampac root password."
  printf '%s' "$APP_PASSWORD" | write_file /lampac/passwd
fi

if [ ! -s "$CONF" ]; then
  echo "Creating init.conf."
  sed -e "s|__JACKETT_URL__|$JACKETT_URL|g" \
      -e "s|__TORRSERVER_PUBLIC_URL__|$TORRSERVER_PUBLIC_URL|g" \
      /init.conf.template | write_file "$CONF"
fi

if grep -q '__JACKETT_API_KEY__' "$CONF"; then
  echo "Waiting for Jackett to create its API key..."
  key=""
  tries=0
  while [ -z "$key" ]; do
    key=$(sed -n 's/.*"APIKey": *"\([^"]*\)".*/\1/p' "$JACKETT_CONFIG" 2>/dev/null || true)
    if [ -z "$key" ]; then
      tries=$((tries + 1))
      if [ "$tries" -ge 90 ]; then
        echo "Jackett has no API key after 3 minutes. The JackTor source stays off until the next start." >&2
        break
      fi
      sleep 2
    fi
  done
  if [ -n "$key" ]; then
    sed "s|__JACKETT_API_KEY__|$key|g" "$CONF" | write_file "$CONF"
    echo "Added the Jackett API key to init.conf."
  fi
fi

if [ ! -e "$TS_MARKER" ]; then
  echo "Waiting for TorrServer..."
  tries=0
  until sets=$(wget -qO- --header 'Content-Type: application/json' --post-data '{"action":"get"}' "$TORRSERVER_URL/settings" 2>/dev/null) && [ -n "$sets" ]; do
    tries=$((tries + 1))
    if [ "$tries" -ge 60 ]; then
      echo "TorrServer is not answering after 2 minutes. Its cache settings are applied on the next start." >&2
      exit 0
    fi
    sleep 2
  done

  bytes=$((TORRSERVER_CACHE_MB * 1024 * 1024))
  sets=$(printf '%s' "$sets" | sed -e "s/\"CacheSize\": *[0-9]*/\"CacheSize\":$bytes/" -e 's/"UseDisk": *true/"UseDisk":false/')
  if wget -qO- --header 'Content-Type: application/json' --post-data "{\"action\":\"set\",\"sets\":$sets}" "$TORRSERVER_URL/settings" >/dev/null; then
    : > "$TS_MARKER"
    echo "TorrServer caches in RAM only (${TORRSERVER_CACHE_MB} MB)."
  else
    echo "Could not save the TorrServer settings. They are applied on the next start." >&2
  fi
fi

echo "Setup finished."
