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
    from .info import deliver_label, routine_action, routine_ok, routines, status_words
    if args.action:
        if not args.agent or not args.id:
            con.print("[red]Usage: orrery routines run|pause|resume AGENT ROUTINE_ID[/]  (IDs: orrery routines --ids)")
            sys.exit(2)
        a = _need(args.agent)
        ok, msg = routine_action(a, args.id, args.action)
        con.print(("[#7fe0c2]✓[/] " if ok else "[red]✗[/] ") + msg)
        sys.exit(0 if ok else 1)
    t = Table(box=None, header_style="#8b92a8")
    cols = ("NEXT", "AGENT", "ROUTINE", "SCHEDULE", "LAST", "DELIVERS TO") + (("ID",) if args.ids else ())
    for c in cols:
        t.add_column(c)
    for r in routines():
        nxt = r.next_run.strftime("%a %H:%M") if r.next_run else "—"
        # 1.0.1: delivery_queued is a good run too (green), shown in plain words
        last = f"[{'#7fe0c2' if routine_ok(r.last_status) else '#ffbf69'}]{status_words(r.last_status, r.last_run)}[/]" if r.last_status else "[#6f7690]not run yet[/]"
        name = r.name + (" [#6f7690](gated)[/]" if r.gated else "")
        row = [nxt if r.enabled else "[#505874]paused[/]", r.agent, name, r.schedule, last, deliver_label(r.deliver)]
        if args.ids:
            row.append(f"[#6f7690]{r.id}[/]")
        t.add_row(*row)
    con.print(t)


def _bar(p: float, width: int = 28) -> str:
    p = max(0.0, min(100.0, float(p or 0)))
    n = int(round(p / 100 * width))
    col = "#e2715f" if p >= 85 else "#d9b26f" if p >= 60 else "#5aa86a"
    return f"[{col}]{'━' * n}[/][#2a3045]{'━' * (width - n)}[/]"


def _tok(n: int) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{round(n / 1e3)}k" if n >= 1e3 else str(n)


