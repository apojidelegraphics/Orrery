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

BRASS, GOLD, SKY, MINT, ROSE, LAV, AMBER, MUTE, DIM = ("#d9b26f", "#f3d9a4", "#8fb8ff", "#7fe0c2",
                                                      "#f29bb0", "#b9a4ff", "#ffbf69", "#8b92a8", "#5d6580")
PALETTE = [AMBER, SKY, ROSE, LAV, MINT, "#6aa6ff", "#ffd166", "#f7b6c6", "#9be7ff", "#c3f584"]
KIND = {"task": ("> working", SKY), "custom": ("* custom", GOLD), "default": ("· default", DIM), "none": ("  —", DIM)}
DURATIONS = [("30m", "30m"), ("1h", "1h"), ("2h", "2h"), ("4h", "4h"), ("tonight", "tonight"), ("no end", "")]


def color_for(i: int) -> str:
    return PALETTE[i % len(PALETTE)]


# ---------------------------------------------------------------- orbit
class Orbit(Widget, can_focus=True):
    """Agents as planets on three rings around you. ←→ picks a planet."""
    BINDINGS = [Binding("left", "app.pick(-1)", "Prev planet", show=False),
                Binding("right", "app.pick(1)", "Next planet", show=False)]
    selected = reactive(0)
    tick = reactive(0.0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.agents: List[Agent] = []
        self.statuses = {}
        self._orbit_cfg = {}
        self.t0 = time.time()

    def on_mount(self) -> None:
        self.set_interval(0.25, self._step)

    def _step(self) -> None:
        self.tick = time.time() - self.t0

    def ring_of(self, name: str, i: int, n: int) -> int:
        rings = self._orbit_cfg
        for k, idx in (("inner", 0), ("middle", 1), ("outer", 2)):
            if name in (rings.get(k) or []):
                return idx
        if n <= 3:
            return min(i, 2)
        return 0 if i < 2 else (1 if i < 5 else 2)

    def set_agents(self, agents, statuses) -> None:
        from .info import config
        self._orbit_cfg = config().get("orbit") or {}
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
        rings = [(0.36, "#3b4566"), (0.66, "#2e3753"), (0.98, "#283048")]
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
            speed = (0.05, 0.03, 0.018)[ring] * (1.8 if st and st.kind == "task" else 1)
            mates = [j for j, b in enumerate(self.agents) if self.ring_of(b.name, j, n) == ring]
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
class OrreryApp(App):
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
    """
    BINDINGS = [
        Binding("0", "tab('orbit')", "Orbit"), Binding("1", "tab('agents')", "Agents"),
        Binding("2", "tab('statuses')", "Statuses"), Binding("3", "tab('routines')", "Routines"),
        Binding("4", "tab('handoffs')", "Handoffs"), Binding("5", "tab('health')", "Health"),
        Binding("s", "edit_selected", "Set status"), Binding("r", "reload", "Refresh"),
        Binding("q", "quit", "Quit"),
    ]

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
                yield DataTable(id="rttable", cursor_type="row")
            with TabPane("Handoffs", id="handoffs"):
                yield DataTable(id="hotable", cursor_type="row")
            with TabPane("Health", id="health_t"):
                yield Static(id="health")
        yield Footer()

    def on_mount(self) -> None:
        self.reload()
        self.set_interval(5, self.reload)
        if self.start_tab == "orbit":
            self.query_one(Orbit).focus()
        self.query_one("#agtable", DataTable).add_columns("Agent", "Platforms", "Status", "", "Left")
        self.query_one("#rttable", DataTable).add_columns("Next", "Agent", "Routine", "Schedule", "Last", "Deliver")
        self.query_one("#hotable", DataTable).add_columns("Status", "From", "To", "Task")
        self.reload_tables()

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
        t.append("inner · middle · outer — set them in\n~/.hermes/orrery/config.json (\"orbit\")\n", MUTE)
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
        rt = self.query_one("#rttable", DataTable)
        rt.clear()
        for r in routines():
            rt.add_row(r.next_run.strftime("%a %H:%M") if r.next_run and r.enabled else Text("paused", style=DIM),
                       r.agent, r.name + (" (gated)" if r.gated else ""), r.schedule,
                       Text(r.last_status or "—", style=MINT if r.last_status == "ok" else AMBER), r.deliver)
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
        self.query_one("#health", Static).update(t)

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
        if ev.key == "delete" and self.focused is self.query_one("#defs", ListView) and self.cur:
            i = self.query_one("#defs", ListView).index
            if i is not None:
                store.remove_default(self.cur, i)
                self._editor()

    # ---------- actions
    def action_tab(self, tab: str) -> None:
        if isinstance(self.focused, Input):
            return
        self.query_one(TabbedContent).active = "health_t" if tab == "health" else tab
        if tab == "orbit":
            self.query_one(Orbit).focus()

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
