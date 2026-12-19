# Changelog

## 1.1.2 — 2026-12-18
- **"Working" is one rule everywhere.** The app counted only agents with a live task; the display board, the iPhone widget and Discord's dot also count an agent that was active in the last few minutes (Settings → Presence). The app now uses the same rule (`working` in `/api/agents`), so "0 working" in the app and "Plutarch · WORKING" on the board can't disagree. Working agents get a WORKING tag in the In orbit list and their planets speed up.
- **Nexus usage on the phone.** The desktop app and the background service (which answers the phone) share one Nexus sign-in, and Nexus hands out a new refresh token each time. When both renewed at once, one of them lost the sign-in and the phone said "Sign in". Renewing now happens one process at a time (a file lock). If Nexus still can't be reached, the phone shows the last numbers with a note saying why, instead of asking you to sign in.
- **Phone app → Settings → This phone:** the computer it's connected to, the Nexus account signed in there, and **Sign out of this phone** (forgets the address and key on this phone only).
- **Stability:**
  - Chat sends one message at a time per agent. A second message (from the phone while the desktop waits, say) gets "still answering" instead of two Hermes runs writing over each other's history.
  - Phone requests give up after 20 seconds (a minute for saves, 11 for chat and Ask) instead of hanging forever after the phone sleeps.
  - The app never starts a refresh while the last one is still waiting.
- **Website:** new screenshots, including Chat, Memory and the terminal app's chat.

## 1.1.1 — 2026-12-18
A stability update, plus fixes from the screenshots.
- **Phone → Tailscale:** when Tailscale's command doesn't answer (it can hang when an app starts it), Orrery now asks Tailscale's own DNS (MagicDNS, `100.100.100.100`) for this computer's `.ts.net` name. It also tries the open-source tailscaled's socket, runs the Mac app's command in command mode (`TAILSCALE_BE_CLI`), and remembers the last address it found, so one slow answer no longer breaks the Phone page. "Check again" sits on its own line under the message.
- **Routines:** "done · handed to the gateway to send" changes to just "done" once the run is more than 6 hours old (app, phone, terminal, `orrery routines` and the display board).
- **"Add a new agent":** the little planet stays on the dashed ring. An older animation rule was still on and moved it off the ring.
- **Phone, System page:** the Ask Orrery bar sits above the orbit, the same width as the cards, with a shorter hint, and it no longer covers "Watch & guests".
- **Stability:** a request that hits an error answers with a message instead of dropping the connection. The background status loop logs a bad round and keeps going instead of stopping. The terminal app shows one note and tries again when a refresh fails, instead of closing.

## 1.1.0 — 2026-12-18
The terminal app catches up with the desktop app, and Orrery now tells you what's new.
- **Chat in the terminal** (press `c`): Ask Orrery sits at the top of the list, then each agent. Type and press Enter; the answer shows as formatted text, with how long it took and the tokens. `ctrl+k` clears the chat. It's the same chat history as the desktop app, so you can switch between them.
- **Memory** (`m`): search the shared facts, see the pairs that may disagree, and mark the highlighted fact Wrong (`w`) or Outdated (`o`) with a note. As in the app, Orrery sends the fix to Plutarch as a handoff; `u` removes the flag.
- **Inbox** (`i`): what people said to your bots in the last 3 days, answered or waiting. Enter replies as the agent's bot (it shows you the message and asks before sending); `h` hands it to another agent.
- **Snapshots** (`n`): `t` takes one, `c` lists what changed since, `R` restores (asks first, and saves a snapshot of now before it does).
- **Away mode** (`a`) from any tab; the top bar shows "☾ away" with how many routines are paused.
- **Agents tab:** `o` changes the highlighted agent's model. **Health** adds each agent's health score and why; **Usage** adds today's budget; **Routines** lists your chains.
- **What's new popup:** after an update Orrery shows what changed, once, in the desktop app, on the phone and in the terminal (each keeps its own). See it again with Settings → About → What's new, `W` in the terminal, or `orrery whatsnew`.