def _resets(iso) -> str:
    if not iso:
        return ""
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        sec = max(0, (t - datetime.now(t.tzinfo)).total_seconds())
    except ValueError:
        return ""
    d, h, m = int(sec // 86400), int(sec % 86400 // 3600), int(sec % 3600 // 60)
    return "resets in " + (f"{d}d {h}h" if d else f"{h}h" if h else f"{max(1, m)}m")


def cmd_limits(args):
    from .limits import plan_limits
    L = plan_limits(refresh=args.refresh)
    if not L.get("ok"):
        con.print(f"[#ffbf69]Plan limits not available:[/] {L.get('error')}")
        return
    con.print(f"[bold]Plan limits[/]  [#8b92a8]{L.get('plan') or L.get('title') or L.get('provider') or ''}[/]")
    for w in L.get("windows") or []:
        p = float(w.get("used_percent") or 0)
        con.print(f"  {w.get('label') or '':<14} {_bar(p)}  {p:>3.0f}% used  [#6f7690]{_resets(w.get('resets_at'))}[/]")
    sc = L.get("spend_cap")
    if sc:
        con.print(f"  {'Spend cap':<14} {_bar(sc.get('used_percent') or 0)}  ${sc['spent']:,.0f} of ${sc['cap']:,.0f}")
    for d in L.get("details") or []:
        con.print(f"  {d['label']:<14} [#f3d9a4]{d['value']}[/]")


def cmd_usage(args):
    from .usage import summary
    U = summary()
    con.print(f"[bold]Tokens[/]  today [#f3d9a4]{_tok(U['today'])}[/] · 7 days {_tok(U['week'])} · est. cost today ${U['cost_today']:.2f}")
    t = Table(box=None, header_style="#8b92a8")
    for c in ("AGENT", "TODAY", "7 DAYS", "", "SESSIONS TODAY", "MODEL"):
        t.add_column(c)
    mx = max([v["week"] for v in U["agents"].values()] + [1])
    for n, v in sorted(U["agents"].items(), key=lambda kv: -kv[1]["today"]):
        t.add_row(n, _tok(v["today"]), _tok(v["week"]), _bar(v["week"] / mx * 100, 16).replace("#e2715f", "#d9b26f"),
                  str(v["sessions_today"]), f"[#6f7690]{v['model'] or '—'}[/]")
    con.print(t)
    con.print()
    cmd_limits(argparse.Namespace(refresh=False))


def cmd_activity(args):
    from .activity import recent
    t = Table(box=None, header_style="#8b92a8")
    for c in ("WHEN", "AGENT", "CONVERSATION", "WHERE", "MSGS", "TOKENS"):
        t.add_column(c)
    for r in recent(args.limit, args.days):
        when = datetime.fromtimestamp(r["at"]).strftime("%a %H:%M")
        live = "[#7fe0c2]● [/]" if r["live"] else ""
        t.add_row(when, r["agent"], live + r["title"][:70], r["source"], str(r["messages"]), _tok(r["tokens"]))
    con.print(t)


def cmd_logs(args):
    import time as _t
    from .logs import read
    seen: list = []
    while True:
        r = read(args.source, args.agent, args.level, args.q, args.lines)
        if not r["sources"]:
            con.print("[#ffbf69]No logs found.[/]")
            return
        new = [ln for ln in r["lines"] if ln not in seen[-2000:]]
        for ln in new if seen else r["lines"]:
            style = "#ff8f8f" if " ERROR " in ln or " CRITICAL " in ln else "#ffbf69" if " WARNING " in ln else "#bfc4d4"
            con.print(ln, style=style, highlight=False, markup=False)
        seen.extend(new if seen else r["lines"])
        if not args.follow:
            if r["source"] not in r["sources"]:
                con.print(f"[#8b92a8]Sources: {', '.join(r['sources'])}[/]")
            return
        _t.sleep(2)


def cmd_personas(args):
    from .personas import personas, set_role, set_soul
    if args.agent:
        a = _need(args.agent)
        if args.role is not None:
            set_role(a.name, args.role)
            con.print(f"{a.title}'s role: {args.role or '(cleared)'}")
        if args.edit:
            import os
            import subprocess
            import tempfile
            p = next(x for x in personas() if x["name"] == a.name)
            with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
                f.write(p["soul"] or f"# {a.title}\n\n")
                tmp = f.name
            editor = os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "nano")
            subprocess.call([editor, tmp])
            text = open(tmp, encoding="utf-8").read()
            os.unlink(tmp)
            if text != (p["soul"] or ""):
                set_soul(a.name, text)
                con.print(f"[#7fe0c2]✓[/] Saved {a.title}'s SOUL.md (the old one is kept as a backup).")
            else:
                con.print("No changes.")
        if args.role is None and not args.edit:
            p = next(x for x in personas() if x["name"] == a.name)
            con.print(f"[bold]{a.title}[/]  [#f3d9a4]{p['role'] or ''}[/]  [#6f7690]{p['model'] or ''}[/]")
            con.print(p["soul"] or "[#6f7690](no SOUL.md)[/]", markup=False, highlight=False)
        return
    t = Table(box=None, header_style="#8b92a8")
    for c in ("AGENT", "ROLE", "MODEL", "PLATFORMS"):
        t.add_column(c, no_wrap=True)
    t.add_column("SOUL.md", no_wrap=True, overflow="ellipsis", max_width=56)
    for p in personas():
        first = next((l.strip("# ").strip() for l in p["soul"].splitlines() if l.strip() and not l.startswith("#")), "")
        t.add_row(p["title"], f"[#f3d9a4]{p['role']}[/]", p["model"] or "—", " ".join(SHORT.get(x, x) for x in p["platforms"]),
                  f"[#8b92a8]{first[:60]}[/]" if p["has_soul"] else "[#505874]none[/]")
    con.print(t)


