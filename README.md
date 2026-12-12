<p align="center">
  <img src="docs/assets/app.png" alt="Orrery: your Hermes agents in orbit" width="900">
</p>

<h1 align="center">Orrery</h1>
<p align="center"><b>Every agent, in orbit.</b><br>
See and steer a team of <a href="https://github.com/NousResearch/hermes-agent">Hermes</a> agents (statuses, routines, handoffs and health) from your terminal.<br>
Works with Discord, Telegram, iMessage and everything else Hermes connects to.</p>

<p align="center">
  <a href="https://github.com/apojidelegraphics/Orrery/actions/workflows/tests.yml"><img src="https://github.com/apojidelegraphics/Orrery/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/apojidelegraphics/Orrery/releases"><img src="https://img.shields.io/github/v/release/apojidelegraphics/orrery?include_prereleases&color=d9b26f" alt="release"></a>
  <img src="https://img.shields.io/badge/macOS%20·%20Windows%20·%20Linux-8fb8ff" alt="platforms">
  <img src="https://img.shields.io/badge/python-3.9%2B-7fe0c2" alt="python">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-b9a4ff" alt="MIT"></a>
</p>

<p align="center"><a href="https://apojidelegraphics.github.io/Orrery/">Website</a> · <a href="https://apojidelegraphics.github.io/Orrery/app.html">Live preview</a> · <a href="#install">Install</a> · <a href="#commands">Commands</a> · <a href="CHANGELOG.md">Changelog</a></p>

> **Early preview (0.1).** Covered by automated tests on macOS, Windows and Linux; real-world testing is in progress. Expect rough edges, and please open issues.

---

## Why
Hermes is great at running agents. Once you have a *team* of them, though, a lot goes unseen:
- what each one is doing right now
- what it's showing as its status
- which routines are about to run and what they cost
- whether the background pieces are even alive

Orrery puts all of that in one place and lets you change it.

<p align="center"><img src="docs/assets/tui-orbit.png" alt="Orrery terminal app, orbit view" width="860"></p>

## Features
- 🪐 **Orbit view:** your agents as planets around you, on three rings (core, specialists, watchers). Working agents move faster and leave a trail.
- ◐ **Statuses that make sense**
  - Each agent has a rotating list of **default statuses** you can edit.
  - You can set a **custom status for a set time** (30m, 2h, until tonight, 18:30). When it runs out, the agent goes back to its defaults.
  - While an agent is actually working, its live task shows first.
- 📡 **Shows up where your agents live:** the status daemon keeps each bot's Discord custom status and Telegram bio in sync.
- 🛰 **orrery-agent plugin:** gives agents a `set_status` tool, and shows tasks like *"Searching the web"* automatically while they work.
- ◷ **Routines:** every scheduled job across every agent, with next run, last result, and whether it's gated.
- ⇄ **Handoffs:** reads handoff cards if your team passes work between agents.
- ♥ **Doctor:** one command to check that everything is wired up.
- 🔒 **Private by default**
  - Tokens are read from your Hermes profiles in memory only and never printed, logged or returned.
  - The local API listens on 127.0.0.1 and needs a token.

<p align="center"><img src="docs/assets/tui-statuses.png" alt="Orrery terminal app, status editor" width="860"></p>

## Install
You need [Hermes](https://github.com/NousResearch/hermes-agent) set up with at least one profile.

**Option 1: download a build** (no Python needed). Grab the file for your computer from [Releases](https://github.com/apojidelegraphics/Orrery/releases), put it on your PATH as `orrery`, then:
```bash
orrery setup              # adds the orrery-agent plugin to every profile
hermes gateway restart
orrery
```
<sub>On macOS, the first time: `xattr -d com.apple.quarantine ./orrery-macos-*` (builds aren't notarized yet).</sub>

**Option 2: from source** (macOS / Linux):
```bash
git clone https://github.com/apojidelegraphics/Orrery && cd orrery
bash scripts/install.sh
hermes gateway restart
orrery
```
**Windows** (PowerShell):
```powershell
git clone https://github.com/apojidelegraphics/Orrery; cd orrery
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
hermes gateway restart
orrery
```
**Or with pipx / uv:**
```bash
pipx install "orrery-agents[discord] @ git+https://github.com/apojidelegraphics/Orrery"
orrery setup
```

### Turn on live statuses
When you're ready for Orrery to show statuses on Discord and Telegram:
```bash
orrery setup --replace-live-status    # switches off the older live-status plugin, starts the daemon at log-in
hermes gateway restart
orrery status myagent "Testing Orrery" --for 30m
```
The daemon runs as a launchd agent on macOS, a systemd user service on Linux, and a Task Scheduler task on Windows.

## Commands
| Command | What it does |
|---|---|
| `orrery` | Terminal app: `0` Orbit · `1` Agents · `2` Statuses · `3` Routines · `4` Handoffs · `5` Health |
| `orrery agents` | What every agent is showing right now |
| `orrery status NAME "Deep work" --for 2h` | Custom status for 2 hours, then back to defaults |
| `orrery clear NAME` | Drop the custom status now |
| `orrery defaults NAME add "Reading the code"` | Edit the default rotation (`list` · `add` · `rm N` · `edit N "…"` · `move N M`) |
| `orrery rotate 20` | Defaults change every 20 min (`--agent NAME` for one agent) |
| `orrery routines` · `orrery handoffs` | Scheduled jobs · handoff cards |
| `orrery doctor` | Check the setup |
| `orrery setup` | Install the plugin (`--replace-live-status`, `--service`, `--remove`) |
| `orrery daemon` | Run the status sync in the foreground |
| `orrery serve` | Local API on `127.0.0.1:9230` (for the upcoming desktop app) |

Durations accept `30m`, `1h30m`, `2h`, `tonight`, `tomorrow`, `18:30`, `6:30pm`, or nothing for no end.

## How a status is chosen
```
live task  ──▶  custom status (until it expires)  ──▶  default rotation (every N minutes)
```

| Platform | Status | How |
|---|---|---|
| Discord | ✓ | bot custom status |
| Telegram | ✓ | bot short description (at most once a minute) |
| Slack | planned | presence (away/active) |
| iMessage · WhatsApp · Signal · Matrix · email… | — | these platforms have no bot status, but routines and handoffs still show |

## Configure (optional)
`~/.hermes/orrery/config.json`
```json
{
  "orbit": { "inner": ["atlas", "mira"], "middle": ["juniper", "archive", "wren"], "outer": ["sentinel", "guest"] },
  "handoffs_dir": "~/notes/_System/Handoffs",
  "allowed_origins": ["https://YOUR-NAME.github.io"]
}
```
Orrery keeps its data next to Hermes:
- `statuses.json` holds defaults and custom statuses.
- `state/` holds live tasks.
- `daemon.log` is the daemon's log.
- `token` is the API key.

## Roadmap
- [ ] Desktop app (macOS · Windows · Linux), plus the same pages as a tab in `hermes dashboard`
- [ ] Handoff board, persona (SOUL) editor with backups, token cost per routine
- [ ] Phone check-ins through the website + Tailscale
- [ ] Setup wizard and more add-ons: routine gate, guest guard, greeter, vault sync
- [ ] Slack presence

## Contributing
Issues and PRs welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: see [SECURITY.md](SECURITY.md).

## Uninstall
`orrery setup --remove`, then `bash scripts/uninstall.sh` (or `scripts\uninstall.ps1` on Windows). Your statuses stay in `~/.hermes/orrery`.

---
<p align="center"><sub>An <b>Apoji Delegraphics</b> project · MIT · Not affiliated with Nous Research.</sub></p>
