<p align="center">
  <img src="docs/assets/app.png" alt="Orrery: your Hermes agents in orbit" width="900">
</p>

<h1 align="center">Orrery</h1>
<p align="center"><b>Every agent, in orbit.</b><br>
See and steer a team of <a href="https://github.com/NousResearch/hermes-agent">Hermes</a> agents (statuses, routines, handoffs and health) from a desktop app or your terminal.<br>
Works with Discord, Telegram, iMessage and everything else Hermes connects to.</p>

<p align="center">
  <a href="https://github.com/apojidelegraphics/orrery/actions/workflows/tests.yml"><img src="https://github.com/apojidelegraphics/orrery/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/apojidelegraphics/orrery/releases"><img src="https://img.shields.io/github/v/release/apojidelegraphics/orrery?include_prereleases&color=d9b26f" alt="release"></a>
  <img src="https://img.shields.io/badge/macOS%20·%20Windows%20·%20Linux-8fb8ff" alt="platforms">
  <img src="https://img.shields.io/badge/python-3.9%2B-7fe0c2" alt="python">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-b9a4ff" alt="MIT"></a>
</p>

<p align="center"><a href="https://apojidelegraphics.github.io/orrery/">Website</a> · <a href="https://apojidelegraphics.github.io/orrery/app.html">Live preview</a> · <a href="#install">Install</a> · <a href="#commands">Commands</a> · <a href="CHANGELOG.md">Changelog</a></p>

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
- 🪐 **Orbit view:** your agents as planets around you. Name your rings and have up to six; choose which ring each agent is on and where it sits around it. Click a planet and Orrery zooms in on it. Working agents move faster and leave a trail.
- ➕ **Agents page (with personas):** every agent's role, model and SOUL.md side by side, editable in place. From there you can also finish setting up the agents Hermes already has (platform, role, persona, statuses, orbit spot, plugin), or add a new agent step by step. It works with every chat platform Hermes supports, with steps for each. Discord and Telegram tokens are checked before they're saved, and Discord gives you the invite link.
- ◐ **Statuses that make sense**
  - Each agent has a rotating list of **default statuses** you can edit.
  - You can set a **custom status for a set time** (30m, 2h, until tonight, 18:30). When it runs out, the agent goes back to its defaults.
  - While an agent is actually working, its live task shows first.