## 1.0.1 — 2026-12-18
Fixes from the screenshots.
- **Display board:** the orbit looks like the app's now. Every agent sits on its own ring (Auto agents too, where the app puts them, not all on the outer ring), with the sun's rays, "YOU", moving ring marks and a starry sky.
- **Settings → Display board:** the QR code is a small square next to the link instead of filling the page, and "Open the board" is readable (it was blue on gold).
- **Memory:** "1 pair of facts may disagree" stays open while the page refreshes, so the "#… is outdated" buttons can be pressed. On a phone, facts use the whole width with Wrong and Outdated under them.
- **System on a phone:** Away mode and the platform chips sit side by side, the Tokens today note wraps instead of "24% of daily l…", and the Ask Orrery pill fits the screen without touching the ring names.
- **Agents:** the ring chip on each agent card is a pill like the model and platform chips. On a phone, "Add a new agent" is a compact card without the button you can't use there, and its little planet stays on its ring.
- **`orrery routines` and the terminal app:** a routine whose last run was "delivery_queued" shows in green as "done · handed to the gateway to send", the same as the app.

## 1.0.0 — 2026-12-18
**Orrery 1.0.** Everything from 0.1 to 0.11 is now one release you can count on. From here, versions go 1.0 → 1.9 → 2.0: the middle number never goes past 9.
- **Display board on GitHub Pages.** The company board is a web page (`…/Orrery/app/display.html`) and no longer a page inside the app. It now has the orbit: your agents circle you as planets on your rings, with the same planets as the app, and working agents move faster and pulse. You set it up under Settings → Display board, with on/off, the name on the board, show costs, the link and QR code, Open the board, and New link.
- **Ask Orrery lives in Chat.** It sits at the top of the Chat list, next to your agents. There's also an **Ask Orrery pill** at the bottom of the System page: type a question there and it opens Chat and asks.
- **Changing an agent's model is easy to find.** Every agent card on the Agents page shows its model as a button (◇ model · Change), and so does each agent's side panel, right under its name.
- The old Ask and Display pages are gone from the sidebar; their features moved as described above.

## 0.11.0 — 2026-12-18
- **Ask Orrery** (new page, `orrery ask "…"`): ask about your setup, like "why did the brief fail?" or "who spent the most this week?". One of your agents answers in Hermes' one-shot mode (pick which one; Haymitch by default). Orrery sends it a summary of your costs, routine runs and errors, health scores, check-ups, budget and recent log errors. It never sends tokens, .env files, personas or chats. You need no new key; it runs on your Hermes plan.
- **Routine chains** (Routines → Chains, `orrery chain`): "after Boggs' System check → run Caesar's Morning headlines", if it worked, if it failed, or always. Orrery watches Hermes' run log and starts the second routine with `hermes cron run`. The second routine's own schedule is paused while the chain exists, and you get it back when you remove the chain. Loops are refused, and run history marks runs that a chain started.
- **Health page, rebuilt.** It now shows a team health score, routine runs that worked over the last 7 days, and errors in Hermes' log today. Each agent gets a card with a 0–100 score and the reasons (failed runs, errors today, a lost connection, budget, being quiet for days). The score also shows in each agent's panel, and `orrery health` prints it. The "old live-status plugin" rows are gone; Orrery still warns you if that plugin is actually switched on.
- **Snapshots** (Health → Snapshots, `orrery snapshot`): each one saves every agent's config, persona, routines, memory notes and skills, plus Orrery's settings, and never tokens or .env files. One is taken automatically every day, and before every restore. You can see what changed since a snapshot and restore it with one click.
- **Memory tools:** mark a shared fact as Wrong or Outdated. Orrery doesn't edit the team's memory itself; it sends the fix to Plutarch as a handoff card. A "may disagree" list shows pairs of facts about the same thing with different numbers or dates.
- **Inbox** (new page): what people said to your bots on Discord and Telegram in the last 3 days, showing whether each one got an answer. You can reply as that agent's bot (`hermes send`, after you confirm) or hand a message off to another agent.
- **Display mode** (new page): a live board for a TV, second screen or the team, showing who's working, today's numbers, what's coming up and what just ran, each agent's health, and activity. Use Full screen to fill the screen. **Share this board** makes a read-only display link: it can only read the board, and you can turn it off or replace it any time.
- **Fixes**
  - A routine whose last run says "delivery_queued" no longer counts as failed. It ran fine, and the gateway sends the result. It now shows as "done · handed to the gateway to send".
  - The Routines buttons sit in a neat row with even gaps.
  - Settings: About is now at the very bottom, under every section.

