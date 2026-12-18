"""1.0.1: fixes from the screenshots (display board orbit, QR size, memory conflicts, phone layout, delivery_queued)."""
from pathlib import Path

R = Path(__file__).resolve().parents[1]


def read(p):
    return (R / p).read_text(encoding="utf-8")


def test_display_orbit_matches_app():
    js = read("renderer/display.js")
    assert "SH.ringFor(i, A.length, orbit, a.name, RL)" in js      # Auto agents land where the app puts them
    assert "SH.ringOrder(" in js and "'Y O U'" in js and "ctx.rotate(t / 16000)" in js and "ORB.stars" in js
    assert "placed.has(n)" not in js                              # no more "everyone unplaced goes on the outer ring"


def test_css_fixes():
    css = read("renderer/app.css")
    assert ".setrow>.ds-qr{flex:0 0 140px" in css and ".b1[data-open]" in css
    assert "@keyframes ncell" in css and ".newcard .b:disabled{display:none}" in css
    assert ".fact{grid-template-columns:1fr auto!important}" in css
    assert ".askpill{width:100%;max-width:100%" in css and ".fcard .meta .ring-l{display:inline-flex" in css


def test_conflicts_stay_open():
    js = read("renderer/v11.js")
    assert "V.mconfOpen ? ' open' : ''" in js and "V.mconfOpen = mc.open" in js


def test_delivery_queued_is_green_in_terminal():
    assert "routine_ok(r.last_status) else '#ffbf69'" in read("src/orrery/cli.py")
    assert "style=MINT if routine_ok(r.last_status)" in read("src/orrery/tui.py")
    from orrery.info import routine_ok, status_words
    assert routine_ok("delivery_queued") and status_words("delivery_queued").startswith("done")
