# Contributing

Bug reports and pull requests are welcome. For a larger change, open an
[issue](https://github.com/Simaky/umbrel-app-store/issues) first. Problems with the apps themselves belong in their own
repositories, for example [Pterodactyl](https://github.com/pterodactyl) or [Fossorial](https://github.com/fosrl).

## Layout

Each app has its own folder with `umbrel-app.yml` (the listing), `docker-compose.yml` (the containers) and `data/`.

```text
umbrel-app-store.yml           Store ID and name
simaky-echo-assistant/
  hooks/assistant/             Home Assistant configuration, setup and backup scripts
simaky-lampac/
  setup.sh                     Writes the configs
  init.conf.template           First init.conf for Lampac
  repository.yaml              Ukrainian modules
simaky-newt/
  run-newt.sh                  Starts Newt with the saved site details
  www/cgi-bin/index.cgi        Setup page
simaky-pterodactyl/
  setup.sh                     First-start setup
simaky-pterodactyl-v2-beta/    Same layout
scripts/
  update-apps.ps1              Finds new releases
  smoke-test*.sh               Start an app in Docker and check it
  changed-apps.sh              Which apps CI has to test
  test_echo_*.py               Voice commands, backup and restore
```

Two things to know:

- Both Pterodactyl apps use the same `setup.sh`. If you change it, copy it to the other app. CI checks that they match.
- When umbrelOS updates an app, it replaces only `docker-compose.yml`, `*.template`, `exports.sh`, `torrc` and `hooks/`.
  Other files stay as they were at installation.

## Test an app

On Linux, with Docker, `yq`, `jq` and passwordless `sudo`:

```bash
bash scripts/smoke-test.sh simaky-lampac
```

[Test apps](.github/workflows/test-apps.yml) does the same on each push and pull request, but only for the apps that
changed. Start it by hand from the **Actions** tab to test them all.

## Automatic updates

[Update apps](.github/workflows/update-apps.yml) runs once a day, or by hand from the **Actions** tab. It:

1. finds the newest release of each app and its parts,
2. checks that the image exists for amd64 and arm64, and pins it by digest,
3. updates `version` and `releaseNotes`,
4. starts each changed app and runs its smoke test,
5. pushes to `main`, and umbrelOS offers the update.

The version follows the main part of the app. When only another part changes, it gets a `-patch.N` suffix.
SearXNG has no releases and publishes several versions a day, so it is updated only together with another part.

To run it yourself, in PowerShell 5.1 or 7:

```powershell
./scripts/update-apps.ps1        # Update to new releases
./scripts/update-apps.ps1 -Pin   # Also re-pin the MariaDB, Redis and BusyBox digests
```

> [!NOTE]
> GitHub pauses scheduled workflows after 60 days without activity in the repository. Turn it back on in the
> **Actions** tab.

## Containers

Every app has a `setup` container that runs on each start and exits, except Newt.

| App | Containers |
| --- | --- |
| Echo Assistant | `homeassistant`, `music-assistant`, `voice` (HolosTTS), `piper` (spare voice), `speech` (spare speech recognition), `bgutil` (YouTube tokens), `searxng` (web search), `backup` (daily backup and server state) |
| Lampac | `web` (Lampac with Lampa), `torrserver`, `jackett` |
| Pterodactyl | `web` (panel), `db` (MariaDB), `redis`, `wings` (starts the game servers), and in 2.0 `migrate` (database migrations) |
| Newt | `web` (setup page), `newt` (on the host network) |

**Pterodactyl's `setup`** creates the `umbrel` admin, a location, a node sized to your Umbrel, port allocations and the
Wings config. On later starts it changes nothing. Game files are in `app-data/<app-id>/data/wings`.

**Lampac's `setup`** creates `init.conf`, writes the Lampac root password, adds the Jackett API key, and sets TorrServer
to a 512 MB RAM cache. It keeps your later changes.

**Echo Assistant's `setup`** restores a backup if there is one in `data/restore`, and writes `configuration.yaml` and
SearXNG's settings with a new secret key.