## 0.10.1 — 2026-12-18
- **Phone notifications work the way Nexus '28's do.** ntfy is gone. Your computer now sends Web Push notifications itself, encrypted for each phone and signed with its own key. There's no extra app, account or server.
  - To add a phone: open the Orrery phone app from its Home Screen icon → Settings → Phone notifications → **Turn on**. On an iPhone, add Orrery to the Home Screen first.
  - Settings on the computer lists your phones and lets you remove one, send a test, or respect quiet hours. In Terminal: `orrery push`.
- **Fixes**
  - Settings: the Nexus account and Notifications sections no longer disappear when the Away mode and phone sections load. Both were drawing into the same box.
  - Cost by routine counts runs again. Newer Hermes names routine sessions differently, so the routines table said "No routine runs in the last 7 days". Runs are now matched to the routine they belong to.
  - Memory page: clicking an agent always shows that agent. Before, a click could be ignored, or an older answer could draw over a newer one.
  - Routines: the History, Edit, Run now and Pause buttons wrap instead of running off the edge of the table.
  - Pages no longer skip their refresh just because a button was the last thing you clicked.
  - Installing needs the `cryptography` library. The installer adds it, and the app build includes it.

## 0.10.0 — 2026-12-17
- **Budget guard** (Usage page, `orrery budget`). Set a daily limit for the whole team and for any agent. Orrery warns you at 80% (or what you choose), and when an agent goes over it can pause that agent's routines until midnight. It resumes only what it paused, and you can resume early.
- **Away mode.** One switch on the System page, in the menu bar, or `orrery away on`. It pauses every routine that's on and can set everyone's status to "Away". Turning it off brings back only what it paused, so routines you paused yourself stay paused. You can also schedule it every night (Settings → Away mode).
- **Run history for each routine** (Routines → History, `orrery history AGENT ID`). Every run Hermes recorded: when it ran, how long it took, how it ended, whether it was delivered, and its tokens and cost. Click a run to read what it said.
- **Memory viewer** (new Memory page, `orrery memory`). Read what each agent wrote down about its work and about you, and search the facts your whole team shares. It's read-only and works from a copy, so Hermes is never disturbed.
- **Model switcher.** Click the model in an agent's panel (or `orrery model NAME MODEL`) to switch to any model Hermes has seen. It backs up config.yaml first.
- **Handoff board.** Drag a card to Open, Done or Declined. On a phone, use the "Move to…" menu. The file moves too, the same way the agents' own plugin moves it.
- **Status presets per ring** (Statuses page, `orrery ring core 1`). One tap sets the same status on every agent in a ring. You can add and remove presets.
- **Nexus usage alerts** (Usage page, `orrery alerts`). Get told when today's Nexus messages, voice minutes or Axiom minutes pass your limit.
- **Phone notifications** through the free ntfy app (Settings → Phone notifications, `orrery push`). Routine results, budget and Away alerts, Nexus alerts and gateway problems reach your phone even with Orrery's window closed. The topic is a private random name.
- **Fixes**
  - Health check-ups no longer flag old problems from logs that have no dates. A log line counts only if it falls in the last day, and a later "ok" line clears the errors before it.
  - Notifications now come from one event log with a cursor, so nothing is shown twice and alerts from the background service show up too.


## 0.9.2 — 2026-12-17
- The phone tab bar now follows your finger itself (with a flick that glides), so it swipes in landscape too, where the browser wouldn't scroll it. A swipe never counts as a tap.

## 0.9.1 — 2026-12-17
- The phone tab bar scrolls sideways again, in portrait and landscape (an older rule had turned that off), keeps clear of the notch, and the tab you pick slides into view.

## 0.9.0 — 2026-12-17
- **Phone page: Tailscale is found again.** On some Macs Tailscale's command never answers when an app (not Terminal) asks, so step 2 said "install Tailscale" even when it was signed in. Orrery now:
  - asks Tailscale's own local API first, with no command;
  - runs the command with a clean environment and a longer wait if it has to;
  - checks in the background, so the page opens at once ("Asking Tailscale…");
  - lets you type the address yourself (it ends in .ts.net), and shows the one Terminal line to run if sharing still fails.
