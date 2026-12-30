# Simaky Umbrel App Store

[![Test apps](https://github.com/Simaky/umbrel-app-store/actions/workflows/test-apps.yml/badge.svg)](https://github.com/Simaky/umbrel-app-store/actions/workflows/test-apps.yml)
[![Update apps](https://github.com/Simaky/umbrel-app-store/actions/workflows/update-apps.yml/badge.svg)](https://github.com/Simaky/umbrel-app-store/actions/workflows/update-apps.yml)
[![Pterodactyl](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-pterodactyl%2Fumbrel-app.yml&query=%24.version&label=pterodactyl&color=0e4688)](simaky-pterodactyl)
[![Pterodactyl 2 Beta](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-pterodactyl-v2-beta%2Fumbrel-app.yml&query=%24.version&label=pterodactyl%202%20beta&color=orange)](simaky-pterodactyl-v2-beta)
[![Newt](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-newt%2Fumbrel-app.yml&query=%24.version&label=newt&color=f36a21)](simaky-newt)
[![Lampac](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-lampac%2Fumbrel-app.yml&query=%24.version&label=lampac&color=7b2ff7)](simaky-lampac)
[![Echo Assistant](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-echo-assistant%2Fumbrel-app.yml&query=%24.version&label=echo%20assistant&color=38b6ff)](simaky-echo-assistant)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A community app store for [umbrelOS](https://umbrel.com). It runs the
[Pterodactyl](https://pterodactyl.io) game server panel on your Umbrel, and the
[Newt](https://github.com/fosrl/newt) connector that shares your Umbrel's apps and game servers
through your own [Pangolin](https://pangolin.net) server, and [Lampac](https://lampac.dev) for
watching movies, series and anime on your TV, phone and in the browser. Echo Assistant is a voice
assistant that speaks Ukrainian.

The apps update themselves. A GitHub workflow checks for new releases every 3 hours, tests them
and publishes the update to this store.

## Apps

### Pterodactyl

Everything is set up for you: the panel, database, cache and the Wings daemon.

| App | Panel | Wings | Panel | Wings API | SFTP | Game ports |
| --- | --- | --- | --- | --- | --- | --- |
| [Pterodactyl](simaky-pterodactyl) | Latest 1.x | Latest 1.x | `8745` | `8746` | `2022` | `25565-25600` |
| [Pterodactyl 2 Beta](simaky-pterodactyl-v2-beta) | Latest 2.x, including betas | Latest | `8755` | `8756` | `2023` | `26565-26600` |

You can install both apps at the same time. Pterodactyl 2.0 is in open beta, so use the stable
app for servers you care about.

### Newt for Pangolin

| App | Version | Setup page |
| --- | --- | --- |
| [Newt for Pangolin](simaky-newt) | Latest Newt | `8767` |

Newt makes an outgoing, encrypted connection from your Umbrel to a Pangolin server, for example on
a VPS. Pangolin then serves your apps on your domain with HTTPS, and forwards TCP and UDP ports for
game servers. You don't need to open any ports on your home router. See [Newt setup](#newt-setup).

### Lampac

| App | Lampac and Lampa web app | TorrServer | Jackett |
| --- | --- | --- | --- |
| [Lampac](simaky-lampac) | `9118` | `8090` | `9117` |

Lampac finds where to watch what you pick in [Lampa](https://github.com/yumata/lampa): 70+ online
sources, including Rezka and Ukrainian sources from
[lampac-ukraine](https://github.com/lampame/lampac-ukraine), and torrents. Torrents stream through
TorrServer without downloading the whole file. TorrServer keeps its cache in RAM, so streaming doesn't
wear out the SSD. See [Lampac setup](#lampac-setup).

### Echo Assistant

| App | Home Assistant | Music Assistant | Audio streams | Browser player |
| --- | --- | --- | --- | --- |
| [Echo Assistant](simaky-echo-assistant) | `8123` | `8095` | `8097` | `8927` |

A voice assistant that speaks Ukrainian: music, weather, news, Wikipedia, exchange rates, timers, and Google
Gemini for the rest. It bundles Home Assistant, Music Assistant, the Piper voice, a dashboard and a daily
backup. It uses the usual ports of Home Assistant and Music Assistant, so remove those apps first. See
[Echo Assistant setup](#echo-assistant-setup).

## Install

1. In umbrelOS, open the **App Store**.
2. Click the **⋯** button in the top right, then **Community App Stores**.
3. Paste this URL and click **Add**:

   ```text
   https://github.com/Simaky/umbrel-app-store
   ```

4. Open **Simaky App Store** and install the apps you want.

For Pterodactyl, open the app and log in. The username is `umbrel`. The password is shown on the
app's page in umbrelOS. You can create your first game server right away: pick an egg, choose the
`Umbrel` node and one of the free ports.

## Newt setup

You need a Pangolin server. To run your own, follow the
[Pangolin install guide](https://docs.pangolin.net/self-host/quick-install) on a VPS with a public IP.

1. In Pangolin, open your organization, go to **Sites** and create a site of type **Newt**.
2. Open **Newt for Pangolin** on your Umbrel. Paste the Pangolin address, the site ID and the
   site secret, then click **Save and connect**. The status changes to **Connected**.
3. In Pangolin, add resources for this site. Newt uses host networking, so the target address is
   `localhost`:
   - a website or app: an HTTP resource, for example `panel.example.com` to `localhost:8745`,
   - a Minecraft server: a TCP resource on port `25565` to `localhost:25565`.

Raw TCP and UDP ports also need an entry point in Pangolin's Traefik config and an open port in the
VPS firewall. See [Raw TCP and UDP](https://docs.pangolin.net/manage/resources/tcp-udp-resources).

The setup page is behind the umbrelOS login, because it stores the site secret.

## Lampac setup

1. **Browser:** open the app in umbrelOS, or go to `http://umbrel.local:9118`.
2. **Android TV, Android, iOS:** install Lampa. In **Settings → Plugins** add
   `http://umbrel.local:9118/online.js`. In **Settings → TorrServer** set
   `http://umbrel.local:8090`.
3. **Samsung or LG TV:** install `http://umbrel.local:9118/samsung.wgt` or
   `http://umbrel.local:9118/lg.ipk`.
4. **Toloka and other trackers:** open Jackett at `http://umbrel.local:9117`, click **Add indexer**,
   pick **Toloka** and enter your Toloka login. Results show up in Lampa under the **Торренти** source.

If a device can't find `umbrel.local`, use your Umbrel's IP address instead. For the torrent source,
also change `torrs` in `data/lampac/init.conf`.

Settings live in `data/lampac/init.conf` in the app's data folder. Lampac reloads it without a restart.
Some sources need an account or a token there, for example `"Rezka": { "enable": true, "premium": true }`.
See the [provider docs](https://docs.lampac.dev/providers/overview).

Lampac and Jackett have no login by default and are reachable from your home network. Don't forward
their ports to the internet. To use Lampac outside your home, turn on its access control (`accsdb`)
first.

## Echo Assistant setup

1. Open the app and create your Home Assistant account.
2. Open Music Assistant at `http://umbrel.local:8095`, create an account and add your music service. For
   YouTube Music, use `http://bgutil:4416` as the PO token server.
3. In Home Assistant, open **Settings → Devices & services** and add:
   - **Music Assistant**, at `http://music-assistant:8095`,
   - **Wyoming Protocol**, host `piper`, port `10200`,
   - **Google Gemini**, with a free key from [Google AI Studio](https://aistudio.google.com/apikey).
4. Open **Settings → Voice assistants** and create an assistant in Ukrainian with Gemini and Piper. Expose the
   scripts for music, weather, news and timers to it, so Gemini can use them.

The **Асистент** dashboard in the sidebar shows the music, timers and weather, and whether everything works.

**Backup.** Once a day the app saves your settings, logins and keys to **Downloads → echo-assistant-backups** and
keeps the last 7 copies. They are not encrypted. The button on the dashboard makes a copy right away.

**Restore.** Put a copy into the app's `data/restore` folder and restart the app. The data from before is kept in
`data/before-restore`.

The app writes `configuration.yaml` on every start, so your own changes to that file are lost.

## How it works

### Pterodactyl

Each Pterodactyl app runs these containers:

| Container | What it does |
| --- | --- |
| `web` | The Pterodactyl panel (nginx, PHP, queue worker) |
| `db` | MariaDB 11.4 |
| `redis` | Redis 7.4 for cache, sessions and the queue |
| `migrate` | 2.0 only. Runs database migrations on every start, because Panel 2.0 doesn't do it by itself |
| `setup` | Runs once on every start, then exits |
| `wings` | The Wings daemon. It starts game servers as Docker containers on your Umbrel |

On the first start, `setup` creates:

- an admin user `umbrel` (email `umbrel@umbrel.local`),
- a location `umbrel`,
- a node `Umbrel`, sized to your Umbrel's RAM and disk,
- port allocations for game servers,
- the Wings config, connected to the panel.

On later starts, `setup` sees that everything exists and exits. Your changes in the panel are kept.

Game server files are stored in the app's data folder: `app-data/<app-id>/data/wings`.

### Newt

| Container | What it does |
| --- | --- |
| `web` | The setup page (BusyBox httpd). Saves the site details to `data/site.json` |
| `newt` | Newt on the host network. Starts once `data/site.json` exists and restarts when it changes |

### Lampac

| Container | What it does |
| --- | --- |
| `web` | Lampac NextGen with the Lampa web app. Downloads the lampac-ukraine modules on every start |
| `torrserver` | TorrServer. Streams torrents with a RAM cache |
| `jackett` | Jackett. Searches torrent trackers for the JackTor source |
| `setup` | Runs once on every start, then exits |

On the first start, `setup` creates `data/lampac/init.conf` from `init.conf.template`, writes the Lampac
root password (the app password), adds the Jackett API key to `init.conf`, and sets TorrServer to a
512 MB RAM cache with disk cache off. Your later changes to `init.conf` and the TorrServer settings are
kept.

### Echo Assistant

| Container | What it does |
| --- | --- |
| `homeassistant` | Home Assistant with the Ukrainian voice commands, Gemini's tools and the dashboard |
| `music-assistant` | Music Assistant |
| `piper` | Text to speech. Downloads the voice on the first start |
| `bgutil` | YouTube tokens for Music Assistant |
| `backup` | Daily backup, and the server's state for the dashboard |
| `setup` | Runs once on every start, then exits. Restores a backup if there is one, and writes the configuration |

The configuration is in `hooks/assistant`, because umbrelOS replaces only `docker-compose.yml`, templates and
`hooks/` when it updates an app.

## Pterodactyl tips

- **Use the panel by IP or Tailscale.** The node address is `umbrel.local`. If you open the panel
  from another address, change the node's FQDN to that address. Otherwise the server console
  can't connect.
- **Need more ports?** Add them in the node's **Allocation** tab. Make sure no other Umbrel app uses them.
- **Before you uninstall**, delete your game servers in the panel. Uninstalling the app doesn't
  remove the game server containers that Wings started.
- **Reset the Wings setup.** Delete `data/wings/config.yml` and `data/wings/.node-id` from the
  app's data folder, then restart the app.
- **Moving from 1.x to 2.0** needs manual steps. Read the
  [upgrade guide](https://docs.pterodactyl.io/v2/upgrading/upgrading-from-v1). The stable app
  never moves to 2.0 by itself.

## Automatic updates

The [Update apps](.github/workflows/update-apps.yml) workflow runs every 3 hours.
You can also start it by hand from the **Actions** tab. It runs
[`scripts/update-apps.ps1`](scripts/update-apps.ps1), which:

1. Finds the newest release for each app: `pterodactyl/panel` and `pterodactyl/wings` for
   Pterodactyl, `fosrl/newt` for Newt, and `lampac-nextgen/lampac`, `YouROK/TorrServer` (MatriX
   releases) and `linuxserver/docker-jackett` for Lampac, and `home-assistant/core`,
   `music-assistant/server`, `rhasspy/wyoming-piper` and `Brainicism/bgutil-ytdlp-pot-provider` for Echo
   Assistant.
2. Checks that the image is published for both amd64 and arm64. If it isn't yet, it tries again
   on the next run.
3. Pins the image by its digest in `docker-compose.yml`.
4. Updates `version` and `releaseNotes` in `umbrel-app.yml`.
5. Starts the changed app in Docker with [`scripts/smoke-test.sh`](scripts/smoke-test.sh). For
   Pterodactyl it checks that the panel works and Wings connects to it. For Newt it checks that the
   setup page saves the details and Newt starts. For Lampac it checks that setup writes the configs,
   TorrServer caches in RAM only and Lampac serves the Lampa plugin. For Echo Assistant it checks the voice
   commands, the dashboard's sensors, and that a backup can be restored.
6. Commits and pushes the update to `main`.

umbrelOS then offers the update on your Umbrel. When only Wings changes, or only TorrServer or
Jackett in Lampac, the version gets a `-patch.N` suffix, so umbrelOS still sees a new version.

The [Test apps](.github/workflows/test-apps.yml) workflow runs the same smoke test on every push
and pull request.

> [!NOTE]
> GitHub pauses scheduled workflows in repositories with no activity for 60 days.
> If that happens, turn the workflow back on in the **Actions** tab.

## Development

Repository layout:

```text
.
├── umbrel-app-store.yml           # Store ID and name
├── simaky-pterodactyl/            # Stable app
│   ├── umbrel-app.yml             # App listing for umbrelOS
│   ├── docker-compose.yml         # Containers
│   ├── setup.sh                   # First-start setup
│   └── data/                      # Folders for app data
├── simaky-pterodactyl-v2-beta/    # Beta app, same layout
├── simaky-newt/                   # Newt app
│   ├── run-newt.sh                # Starts Newt with the saved site details
│   └── www/cgi-bin/index.cgi      # Setup page
├── simaky-lampac/                 # Lampac app
│   ├── setup.sh                   # Writes configs and the TorrServer RAM cache
│   ├── init.conf.template         # First init.conf for Lampac
│   └── repository.yaml            # Ukrainian modules (lampac-ukraine)
├── simaky-echo-assistant/         # Echo Assistant app
│   └── hooks/assistant/           # Home Assistant configuration, backup and setup scripts
├── scripts/
│   ├── update-apps.ps1            # Release updater
│   ├── smoke-test.sh              # Docker smoke test (Pterodactyl)
│   ├── smoke-test-newt.sh         # Docker smoke test (Newt)
│   ├── smoke-test-lampac.sh       # Docker smoke test (Lampac)
│   ├── smoke-test-echo-assistant.sh
│   └── test_echo_*.py             # Voice commands, backup and restore
└── .github/workflows/             # CI
```

Run the updater (PowerShell 5.1 or 7):

```powershell
./scripts/update-apps.ps1        # Update to new releases
./scripts/update-apps.ps1 -Pin   # Also re-pin the MariaDB, Redis and BusyBox digests
```

Run the smoke test on Linux with Docker and `yq`:

```bash
bash scripts/smoke-test.sh simaky-pterodactyl
bash scripts/smoke-test.sh simaky-newt
bash scripts/smoke-test.sh simaky-lampac
bash scripts/smoke-test.sh simaky-echo-assistant
```

Both Pterodactyl apps use the same `setup.sh`. If you change it, copy it to the other app. CI checks that the
two files match.

## Contributing

Bug reports and pull requests are welcome. Please open an
[issue](https://github.com/Simaky/umbrel-app-store/issues) first for larger changes.

Problems with Pterodactyl or Pangolin themselves belong in the
[Pterodactyl](https://github.com/pterodactyl) or [Fossorial](https://github.com/fosrl) repositories.

## License

This repository is released under the [MIT License](LICENSE).

Pterodactyl is made by [Pterodactyl Software](https://pterodactyl.io) (MIT). Pangolin and Newt are
made by [Fossorial](https://github.com/fosrl); Newt is AGPL-3.0. Lampac NextGen (AGPL-3.0),
TorrServer (GPL-3.0) and Jackett (GPL-2.0) are made by their own authors. This store is not affiliated
with Pterodactyl, Fossorial, Lampac, Umbrel or any content source.
