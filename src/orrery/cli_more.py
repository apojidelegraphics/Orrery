"""Commands added in 0.10: budget, away, history, memory, model, move, ring, push, alerts."""
from __future__ import annotations

import time


def _money(v) -> str:
    return f"${float(v or 0):.2f}"


def cmd_budget(args):
    from . import guard
    if args.action == "resume":
        print(f"Resumed {guard.budget_resume()} routine(s)."); return 0
    body = {}
    if args.action in ("on", "off"): body["on"] = args.action == "on"
    if args.team is not None: body["team"] = args.team
    if args.warn is not None: body["warn_at"] = args.warn
    if args.agent:
        cur = dict(guard.budget_settings()["agents"])
        for pair in args.agent:
            name, _, val = pair.partition("=")
            cur[name.lower()] = float(val or 0)
        body["agents"] = cur
    b = guard.save_budget(body) if body else guard.budget()
    print(f"Budget {'on' if b['on'] else 'off'} · warn at {b['warn_at']}% · {'pauses routines' if b['pause'] else 'only warns'} when over")
    print(f"  Team   {_money(b['team_spend'])} of {_money(b['team']) if b['team'] else 'no limit'} today")
    for n, lim in b["agents"].items():
        print(f"  {n:<10} {_money(b['spend'].get(n))} of {_money(lim)}")
    if b["paused"]:
        print("  Paused for today: " + ", ".join(f"{k} ({len(v)})" for k, v in b["paused"].items()) + " — `orrery budget resume` to undo")
    return 0


def cmd_away(args):
    from . import guard
    if args.action in ("on", "off"):
        a = guard.set_away(args.action == "on")
    elif args.action == "schedule":
        sch = {"on": args.start != "off"}
        if args.start and args.start != "off": sch["start"] = args.start
        if args.end: sch["end"] = args.end
        a = guard.save_away({"schedule": sch})
    else:
        a = guard.away()
    s = a["schedule"]
    print(f"Away mode is {'ON' if a['on'] else 'off'}" + (f" · {a['count']} routine(s) paused" if a["on"] else ""))
    print(f"Schedule: {'every night ' + s['start'] + '–' + s['end'] if s['on'] else 'off'} · status while away: “{a['status']}”")
    return 0


def cmd_history(args):
    from .history import output, runs
    if args.run:
        print(output(args.agent, args.id, args.run)["text"]); return 0
    r = runs(args.agent, args.id, args.limit)
    s = r["summary"]
    print(f"{s['runs']} runs · {s['ok']} ok · {s['failed']} failed · avg {s['avg_seconds'] or '–'} s · {_money(s['cost'])}")
    for x in r["runs"]:
        when = (x["started"] or x["finished"] or "")[:16].replace("T", " ")
        extra = x["error"] or (x["preview"] or "")[:60].replace("\n", " ")
        print(f"  {when}  {x['status']:<10} {str(x['seconds'] or '–'):>5}s  {x['tokens'] or '':>7}  {extra}")
        if x["output"]:
            print(f"      orrery history {r['agent']} {r['id']} --run {x['output']}")
    return 0


def cmd_memory(args):
    from . import memory_view
    if args.search is not None or not args.agent:
        f = memory_view.facts(args.search or "", agent=args.agent or "", limit=args.limit)
        print(f"Shared memory · {f['total']} facts" + (f" · matching “{args.search}”" if args.search else ""))
        for x in f["facts"]:
            print(f"  [{x['category']}] {x['text'][:140]}")
        return 0
    m = memory_view.agent_memory(args.agent)
    if not m["files"]:
        print(f"{m['title']} hasn't saved any memories yet.")
    for f in m["files"]:
        print(f"── {f['name']} ({f['what']})")
        for e in f["entries"]:
            print("  • " + e.replace("\n", "\n    "))
    return 0