- **Your Nexus '28 usage** (Usage page, needs Nexus sign-in): messages today and this week, voice and Axiom minutes, streak and points, every day for the last 30, messages by model, and which Nexus apps you used. Also `orrery nexus` in Terminal.
- **iPhone widget summary.** Phone page → "Share a summary with my iPhone widget" turns on `/api/widget` on your tailnet: who's working, next routines, failed routines, today's tokens and cost, and health problems. Read-only, no key, nothing private (no messages, personas, settings or logs).
- **Fixes**
  - Phones in portrait scroll again (the page scrolls itself now).
  - Agent cards wrap their buttons instead of cutting off "Edit setup".
  - The little planet on "Add a new agent" sits exactly on its ring.
  - Your Nexus profile picture shows (it was blocked), with your initial if it can't load.

## 0.8.0 — 2026-12-16
- **Sign in with your Nexus account** (Settings → Nexus account):
  - Upload this computer's rings, roles, default statuses, notification settings and templates, and download them on another computer.
  - **Let my phone connect by signing in:** the phone app's connect screen gets a "Sign in with your Nexus account" button, so there's no QR code to scan.
  - Uses the Nexus server's public key, and row level security means you only ever see your own data. Needs `supabase/orrery_sync.sql` run once.
- **Agent templates.** New agents can start from Researcher, Coder, News, Watcher or Assistant, or from any agent you save with **Save as template**. Templates keep the role, persona, default statuses and ring, and never tokens.
- **Notifications**, even with the window closed:
  - when a routine finishes (with its tokens and cost) or fails
  - when the gateway stops or comes back
  - when a handoff is waiting for you
  - when a check-up finds a new problem
  
  You can set quiet hours.
- **Menu-bar Orrery.** The Orrery mark sits in the menu bar with how many agents are working. From it you can see each agent's status, set a quick status for one agent or everyone, open a chat, or restart the gateway. Closing the window keeps Orrery running there; you can turn that off.
- **Routine editor.** **+ New routine** and **Edit** on every routine: name, schedule (with presets), instructions, and where the result goes. You can also delete a routine. It all goes through Hermes' own `hermes cron` commands.
- **Chat.** A new Chat page to message any agent without Discord. It keeps the same Hermes session, so the agent remembers the conversation, and shows tokens and cost for each reply.
- **Cost by agent and routine.** Usage shows the last 7 days by agent and by routine (runs, per run, total) and compares with the week before. Routines show their 7-day cost too.
- **Health check-ups.** Every 15 minutes Orrery checks for:
  - the gateway being down
  - the status service being off
  - a missing plugin
  - **a folder setting pointing to a folder that no longer exists** (like a renamed vault), with a picker to choose the right one
  - two agents sharing one bot token
  - a routine that failed
  - macOS blocking a job ("Operation not permitted"), with a button that opens Full Disk Access
  - iCloud files that aren't downloaded, with a button to download them
  - low disk space
- **Fixed:** after closing an agent's drawer, its label no longer stays stuck to the planet. The planet on "Add a new agent" now rides its ring exactly.
- **New commands:** `orrery chat NAME "hi"`, `orrery costs`, `orrery checkup`.

## 0.7.1 — 2026-12-15
- **Agents and Personas are one page.** Each agent's card shows:
  - its role, which you can edit right there and which saves as you type
  - its model and platforms
  - a preview of its persona: click it (or press Edit persona) to edit the SOUL.md
  - its setup
  
  The page has a new feather icon in the sidebar.
- **Fixed:** agents on an **Auto** ring showed as not fully set up. Auto now counts as being in orbit.
- **Small windows:** the sidebar stays slim and nothing gets cut off. The collapse button goes away, and the green dot at the bottom opens the full sidebar over the page (so does ⌘B). Very short windows scroll the sidebar instead of clipping it.
- The token sparkline sits next to its label instead of across the numbers, and the plan line reads "26% of daily limit".
- The little planet on "Add a new agent" now follows its ring.
- **Website:** the version pill is stamped with the app's version on every build. It also checks GitHub for the newest release, or for a newer tag while that release is still building.
- **Credits:** designed by Apoji Studios, alongside Apoji Instruments, Apoji Delegraphics and Apoji Group.