def cmd_settings(args):
    from .api import _save_settings, _settings
    if args.key:
        body: dict = {}
        k, v = args.key, args.value
        if k in ("presence.working", "presence.idle", "presence.idle_after"):
            body["presence"] = {k.split(".")[1]: v}
        elif k == "rotate_minutes":
            body["rotate_minutes"] = int(v)
        elif k == "handoffs_dir":
            body["handoffs_dir"] = v or ""
        elif k.startswith("orbit."):
            cur = _settings()["orbit"]
            ring = k.split(".", 1)[1]
            if ring not in ("inner", "middle", "outer"):
                con.print("[red]orbit.inner, orbit.middle or orbit.outer[/]")
                sys.exit(2)
            cur[ring] = [x.strip() for x in (v or "").split(",") if x.strip()]
            body["orbit"] = cur
        else:
            con.print("[red]Settings you can change:[/] presence.working, presence.idle, presence.idle_after, "
                      "rotate_minutes, handoffs_dir, orbit.inner, orbit.middle, orbit.outer")
            sys.exit(2)
        try:
            _save_settings(body)
        except (TypeError, ValueError) as e:
            con.print(f"[red]{e}[/]")
            sys.exit(2)
        con.print(f"[#7fe0c2]✓[/] {k} = {v}")
        return
    st = _settings()
    p = st["presence"]
    rows = [("presence.working", p["working"], "how bots look while working"),
            ("presence.idle", p["idle"], "how bots look when not working"),
            ("presence.idle_after", f"{p['idle_after']} min", "quiet time before switching"),
            ("rotate_minutes", f"{st['rotate_minutes']} min", "how often default statuses change"),
            ("handoffs_dir", st["handoffs_dir"] or "—", "where handoff cards live")]
    rows += [(f"orbit.{k}", ", ".join(st["orbit"].get(k) or []) or "auto", "agents on this ring") for k in ("inner", "middle", "outer")]
    t = Table(box=None, header_style="#8b92a8")
    for c in ("SETTING", "VALUE", ""):
        t.add_column(c)
    for k, v, d in rows:
        t.add_row(k, f"[#f3d9a4]{v}[/]", f"[#6f7690]{d}[/]")
    con.print(t)
    con.print(f"[#6f7690]Change one: orrery settings presence.idle_after 15 · Orrery {st['version']} · phone API port {st['api_port']}[/]")


def cmd_gateway(args):
    from .info import gateway, restart_gateway
    if args.action == "restart":
        con.print("Restarting the Hermes gateway…")
        ok, msg = restart_gateway()
        con.print(("[#7fe0c2]✓[/] " if ok else "[red]✗[/] ") + msg)
        return
    g = gateway()
    mark = "[#7fe0c2]● online[/]" if g["online"] else "[#ffbf69]● offline[/]" if g["online"] is False else "[#6f7690]○ unknown[/]"
    con.print(f"Gateway {mark}  [#8b92a8]{g.get('detail') or ''}[/]")


def cmd_phone(args):
    from .api import _phone_info, _phone_share
    info = _phone_share() if args.share else _phone_info()
    if args.share and not info.get("ok"):
        con.print(f"[red]✗[/] {info.get('error')}")
        sys.exit(1)
    web = "https://apojidelegraphics.github.io/Orrery/app/"
    con.print(f"Phone app: {web}")
    con.print(f"Status service serving the phone API: {'[#7fe0c2]yes[/]' if info['daemon_api'] else '[#ffbf69]no — run orrery setup --service[/]'}")
    if not info.get("url"):
        con.print("[#ffbf69]Tailscale isn't running or signed in on this computer.[/] Open Tailscale, sign in, then: orrery phone --share")
        return
    con.print(f"Tailscale address: {info['url']}  {'[#7fe0c2](shared)[/]' if info.get('serving') else '[#ffbf69](not shared yet: orrery phone --share)[/]'}")
    if args.link:
        from urllib.parse import quote
        con.print("Phone link (contains your key, only send it to yourself):")
        con.print(f"{web}#server={quote(info['url'], safe='')}&token={quote(info['token'], safe='')}", markup=False, highlight=False)
    else:
        con.print("[#8b92a8]Show the link to open on your phone: orrery phone --link[/]")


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


