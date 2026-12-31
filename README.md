<div align="center">

# Simaky App Store

**Game servers, movies, secure remote access and a Ukrainian voice assistant for your [Umbrel](https://umbrel.com).**

[![Test apps](https://github.com/Simaky/umbrel-app-store/actions/workflows/test-apps.yml/badge.svg)](https://github.com/Simaky/umbrel-app-store/actions/workflows/test-apps.yml)
[![Update apps](https://github.com/Simaky/umbrel-app-store/actions/workflows/update-apps.yml/badge.svg)](https://github.com/Simaky/umbrel-app-store/actions/workflows/update-apps.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

## Install

1. In umbrelOS, open the **App Store**.
2. Click **⋯** in the top right, then **Community App Stores**.
3. Paste this address and click **Add**:

   ```text
   https://github.com/Simaky/umbrel-app-store
   ```

4. Open **Simaky App Store** and install what you like.

## Apps

| | App | What it does | Version |
| :-: | --- | --- | --- |
| <img src="simaky-echo-assistant/icon.svg" width="48" alt=""> | **[Echo Assistant](#echo-assistant)** | A voice assistant that speaks Ukrainian: music, weather, news, web search, timers and Google Gemini | ![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-echo-assistant%2Fumbrel-app.yml&query=%24.version&label=&color=38b6ff) |
| <img src="https://raw.githubusercontent.com/yumata/lampa/main/img/icons/android/android-launchericon-512-512.png" width="48" alt=""> | **[Lampac](#lampac)** | Movies, series and anime from online sources and torrents, on your TV, phone and in the browser | ![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-lampac%2Fumbrel-app.yml&query=%24.version&label=&color=7b2ff7) |
| <img src="https://raw.githubusercontent.com/pterodactyl/panel/v1.15.1/public/favicons/android-chrome-512x512.png" width="48" alt=""> | **[Pterodactyl](#pterodactyl)** | Create and manage game servers. Everything is set up for you | ![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-pterodactyl%2Fumbrel-app.yml&query=%24.version&label=&color=0e4688) |
| <img src="https://raw.githubusercontent.com/pterodactyl/panel/v1.15.1/public/favicons/android-chrome-512x512.png" width="48" alt=""> | **[Pterodactyl 2 Beta](#pterodactyl)** | The open beta of Pterodactyl 2.0. Runs next to the stable app | ![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-pterodactyl-v2-beta%2Fumbrel-app.yml&query=%24.version&label=&color=orange) |
| <img src="https://raw.githubusercontent.com/fosrl/pangolin/1.24.0/public/logo/pangolin_orange_512x512.png" width="48" alt=""> | **[Newt for Pangolin](#newt-for-pangolin)** | Open your apps and game servers to the internet without opening ports on your router | ![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FSimaky%2Fumbrel-app-store%2Fmain%2Fsimaky-newt%2Fumbrel-app.yml&query=%24.version&label=&color=f36a21) |

**Always up to date.** New releases are found once a day, tested, and offered to you as a normal umbrelOS update.

## Echo Assistant

Home Assistant, Music Assistant, a Ukrainian voice, a dashboard and a daily backup in one app.

1. Open the app and create your Home Assistant account.
2. Open Music Assistant at `http://umbrel.local:8095`, create an account and add your music service.
   For YouTube Music, the PO token server is `http://bgutil:4416`.
3. In Home Assistant, go to **Settings → Devices & services** and add:
   - **Music Assistant**: `http://music-assistant:8095`
   - **Wyoming Protocol**: host `voice`, port `10200`
   - **Google Gemini**: a free key from [Google AI Studio](https://aistudio.google.com/apikey)
4. In **Settings → Voice assistants**, create a Ukrainian assistant with Gemini and Holos TTS. Expose the music,
   weather, news, web search and timer scripts to it.

The **Echo Assistant** dashboard in the sidebar has your music, timers, weather and speaker, and shows if something is
broken. It is in English: tap **Language** at the top of its first page to switch to Ukrainian. The assistant itself speaks
Ukrainian either way.

> [!IMPORTANT]
> It can't run next to the separate Home Assistant and Music Assistant apps, because they use the same ports.

<details>
<summary><b>Connect an Echo</b></summary>

<br>

This is for an Echo with [echo-dot-assist](https://github.com/Gamer92000/echo-dot-assist) on it. Give the Echo and your
Umbrel fixed addresses in your router first: the apps run in Docker and don't find the Echo by themselves.

1. In Home Assistant, go to **Settings → System → Network** and set the local URL to `http://<Umbrel's IP>:8123`.
   Without it the Echo can't play the answers.
2. In **Settings → Devices & services**, add **ESPHome**: host `<Echo's IP>`, port `26053`.
3. On the Echo's page there, choose your assistant and the wake word. With "no wake word" it ignores you.
4. For music, open Music Assistant, go to **Settings → Players → Player support → Sendspin** and add
   `<Echo's IP>:28928` to the manual IP addresses. It then asks for a pairing token. The token is in the Echo's log:
   `adb shell "grep -o 'SP:[0-9A-Z]*' /data/local/hassmic/boot.log | tail -n 1"`. Keep it secret.
5. To see the room's temperature and the Wi-Fi signal on the dashboard, open the Echo's settings page,
   `http://<Echo's IP>:28931`, and switch on **Ambient temperature** and **Wi-Fi signal** under **Features**. Not every
   model has a temperature sensor.

</details>

<details>
<summary><b>YouTube Music signs out after a few hours</b></summary>

<br>

Take the cookie from a private window in **Firefox** or **Safari**, not Chrome. People report that cookies copied
from Chrome [stop working within hours](https://github.com/music-assistant/support/issues/7565). Close the window
right after copying, without signing out.

</details>

<details>
<summary><b>Choose another voice</b></summary>

<br>

[HolosTTS](https://huggingface.co/patriotyk/HolosTTS) knows Ukrainian stress and has 29 free voices. Listen to them on
[their page](https://huggingface.co/datasets/Morkon/holos-voices-uk-cc0), then pick one in
**Settings → Voice assistants**. It uses up to 2 GB of memory.

To use a voice of your own, clone it in the [HolosTTS demo](https://huggingface.co/spaces/patriotyk/HolosTTS), put the
`.pt` file into the app's `data/voice/voices` folder and restart the app. The file name becomes the voice's name.

If a word gets the wrong stress, write `+` after the right vowel in your own texts: `за+мок`.

Piper is the spare voice. To switch to it by itself, add **Wyoming Protocol** with host `piper`, port `10200`, then
**Entity Fallback** for text-to-speech (Holos TTS, then piper), and choose that in your assistant.

</details>

<details>
<summary><b>Search the internet</b></summary>

<br>

The assistant searches with [SearXNG](https://docs.searxng.org), which is in the app and needs no key. It asks
DuckDuckGo and Yahoo, and leaves out results in Russian. After updating from an older version, expose
**Web search** to your assistant in **Settings → Voice assistants → Expose**.

Models like to answer from memory or to give up. If yours does, add this to its instructions: "It is now {{
now().strftime('%Y-%m-%d %H:%M') }}. What you remember is out of date. Before you answer about prices, release dates,
opening hours or who holds a post, call script__web_search. Never say that you don't know or can't find out before you
have searched for it there. If the answer is not in what you found, say so."

If it stops finding things, the search engines may be refusing your address for a while. Try again later.

</details>

<details>
<summary><b>Keep working when Gemini's free limit runs out</b></summary>

<br>

Gemini both hears you and answers, so it needs two spares. Speech recognition is in the app already and uses about
1.5 GB of memory. The model needs the **Ollama** app and, to be quick enough, a graphics card.

1. Install **Ollama** from the Umbrel App Store.
2. In **Settings → Devices & services**, add:
   - **Ollama**: `http://ollama_ollama_1:11434`, then a conversation agent with a model that knows your language and
     can use tools, for example `gemma4:e4b-it-qat`. Let it control Home Assistant. Small models follow short
     English instructions best, such as "Always answer in Ukrainian. Call the matching tool immediately, never ask
     for optional details."
   - **Wyoming Protocol**: host `speech`, port `10300`
   - **Entity Fallback**, twice: conversation agents (Gemini, then Ollama) and speech-to-text (Gemini, then onnx-asr)
3. In **Settings → Voice assistants**, choose the two new entries in your assistant instead of Gemini.

Every Gemini model has a free limit of its own. So before the switch to Ollama you can use more of them: add a
conversation agent for each to the Google integration, with the same instructions, and put them into Entity Fallback in
order, for example `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.6-flash`, then Ollama. For
speech-to-text one Gemini model and onnx-asr are enough: `gemini-3.5-flash-lite` took over 10 seconds to hear a short
question, onnx-asr less than one. Gemma on Google's servers is no use here: its limit of 16 000 tokens a minute is one or two questions.

The dashboard shows which model answered last, and why the ones before it didn't. The switch **Local only** there
leaves out all cloud models, for speech and for answers. Web search, weather and music still use the internet.

For a quicker first answer, set **Keep alive** of the Ollama agent to `-1`, so the model stays in the card's memory, and
don't put the current time into its instructions: every change makes the model read all of them again. On a GTX 970 that
is 16 seconds.

If Gemini stays silent, choose another model in its conversation agent: turn off the recommended settings and pick
`gemini-3.5-flash-lite`.

</details>

<details>
<summary><b>Dashboard: limits, tokens, graphics card and themes</b></summary>

<br>

- **Gemini's limit.** Google doesn't report what is left, so the app counts requests itself, from midnight in
  California. It assumes 500 a day for each model, the free limit of Flash-Lite. Other models can have far less. When
  Google refuses a request, it names the real limit, and the dashboard uses that from then on. Requests made with the
  same key outside this app are not counted. Your limits are in [AI Studio](https://aistudio.google.com/rate-limit).
- **Themes.** Open your profile in Home Assistant and choose **Catppuccin** or **Graphite**. The **Auto** ones follow
  the light or dark mode of your device.
- **Graphics card.** Apps can't see it unless umbrelOS gives it to all their services, so the numbers come from
  the server itself. For an NVIDIA card, run [`gpu-status.sh`](scripts/gpu-status.sh) on your Umbrel, for
  example from `~/umbrel/custom-hooks/pre-start`, and the card appears on the dashboard.

</details>

<details>
<summary><b>Backup and restore</b></summary>

<br>

Every day the app saves your settings, logins and keys to **Downloads → echo-assistant-backups** and keeps the last
7 copies. They are not encrypted. The dashboard has a button to make one right away.

To restore, put a copy into the app's `data/restore` folder and restart the app. Your data from before is kept in
`data/before-restore`.

The app writes `configuration.yaml` on every start, so your own changes to that file are lost.

</details>

## Lampac

- **Browser:** open the app, or go to `http://umbrel.local:9118`.
- **Android TV, Android, iOS:** install Lampa, then add `http://umbrel.local:9118/online.js` in
  **Settings → Plugins** and set `http://umbrel.local:8090` in **Settings → TorrServer**.
- **Samsung or LG TV:** install `http://umbrel.local:9118/samsung.wgt` or `http://umbrel.local:9118/lg.ipk`.

It has 70+ online sources, including Rezka and [Ukrainian ones](https://github.com/lampame/lampac-ukraine).
Torrents stream without downloading the whole file, and the cache stays in RAM, so your SSD doesn't wear out.

> [!WARNING]
> Lampac and Jackett have no login by default. Don't open their ports to the internet before you turn on Lampac's
> access control (`accsdb`).

<details>
<summary><b>Toloka and other torrent trackers</b></summary>

<br>

Open Jackett at `http://umbrel.local:9117`, click **Add indexer**, pick **Toloka** and enter your login. Results
show up in Lampa under **Торренти**.

</details>

<details>
<summary><b>Settings, and devices that can't find umbrel.local</b></summary>

<br>

Use your Umbrel's IP address instead of `umbrel.local`. For the torrent source, also change `torrs` in
`data/lampac/init.conf`.

All settings are in that file, and Lampac reloads it without a restart. Some sources need an account there, for
example `"Rezka": { "enable": true, "premium": true }`. See the
[provider docs](https://docs.lampac.dev/providers/overview).

</details>

## Pterodactyl

Open the app and log in as `umbrel`. The password is on the app's page in umbrelOS. Then create a server: pick an
egg, the `Umbrel` node and a free port.

> [!WARNING]
> Delete your game servers in the panel before you uninstall the app. Otherwise their containers stay behind.

<details>
<summary><b>The server console doesn't connect</b></summary>

<br>

The node's address is `umbrel.local`. If you open the panel by IP or through Tailscale, change the node's FQDN to that
address.

</details>

<details>
<summary><b>More ports, resetting Wings, moving to 2.0</b></summary>

<br>

- **More ports:** add them in the node's **Allocation** tab. Check that no other app uses them.
- **Reset Wings:** delete `data/wings/config.yml` and `data/wings/.node-id` in the app's data folder, then restart
  the app.
- **From 1.x to 2.0:** the stable app never moves by itself. Follow the
  [upgrade guide](https://docs.pterodactyl.io/v2/upgrading/upgrading-from-v1).

</details>

## Newt for Pangolin

You need your own [Pangolin](https://docs.pangolin.net/self-host/quick-install) server, for example on a VPS.

1. In Pangolin, go to **Sites** and create a site of type **Newt**.
2. Open the app, paste the address, site ID and secret, and click **Save and connect**.
3. In Pangolin, add resources for the site with `localhost` as the target:
   - a website: an HTTP resource, for example `panel.example.com` to `localhost:8745`
   - a Minecraft server: a TCP resource on port `25565` to `localhost:25565`

TCP and UDP ports also need an entry point in Pangolin's Traefik config and an open port in the VPS firewall. See
[Raw TCP and UDP](https://docs.pangolin.net/manage/resources/tcp-udp-resources).

## Ports

| App | Opens on | Also uses |
| --- | --- | --- |
| Echo Assistant | `8123` | `8095` Music Assistant, `8097` audio, `8927` browser player |
| Lampac | `9118` | `8090` TorrServer, `9117` Jackett |
| Pterodactyl | `8745` | `8746` Wings, `2022` SFTP, `25565-25600` games |
| Pterodactyl 2 Beta | `8755` | `8756` Wings, `2023` SFTP, `26565-26600` games |
| Newt for Pangolin | `8767` | |

## Contributing

Found a bug or want an app? Open an [issue](https://github.com/Simaky/umbrel-app-store/issues). How the apps, updates
and tests work is in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This repository is under the [MIT License](LICENSE). The apps belong to their authors and have their own licenses. This
store is not affiliated with them, Umbrel, Amazon or any content source.
