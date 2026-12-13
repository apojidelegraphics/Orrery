import asyncio

from orrery import store
from orrery.tui import OrreryApp


def test_tui_smoke(hermes):
    store.import_live_status()

    async def go():
        app = OrreryApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await pilot.pause()
            await pilot.press("right")
            await pilot.press("s")
            await pilot.pause()
            app.query_one("#custom").value = "Testing Orrery"
            await pilot.press("enter")
            await pilot.pause()
            assert store.resolve(app.cur).text == "Testing Orrery"
            for k in "12345":
                await pilot.press("escape")
                app.action_tab({"1": "agents", "2": "statuses", "3": "routines", "4": "handoffs", "5": "health"}[k])
                await pilot.pause()
    asyncio.run(go())


def test_tui_all_tabs(hermes):
    async def go():
        app = OrreryApp()
        async with app.run_test(size=(150, 45)) as pilot:
            await pilot.pause()
            for tab in ("agents", "statuses", "routines", "handoffs", "activity", "usage", "personas", "logs", "health", "settings"):
                app.action_tab(tab)
                await pilot.pause()
            app.query_one("#s_idle_after").value = "12"
            app._save_settings()
            await pilot.pause()
            assert store.presence_settings()["idle_after"] == 12
    asyncio.run(go())
