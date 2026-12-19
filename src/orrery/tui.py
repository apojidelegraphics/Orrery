"""The terminal app. `orrery` or `orrery orbit`."""
from __future__ import annotations

import math
import time
from datetime import datetime
from typing import List, Optional

from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import (Button, DataTable, Footer, Input, Label, ListItem, ListView, Static,
                             TabbedContent, TabPane)

from . import __version__, store
from .agents import SHORT, Agent, discover
from .durations import human_left, parse_until
from .tui_more import MORE_BINDINGS, MORE_CSS, MORE_TABS, MoreMixin

BRASS, GOLD, SKY, MINT, ROSE, LAV, AMBER, MUTE, DIM = ("#d9b26f", "#f3d9a4", "#8fb8ff", "#7fe0c2",
                                                      "#f29bb0", "#b9a4ff", "#ffbf69", "#8b92a8", "#5d6580")
PALETTE = [AMBER, SKY, ROSE, LAV, MINT, "#6aa6ff", "#ffd166", "#f7b6c6", "#9be7ff", "#c3f584"]
KIND = {"task": ("> working", SKY), "custom": ("* custom", GOLD), "default": ("· default", DIM), "none": ("  —", DIM)}
DURATIONS = [("30m", "30m"), ("1h", "1h"), ("2h", "2h"), ("4h", "4h"), ("tonight", "tonight"), ("no end", "")]


def color_for(i: int) -> str:
    return PALETTE[i % len(PALETTE)]