## 0.7.0 — 2026-12-13
- **New Agents page.** *Found in Hermes* lists every agent with what's set up and what's missing: platform, role, persona, default statuses, orbit spot and the Orrery plugin. **New agent** walks you through five steps:
  - Who it is: name, role, persona, and optionally copying the model from another agent.
  - Where it talks: every chat platform your Hermes supports, each with its own steps.
  - Default statuses.
  - Orbit: which ring and where around it.
  - Review: Orrery makes the Hermes profile and saves everything.
- **Every Hermes platform.** The platform list is read from your installed Hermes (its platform plugins), so new platforms appear without an Orrery update. Discord and Telegram tokens are checked before saving, and Discord gives you an invite link with the right permissions. Allowed users and home channel can be copied from another agent. Tokens never are.
- **Tokens stay safe.** They're written straight into the agent's own `.env` (readable only by you), never shown again, and never logged. The phone app can't add agents or save tokens.
- **Your rings.** Settings → Orbit lets you rename rings, add up to six, reorder them, and choose each agent's ring and its place around it. This also works in the terminal app and with `orrery rings`.
- **Zoom.** Click a planet and the orbit zooms in on it and follows it. Close the drawer or press Esc to zoom back out.
- **Roles no longer save mid-word.** A role saves 2.5 seconds after you stop typing, or when you leave the box or press Enter. The Personas page doesn't refresh while you're typing in it.
- **New commands:** `orrery new`, `orrery platforms`, `orrery connect`, `orrery rings`.
- **Branding:** Orrery is an Apoji Instruments project, made by Apoji Delegraphics, © 2026 Apoji Group. This now shows in the app's About, the sidebar, Settings, the terminal, the website, the README and the LICENSE.

## 0.6.2 — 2026-12-13
- **Connect your phone once.** The phone remembers its connection when you close it or switch apps (kept in three places on the phone, including the address used by Add to Home Screen). If your computer is briefly out of reach it shows "Reconnecting…" and keeps trying instead of asking you to connect again.
- **The connect screen says exactly what to type:** the Address and Key from Orrery → Phone, or paste the whole phone link.
- **Phone page:** shows the Address and Key to type (with Show and Copy), and a Disconnect section: Stop sharing, or New key (signs out every phone).
- New keys are easy to type on a phone: six groups of four letters and digits, no look-alike characters.

## 0.6.1 — 2026-12-13
- The phone app's files are versioned, so phones load the new version instead of an old cached copy.
- The Phone page says when Tailscale is installed but turned off or signed out.
- Orrery keeps a small Tailscale check (no keys) in ~/.hermes/orrery/state/_tailscale.json for troubleshooting.

## 0.6.0 — 2026-12-13
- **Phone setup without Terminal:** a new Phone page walks you through it (Orrery running → Tailscale → Share → scan the QR code). Sharing is one button, and if Tailscale needs Serve/HTTPS switched on, Orrery gives you the link to do it.
- **Phone key fixed:** the phone app sends its key in a second header that proxies can't drop, explains what went wrong when a key is refused (and logs it on your computer), and can tell "can't reach your computer" from "wrong key".
- **Fixed:** pressing Search left the window empty.
- **New website:** not a preview any more. Shows the latest release, downloads the right file for your computer, and walks through features, phone, set-up and the terminal with fresh screenshots. Old preview pages redirect.
- The terminal orbit legend points to the Settings tab for rings.

## 0.5.0 — 2026-12-13
- **More of a Hermes dashboard:** new Activity page (recent conversations across every agent, live ones marked), Run now / Pause / Resume on routines, Restart gateway on Health, and a ⌘K command palette to jump to any page or agent or run an action. The status drawer shows each agent's tokens today, presence, role, next routine and recent conversations.
- **The terminal does everything the app does:** new tabs (Activity, Usage with plan limits, Personas, Logs, Settings; `x`/`p`/`u` on Routines) and commands (`orrery activity`, `usage`, `limits`, `personas`, `logs -f`, `settings`, `gateway`, `phone`, `routines run|pause|resume`).
- **Plan limits and gateway status now come from inside Hermes.** The orrery-agent plugin reports them every few minutes, so they no longer depend on `hermes usage` (which has no Nous Portal support) or on parsing command output.
- **Phone:** `orrery phone --share` / `--link`, and the Settings page explains the Tailscale-inside-the-app path on macOS.
- Settings save as you change them. Routines show where they deliver in plain words. A diagnostics snapshot (no secrets) is written to ~/.hermes/orrery/diagnostics.json.
- `scripts/make-demo.py` builds a pretend Hermes home with made-up agents for trying Orrery and taking screenshots.