def cmd_platforms(args):
    from .platforms import catalog
    t = Table(box=None, header_style="#8b92a8", pad_edge=False)
    for c in ("KEY", "PLATFORM", "NEEDS", "STATUS ON IT"):
        t.add_column(c)
    for p in catalog():
        t.add_row(p["key"], p["label"], ", ".join(f["name"] for f in p["fields"] if f["required"]), p["status"] or "[#505874]chat only[/]")
    con.print(t)
    con.print("[#6f7690]Connect one: orrery connect AGENT PLATFORM   (or use Agents in the desktop app)[/]")


def cmd_connect(args):
    """Ask for each setting (tokens are typed hidden) and save them in the agent's .env."""
    import getpass
    import re as _re
    from .platforms import connect, get, verify
    a = _need(args.agent)
    p = get(args.platform)
    if not p:
        con.print(f"[red]Hermes doesn't know '{args.platform}'.[/] See: orrery platforms")
        sys.exit(1)
    con.print(f"[bold]{a.title}[/] → [bold]{p['label']}[/]")
    for step in p["guide"]:
        con.print("  [#8b92a8]•[/] " + _re.sub(r"<[^>]+>", "", step).replace("&amp;", "&"))
    vals = {}
    for f in p["fields"]:
        label = f"{f['prompt']}{'' if f['required'] else ' (optional, Enter to skip)'}: "
        v = getpass.getpass(label) if f["secret"] else input(label)
        if v.strip():
            vals[f["name"]] = v.strip()
    if p["verify"]:
        r = verify(p["key"], vals)
        if r.get("ok"):
            con.print(f"[#7fe0c2]✓ This token belongs to {r['name']}[/]" + (f"\n  Invite / open: {r['invite']}" if r.get("invite") else ""))
        elif r.get("ok") is False:
            con.print(f"[#ffbf69]{r['error']}[/]")
            if input("Save it anyway? [y/N] ").strip().lower() != "y":
                return
    try:
        keys = connect(a.home, p["key"], vals)
    except ValueError as e:
        con.print(f"[red]{e}[/]")
        sys.exit(1)
    con.print(f"[#d9b26f]◎[/] Saved {len(keys)} setting(s) in {a.name}'s .env. Restart your agents: orrery gateway restart")


def cmd_new(args):
    from .agent_setup import create
    body = {"name": args.name, "role": args.role or "", "clone_from": args.clone_from or "", "description": args.description or ""}
    if args.ring is not None:
        body["ring"] = _ring_id(args.ring)
    try:
        name = create(body, lambda m: con.print(f"[#d9b26f]◎[/] {m}"))
    except (ValueError, RuntimeError) as e:
        con.print(f"[red]{e}[/]")
        sys.exit(1)
    con.print(f"[bold]{name}[/] is made. Next: orrery connect {name} discord   (orrery platforms lists them all)")


def _ring_id(txt: str) -> str:
    from .orbit import rings
    if txt.lower() in ("", "auto"):
        return ""
    for r in rings():
        if txt.lower() in (r["id"], r["name"].lower()):
            return r["id"]
    con.print(f"[red]No ring called '{txt}'.[/] Rings: " + ", ".join(r["name"] for r in rings()))
    sys.exit(1)


def cmd_rings(args):
    from .orbit import clean_rings, place, placement, rings
    if args.action == "set":
        from .info import config, save_config
        old = {r["name"].lower(): r["id"] for r in rings()}
        names = [x.strip() for x in " ".join(args.rest).split(",") if x.strip()]
        c = config()
        c["rings"] = clean_rings([{"id": old.get(n.lower(), ""), "name": n} for n in names])
        c["orbit"] = {k: v for k, v in placement(c).items()}
        save_config(c)
    elif args.action == "place":
        if len(args.rest) < 2:
            con.print("Usage: orrery rings place AGENT RING [POSITION]")
            sys.exit(1)
        a = _need(args.rest[0])
        place(a.name, _ring_id(args.rest[1]) or None, int(args.rest[2]) - 1 if len(args.rest) > 2 else None)
    o = placement()
    for k, r in enumerate(rings()):
        con.print(f"[#d9b26f]{k + 1}[/] [bold]{r['name']}[/]  [#8b92a8]{', '.join(o.get(r['id']) or []) or '—'}[/]")
    con.print("[#6f7690]orrery rings set \"Core, Builders, Watch\" · orrery rings place AGENT RING [POSITION][/]")