- 📡 **Shows up where your agents live:** the status daemon keeps each bot's Discord custom status and Telegram bio in sync.
- 🌙 **Real online / idle:** statuses go out through each agent's own Discord connection inside Hermes, so the idle moon works and there's only one bot session.
- 💸 **Budget guard and Away mode:** daily spending limits that warn you and can pause an agent's routines when it goes over, and one switch (or a nightly schedule) that pauses every routine and brings back only what it paused.
- 🧠 **Memory viewer, run history and a model switcher:** read what each agent remembers and the team's shared facts, see every past run of a routine (time, result, cost, what it said), and switch an agent's model in two clicks.
- ✦ **Ask Orrery, chains, health scores and snapshots:** ask about your setup in plain words, chain routines ("after this, run that"), see a 0–100 health score for every agent, and save or restore your agents' setup.
- 📺 **Inbox and a company board:** every message to your bots in one list (reply or hand off), and a live board with your orbit on GitHub Pages for a TV or the team, shared with a read-only link (Settings → Display board).
- 💬 **Chat with any agent**, see **cost by agent and routine**, and **make or edit routines** right in the app.
- 🔔 **Notifications and a menu-bar icon:** Orrery tells you when a routine finishes or fails, the gateway stops, or a handoff is waiting for you. The menu bar shows who's working and sets quick statuses.
- 🩺 **Health check-ups** catch stale folder paths, blocked background jobs, shared bot tokens and more, with one-click fixes.
- 👤 **Sign in with your Nexus account** to carry your settings and templates between computers, connect your phone by signing in, and see your own Nexus '28 usage (messages, voice and Axiom minutes, streaks, which apps you used) on the Usage page.
- 📱 **iPhone widget summary:** turn it on in the Phone page and a Claude widget on your iPhone can show who's working, the next routines, today's cost and health problems, over your Tailscale only.
- 🧭 **A dashboard for Hermes:** System, Statuses, Handoffs, Activity, Routines (run, pause, resume), Personas, Usage with plan limits, Logs, Health (restart the gateway) and Settings, in the desktop app, the terminal app and on your phone. ⌘K jumps anywhere.
- 🛰 **orrery-agent plugin:** gives agents an `orrery_status` tool, and shows tasks like *"Searching the web"* automatically while they work.
- ◷ **Routines:** every scheduled job across every agent, with next run, last result, and whether it's gated.
- ⇄ **Handoff board:** drag handoff cards between Open, Done and Declined (or use the menu on a phone).
- 📲 **Phone notifications** straight from your computer (Web Push, like Nexus '28: no extra app or server), plus **Nexus usage alerts** and **status presets per ring**.
- ♥ **Doctor:** one command to check that everything is wired up.
- 🔒 **Private by default**
  - Tokens are read from your Hermes profiles in memory only and never printed, logged or returned.
  - The local API listens on 127.0.0.1 and needs a token.

<p align="center"><img src="docs/assets/tui-statuses.png" alt="Orrery terminal app, status editor" width="860"></p>

## Install
You need [Hermes](https://github.com/NousResearch/hermes-agent) set up with at least one profile.

**Option 1: download a build** (no Python needed). Grab the file for your computer from [Releases](https://github.com/apojidelegraphics/orrery/releases), put it on your PATH as `orrery`, then:
```bash
orrery setup              # adds the orrery-agent plugin to every profile
hermes gateway restart
orrery
```
<sub>On macOS, the first time: `xattr -d com.apple.quarantine ./orrery-macos-*` (builds aren't notarized yet).</sub>

**From source** (macOS / Linux):
```bash
git clone https://github.com/apojidelegraphics/orrery && cd orrery
bash scripts/install.sh
hermes gateway restart
orrery
```
**Windows** (PowerShell):
```powershell
git clone https://github.com/apojidelegraphics/orrery; cd orrery
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
hermes gateway restart
orrery
```
**Or with pipx / uv:**
```bash
pipx install "orrery-agents[discord] @ git+https://github.com/apojidelegraphics/orrery"
orrery setup
```

### Turn on live statuses
When you're ready for Orrery to show statuses on Discord and Telegram:
```bash
orrery setup --replace-live-status --restart   # switches off the older live-status plugin, starts the daemon at log-in, restarts your agents
orrery status myagent "Testing Orrery" --for 30m
```
Or press **Hand control to Orrery** in the desktop app. The daemon runs as a launchd agent on macOS, a systemd user service on Linux, and a Task Scheduler task on Windows.

### Run the desktop app from source
```bash
npm install
npm start                 # uses the Python engine in src/ directly
npm run install-app       # macOS: build Orrery.app into /Applications (ad-hoc signed)
```

## On your phone

The same app runs in your browser at **https://apojidelegraphics.github.io/Orrery/app/** (add it to your home screen). There's a demo with made-up agents if you just want to look.

To connect it to your own agents, privately:

1. Install [Tailscale](https://tailscale.com) on your computer and your phone (same account).
2. Make sure Orrery's status service is running (the **Hand control to Orrery** button in the app, or `orrery setup --replace-live-status --restart`). It serves the phone app on `127.0.0.1:9230`.
3. In the desktop app open **Settings → Use Orrery on your phone**, press **Share with my phone** (this runs `tailscale serve --bg 9230` for you; on a Mac the Tailscale command lives inside Tailscale.app), then **Copy phone link**, send it to yourself and open it on your phone.

If the Phone page can't find Tailscale's address, type it in (it ends in `.ts.net`; the Tailscale menu-bar icon copies it), and if sharing still fails run the one line it shows in Terminal (`/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg 9230` on a Mac).

Your key stays on your phone and only goes to your own computer. Nothing is exposed to the public internet.

## Commands
| Command | What it does |
|---|---|
| `orrery` | Terminal app: `0` Orbit · `1` Agents · `2` Statuses · `3` Routines · `4` Handoffs · `5` Activity · `6` Usage · `7` Personas · `8` Logs · `9` Health · `,` Settings |
| `orrery agents` | What every agent is showing right now |
| `orrery new NAME --role "Researcher"` | Make a new agent (a Hermes profile); `--clone-from AGENT` copies model and settings, never bot tokens |
| `orrery platforms` · `orrery connect NAME discord` | Every platform Hermes supports · connect an agent to one (tokens are typed hidden) |
| `orrery chat NAME "hi"` · `orrery costs` · `orrery checkup` | Message an agent · cost by routine · look for problems |
| `orrery rings` | Your rings (`rings set "Core, Builders, Watch"`, `rings place NAME RING [POSITION]`) |
| `orrery status NAME "Deep work" --for 2h` | Custom status for 2 hours, then back to defaults |
| `orrery clear NAME` | Drop the custom status now |
| `orrery defaults NAME add "Reading the code"` | Edit the default rotation (`list` · `add` · `rm N` · `edit N "…"` · `move N M`) |
| `orrery rotate 20` | Defaults change every 20 min (`--agent NAME` for one agent) |
| `orrery routines` | Every scheduled job (`--ids` to show IDs; `routines run\|pause\|resume NAME ID`) |
| `orrery activity` | Recent conversations across all agents |
| `orrery usage` · `orrery limits` | Tokens per agent · plan limits (today / week / month, credits, spend cap) |
| `orrery personas` | Roles, models and SOUL.md (`personas NAME --role "coding"`, `personas NAME --edit`) |
| `orrery logs -f` | Follow Hermes' gateway log, secrets blanked (`--source agent\|errors\|orrery`, `--agent`, `--level`, `-q`) |
| `orrery settings` | Show settings; change one with `orrery settings presence.idle_after 15` |
| `orrery gateway` · `orrery gateway restart` | Is the Hermes gateway running · restart it |
| `orrery phone --share` · `orrery phone --link` | Share the phone app on your tailnet · print your phone link |
| `orrery handoffs` · `orrery move H-12 done` · `orrery doctor` | Handoff cards · move one (open, done, declined) · check the setup |
| `orrery budget on --team 5 --agent NAME=2` | Daily spending limits (`budget resume` brings paused routines back) |
| `orrery away on` · `orrery away schedule 23:00 07:00` | Pause every routine now · or every night |
| `orrery history NAME ID` | A routine's past runs (`--run RUN` prints what it said) |
| `orrery memory [NAME]` · `orrery memory --search WORD` | What an agent remembers · search the shared facts |
| `orrery model NAME [MODEL]` | Show or switch an agent's model |
| `orrery ring RING "text"\|N\|clear --minutes 60` | One status for every agent in a ring (no ring lists your presets) |
| `orrery ask "why did the brief fail?"` · `orrery health` | Ask Orrery · health score per agent |
| `orrery chain add boggs/ID caesar/ID --when ok` | Run one routine after another (`chain` lists, `chain rm ID`) |
| `orrery snapshot` · `snapshot take` · `snapshot restore NAME` | Saved copies of your agents' setup |
| `orrery alerts on --messages 60` · `orrery push on` | Nexus usage alerts · phone notifications (`push test` sends one) |
| `orrery setup` | Install the plugin (`--replace-live-status`, `--service`, `--restart`, `--remove`) |
| `orrery daemon` · `orrery serve` | Run the status sync in the foreground · local API |

In the desktop app, press **⌘K** (Ctrl+K) to jump to any page or agent, or run an action.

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
  "rings": [{ "id": "inner", "name": "Core" }, { "id": "builders", "name": "Builders" }, { "id": "outer", "name": "Watch & guests" }],
  "orbit": { "inner": ["atlas", "mira"], "builders": ["juniper", "archive", "wren"], "outer": ["sentinel", "guest"] },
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
- [x] Desktop app (macOS · Windows · Linux)
- [ ] The same pages as a tab in `hermes dashboard`
- [x] Handoff board, persona (SOUL) editor with backups, token cost per routine
- [x] Budget guard, Away mode, run history, memory viewer, model switcher
- [ ] Phone check-ins through the website + Tailscale
- [x] Agent setup: found agents and new agents, on every Hermes platform
- [ ] More add-ons: routine gate, guest guard, greeter, vault sync
- [ ] Slack presence

## Contributing
Issues and PRs welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: see [SECURITY.md](SECURITY.md).

## Uninstall
`orrery setup --remove`, then `bash scripts/uninstall.sh` (or `scripts\uninstall.ps1` on Windows). Your statuses stay in `~/.hermes/orrery`.

---
<p align="center"><sub>An <b>Apoji Instruments</b> project · Made by <b>Apoji Delegraphics</b> · Designed by <b>Apoji Studios</b> · © 2026 Apoji Group · MIT<br>Hermes Agent is made by Nous Research. Orrery isn't affiliated with Nous Research, Discord or the other platforms it connects to.</sub></p>