def cmd_model(args):
    from . import models
    if args.model:
        r = models.set_model(args.agent, args.model, args.provider)
        print(f"{r['agent']}: {r['before']['model']} → {r['now']['model']}. {r['note']}"); return 0
    c = models.catalog(args.agent)
    cur = c["agents"][args.agent.lower()] if args.agent.lower() in c["agents"] else next(iter(c["agents"].values()))
    print(f"Now: {cur['model']} ({cur['provider'] or 'default provider'})")
    for p, ms in c["providers"].items():
        print(f"  {p}: {len(ms)} models, e.g. {', '.join(ms[:4])}")
    return 0


def cmd_move(args):
    from .info import move_handoff
    h = move_handoff(args.id, args.status)
    print(f"{h.id} is now {h.status}."); return 0


def cmd_ring(args):
    from .presets import presets, set_ring
    if not args.ring:
        for i, p in enumerate(presets(), 1):
            print(f"  {i}. {p['text']}" + (f" ({p['minutes']} min)" if p["minutes"] else ""))
        return 0
    text = " ".join(args.text) if args.text else None
    if text and text.isdigit() and 0 < int(text) <= len(presets()):
        p = presets()[int(text) - 1]
        text, args.minutes = p["text"], args.minutes or p["minutes"]
    r = set_ring(args.ring, None if text in (None, "clear") else text, args.minutes or 0)
    print(f"{len(r['agents'])} agent(s) on {r['ring']}: " + (f"“{r['text']}”" if r["text"] else "custom status cleared")); return 0


def cmd_push(args):
    from . import phone_push
    if args.action == "test":
        n = phone_push.send("Orrery", "Notifications on this phone are working.", "test")
        print(f"Sent to {n} phone(s)." if n else "No phone got it. Open Orrery on your phone (from the Home Screen) → Settings → Turn on notifications."); return 0
    s = phone_push.save({"on": args.action == "on"}) if args.action in ("on", "off") else phone_push.settings()
    print(f"Phone notifications {'on' if s['on'] else 'off'} · {len(s['phones'])} phone(s)")
    for p in s["phones"]:
        print(f"  {p['device']} (since {time.strftime('%b %d', time.localtime(p['added'] or 0))})")
    if not s["phones"]:
        print("  To add a phone: open the Orrery phone app from your Home Screen → Settings → Turn on notifications on this phone.")
    return 0


def cmd_alerts(args):
    from . import guard
    body = {k: v for k, v in (("messages", args.messages), ("voice_minutes", args.voice), ("axiom_minutes", args.axiom)) if v is not None}
    if args.action in ("on", "off"): body["on"] = args.action == "on"
    n = guard.save_nexus(body) if body else guard.nexus_settings()
    print(f"Nexus alerts {'on' if n['on'] else 'off'} · messages {n['messages'] or '–'} · voice {n['voice_minutes'] or '–'} min · Axiom {n['axiom_minutes'] or '–'} min a day")
    return 0


def cmd_ask(args):
    from .ask import ask
    r = ask(" ".join(args.question))
    print(r["items"][-1]["a"]); return 0


def cmd_health(args):
    from .healthscore import scores
    for n, v in sorted(scores(force=True).items(), key=lambda kv: kv[1]["score"]):
        print(f"  {v['score']:>3}  {n:<10} {'; '.join(v['why'])}")
    return 0


def cmd_chain(args):
    from . import chains
    if args.action == "add":
        a, b = args.after.split("/", 1), args.then.split("/", 1)
        chains.add(a[0], a[1], b[0], b[1], args.when)
    elif args.action == "rm":
        chains.remove(args.after)
    for x in chains.chains():
        print(f"  {x['id']}  {x['after']['agent']}/{x['after_name']} → ({x['when_label']}) → {x['then']['agent']}/{x['then_name']}")
    return 0


