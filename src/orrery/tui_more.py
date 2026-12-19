"""1.1.0: the parts of the desktop app the terminal app was missing. Chat (your agents + Ask Orrery), Memory, Inbox,
Snapshots, Away mode, changing an agent's model, health scores, today's budget, routine chains, and the What's new
popup. Mixed into OrreryApp (tui.py); the data comes from the same modules the desktop app uses."""
from __future__ import annotations

import time
from datetime import datetime
from typing import List, Optional

from rich.console import Group
from rich.markdown import Markdown
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, ListItem, ListView, Static, TabbedContent, TabPane

BRASS, GOLD, SKY, MINT, ROSE, AMBER, MUTE, DIM = "#d9b26f", "#f3d9a4", "#8fb8ff", "#7fe0c2", "#f29bb0", "#ffbf69", "#8b92a8", "#5d6580"

MORE_CSS = f"""
#chatpane {{ layout: horizontal; }}
#chatlist {{ width: 28; border-right: solid #222941; background: #0b0f18; }}
#chatmain {{ width: 1fr; }}
#chatscroll {{ height: 1fr; padding: 0 2; }}
#chatwait {{ height: 1; padding: 0 2; color: {MUTE}; }}
#chatin {{ margin: 0 1 0 1; }}
#membar, #snapbar {{ height: 3; padding: 0 1; }}
#memq {{ width: 46; }}
#memsum, #snapinfo {{ width: 1fr; padding: 1 1; color: {MUTE}; }}
#memconf {{ height: auto; max-height: 8; padding: 0 2; }}
.hint {{ height: 1; padding: 0 1; color: {MUTE}; }}
#memtable, #inbtable, #snaptable {{ height: 1fr; }}
#snapchanges {{ height: auto; max-height: 12; padding: 0 2; }}
#chains {{ height: auto; max-height: 8; padding: 0 1; }}
WhatsNewScreen, AskScreen, ConfirmScreen {{ align: center middle; background: rgba(3, 5, 9, 0.7); }}
#wnbox, #askbox, #cfbox {{ width: 84; max-width: 95%; height: auto; max-height: 90%; padding: 1 2; background: #10141f; border: round {BRASS}; }}
#wnbody {{ height: auto; max-height: 30; }}
#wnok, #askok, #cfok {{ margin-top: 1; background: {BRASS}; color: #1a1408; text-style: bold; }}
#cfno, #askno {{ margin-top: 1; margin-left: 1; background: #161b29; color: {MUTE}; }}
#askhelp {{ color: {MUTE}; margin-top: 1; height: auto; max-height: 8; }}
"""

MORE_BINDINGS = [
    Binding("c", "tab('chat')", "Chat"), Binding("m", "tab('memory')", "Memory", show=False),
    Binding("i", "tab('inbox')", "Inbox", show=False), Binding("n", "tab('snapshots')", "Snapshots", show=False),
    Binding("a", "away", "Away"), Binding("W", "whatsnew", "What's new", show=False),
]
MORE_TABS = {"chat": "chat_t", "memory": "memory_t", "inbox": "inbox_t", "snapshots": "snap_t"}


def _ago(ts) -> str:
    try:
        s = time.time() - float(ts)
    except (TypeError, ValueError):
        return ""
    return "just now" if s < 60 else f"{int(s // 60)}m ago" if s < 3600 else f"{int(s // 3600)}h ago" if s < 86400 else f"{int(s // 86400)}d ago"