def cmd_chat(args):
    from .chat import send
    a = _need(args.agent)
    r = send(a.name, " ".join(args.message))
    m = r["messages"][-1]
    con.print(f"[bold]{a.title}[/]  " + m["text"])
    if m.get("tokens"):
        con.print(f"[#6f7690]{m['tokens']:,} tokens · {m.get('seconds', 0)}s[/]")


def cmd_nexus(args):
    from .account import nexus_usage
    u = nexus_usage(refresh=True)
    if not u.get("signed_in"):
        print("Not signed in. Sign in with your Nexus account in Orrery → Settings first.")
        return 1
    m = lambda s: f"{round(s / 60)} min"  # noqa: E731
    print(f"Nexus usage — today: {u['today']['messages']} messages, voice {m(u['today']['voice_s'])}, Axiom {m(u['today']['axiom_s'])}")
    print(f"Last 7 days: {u['week']['messages']} messages, voice {m(u['week']['voice_s'])}, Axiom {m(u['week']['axiom_s'])}, active {u['week']['active_days']} of 7 days")
    t = u["totals"]
    print(f"All time: {t['chats']} chats, {t['points']} points, streak {t['streak']} (best {t['best_streak']})")
    for x in u["models"]:
        print(f"  {x['name']:<24} {x['count']}")
    for a in u["apps"]:
        print(f"  {a['source']:<10} {a['days']} days in {u['days']}, last {a['last']} (v{a['version']})")
    return 0


def cmd_costs(args):
    from .usage import costs
    c = costs(args.days)
    t = c["total"]
    con.print(f"[bold]Last {c['days']} days[/]  ${t['cost']:.2f} · {t['tokens']:,} tokens")
    tb = Table(box=None, header_style="#8b92a8", pad_edge=False)
    for col in ("ROUTINE", "AGENT", "RUNS", "PER RUN", "TOTAL"):
        tb.add_column(col)
    for j in c["routines"][:20]:
        tb.add_row(j["name"], j["agent"], str(j["runs"]), f"{j['avg_tokens']:,}", f"${j['cost']:.2f}")
    con.print(tb)


def cmd_checkup(args):
    from .checkups import run
    probs = run(force=True)
    if not probs:
        con.print("[#7fe0c2]✓ All clear[/]")
    for p in probs:
        con.print(f"[{'#e2715f' if p['level'] == 'error' else '#ffbf69'}]{'✗' if p['level'] == 'error' else '!'}[/] [bold]{p['title']}[/]\n  [#8b92a8]{p['detail']}[/]")
    if any(p.get("fix") for p in probs):
        con.print("[#6f7690]Fix these with one click on Orrery's Health page.[/]")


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


def cmd_whatsnew(args) -> int:
    from .whatsnew import RELEASES
    for r in RELEASES[:3]:
        con.print(f"[bold #f3d9a4]{r['version']}[/]  [#8b92a8]{r['date']}[/]  {r['title']}")
        for it in r["items"]:
            con.print(f"  [#d9b26f]•[/] {it}")
        con.print()
    return 0


