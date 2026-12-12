import src.main as main_mod


async def test_lifespan_opens_and_closes_pool(monkeypatch):
    events = []

    async def fake_open():
        events.append("open")

    async def fake_close():
        events.append("close")

    monkeypatch.setattr(main_mod, "open_pool", fake_open)
    monkeypatch.setattr(main_mod, "close_pool", fake_close)

    async with main_mod.lifespan(None):
        events.append("body")

    assert events == ["open", "body", "close"]
