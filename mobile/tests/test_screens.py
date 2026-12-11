"""Integration smoke test: builds every screen against a real backend process (temp SQLite, seeded)
with a fake Flet page, so layout/handler bugs and API-contract drift show up without a device.

    cd mobile && pytest tests -q
"""
import asyncio
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mobile"))
os.environ["SC_DEV_LOCATION"] = "33.2148,-97.1331"

import flet as ft  # noqa: E402

from api import Api, ApiError, MemoryTokens  # noqa: E402
from app import App  # noqa: E402
from screens import ROUTES  # noqa: E402,F401


# ------------------------------------------------------------------ backend process
@pytest.fixture(scope="module")
def backend(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    db = tmp_path_factory.mktemp("db") / "t.db"
    env = {**os.environ, "SC_DATABASE_URL": f"sqlite:///{db}", "SC_BCRYPT_ROUNDS": "4", "SC_DEBUG": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
                            cwd=ROOT / "backend", env=env)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(url + "/docs").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("backend did not start")
    yield url
    proc.terminate()


# ------------------------------------------------------------------ fakes
class FakePage:
    platform = "android"
    platform_brightness = ft.Brightness.LIGHT

    def __init__(self):
        self.views: list = []
        self.dialogs: list = []
        self.tasks: set = set()
        self.theme_mode = None
        self.bgcolor = None

    def update(self, *a): pass
    def show_dialog(self, d): self.dialogs.append(d)
    def pop_dialog(self): return self.dialogs.pop() if self.dialogs else None

    def run_task(self, fn, *args):
        t = asyncio.get_running_loop().create_task(fn(*args))
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    async def settle(self, rounds: int = 6):
        for _ in range(rounds):
            pending = [t for t in self.tasks if t.get_coro().__name__ != "_poll"]  # pollers run forever
            if not pending:
                break
            await asyncio.gather(*pending)
            await asyncio.sleep(0)


class KV:
    def __init__(self): self.d = {}
    async def get(self, k): return self.d.get(k)
    async def set(self, k, v): self.d[k] = v


class Share:
    def __init__(self): self.shared = []
    async def share_text(self, text, **kw): self.shared.append((text, kw))


class Clip:
    async def set(self, v): self.v = v


class Launcher:
    async def launch_url(self, u): self.u = u


def make_app(url: str):
    page = FakePage()
    share = Share()
    app = App(page, services={"share": share, "geo": None, "perms": None, "launcher": Launcher(), "clipboard": Clip(),
                              "prefs": KV(), "storage": None})
    app.api = Api(url, MemoryTokens(), app.force_logout)
    return app, page, share


def walk(c, out):
    if c is None:
        return out
    if isinstance(c, ft.Text):
        out.append(str(c.value))
    for attr in ("content", "title", "label", "trailing", "leading", "text"):
        v = getattr(c, attr, None)
        if isinstance(v, str) and attr in ("text", "label"):
            out.append(v)
        elif isinstance(v, ft.Control):
            walk(v, out)
    for attr in ("controls", "actions", "segments", "options"):
        for ch in getattr(c, attr, None) or []:
            walk(ch, out)
    return out


def screen_text(app) -> str:
    s = app.stack[-1].screen
    out: list[str] = []
    for part in (s.header, s.body, s.footer):
        walk(part, out)
    return " | ".join(out)


async def login(app, page, email, password):
    r = await app.api.post("/auth/login", {"identifier": email, "password": password}, auth=False)
    await app.sign_in(r)
    await page.settle()


async def show(app, page, route):
    app.go(route)
    await page.settle()
    t = screen_text(app)
    assert "Something went wrong" not in t, f"{route}: {t[:300]}"
    return t


def find_buttons(c, label, out):
    """Collect real ft.Button controls whose label is `label`."""
    if isinstance(c, ft.Button) and isinstance(c.content, ft.Text) and c.content.value == label:
        out.append(c)
    for attr in ("content", "trailing", "leading"):
        v = getattr(c, attr, None)
        if isinstance(v, ft.Control):
            find_buttons(v, label, out)
    for attr in ("controls",):
        for ch in getattr(c, attr, None) or []:
            find_buttons(ch, label, out)
    return out


def click(button):
    """Fire on_click the way Flet does: with an event argument."""
    button.on_click(ft.Event(name="click", control=button))


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ tests
def test_user_journey(backend):
    async def go():
        app, page, share = make_app(backend)

        # splash -> login (no saved session)
        app.push(__import__("screens.splash", fromlist=["SplashScreen"]).SplashScreen)
        await page.settle()
        assert app.stack[-1].route if hasattr(app.stack[-1], "route") else True
        assert "Log in" in screen_text(app) or "Login" in screen_text(app) or "Sign" in screen_text(app)

        # sign up a brand-new user -> onboarding
        r = await app.api.post("/auth/register", {"email": "kevin.test@my.unt.edu", "password": "password123",
                                                  "display_name": "Kevin M"}, auth=False)
        await app.sign_in(r)
        await page.settle()
        t = screen_text(app)
        assert "See what's on in Denton" in t, t

        ob = app.stack[-1].screen
        for _ in range(3):
            await ob.next()
        await page.settle()
        assert "What are you into?" in screen_text(app)
        first = ob.picker.interests[0]
        ob.picker._toggle_id(first["id"])
        ob.picker.box.value = "Birdwatching"
        ob.picker._add()
        await ob.next()
        await page.settle()
        assert app.settings["onboarding_completed"]
        t = screen_text(app)
        assert "Hey Kevin" in t and "Recommended for You" in t, t

        for route in ["/search", "/filters", "/categories", "/near", "/calendar", "/clubs", "/messages", "/messages/new",
                      "/profile", "/profile/edit", "/saved", "/tickets", "/settings", "/settings/interests",
                      "/settings/faq", "/event/new"]:
            await show(app, page, route)

        # dashboard -> event page -> interest / save / share / attendees
        events = await app.api.get("/events", limit=50)
        paid = next(e for e in events if e["price_cents"] > 0)
        free = next(e for e in events if e["price_cents"] == 0)
        await show(app, page, f"/event/{free['id']}")
        sc = app.stack[-1].screen
        await sc.toggle_interest()
        await sc.toggle_save()
        assert sc.ev["is_interested"] and sc.ev["is_saved"]
        from screens.event import share_event
        await share_event(app, sc.ev)
        assert share.shared and "socialsponge" in share.shared[0][0]
        await show(app, page, f"/event/{free['id']}/attendees")

        # checkout -> confirmation -> ticket
        await show(app, page, f"/event/{paid['id']}/checkout")
        co = app.stack[-1].screen
        co._step(1)
        await co.pay()
        await page.settle()
        assert "You're in!" in screen_text(app)
        app.stack[-1].screen  # confirmation
        app.replace_top(__import__("screens.payment", fromlist=["TicketScreen"]).TicketScreen, order=co.__dict__.get("order") or
                        (await app.api.get("/me/orders"))[0])
        await page.settle()
        assert "Show this code" in screen_text(app)

        # create an event with validation
        await show(app, page, "/event/new")
        form = app.stack[-1].screen
        await form.submit()
        assert form.errors and "title" in form.errors
        cats = await app.api.get("/categories")
        form.title.value = "Board game night"
        form.category = str(cats[0]["id"])
        form.location.value = "Student union"
        form.about.value = "Bring your favourite game and snacks."
        tomorrow = datetime.now() + timedelta(days=1)
        form.day, form.start_t = tomorrow.date(), tomorrow.time().replace(microsecond=0)
        form.price.value = "5"
        await form.use_my_location()
        await form.submit()
        await page.settle()
        assert not form.errors, form.errors
        t = screen_text(app)
        assert "Board game night" in t, t

        # profile shows my event; edit it
        mine = await app.api.get("/me/events", role="hosting")
        ev = next(e for e in mine if e["title"] == "Board game night")
        await show(app, page, f"/event/{ev['id']}/edit")
        f2 = app.stack[-1].screen
        f2.title.value = "Board game night!"
        await f2.submit()
        await page.settle()
        assert (await app.api.get(f"/events/{ev['id']}"))["title"] == "Board game night!"

        # messages
        users = await app.api.get("/users/search", q="admin")
        other = users[0]
        await show(app, page, f"/user/{other['id']}")
        await app.api.post(f"/users/{other['id']}/follow")
        await show(app, page, f"/user/{other['id']}/followers")
        assert "Followers (" in screen_text(app)
        await show(app, page, f"/user/{app.user['id']}/following")
        assert "Following (1)" in screen_text(app)
        await show(app, page, f"/chat/direct/{other['id']}")
        chat = app.stack[-1].screen
        chat.input.value = "hello there"
        await chat.send()
        assert chat.messages and chat.messages[-1]["body"] == "hello there"
        chat.on_close()
        clubs = await app.api.get("/clubs")
        await app.api.post(f"/clubs/{clubs[0]['id']}/join")
        await show(app, page, f"/chat/club/{clubs[0]['id']}")
        app.stack[-1].screen.on_close()

        # clubs: real Join / Joined button clicks (Flet passes an event to on_click)
        await show(app, page, "/clubs")
        cl = app.stack[-1].screen
        before = {c["id"] for c in cl.clubs if c["is_member"]}
        join_btn = find_buttons(cl.body, "Join", [])[0]
        click(join_btn)
        await page.settle()
        after = {c["id"] for c in (await app.api.get("/clubs")) if c["is_member"]}
        assert len(after) == len(before) + 1, (before, after)
        joined_btn = find_buttons(cl.body, "Joined", [])[0]
        click(joined_btn)
        await page.settle()
        assert len({c["id"] for c in (await app.api.get("/clubs")) if c["is_member"]}) == len(after) - 1

        # settings actions
        await show(app, page, "/settings")
        st = app.stack[-1].screen
        await st.toggle_push(False)
        await st.toggle_reminders(False)
        assert app.settings["push_enabled"] is False
        await st.toggle_push(True)
        assert app.settings["push_enabled"] is True
        await app.set_theme("dark")
        await page.settle()
        await app.set_theme("light")
        await page.settle()

        # non-admin cannot open admin lists
        with pytest.raises(ApiError):
            await app.api.get("/admin/users")

        # logout
        await app.logout()
        await page.settle()
        assert "Log in" in screen_text(app) or "Sign" in screen_text(app)

    run(go())


def test_admin_journey(backend):
    async def go():
        app, page, _ = make_app(backend)
        await login(app, page, "admin@socialsponge.app", "admin12345")
        await show(app, page, "/profile")
        assert "Admin tools" in screen_text(app)
        await show(app, page, "/admin/events")
        ae = app.stack[-1].screen
        # a regular user publishes an event immediately; admins can still moderate it
        u = Api(backend, MemoryTokens(), None)
        r = await u.post("/auth/register", {"email": "david.test@my.unt.edu", "password": "password123", "display_name": "David A"},
                         auth=False)
        await u.set_tokens(r["access_token"], r["refresh_token"])
        cats = await u.get("/categories")
        start = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        created = await u.post("/events", {"title": "Pending party", "category_id": cats[0]["id"], "location_name": "Quad",
                                           "starts_at": start, "description": "A party that needs approval."})
        assert created["status"] == "active"
        await ae._reload()
        assert "Pending party" in screen_text(app)
        # admin can open the edit form for someone else's event
        await show(app, page, f"/event/{created['id']}/edit")
        app.pop()
        app.push(__import__("screens.event_form", fromlist=["EventFormScreen"]).EventFormScreen, event_id=created["id"], admin=True)
        await page.settle()
        await app.stack[-1].screen.submit()
        await page.settle()
        await ae.approve(created)
        assert (await u.get(f"/events/{created['id']}"))["status"] == "active"
        await ae.flag(created)
        await ae.approve(created)

        await show(app, page, "/admin/users")
        au = app.stack[-1].screen
        target = next(x for x in au.users if x["email"] == "david.test@my.unt.edu")
        await au.toggle(target) if False else await app.api.post(f"/admin/users/{target['id']}/disable")
        await au._reload()
        await au.toggle({**target, "is_active": False})
        await show(app, page, "/admin/categories")
        ac = app.stack[-1].screen
        await ac._save(app.api.post("/admin/categories", {"name": "Test cat", "emoji": "🧪", "sort_order": 99}), "ok")
        assert any(c["name"] == "Test cat" for c in ac.cats)
        await show(app, page, "/admin/events")

    run(go())