def main(argv=None):
    _utf8_console()
    from .util import use_bundled_certs
    use_bundled_certs()
    from . import BRAND_LINE
    p = argparse.ArgumentParser(prog="orrery", description="See and steer your Hermes agents.", epilog=BRAND_LINE)
    p.add_argument("--version", action="version", version=f"orrery {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("agents", help="list agents and what they're showing").set_defaults(fn=cmd_agents)
    sub.add_parser("whatsnew", help="what's new in this version of Orrery").set_defaults(fn=cmd_whatsnew)
    from .cli_more import register as _more
    _more(sub)
    sub.add_parser("platforms", help="every chat platform Hermes supports, and what each needs").set_defaults(fn=cmd_platforms)
    s = sub.add_parser("chat", help='message an agent: orrery chat NAME "hello"')
    s.add_argument("agent"); s.add_argument("message", nargs="+"); s.set_defaults(fn=cmd_chat)
    s = sub.add_parser("nexus", help="your Nexus '28 usage (needs Nexus sign-in)")
    s.set_defaults(fn=cmd_nexus)
    s = sub.add_parser("costs", help="tokens and cost by routine (and agent)")
    s.add_argument("--days", type=int, default=7); s.set_defaults(fn=cmd_costs)
    sub.add_parser("checkup", help="look for problems (stale folders, blocked jobs, shared bot tokens, ...)").set_defaults(fn=cmd_checkup)
    s = sub.add_parser("connect", help="connect an agent to a platform (tokens are typed hidden)")
    s.add_argument("agent"); s.add_argument("platform"); s.set_defaults(fn=cmd_connect)
    s = sub.add_parser("new", help="make a new agent (a Hermes profile) and set it up")
    s.add_argument("name"); s.add_argument("--role"); s.add_argument("--description"); s.add_argument("--ring")
    s.add_argument("--clone-from", help="copy model and settings (never bot tokens) from this agent")
    s.set_defaults(fn=cmd_new)
    s = sub.add_parser("rings", help="your orbit rings: show, set \"A, B, C\", or place AGENT RING [POS]")
    s.add_argument("action", nargs="?", choices=["show", "set", "place"], default="show"); s.add_argument("rest", nargs="*")
    s.set_defaults(fn=cmd_rings)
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
    s = sub.add_parser("routines", help="every scheduled job (or: routines run|pause|resume AGENT ID)")
    s.add_argument("action", nargs="?", choices=["run", "pause", "resume"])
    s.add_argument("agent", nargs="?")
    s.add_argument("id", nargs="?")
    s.add_argument("--ids", action="store_true", help="show routine IDs")
    s.set_defaults(fn=cmd_routines)
    sub.add_parser("usage", help="tokens per agent, plus plan limits").set_defaults(fn=cmd_usage)
    s = sub.add_parser("limits", help="plan limits (today / week / month, credits)")
    s.add_argument("--refresh", action="store_true")
    s.set_defaults(fn=cmd_limits)
    s = sub.add_parser("activity", help="recent conversations across all agents")
    s.add_argument("--limit", type=int, default=30)
    s.add_argument("--days", type=int, default=3)
    s.set_defaults(fn=cmd_activity)
    s = sub.add_parser("logs", help="recent Hermes and Orrery log lines (secrets blanked)")
    s.add_argument("--source", default="gateway", help="gateway, agent, errors or orrery")
    s.add_argument("--agent")
    s.add_argument("--level", choices=["INFO", "WARNING", "ERROR"])
    s.add_argument("-q", help="search text")
    s.add_argument("-n", "--lines", type=int, default=60)
    s.add_argument("-f", "--follow", action="store_true")
    s.set_defaults(fn=cmd_logs)
    s = sub.add_parser("personas", help="roles, models and SOUL.md (or: personas AGENT [--role X] [--edit])")
    s.add_argument("agent", nargs="?")
    s.add_argument("--role")
    s.add_argument("--edit", action="store_true", help="edit SOUL.md in $EDITOR (a backup is kept)")
    s.set_defaults(fn=cmd_personas)
    s = sub.add_parser("settings", help="show settings, or: settings KEY VALUE")
    s.add_argument("key", nargs="?")
    s.add_argument("value", nargs="?")
    s.set_defaults(fn=cmd_settings)
    s = sub.add_parser("gateway", help="is the Hermes gateway running? (or: gateway restart)")
    s.add_argument("action", nargs="?", choices=["status", "restart"], default="status")
    s.set_defaults(fn=cmd_gateway)
    s = sub.add_parser("phone", help="use Orrery on your phone through Tailscale")
    s.add_argument("--share", action="store_true", help="share the phone API on your tailnet (tailscale serve)")
    s.add_argument("--link", action="store_true", help="print the link to open on your phone")
    s.set_defaults(fn=cmd_phone)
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
    try:
        return args.fn(args)
    except ValueError as e:
        print(f"orrery: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    main()
