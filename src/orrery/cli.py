"""orrery — command line. Run with no arguments to open the terminal app."""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime

from rich.console import Console
from rich.table import Table

from . import __version__, store
from .agents import SHORT, discover, find
from .durations import human_left, parse_until

con = Console()
KIND_STYLE = {"task": "#8fb8ff", "custom": "#f3d9a4", "default": "#6f7690", "none": "#505874"}
KIND_LABEL = {"task": "> working", "custom": "* custom", "default": "· default", "none": "  —"}


def _need(name: str):
    a = find(name)
    if not a:
        names = ", ".join(x.name for x in discover()) or "none found"
        con.print(f"[red]No agent called '{name}'.[/] Agents: {names}")
        sys.exit(1)
    return a


def cmd_agents(args):
    t = Table(box=None, header_style="#8b92a8", pad_edge=False)
    for c in ("AGENT", "PLATFORMS", "LIVE NOW", "ORRERY", "", "ROUTINES"):
        t.add_column(c)
    from .info import routines
    from .live import legacy_active, shown
    rs = routines()
    for a in discover():
        st = store.resolve(a.name)
        lv = shown(a.name)
        left = f"  [#6f7690]({human_left(st.until)})[/]" if st.kind == "custom" and st.until else ""
        n = sum(1 for r in rs if r.agent == a.name)
        live_txt = (lv["text"] or "—") if lv else "[#505874]unknown[/]"
        t.add_row(f"[bold]{a.title}[/]", " ".join(SHORT.get(p, p) for p in a.platforms), live_txt,
                  f"[{KIND_STYLE[st.kind]}]{KIND_LABEL[st.kind]}[/]", st.text + left, str(n or ""))
    con.print(t)
    if legacy_active():
        con.print("[#ffbf69]The older live-status plugin is still controlling Discord, so Orrery's statuses aren't live yet.[/]\n"
                  "[#8b92a8]Hand control to Orrery: orrery setup --replace-live-status --restart[/]")


def cmd_status(args):
    if not args.agent:
        return cmd_agents(args)
    a = _need(args.agent)
    if args.text is None:
        st = store.resolve(a.name)
        con.print(f"[bold]{a.title}[/]  [{KIND_STYLE[st.kind]}]{KIND_LABEL[st.kind]}[/]  {st.text}")
        if st.kind == "custom":
            con.print(f"  [#8b92a8]{human_left(st.until)} left · then: {st.next_default or 'nothing (no defaults)'}[/]")
        elif st.next_default and st.next_default != st.text:
            con.print(f"  [#8b92a8]next default in ≤{st.rotate_minutes}m: {st.next_default}[/]")
        return
    try:
        until = parse_until(args.for_)
    except ValueError as e:
        con.print(f"[red]{e}[/]")
        sys.exit(2)
    c = store.set_custom(a.name, args.text, until)
    when = f"until {until.strftime('%I:%M %p').lstrip('0').lower()} ({human_left(until)})" if until else "with no end"
    con.print(f"[#f3d9a4]★[/] {a.title}: “{c['text']}” {when}. Then back to defaults.")
    from .live import legacy_active
    if legacy_active():
        con.print("[#ffbf69]Heads up: the older live-status plugin still controls Discord, so this won't show there yet.[/] "
                  "[#8b92a8]Run: orrery setup --replace-live-status[/]")


def cmd_clear(args):
    a = _need(args.agent)
    store.clear_custom(a.name)
    st = store.resolve(a.name)
    con.print(f"Cleared {a.title}'s custom status. Now showing: {st.text or '(nothing)'}")


def cmd_defaults(args):
    a = _need(args.agent)
    try:
        if args.action == "add":
            d = store.add_default(a.name, " ".join(args.rest), (args.at - 1) if args.at else None)
        elif args.action in ("rm", "remove", "delete"):
            d = store.remove_default(a.name, int(args.rest[0]) - 1)
        elif args.action == "edit":
            d = store.edit_default(a.name, int(args.rest[0]) - 1, " ".join(args.rest[1:]))
        elif args.action == "move":
            d = store.move_default(a.name, int(args.rest[0]) - 1, int(args.rest[1]) - 1)
        else:
            d = store.defaults(a.name)
    except (IndexError, ValueError) as e:
        con.print(f"[red]{e}[/]")
        sys.exit(2)
    con.print(f"[bold]{a.title}[/] default rotation:")
    for i, line in enumerate(d, 1):
        con.print(f"  [#6f7690]{i:>2}[/]  {line}")
    if not d:
        con.print("  [#6f7690](none yet — orrery defaults NAME add \"text\")[/]")


def cmd_rotate(args):
    store.set_rotate(args.minutes, args.agent)
    con.print(f"Defaults now rotate every {args.minutes} min" + (f" for {args.agent}." if args.agent else "."))


def cmd_task(args):
    a = _need(args.agent)
    store.set_task(a.name, None if args.clear else " ".join(args.text), source="cli")
    con.print("Task cleared." if args.clear else "Task set.")


def cmd_routines(args):
    from .info import routines
    t = Table(box=None, header_style="#8b92a8")
    for c in ("NEXT", "AGENT", "ROUTINE", "SCHEDULE", "LAST", "DELIVER"):
        t.add_column(c)
    for r in routines():
        nxt = r.next_run.strftime("%a %H:%M") if r.next_run else "—"
        last = f"[{'#7fe0c2' if r.last_status == 'ok' else '#ffbf69'}]{r.last_status or '—'}[/]"
        name = r.name + (" [#6f7690](gated)[/]" if r.gated else "")
        t.add_row(nxt if r.enabled else "[#505874]paused[/]", r.agent, name, r.schedule, last, r.deliver)
    con.print(t)