## 0.4.2 — 2026-12-12
- **Idle really shows now.** Statuses go out through each agent's own Discord connection inside Hermes (the orrery-agent plugin), so there's one bot session and Discord shows the idle moon. Orrery only opens its own connection for agents where that isn't available.
- **Gateway card** reads Hermes' own gateway_state.json (with uptime) instead of guessing from `hermes gateway status`.
- **Plan limits** for Nous Portal are read through Hermes' own account code (what `/usage` shows), including the monthly spend cap. `hermes usage` is still used for other providers.
- **Phone:** a Share with my phone button runs `tailscale serve` for you (finds Tailscale inside Tailscale.app on a Mac).
- Health and the System feed show how often Hermes had to restart each bot's Discord connection today.
- Installing the app restarts the status service so it always runs the new version.

## 0.4.1 — 2026-12-12
- **Plan limits** on the Usage page: today / this week / this month with reset times, plus top-up credits, straight from your provider (Nous Portal and others) via `hermes usage --json`. The Tokens today card shows how much of today's plan you've used.
- Test values that look like tokens are assembled at run time, so GitHub's secret scanning doesn't block pushes.

## 0.4.0 — 2026-12-12
- **All the pages are back:** Statuses (every agent at a glance, set one status for everyone), Personas (role, model and SOUL.md, editable with automatic backups), Usage (tokens and cost today and over 7 days, by hour and by agent, read from Hermes' own records), Logs (gateway, agent, errors and Orrery logs with secrets blanked out) and Settings.
- **Idle is back:** agents show online while working and for a while after, then idle (the moon). Both looks and the delay are in Settings; the delay is imported from live-status.
- System page: Gateway, Tokens today (with sparkline), Handoffs and Next routine cards, an "In orbit" list with roles and tokens, and a feed of handoffs and alerts.
- Pages scroll properly (Health no longer cuts off); the phone tab bar scrolls sideways.

## 0.3.0 — 2026-12-12
- **Statuses really go live on Discord.** Fixed the certificate error that stopped the standalone build from connecting to Discord, and the status service now reconnects on its own and reports problems instead of failing quietly.
- **Hand control to Orrery** from the app: one button switches off the older live-status plugin (now found by its real plugin name), starts the status service and restarts your agents. Same as `orrery setup --replace-live-status --restart`.
- The agent tool is now `orrery_status`, so it no longer clashes with live-status's `set_status`.
- **New orbit:** fills the window; every agent is its own textured, sun-lit, spinning planet (gas giants, ringed, rocky, ice, storm worlds) with moons and trails.
- The status editor is a drawer that opens when you pick a planet and closes with × or Esc; the sidebar collapses to icons (⌘B).
- **Phone and web app** on GitHub Pages (`/app`): the same app in your browser, connecting to your computer privately through Tailscale. Includes a demo with made-up agents.
- The status service also serves the phone app on 127.0.0.1:9230 (share it with `tailscale serve --bg 9230`).

## 0.2.0 — 2026-12-11
- **Desktop app** for macOS (Apple Silicon + Intel), Windows and Linux: live orbit of your agents, status editor (custom status with a timer, editable default rotation, rotation speed), routines, handoffs and health. Ships with the Orrery engine built in.
- **Shows what's really live:** reads what's on Discord right now, including from the older live-status plugin, and says plainly when that plugin, not Orrery, is in control.
- Planets are spread evenly around each ring; bundled fonts (works offline); finds `hermes`/`orrery` even when opened from the Dock.
- Release builds now produce installers (DMG, Setup.exe, AppImage, .deb) plus the terminal app for each system.

## 0.1.0 — 2026-12-11
First preview.
- Terminal app: orbit view, agents, statuses, routines, handoffs and health tabs
- Statuses: editable default rotation, timed custom status, live task priority
- Status daemon: Discord custom status, Telegram short description
- `orrery-agent` Hermes plugin: `set_status` tool and automatic task status
- `orrery setup` for macOS, Linux and Windows (plugin install, live-status migration, background service)
- Standalone builds for macOS (Apple Silicon + Intel), Windows and Linux via GitHub Releases
- Local token-protected API (`orrery serve`)