def cmd_snapshot(args):
    from . import snapshots
    if args.action == "take":
        print("Took", snapshots.take(" ".join(args.rest))["name"])
    elif args.action == "restore" and args.rest:
        r = snapshots.restore(args.rest[0])
        print(f"Restored {len(r['restored'])} file(s); the way things were is saved as {r['backup']}. {r['note']}")
    else:
        for x in snapshots.list_all():
            print(f"  {x['name']}  {'auto ' if x['auto'] else ''}{x['note']}  {x['files']} files")
    return 0


def register(sub) -> None:
    s = sub.add_parser("ask", help='ask Orrery about your setup: ask "why did the brief fail?"')
    s.add_argument("question", nargs="+"); s.set_defaults(fn=cmd_ask)
    sub.add_parser("health", help="a 0–100 health score per agent, with the reasons").set_defaults(fn=cmd_health)
    s = sub.add_parser("chain", help="routine chains: chain [add AGENT/JOB AGENT/JOB --when ok|failed|always | rm ID]")
    s.add_argument("action", nargs="?", choices=["add", "rm"]); s.add_argument("after", nargs="?"); s.add_argument("then", nargs="?")
    s.add_argument("--when", default="ok", choices=["ok", "failed", "always"]); s.set_defaults(fn=cmd_chain)
    s = sub.add_parser("snapshot", help="snapshots: snapshot [take NOTE | restore NAME]")
    s.add_argument("action", nargs="?", choices=["take", "restore"]); s.add_argument("rest", nargs="*"); s.set_defaults(fn=cmd_snapshot)
    s = sub.add_parser("budget", help="daily spending limit: budget [on|off|resume] [--team 5] [--agent beetee=2]")
    s.add_argument("action", nargs="?", choices=["on", "off", "resume"]); s.add_argument("--team", type=float)
    s.add_argument("--agent", action="append"); s.add_argument("--warn", type=int); s.set_defaults(fn=cmd_budget)
    s = sub.add_parser("away", help="pause every routine: away [on|off|schedule 23:00 07:00|schedule off]")
    s.add_argument("action", nargs="?", choices=["on", "off", "schedule"]); s.add_argument("start", nargs="?"); s.add_argument("end", nargs="?")
    s.set_defaults(fn=cmd_away)
    s = sub.add_parser("history", help="a routine's past runs: history AGENT ID [--run RUN]")
    s.add_argument("agent"); s.add_argument("id"); s.add_argument("--run"); s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_history)
    s = sub.add_parser("memory", help="what an agent remembers (memory AGENT), or the shared facts (memory --search WORD)")
    s.add_argument("agent", nargs="?"); s.add_argument("--search", nargs="?", const=""); s.add_argument("--limit", type=int, default=40)
    s.set_defaults(fn=cmd_memory)
    s = sub.add_parser("model", help="show or switch an agent's model: model AGENT [MODEL] [--provider P]")
    s.add_argument("agent"); s.add_argument("model", nargs="?"); s.add_argument("--provider"); s.set_defaults(fn=cmd_model)
    s = sub.add_parser("move", help="move a handoff: move H-123 open|done|declined")
    s.add_argument("id"); s.add_argument("status", choices=["open", "done", "declined"]); s.set_defaults(fn=cmd_move)
    s = sub.add_parser("ring", help="status for a whole ring: ring RING \"text\"|N|clear [--minutes 60]; no ring = list presets")
    s.add_argument("ring", nargs="?"); s.add_argument("text", nargs="*"); s.add_argument("--minutes", type=int, default=0)
    s.set_defaults(fn=cmd_ring)
    s = sub.add_parser("push", help="phone notifications (Web Push, like Nexus): push [on|off|test]")
    s.add_argument("action", nargs="?", choices=["on", "off", "test"]); s.set_defaults(fn=cmd_push)
    s = sub.add_parser("alerts", help="Nexus usage alerts: alerts [on|off] [--messages 50] [--voice 30] [--axiom 20]")
    s.add_argument("action", nargs="?", choices=["on", "off"]); s.add_argument("--messages", type=int)
    s.add_argument("--voice", type=int); s.add_argument("--axiom", type=int); s.set_defaults(fn=cmd_alerts)