def cmd_handoffs(args):
    from .info import handoffs, handoffs_dir
    hs = handoffs()
    if not hs:
        con.print("No handoff cards found." + ("" if handoffs_dir() else " Set handoffs_dir in ~/.hermes/orrery/config.json."))
        return
    col = {"open": "#8fb8ff", "done": "#7fe0c2", "declined": "#f29bb0"}
    for h in hs[: args.limit]:
        con.print(f"[{col.get(h.status, '#8b92a8')}]{h.status:<9}[/] {h.sender} → {h.receiver}  {h.title}")


def cmd_doctor(args):
    from .info import health
    for c in health():
        mark = "[#7fe0c2]✓[/]" if c.ok else ("[#6f7690]○[/]" if c.ok is None else "[#f29bb0]✗[/]")
        con.print(f" {mark} {c.name:<34} [#8b92a8]{c.detail}[/]")


def cmd_daemon(args):
    from .daemon import run
    only = args.only.split(",") if args.only else None
    try:
        asyncio.run(run(only=only, once=args.once))
    except KeyboardInterrupt:
        pass


def cmd_import(args):
    try:
        done = store.import_live_status(overwrite=args.overwrite)
    except FileNotFoundError as e:
        con.print(f"[red]{e}[/]")
        sys.exit(1)
    if not done:
        con.print("Nothing imported (agents already have defaults — use --overwrite to replace).")
    for k, v in done.items():
        con.print(f"  {k}: {v} default statuses")


def cmd_serve(args):
    from .api import serve
    serve(args.host, args.port)


def cmd_setup(args):
    from .setup import run
    run(replace_live_status=args.replace_live_status, service=args.service, remove=args.remove,
        restart=args.restart, say=lambda m: con.print(f"[#d9b26f]◎[/] {m}"))


def cmd_tui(args, tab: str = "orbit"):
    from .tui import OrreryApp
    OrreryApp(start_tab=tab).run()


def _utf8_console() -> None:
    """Windows consoles and CI pipes often default to cp1252, which can't print ✓ ◎ ★."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream and (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _utf8_console()
    from .util import use_bundled_certs
    use_bundled_certs()
    p = argparse.ArgumentParser(prog="orrery", description="See and steer your Hermes agents.")
    p.add_argument("--version", action="version", version=f"orrery {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("agents", help="list agents and what they're showing").set_defaults(fn=cmd_agents)
    s = sub.add_parser("status", help="show or set a custom status")
    s.add_argument("agent", nargs="?")
    s.add_argument("text", nargs="?")
    s.add_argument("--for", dest="for_", default=None, help="30m, 2h, tonight, 18:30 … (default: no end)")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("clear", help="clear an agent's custom status")
    s.add_argument("agent")
    s.set_defaults(fn=cmd_clear)
    s = sub.add_parser("defaults", help="edit an agent's default status rotation")
    s.add_argument("agent")
    s.add_argument("action", nargs="?", default="list", choices=["list", "add", "rm", "remove", "delete", "edit", "move"])
    s.add_argument("rest", nargs="*")
    s.add_argument("--at", type=int, help="position for add (1 = first)")
    s.set_defaults(fn=cmd_defaults)
    s = sub.add_parser("rotate", help="how often defaults change, in minutes")
    s.add_argument("minutes", type=int)
    s.add_argument("--agent")
    s.set_defaults(fn=cmd_rotate)
    s = sub.add_parser("task", help="set or clear an agent's live task (scripts)")
    s.add_argument("agent")
    s.add_argument("text", nargs="*")
    s.add_argument("--clear", action="store_true")
    s.set_defaults(fn=cmd_task)
    sub.add_parser("routines", help="every scheduled job").set_defaults(fn=cmd_routines)
    s = sub.add_parser("handoffs", help="recent handoff cards")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_handoffs)
    sub.add_parser("doctor", help="check that everything is wired up").set_defaults(fn=cmd_doctor)
    s = sub.add_parser("daemon", help="keep statuses showing on Discord/Telegram")
    s.add_argument("--once", action="store_true")
    s.add_argument("--only", help="comma-separated agent names")
    s.set_defaults(fn=cmd_daemon)
    s = sub.add_parser("import-live-status", help="copy default lines from the older live-status plugin")
    s.add_argument("--overwrite", action="store_true")
    s.set_defaults(fn=cmd_import)
    s = sub.add_parser("setup", help="install the agent plugin (and the status service) into Hermes")
    s.add_argument("--replace-live-status", action="store_true", help="switch off the older live-status plugin and start the daemon")
    s.add_argument("--service", action="store_true", help="run the status daemon in the background at log-in")
    s.add_argument("--restart", action="store_true", help="restart your agents afterwards (hermes gateway restart)")
    s.add_argument("--remove", action="store_true", help="undo setup (keeps your statuses)")
    s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("serve", help="local API for the desktop app")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=9230)
    s.set_defaults(fn=cmd_serve)
    sub.add_parser("orbit", help="open the terminal app on the orbit view").set_defaults(fn=lambda a: cmd_tui(a, "orbit"))
    sub.add_parser("tui", help="open the terminal app").set_defaults(fn=lambda a: cmd_tui(a, "orbit"))
    args = p.parse_args(argv)
    if not getattr(args, "fn", None):
        return cmd_tui(args)
    args.fn(args)


if __name__ == "__main__":
    main()