# ---------------------------------------------------------------- orbit
class Orbit(Widget, can_focus=True):
    """Agents as planets on your rings around you. ←→ picks a planet."""
    BINDINGS = [Binding("left", "app.pick(-1)", "Prev planet", show=False),
                Binding("right", "app.pick(1)", "Next planet", show=False)]
    selected = reactive(0)
    tick = reactive(0.0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.agents: List[Agent] = []
        self.statuses = {}
        self._orbit_cfg = {}
        self._rings = []
        self.t0 = time.time()

    def on_mount(self) -> None:
        self.set_interval(0.25, self._step)

    def _step(self) -> None:
        self.tick = time.time() - self.t0

    def ring_of(self, name: str, i: int, n: int) -> int:
        from .orbit import ring_index
        return ring_index(name, i, n, self._rings or [{"id": "inner"}, {"id": "middle"}, {"id": "outer"}], self._orbit_cfg)

    def set_agents(self, agents, statuses) -> None:
        from .info import config
        from .orbit import placement, rings
        c = config()
        self._orbit_cfg, self._rings = placement(c), rings(c)
        self.agents, self.statuses = agents, statuses
        self.refresh()

    def render(self) -> Text:
        W, H = max(self.size.width, 20), max(self.size.height, 8)
        grid = [[(" ", "")] * W for _ in range(H)]

        def put(x, y, ch, st):
            if 0 <= x < W and 0 <= y < H:
                grid[y][x] = (ch, st)

        cx, cy = W // 2, H // 2
        R = min((W - 4) / 2.3, (H - 2) * 1.05)          # characters are ~2x taller than wide
        NR = max(1, len(self._rings) or 3)
        cols = ("#3b4566", "#343e5c", "#2e3753", "#2b334d", "#283048", "#252c42")
        rings = [((0.36 + 0.62 * k / (NR - 1)) if NR > 1 else 0.66, cols[k % len(cols)]) for k in range(NR)]
        for frac, col in rings:
            rx, ry = R * frac * 1.15, R * frac * 0.5
            steps = int(rx * 8) + 40
            for i in range(steps):
                a = 2 * math.pi * i / steps
                x, y = round(cx + rx * math.cos(a)), round(cy + ry * math.sin(a))
                if 0 <= y < H and 0 <= x < W and grid[y][x][0] == " ":
                    put(x, y, "·", col)
        for dx, ch in ((-1, "("), (0, "✦"), (1, ")")):
            put(cx + dx, cy, ch, f"bold {GOLD}")
        for i, ch in enumerate("you"):
            put(cx - 1 + i, cy + 1, ch, MUTE)
        n = len(self.agents)
        placed = []
        for i, a in enumerate(self.agents):
            st = self.statuses.get(a.name)
            ring = self.ring_of(a.name, i, n)
            frac = rings[ring][0]
            rx, ry = R * frac * 1.15, R * frac * 0.5
            speed = 0.05 * (0.36 ** (ring / max(1, NR - 1))) * (1.8 if st and st.kind == "task" else 1)
            order = (self._orbit_cfg.get((self._rings[ring] if ring < len(self._rings) else {}).get("id", "")) or [])
            mates = sorted([j for j, b in enumerate(self.agents) if self.ring_of(b.name, j, n) == ring],
                           key=lambda j: order.index(self.agents[j].name) if self.agents[j].name in order else 1e6 + j)
            base = (mates.index(i) / len(mates)) * 2 * math.pi + ring * 1.1   # spread evenly around the ring
            ang = base + self.tick * speed
            x, y = round(cx + rx * math.cos(ang)), round(cy + ry * math.sin(ang))
            col = color_for(i)
            sel = i == self.selected
            ch = "◉" if sel else ("●" if st and st.kind != "none" else "○")
            put(x, y, ch, f"bold {col}")
            if st and st.kind == "task":                 # a short trail behind working planets
                for k in range(1, 4):
                    a2 = ang - k * (1.3 / max(rx, 1))
                    tx, ty = round(cx + rx * math.cos(a2)), round(cy + ry * math.sin(a2))
                    if grid[ty][tx][0] in " ·" if 0 <= ty < H and 0 <= tx < W else False:
                        put(tx, ty, "∙", col)
            label = a.title + (" *" if st and st.kind == "custom" else "")
            lx = x + 2 if x >= cx else x - 1 - len(label)
            if lx < 0:
                lx = x + 2
            if lx + len(label) >= W:
                lx = x - 1 - len(label)
            style = f"bold {GOLD}" if sel else col
            for j, c2 in enumerate(label):
                put(lx + j, y, c2, style)
            placed.append((x, y))
        out = Text()
        for y in range(H):
            run, style = "", None
            for ch, st in grid[y]:
                if st != style and run:
                    out.append(run, style or None)
                    run = ""
                style = st
                run += ch
            if run:
                out.append(run, style or None)
            if y < H - 1:
                out.append("\n")
        return out


# ---------------------------------------------------------------- app
class OrreryApp(MoreMixin, App):
    TITLE = "Orrery"
    CSS = f"""
    Screen {{ background: #0b0f18; color: #e6e2d8; }}
    #top {{ height: 1; padding: 0 1; background: #0b0f18; }}
    TabbedContent {{ height: 1fr; }}
    Tabs {{ background: #0b0f18; }}
    Tab {{ color: {MUTE}; }}
    Tab.-active, Tabs:focus Tab.-active {{ color: {GOLD}; background: #0b0f18; text-style: bold; }}
    Tab:hover {{ background: #161b29; }}
    Underline > .underline--bar {{ color: {BRASS}; background: #222941; }}
    #orbitpane {{ layout: horizontal; }}
    Orbit {{ width: 1fr; height: 1fr; }}
    #legend {{ width: 52; padding: 1 1 0 2; border-left: solid #222941; }}
    DataTable {{ background: #0b0f18; height: 1fr; }}
    DataTable > .datatable--header {{ background: #0b0f18; color: {MUTE}; }}
    DataTable > .datatable--cursor {{ background: #1b2233; }}
    #statuspane {{ layout: horizontal; }}
    #agentlist {{ width: 26; border-right: solid #222941; background: #0b0f18; }}
    ListView > ListItem.--highlight {{ background: #1b2233; }}
    #editor {{ padding: 0 2; width: 1fr; }}
    .h {{ color: {MUTE}; margin-top: 1; }}
    #now {{ margin-top: 1; height: auto; }}
    Input {{ background: #070a11; border: tall #2a3147; }}
    Input:focus {{ border: tall {BRASS}; }}
    #durs {{ height: 1; }}
    #durs Button, #acts Button {{ min-width: 9; height: 1; margin-right: 1; background: #161b29; border: none; color: {MUTE}; }}
    #durs Button:focus, #acts Button:focus {{ text-style: bold; color: #e6e2d8; }}
    #durs Button.-on {{ background: {BRASS}; color: #1a1408; text-style: bold; }}
    #acts {{ height: 1; margin-top: 1; }}
    #set {{ background: {BRASS}; color: #1a1408; text-style: bold; }}
    #defs {{ height: auto; max-height: 12; background: #0b0f18; border: none; }}
    #addrow {{ height: 3; }}
    #health {{ padding: 1 2; }}
    #usage, #soul, #logbox {{ padding: 1 2; }}
    #perspane {{ layout: horizontal; }}
    #pertable {{ width: 60%; }}
    #soulwrap {{ width: 1fr; border-left: solid #222941; }}
    #logbar, #setbar {{ height: 3; padding: 0 1; }}
    #logbar Input {{ width: 40; }}
    #logsrc {{ width: 1fr; padding: 1 1; color: {MUTE}; }}
    #settings {{ padding: 1 2; }}
    #settings Input {{ width: 30; }}
    #settings Label {{ margin-top: 1; color: {MUTE}; }}
    #savesettings {{ margin-top: 1; background: {BRASS}; color: #1a1408; text-style: bold; height: 3; }}
    #rthint {{ height: 1; padding: 0 1; color: {MUTE}; }}
    #chainbox {{ height: auto; max-height: 8; padding: 0 1; }}
    """ + MORE_CSS
    BINDINGS = [
        Binding("0", "tab('orbit')", "Orbit"), Binding("1", "tab('agents')", "Agents"),
        Binding("2", "tab('statuses')", "Statuses"), Binding("3", "tab('routines')", "Routines"),
        Binding("4", "tab('handoffs')", "Handoffs"), Binding("5", "tab('activity')", "Activity"),
        Binding("6", "tab('usage')", "Usage"), Binding("7", "tab('personas')", "Personas"),
        Binding("8", "tab('logs')", "Logs"), Binding("9", "tab('health')", "Health"),
        Binding("comma", "tab('settings')", "Settings"),
        Binding("s", "edit_selected", "Set status"), Binding("r", "reload", "Refresh"),
        Binding("q", "quit", "Quit"),
    ] + MORE_BINDINGS

    def __init__(self, start_tab: str = "orbit"):
        super().__init__()
        self.start_tab = start_tab
        self.agents: List[Agent] = []
        self.statuses = {}
        self.cur: Optional[str] = None
        self.dur = "2h"

    # ---------- layout
    def compose(self) -> ComposeResult:
        yield Static(id="top")
        with TabbedContent(initial=self.start_tab):
            with TabPane("Orbit", id="orbit"):
                with Horizontal(id="orbitpane"):
                    yield Orbit(id="orb")
                    yield Static(id="legend")
            yield from self.chat_pane()
            with TabPane("Agents", id="agents"):
                yield DataTable(id="agtable", cursor_type="row", zebra_stripes=False)
            with TabPane("Statuses", id="statuses"):
                with Horizontal(id="statuspane"):
                    yield ListView(id="agentlist")
                    with VerticalScroll(id="editor"):
                        yield Static(id="now")
                        yield Label("Custom status", classes="h")
                        yield Input(placeholder="What should it say? (Enter to set)", id="custom", max_length=128)
                        yield Label("Keep it for", classes="h")
                        with Horizontal(id="durs"):
                            for label, val in DURATIONS:
                                yield Button(label, id=f"d_{label.replace(' ', '_')}", classes="-on" if val == self.dur else "")
                        with Horizontal(id="acts"):
                            yield Button("Set status", id="set")
                            yield Button("Clear", id="clear")
                        yield Label("Default rotation  (Delete removes the highlighted one)", classes="h")
                        yield ListView(id="defs")
                        with Horizontal(id="addrow"):
                            yield Input(placeholder="Add a default status…", id="adddef", max_length=128)
            with TabPane("Routines", id="routines"):
                yield Static("x run now · p pause · u resume (on the highlighted routine)", id="rthint")
                yield DataTable(id="rttable", cursor_type="row")
                yield Static(id="chainbox")
            with TabPane("Handoffs", id="handoffs"):
                yield DataTable(id="hotable", cursor_type="row")
            with TabPane("Activity", id="activity"):
                yield DataTable(id="acttable", cursor_type="row")
            with TabPane("Usage", id="usage_t"):
                with VerticalScroll():
                    yield Static(id="usage")
            with TabPane("Personas", id="personas"):
                with Horizontal(id="perspane"):
                    yield DataTable(id="pertable", cursor_type="row")
                    with VerticalScroll(id="soulwrap"):
                        yield Static(id="soul")
            with TabPane("Logs", id="logs"):
                with Horizontal(id="logbar"):
                    yield Input(placeholder="Filter (agent name or text)", id="logq")
                    yield Static(id="logsrc")
                with VerticalScroll(id="logscroll"):
                    yield Static(id="logbox")
            yield from self.more_panes()
            with TabPane("Health", id="health_t"):
                with VerticalScroll():
                    yield Static(id="health")
            with TabPane("Settings", id="settings_t"):
                with VerticalScroll(id="settings"):
                    yield Label("While working, bots show  (online · idle · dnd · invisible)")
                    yield Input(id="s_working")
                    yield Label("When not working, bots show")
                    yield Input(id="s_idle")
                    yield Label("Switch after this many quiet minutes")
                    yield Input(id="s_idle_after")
                    yield Label("Default statuses rotate every (minutes)")
                    yield Input(id="s_rotate")
                    yield Label("Rings, inside out (comma-separated names, up to 6)")
                    yield Input(id="s_rings")
                    yield Label("Who sits where  (e.g.  Core: atlas, mira; Specialists: wren)")
                    yield Input(id="s_orbit")
                    yield Label("Handoffs folder")
                    yield Input(id="s_handoffs")
                    yield Button("Save settings", id="savesettings")
                    yield Static(id="setinfo")
        yield Footer()

    def on_mount(self) -> None:
        self.reload()
        self.set_interval(5, lambda: self._steady(self.reload))
        if self.start_tab == "orbit":
            self.query_one(Orbit).focus()
        self.query_one("#agtable", DataTable).add_columns("Agent", "Platforms", "Status", "", "Left")
        self.query_one("#rttable", DataTable).add_columns("Next", "Agent", "Routine", "Schedule", "Last", "Deliver")
        self.query_one("#hotable", DataTable).add_columns("Status", "From", "To", "Task")
        self.query_one("#acttable", DataTable).add_columns("When", "Agent", "Conversation", "Where", "Msgs", "Tokens")
        self.query_one("#pertable", DataTable).add_columns("Agent", "Role", "Model", "Platforms")
        self.reload_tables()
        self._load_settings()
        self.set_interval(5, lambda: self._steady(self._live_views))
        self.more_mount()

    def _steady(self, fn) -> None:
        """1.1.1: a refresh that hits a broken file or a busy database shows one note and tries again next time,
        instead of closing the terminal app."""
        try:
            fn()
            self._steady_err = None
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {str(e)[:120]}"
            if getattr(self, "_steady_err", None) != msg:
                self._steady_err = msg
                self.notify(f"Couldn't refresh ({msg}). Trying again in a few seconds.", severity="warning")

    # ---------- data
    def reload(self) -> None:
        self.agents = discover()
        data = store.load()
        self.statuses = {a.name: store.resolve(a.name, data=data) for a in self.agents}
        orb = self.query_one(Orbit)
        orb.set_agents(self.agents, self.statuses)
        if self.agents and orb.selected >= len(self.agents):
            orb.selected = 0
        self._top()
        self._legend()
        self._agentlist()
        if self.cur:
            self._editor(refresh_inputs=False)

    def action_reload(self) -> None:
        self.reload()
        self.reload_tables()
        self.notify("Refreshed")

    def _top(self) -> None:
        from .daemon import heartbeat
        plats = sorted({p for a in self.agents for p in a.platforms})
        b = heartbeat()
        t = Text()
        t.append(" ◎ ", BRASS)
        t.append("orrery", "bold")
        t.append(f" v{__version__}   ", MUTE)
        for p in plats:
            t.append("● ", MINT)
            t.append(p.capitalize() + "  ")
        from .live import legacy_active
        t.append("   statuses: ", MUTE)
        if b and b["alive"]:
            t.append("Orrery", MINT)
        elif legacy_active():
            t.append("old live-status plugin (run orrery setup --replace-live-status)", AMBER)
        else:
            t.append("not synced (daemon off)", AMBER)
        t.append(f"   {len(self.agents)} agents", MUTE)
        aw = self.away_text()
        if aw:
            t.append(aw)
        self.query_one("#top", Static).update(t)

    def _legend(self) -> None:
        orb = self.query_one(Orbit)
        t = Text()
        t.append("── In orbit ─────────────────────────\n", DIM)
        for i, a in enumerate(self.agents):
            st = self.statuses[a.name]
            lab, col = KIND[st.kind]
            sel = i == orb.selected
            t.append("◉ " if sel else "● ", color_for(i))
            t.append(f"{a.title:<10}", f"bold {GOLD}" if sel else "")
            t.append(f"{lab:<10}", col)
            txt = st.text if len(st.text) <= 24 else st.text[:23] + "…"
            t.append(txt + "\n")
        if self.agents:
            a = self.agents[orb.selected]
            st = self.statuses[a.name]
            t.append("\n── Selected ─────────────────────────\n", DIM)
            t.append(a.title, f"bold {GOLD}")
            t.append("  " + " ".join(SHORT.get(p, p) for p in a.platforms) + "\n", MUTE)
            from .live import shown
            lv = shown(a.name)
            if lv and lv["text"] != st.text:
                t.append("live now: ", MUTE)
                t.append(lv["text"] + "\n", MINT)
                t.append("orrery:   ", MUTE)
            t.append(st.text or "(no status)")
            t.append("\n")
            if st.kind == "custom":
                t.append(f"{human_left(st.until)} left, then defaults\n", MUTE)
            elif st.next_default and st.next_default != st.text:
                t.append(f"next: {st.next_default}\n", MUTE)
        t.append("\n── Rings ────────────────────────────\n", DIM)
        from .orbit import rings as _rings
        t.append(" · ".join(r["name"].lower() for r in _rings()) + "\n", MUTE)
        t.append("inside out · rename or add rings in Settings (press ,)\n", DIM)
        t.append("\n←→ pick planet   s set status\n", MUTE)
        self.query_one("#legend", Static).update(t)

    def _agentlist(self) -> None:
        lv = self.query_one("#agentlist", ListView)
        names = [a.name for a in self.agents]
        if [getattr(i, "agent_name", None) for i in lv.children] != names:
            lv.clear()
            for i, a in enumerate(self.agents):
                it = ListItem(Label(Text.assemble(("● ", color_for(i)), a.title)))
                it.agent_name = a.name
                lv.append(it)
            if self.cur is None and self.agents:
                self.cur = self.agents[0].name
                self._editor()

    def reload_tables(self) -> None:
        from .info import handoffs, health, routines
        at = self.query_one("#agtable", DataTable)
        at.clear()
        for i, a in enumerate(self.agents):
            st = self.statuses[a.name]
            lab, col = KIND[st.kind]
            at.add_row(Text(a.title, style=f"bold {color_for(i)}"), " ".join(SHORT.get(p, p) for p in a.platforms),
                       Text(lab, style=col), st.text, human_left(st.until) if st.kind == "custom" and st.until else "")
        from .info import deliver_label, routine_ok, status_words
        rt = self.query_one("#rttable", DataTable)
        rt.clear()
        self._routines = routines()
        for r in self._routines:
            rt.add_row(r.next_run.strftime("%a %H:%M") if r.next_run and r.enabled else Text("paused", style=DIM),
                       r.agent, r.name + (" (gated)" if r.gated else ""), r.schedule,
                       Text(status_words(r.last_status, r.last_run) or "not run yet", style=MINT if routine_ok(r.last_status) else (AMBER if r.last_status else DIM)),   # 1.0.1
                       deliver_label(r.deliver))
        ht = self.query_one("#hotable", DataTable)
        ht.clear()
        col = {"open": SKY, "done": MINT, "declined": ROSE}
        for h in handoffs():
            ht.add_row(Text(h.status, style=col.get(h.status, MUTE)), h.sender, h.receiver, h.title)
        t = Text()
        for c in health():
            t.append(" ✓ " if c.ok else (" ○ " if c.ok is None else " ✗ "), MINT if c.ok else (DIM if c.ok is None else ROSE))
            t.append(f"{c.name:<36}")
            t.append(c.detail + "\n", MUTE)
        t.append(self.health_extra())
        self.query_one("#health", Static).update(t)
        self.query_one("#chainbox", Static).update(self.chains_text())

    # ---------- activity / usage / personas / logs / settings
    def _live_views(self) -> None:
        tab = self.query_one(TabbedContent).active
        if tab == "activity":
            self._activity()
        elif tab == "usage_t":
            self._usage()
        elif tab == "logs":
            self._logs()

    def _activity(self) -> None:
        from .activity import recent
        t = self.query_one("#acttable", DataTable)
        t.clear()
        for r in recent(80, 3):
            tok = r["tokens"]
            t.add_row(datetime.fromtimestamp(r["at"]).strftime("%a %H:%M"), r["agent"],
                      Text(("● " if r["live"] else "") + r["title"][:80], style=MINT if r["live"] else ""),
                      r["source"], str(r["messages"]), f"{tok / 1000:.0f}k" if tok >= 1000 else str(tok))

    def _usage(self) -> None:
        from .limits import plan_limits
        from .usage import summary
        U = summary()
        t = Text()
        tok = lambda n: f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1e3 else str(n)

        def bar(p, w=30, warn=True):
            p = max(0.0, min(100.0, float(p or 0)))
            n = int(round(p / 100 * w))
            c = ("#e2715f" if p >= 85 else BRASS if p >= 60 else "#5aa86a") if warn else BRASS
            t.append("━" * n, c)
            t.append("━" * (w - n), "#2a3045")
        L = plan_limits()
        t.append("Plan limits", "bold")
        t.append(f"   {L.get('plan') or L.get('provider') or ''}\n", MUTE)
        if L.get("ok"):
            for w in L.get("windows") or []:
                t.append(f"  {(w.get('label') or ''):<16}")
                bar(w.get("used_percent"))
                t.append(f"  {float(w.get('used_percent') or 0):>3.0f}% used\n")
            if L.get("spend_cap"):
                sc = L["spend_cap"]
                t.append(f"  {'Spend cap':<16}")
                bar(sc.get("used_percent"))
                t.append(f"  ${sc['spent']:,.0f} of ${sc['cap']:,.0f}\n")
            for d in L.get("details") or []:
                t.append(f"  {d['label']:<16}")
                t.append(d["value"] + "\n", GOLD)
        else:
            t.append(f"  not available: {L.get('error')}\n", AMBER)
        t.append("\nTokens", "bold")
        t.append(f"   today {tok(U['today'])} · 7 days {tok(U['week'])} · est. cost today ${U['cost_today']:.2f}\n\n", MUTE)
        h = datetime.now().hour
        mx = max(U["hourly"] + [1])
        blocks = " ▁▂▃▄▅▆▇█"
        t.append("  today by hour  ", MUTE)
        for i, v in enumerate(U["hourly"]):
            t.append(blocks[int(v / mx * 8)] if i <= h else "·", SKY if i == h else BRASS)
        t.append("\n\n")
        mxw = max([v["week"] for v in U["agents"].values()] + [1])
        for i, (n, v) in enumerate(sorted(U["agents"].items(), key=lambda kv: -kv[1]["today"])):
            t.append(f"  {n:<12}", "bold")
            t.append(f"{tok(v['today']):>6} today  ")
            bar(v["week"] / mxw * 100, 24, warn=False)
            t.append(f" {tok(v['week']):>6} / 7d   ", MUTE)
            t.append(f"{v['model'] or ''}\n", DIM)
        t.append(self.usage_extra())
        self.query_one("#usage", Static).update(t)

    def _personas(self) -> None:
        from .personas import personas
        self._pers = personas()
        pt = self.query_one("#pertable", DataTable)
        pt.clear()
        for p in self._pers:
            pt.add_row(Text(p["title"], style="bold"), Text(p["role"], style=GOLD), p["model"] or "—",
                       " ".join(SHORT.get(x, x) for x in p["platforms"]))
        self._show_soul(0)

    def _show_soul(self, i: int) -> None:
        if not getattr(self, "_pers", None):
            return
        p = self._pers[max(0, min(i, len(self._pers) - 1))]
        t = Text()
        t.append(f"{p['title']}  ", f"bold {GOLD}")
        t.append("SOUL.md  (edit: orrery personas " + p["name"] + " --edit)\n\n", MUTE)
        t.append(p["soul"] or "(no SOUL.md)")
        self.query_one("#soul", Static).update(t)

    @on(TabbedContent.TabActivated)
    def _tab_changed(self, ev) -> None:
        tid = ev.pane.id if getattr(ev, "pane", None) is not None else ""
        {"activity": self._activity, "usage_t": self._usage, "personas": self._personas,
         "logs": self._logs, "settings_t": self._load_settings}.get(tid, lambda: None)()
        self.more_activate(tid)

    # 1.1.0: handlers for the new tabs (tui_more.py)
    @on(ListView.Selected, "#chatlist")
    @on(ListView.Highlighted, "#chatlist")
    def _on_chat_pick(self, ev) -> None:
        self._chat_pick(ev)

    @on(Input.Submitted, "#chatin")
    def _on_chat_send(self, ev) -> None:
        self._chat_send(ev)

    @on(Input.Changed, "#memq")
    def _on_memq(self) -> None:
        self._memq()

    @on(DataTable.RowSelected, "#inbtable")
    def _on_inb(self, ev) -> None:
        self._inb_reply(ev)

    @on(DataTable.RowHighlighted, "#pertable")
    def _per_row(self, ev) -> None:
        self._show_soul(ev.cursor_row)

    def _logs(self) -> None:
        from .logs import read
        q = self.query_one("#logq", Input).value.strip()
        r = read("gateway", None, None, q or None, 300)
        if not r["lines"]:
            r = read("orrery", None, None, q or None, 300) if "orrery" in r["sources"] else r
        t = Text()
        for ln in r["lines"]:
            t.append(ln + "\n", "#ff8f8f" if " ERROR " in ln else AMBER if " WARNING " in ln else "#bfc4d4")
        self.query_one("#logbox", Static).update(t)
        self.query_one("#logsrc", Static).update(f"{r['source']} · {len(r['lines'])} lines · secrets blanked")
        self.query_one("#logscroll", VerticalScroll).scroll_end(animate=False)

    @on(Input.Changed, "#logq")
    def _logq(self) -> None:
        self._logs()

    def _load_settings(self) -> None:
        from .api import _settings
        st = _settings()
        vals = {"s_working": st["presence"]["working"], "s_idle": st["presence"]["idle"],
                "s_idle_after": str(st["presence"]["idle_after"]), "s_rotate": str(st["rotate_minutes"]),
                "s_rings": ", ".join(r["name"] for r in st["rings"]),
                "s_orbit": "; ".join(f"{r['name']}: {', '.join(st['orbit'].get(r['id']) or [])}" for r in st["rings"] if st["orbit"].get(r["id"])),
                "s_handoffs": st["handoffs_dir"]}
        self._rings_loaded = st["rings"]
        for k, v in vals.items():
            self.query_one(f"#{k}", Input).value = v
        from . import BRAND_LINE
        self.query_one("#setinfo", Static).update(Text(f"\nOrrery {st['version']} · phone API on 127.0.0.1:{st['api_port']} · "
                                                       f"phone setup: orrery phone --share\n{BRAND_LINE}", style=MUTE))

    @on(Button.Pressed, "#savesettings")
    def _save_settings(self) -> None:
        from .api import _save_settings
        g = lambda k: self.query_one(f"#{k}", Input).value.strip()
        split = lambda v: [x.strip() for x in v.split(",") if x.strip()]
        try:
            _save_settings({"presence": {"working": g("s_working"), "idle": g("s_idle"), "idle_after": int(g("s_idle_after") or 25)},
                            "rotate_minutes": int(g("s_rotate") or 20), "handoffs_dir": g("s_handoffs"),
                            **self._orbit_form(g("s_rings"), g("s_orbit"))})
            self.notify("Settings saved")
            self.reload()
        except (TypeError, ValueError) as e:
            self.notify(str(e), severity="error")

    def _orbit_form(self, rings_txt: str, orbit_txt: str) -> dict:
        """Ring names (kept in order; existing names keep their ids) and 'Ring: a, b; Ring2: c' placements."""
        old = {r["name"].lower(): r["id"] for r in getattr(self, "_rings_loaded", [])}
        names = [x.strip() for x in rings_txt.split(",") if x.strip()] or ["Core"]
        rings = [{"id": old.get(nm.lower(), ""), "name": nm} for nm in names]
        from .orbit import clean_rings
        rings = clean_rings(rings)
        by_name = {r["name"].lower(): r["id"] for r in rings}
        orbit: dict = {}
        for part in orbit_txt.split(";"):
            if ":" not in part:
                continue
            rn, who = part.split(":", 1)
            rid = by_name.get(rn.strip().lower())
            if not rid:
                raise ValueError(f"no ring called {rn.strip()}")
            orbit[rid] = [w.strip().lower() for w in who.split(",") if w.strip()]
        return {"rings": rings, "orbit": orbit}

    def _routine_action(self, action: str) -> None:
        from .agents import find
        from .info import routine_action
        rt = self.query_one("#rttable", DataTable)
        rows = getattr(self, "_routines", [])
        if not rows or rt.cursor_row is None or rt.cursor_row >= len(rows):
            return
        r = rows[rt.cursor_row]
        a = find(r.agent)
        if not a:
            return
        self.notify(f"{action} {r.name}…")
        ok, msg = routine_action(a, r.id, action)
        self.notify(msg, severity="information" if ok else "error")
        self.reload_tables()

    # ---------- status editor
    def _editor(self, refresh_inputs: bool = True) -> None:
        if not self.cur:
            return
        st = store.resolve(self.cur)
        lab, col = KIND[st.kind]
        t = Text()
        t.append(self.cur.capitalize(), f"bold {GOLD}")
        t.append("   now showing  ", MUTE)
        t.append(lab + "  ", col)
        t.append(st.text or "(nothing)")
        if st.kind == "custom":
            t.append(f"\n{human_left(st.until)} left · then back to defaults", MUTE)
        elif st.next_default:
            t.append(f"\nnext default (every {st.rotate_minutes}m): {st.next_default}", MUTE)
        self.query_one("#now", Static).update(t)
        dl = self.query_one("#defs", ListView)
        idx = dl.index
        dl.clear()
        for i, line in enumerate(store.defaults(self.cur), 1):
            dl.append(ListItem(Label(Text.assemble((f"{i:>2}  ", DIM), line))))
        if idx is not None:
            dl.index = min(idx, max(0, len(dl.children) - 1))

    @on(ListView.Selected, "#agentlist")
    @on(ListView.Highlighted, "#agentlist")
    def _pick_agent(self, ev) -> None:
        if ev.item is not None and getattr(ev.item, "agent_name", None):
            self.cur = ev.item.agent_name
            self._editor()

    @on(Button.Pressed, "#durs Button")
    def _dur(self, ev: Button.Pressed) -> None:
        for b in self.query("#durs Button"):
            b.remove_class("-on")
        ev.button.add_class("-on")
        label = str(ev.button.label)
        self.dur = dict(DURATIONS)[label]

    @on(Button.Pressed, "#set")
    @on(Input.Submitted, "#custom")
    def _set(self, ev=None) -> None:
        if not self.cur:
            return
        inp = self.query_one("#custom", Input)
        if not inp.value.strip():
            self.notify("Type a status first", severity="warning")
            return
        until = parse_until(self.dur)
        store.set_custom(self.cur, inp.value, until)
        inp.value = ""
        self.notify(f"{self.cur.capitalize()}: status set" + (f" for {self.dur}" if self.dur else ""))
        self.reload()
        self.reload_tables()

    @on(Button.Pressed, "#clear")
    def _clear(self) -> None:
        if self.cur:
            store.clear_custom(self.cur)
            self.notify("Custom status cleared")
            self.reload()
            self.reload_tables()

    @on(Input.Submitted, "#adddef")
    def _adddef(self, ev: Input.Submitted) -> None:
        if self.cur and ev.value.strip():
            store.add_default(self.cur, ev.value)
            ev.input.value = ""
            self._editor()

    def on_key(self, ev) -> None:
        if self.more_key(ev):
            ev.stop(); ev.prevent_default()
            return
        if self.query_one(TabbedContent).active == "routines" and not isinstance(self.focused, Input) and ev.key in ("x", "p", "u"):
            self._routine_action({"x": "run", "p": "pause", "u": "resume"}[ev.key])
            return
        if ev.key == "delete" and self.focused is self.query_one("#defs", ListView) and self.cur:
            i = self.query_one("#defs", ListView).index
            if i is not None:
                store.remove_default(self.cur, i)
                self._editor()

    # ---------- actions
    def action_tab(self, tab: str) -> None:
        if isinstance(self.focused, Input):
            return
        tid = {"health": "health_t", "usage": "usage_t", "settings": "settings_t", **MORE_TABS}.get(tab, tab)
        self.query_one(TabbedContent).active = tid
        if tab == "orbit":
            self.query_one(Orbit).focus()
        elif tab == "activity":
            self._activity()
        elif tab == "usage":
            self._usage()
        elif tab == "personas":
            self._personas()
        elif tab == "logs":
            self._logs()
        elif tab == "settings":
            self._load_settings()

    def action_pick(self, d: int) -> None:
        if not self.agents:
            return
        orb = self.query_one(Orbit)
        orb.selected = (orb.selected + d) % len(self.agents)
        orb.refresh()
        self._legend()

    def action_edit_selected(self) -> None:
        if isinstance(self.focused, Input) or not self.agents:
            return
        a = self.agents[self.query_one(Orbit).selected]
        self.cur = a.name
        tc = self.query_one(TabbedContent)
        tc.active = "statuses"
        lv = self.query_one("#agentlist", ListView)
        lv.index = [x.name for x in self.agents].index(a.name)
        self._editor()
        self.query_one("#custom", Input).focus()