# ---------------------------------------------------------------- popups
class WhatsNewScreen(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss", "Close"), Binding("enter", "dismiss", "Close")]

    def __init__(self, releases: List[dict]):
        super().__init__()
        self.releases = releases

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("What's new in Orrery\n\n", f"bold {GOLD}")
        for r in self.releases:
            t.append(f"{r['version']}", f"bold {GOLD}"); t.append(f"  {r['date']}  ", MUTE); t.append(r["title"] + "\n", "bold")
            for it in r["items"]:
                t.append("  • ", BRASS); t.append(it.replace("`", "") + "\n")
            t.append("\n")
        t.append("Press W any time to see this again.", DIM)
        with Vertical(id="wnbox"):
            with VerticalScroll(id="wnbody"):
                yield Static(t)
            yield Button("Got it", id="wnok")

    @on(Button.Pressed, "#wnok")
    def _ok(self) -> None:
        self.dismiss()


class AskScreen(ModalScreen):
    """One line of text (a reply, a note, a model name). Returns the text, or None."""
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, value: str = "", placeholder: str = "", help: str = "", ok: str = "OK"):
        super().__init__()
        self.t, self.v, self.ph, self.help, self.ok = title, value, placeholder, help, ok

    def compose(self) -> ComposeResult:
        with Vertical(id="askbox"):
            yield Label(Text(self.t, f"bold {GOLD}"))
            yield Input(value=self.v, placeholder=self.ph, id="askin", max_length=4000)
            if self.help:
                yield Static(Text(self.help, MUTE), id="askhelp")
            with Horizontal(classes="hint"):
                yield Button(self.ok, id="askok"); yield Button("Cancel", id="askno")

    def on_mount(self) -> None:
        self.query_one("#askin", Input).focus()

    @on(Input.Submitted, "#askin")
    @on(Button.Pressed, "#askok")
    def _ok(self) -> None:
        self.dismiss(self.query_one("#askin", Input).value)

    @on(Button.Pressed, "#askno")
    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmScreen(ModalScreen):
    BINDINGS = [Binding("escape", "no", "No"), Binding("y", "yes", "Yes")]

    def __init__(self, title: str, body: str, ok: str = "Yes"):
        super().__init__()
        self.t, self.b, self.ok = title, body, ok

    def compose(self) -> ComposeResult:
        with Vertical(id="cfbox"):
            yield Label(Text(self.t, f"bold {GOLD}"))
            yield Static(Text(self.b))
            with Horizontal(classes="hint"):
                yield Button(self.ok, id="cfok"); yield Button("Cancel", id="cfno")

    @on(Button.Pressed, "#cfok")
    def action_yes(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#cfno")
    def action_no(self) -> None:
        self.dismiss(False)


# ---------------------------------------------------------------- the mixin
class MoreMixin:
    """@on handlers for these live in OrreryApp (Textual only reads @on from App subclasses)."""
    chat_who: str = "_ask"
    chat_busy: Optional[str] = None

    # ---------- panes (yielded from OrreryApp.compose)
    def chat_pane(self) -> ComposeResult:
        with TabPane("Chat", id="chat_t"):
            with Horizontal(id="chatpane"):
                yield ListView(id="chatlist")
                with Vertical(id="chatmain"):
                    with VerticalScroll(id="chatscroll"):
                        yield Static(id="chatlog")
                    yield Static(id="chatwait")
                    yield Input(placeholder="Message… (Enter sends · ctrl+k clears this chat)", id="chatin", max_length=8000)

    def more_panes(self) -> ComposeResult:
        with TabPane("Memory", id="memory_t"):
            with Horizontal(id="membar"):
                yield Input(placeholder="Search the shared facts", id="memq")
                yield Static(id="memsum")
            yield Static(id="memconf")
            yield Static("w wrong · o outdated · u undo the flag (on the highlighted fact). Orrery sends the fix to Plutarch as a handoff.", classes="hint")
            yield DataTable(id="memtable", cursor_type="row")
        with TabPane("Inbox", id="inbox_t"):
            yield Static("Enter replies as the agent's bot (asks first) · h hands it to another agent", classes="hint")
            yield DataTable(id="inbtable", cursor_type="row")
        with TabPane("Snapshots", id="snap_t"):
            with Horizontal(id="snapbar"):
                yield Static("t take one now · c what changed since · R restore (asks first)", id="snapinfo")
            yield DataTable(id="snaptable", cursor_type="row")
            yield Static(id="snapchanges")

    def more_mount(self) -> None:
        self.query_one("#memtable", DataTable).add_columns("#", "Kind", "Fact", "Sure", "Flag")
        self.query_one("#inbtable", DataTable).add_columns("When", "Agent", "Where", "Message", "")
        self.query_one("#snaptable", DataTable).add_columns("When", "Note", "Agents", "Files")
        self._chat_list()
        self.set_timer(0.6, self._whatsnew_auto)

    def more_activate(self, tid: str) -> None:
        {"chat_t": self._chat_render, "memory_t": self._memory, "inbox_t": self._inbox, "snap_t": self._snapshots}.get(tid, lambda: None)()
        if tid == "chat_t":
            self.query_one("#chatin", Input).focus()

    # ---------- What's new
    def _whatsnew_auto(self) -> None:
        from .whatsnew import mark_seen, pending
        if self.is_headless and not getattr(self, "force_whatsnew", False):   # tests drive it themselves
            return
        p = pending("tui")
        if p:
            self.push_screen(WhatsNewScreen(p), lambda _=None: mark_seen("tui"))

    def action_whatsnew(self) -> None:
        from .whatsnew import RELEASES
        self.push_screen(WhatsNewScreen(RELEASES[:3]))

    # ---------- Away mode
    def action_away(self) -> None:
        if isinstance(self.focused, Input):
            return
        from .guard import away, set_away
        on = not away().get("on")
        try:
            a = set_away(on)
        except Exception as e:  # noqa: BLE001
            self.notify(f"Away mode: {e}", severity="error"); return
        self.notify(f"Away mode on: {a.get('count', 0)} routines paused" if on else "Away mode off: routines are back", title="Away")
        self._top()

    def away_text(self) -> Optional[Text]:
        try:
            from .guard import away
            a = away()
        except Exception:  # noqa: BLE001
            return None
        return Text(f"  ☾ away · {a.get('count', 0)} paused", AMBER) if a.get("on") else None

    # ---------- Chat
    def _chat_list(self) -> None:
        lv = self.query_one("#chatlist", ListView)
        lv.clear()
        lv.append(ListItem(Label(Text("✦ Ask Orrery", f"bold {GOLD}")), id="cw__ask"))
        for i, a in enumerate(self.agents or []):
            lv.append(ListItem(Label(Text("● ", self._color(i)) + Text(a.title)), id=f"cw_{a.name}"))
        lv.index = 0 if self.chat_who == "_ask" else 1 + [a.name for a in self.agents].index(self.chat_who) if self.chat_who in [a.name for a in self.agents] else 0

    def _color(self, i: int) -> str:
        from .tui import color_for
        return color_for(i)

    def _chat_pick(self, ev) -> None:
        item = ev.item
        if not item or not item.id:
            return
        who = item.id[3:]
        if who != self.chat_who:
            self.chat_who = who
            self._chat_render()

    def _chat_render(self) -> None:
        log = self.query_one("#chatlog", Static)
        parts = []
        try:
            if self.chat_who == "_ask":
                from .ask import history
                h = history()
                parts.append(Text(f"Ask Orrery · answered by {h.get('agent')}\n", MUTE))
                parts.append(Text("Ask about your agents, routines and costs: “why did the brief fail?”, “who spent the most this week?”\n", DIM))
                for it in h.get("items", []):
                    parts.append(Text("\nYou  ", f"bold {GOLD}") + Text(_ago(it.get("at")), DIM))
                    parts.append(Text(it.get("q", "")))
                    parts.append(Text(f"\n{h.get('agent')}", f"bold {SKY if it.get('ok') else ROSE}"))
                    parts.append(Markdown(it.get("a", "")))
            else:
                from .chat import history
                h = history(self.chat_who)
                a = next((x for x in self.agents if x.name == self.chat_who), None)
                title = a.title if a else self.chat_who
                if not h.get("messages"):
                    parts.append(Text(f"Say something to {title}. It answers through Hermes, like on Discord.", DIM))
                for m in h.get("messages", []):
                    if m.get("role") == "you":
                        parts.append(Text("\nYou  ", f"bold {GOLD}") + Text(_ago(m.get("at")), DIM))
                        parts.append(Text(m.get("text", "")))
                    else:
                        meta = " · ".join(x for x in [f"{m['seconds']}s" if m.get("seconds") else "", f"{m['tokens']:,} tokens" if m.get("tokens") else ""] if x)
                        parts.append(Text(f"\n{title}  ", f"bold {SKY if m.get('ok', True) else ROSE}") + Text(meta, DIM))
                        parts.append(Markdown(m.get("text", "")))
        except Exception as e:  # noqa: BLE001
            parts.append(Text(str(e), ROSE))
        log.update(Group(*parts))
        self.query_one("#chatwait", Static).update(Text(f"… {self.chat_busy} is thinking (this can take a minute)", SKY) if self.chat_busy else "")
        self.query_one("#chatscroll", VerticalScroll).scroll_end(animate=False)

    def _chat_send(self, ev: Input.Submitted) -> None:
        text = ev.value.strip()
        if not text:
            return
        if self.chat_busy:
            self.notify("Wait for the answer first"); return
        who = self.chat_who
        a = next((x for x in self.agents if x.name == who), None)
        self.chat_busy = "Orrery" if who == "_ask" else (a.title if a else who)
        ev.input.value = ""
        self._chat_render()

        def work():
            err = None
            try:
                if who == "_ask":
                    from .ask import ask
                    ask(text)
                else:
                    from .chat import send
                    send(who, text)
            except Exception as e:  # noqa: BLE001
                err = str(e)
            self.call_from_thread(self._chat_done, err)
        self.run_worker(work, thread=True, exclusive=True, group="chat")

    def _chat_done(self, err: Optional[str]) -> None:
        self.chat_busy = None
        if err:
            self.notify(err, severity="error")
        self._chat_render()

    def chat_clear(self) -> None:
        if self.chat_who == "_ask":
            from .ask import clear
            clear()
        else:
            from .chat import clear
            clear(self.chat_who)
        self._chat_render()
        self.notify("Chat cleared")

    # ---------- Memory
    def _memory(self) -> None:
        from .memory_view import conflicts, facts, flags
        q = self.query_one("#memq", Input).value.strip()
        F = facts(q=q, limit=300)
        fl = flags()
        self._facts = F["facts"]
        t = self.query_one("#memtable", DataTable)
        t.clear()
        for f in self._facts:
            g = fl.get(str(f["id"]))
            t.add_row(str(f["id"]), Text(f["category"], SKY), f["text"].replace("\n", " ")[:140], f"{round(f['trust'] * 100)}%",
                      Text(g["kind"], AMBER) if g else "")
        self.query_one("#memsum", Static).update(Text(f"{len(self._facts)} shown of {F.get('total', 0)} facts" if F.get("db") else "No shared memory found (Holographic memory)", MUTE))
        try:
            cs = conflicts()
        except Exception:  # noqa: BLE001
            cs = []
        c = Text()
        if cs:
            c.append(f"▸ {len(cs)} pair{'s' if len(cs) != 1 else ''} of facts may disagree\n", AMBER)
            for p in cs[:3]:
                c.append(f"  #{p['a']['id']} ", MUTE); c.append(p["a"]["text"][:90] + "\n")
                c.append(f"  #{p['b']['id']} ", MUTE); c.append(p["b"]["text"][:90] + "\n")
                c.append(f"    differ on: {', '.join(p.get('differs', []))[:80]}\n", DIM)
        self.query_one("#memconf", Static).update(c)

    def _memq(self) -> None:
        self._memory()

    def memory_key(self, key: str) -> None:
        t = self.query_one("#memtable", DataTable)
        if t.cursor_row is None or not getattr(self, "_facts", None) or t.cursor_row >= len(self._facts):
            return
        f = self._facts[t.cursor_row]
        kind = {"w": "wrong", "o": "outdated", "u": "ok"}[key]
        from .memory_view import flag_fact

        def go(note: Optional[str]) -> None:
            if note is None and kind != "ok":
                return
            try:
                flag_fact(int(f["id"]), kind, note or "")
                self.notify("Flag removed" if kind == "ok" else "Sent to Plutarch as a handoff")
            except Exception as e:  # noqa: BLE001
                self.notify(str(e), severity="error")
            self._memory()
        if kind == "ok":
            go("")
        else:
            self.push_screen(AskScreen(f"Fact #{f['id']} is {'wrong' if kind == 'wrong' else 'out of date'}", "", "What's right now? (optional)",
                                       f["text"][:400], "Send to Plutarch"), go)

    # ---------- Inbox
    def _inbox(self) -> None:
        from .inbox import conversations
        try:
            self._inb = conversations(72)
        except Exception as e:  # noqa: BLE001
            self._inb = []; self.notify(str(e), severity="error")
        t = self.query_one("#inbtable", DataTable)
        t.clear()
        for c in self._inb:
            t.add_row(_ago(c["at"]), c["title"], c["where"][:28], c["message"].replace("\n", " ")[:110],
                      Text("answered", MINT) if c["answered"] else Text("waiting", AMBER))

    def _inb_reply(self, ev) -> None:
        if not getattr(self, "_inb", None) or ev.cursor_row >= len(self._inb):
            return
        c = self._inb[ev.cursor_row]

        def send(text: Optional[str]) -> None:
            if not text or not text.strip():
                return

            def confirmed(ok: bool) -> None:
                if not ok:
                    return
                from .inbox import reply
                try:
                    reply(c["agent"], c["platform"], c["chat_id"], c["thread_id"], text.strip())
                    self.notify(f"Sent as {c['title']}")
                except Exception as e:  # noqa: BLE001
                    self.notify(str(e), severity="error")
                self._inbox()
            self.push_screen(ConfirmScreen(f"Send as {c['title']}?", f"This posts in {c['where']} as {c['title']}'s bot:\n\n{text.strip()}", "Send"), confirmed)
        self.push_screen(AskScreen(f"Reply in {c['where']} as {c['title']}", "", "Your reply", f"They said: {c['message'][:400]}", "Next"), send)

    def inbox_handoff(self) -> None:
        t = self.query_one("#inbtable", DataTable)
        if not getattr(self, "_inb", None) or t.cursor_row is None or t.cursor_row >= len(self._inb):
            return
        c = self._inb[t.cursor_row]
        names = ", ".join(a.name for a in self.agents if a.name != c["agent"])

        def go(to: Optional[str]) -> None:
            if not to:
                return
            from .inbox import hand_off
            try:
                hand_off(c["agent"], to.strip().lower(), c["message"], c["where"], "")
                self.notify(f"Handed to {to.strip()}")
            except Exception as e:  # noqa: BLE001
                self.notify(str(e), severity="error")
        self.push_screen(AskScreen("Hand this message to…", "", "Agent name", f"Agents: {names}", "Hand off"), go)

    # ---------- Snapshots
    def _snapshots(self) -> None:
        from .snapshots import list_all
        self._snaps = list_all()
        t = self.query_one("#snaptable", DataTable)
        t.clear()
        for s in self._snaps:
            t.add_row(datetime.fromtimestamp(s["at"]).strftime("%a %b %d %H:%M") if s.get("at") else s["name"],
                      ("auto · " if s.get("auto") else "") + (s.get("note") or ""), ", ".join(s.get("agents", []))[:50], str(s.get("files", 0)))

    def snap_key(self, key: str) -> None:
        from . import snapshots as SN
        if key == "t":
            SN.take(note="from the terminal"); self.notify("Snapshot taken"); return self._snapshots()
        t = self.query_one("#snaptable", DataTable)
        if not getattr(self, "_snaps", None) or t.cursor_row is None or t.cursor_row >= len(self._snaps):
            return
        s = self._snaps[t.cursor_row]
        if key == "c":
            ch = SN.changes(s["name"])
            tx = Text(f"Changed since {s['name']}: {len(ch)} file{'s' if len(ch) != 1 else ''}\n", GOLD)
            for x in ch[:20]:
                tx.append(f"  {x.get('change', x.get('kind', '')):<9}", MUTE); tx.append(str(x.get("file", x.get("path", ""))) + "\n")
            self.query_one("#snapchanges", Static).update(tx)
        if key == "R":
            def go(ok: bool) -> None:
                if not ok:
                    return
                r = SN.restore(s["name"])
                self.notify(f"Restored {len(r['restored'])} files (saved now as {r['backup']} first). {r.get('note', '')}")
                self._snapshots()
            self.push_screen(ConfirmScreen("Restore this snapshot?", f"{s['name']}\nOrrery saves a snapshot of how things are now first, so you can undo it.", "Restore"), go)

    # ---------- model (Agents tab)
    def agent_model(self) -> None:
        t = self.query_one("#agtable", DataTable)
        if not self.agents or t.cursor_row is None or t.cursor_row >= len(self.agents):
            return
        a = self.agents[t.cursor_row]
        from .models import catalog, set_model
        try:
            cat = catalog(a.name)
        except Exception as e:  # noqa: BLE001
            return self.notify(str(e), severity="error")
        cur = (cat.get("agents") or {}).get(a.name) or {}
        prov = cur.get("provider") or ""
        sugg = (cat.get("providers") or {}).get(prov, [])[:12]

        def go(v: Optional[str]) -> None:
            if not v or v.strip() == cur.get("model"):
                return
            try:
                set_model(a.name, v.strip(), prov or None)
                self.notify(f"{a.title} now uses {v.strip()}. Restart the gateway to use it everywhere.")
            except Exception as e:  # noqa: BLE001
                self.notify(str(e), severity="error")
        self.push_screen(AskScreen(f"{a.title}'s model ({prov or 'provider'})", cur.get("model") or "", "provider/model",
                                   ("Seen on this provider: " + ", ".join(sugg)) if sugg else "", "Change"), go)

    # ---------- extra lines for Health, Usage and Routines
    def health_extra(self) -> Text:
        t = Text()
        try:
            from .healthscore import scores
            sc = scores()
            if sc:
                t.append("\n Agent health\n", f"bold {GOLD}")
                for name, s in sorted(sc.items(), key=lambda kv: kv[1]["score"]):
                    col = MINT if s["score"] >= 85 else AMBER if s["score"] >= 60 else ROSE
                    t.append(f" {s['score']:>3} ", f"bold {col}"); t.append(f"{name:<12}"); t.append("; ".join(s["why"])[:90] + "\n", MUTE)
        except Exception:  # noqa: BLE001
            pass
        return t

    def usage_extra(self) -> Text:
        t = Text()
        try:
            from .guard import budget
            b = budget()
            if b.get("on"):
                spent = sum((b.get("spend") or {}).values())
                t.append("\n Today's budget  ", f"bold {GOLD}")
                t.append(f"${spent:.2f} of ${float(b.get('daily') or 0):.2f}", MINT if not b.get("paused") else ROSE)
                if b.get("paused"):
                    t.append(f"  · over: {', '.join(b['paused'])} (routines paused)", ROSE)
                t.append("\n")
        except Exception:  # noqa: BLE001
            pass
        return t

    def chains_text(self) -> Text:
        t = Text()
        try:
            from .chains import chains
            cs = chains()
        except Exception:  # noqa: BLE001
            cs = []
        if cs:
            t.append("Chains  ", f"bold {GOLD}")
            for c in cs[:6]:
                t.append(f"after {c.get('after_agent')}/{c.get('after_name', c.get('after_job'))} → {c.get('then_agent')}/{c.get('then_name', c.get('then_job'))} ({c.get('when')})   ", MUTE)
        return t

    def more_key(self, ev) -> bool:
        """Keys for the new tabs. True when handled."""
        tab = self.query_one(TabbedContent).active
        if isinstance(self.focused, Input):
            if tab == "chat_t" and ev.key == "ctrl+k":
                self.chat_clear(); return True
            return False
        if tab == "memory_t" and ev.key in ("w", "o", "u"):
            self.memory_key(ev.key); return True
        if tab == "inbox_t" and ev.key == "h":
            self.inbox_handoff(); return True
        if tab == "snap_t" and ev.key in ("t", "c", "R"):
            self.snap_key(ev.key); return True
        if tab == "agents" and ev.key == "o":
            self.agent_model(); return True
        if tab == "chat_t" and ev.key == "ctrl+k":
            self.chat_clear(); return True
        return False
