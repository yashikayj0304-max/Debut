import os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import config as C
import services as S
import db as D
from db import q, ex


ALL_AI = {"launch_deck", "board", "tasks", "ask", "pulse", "studio", "rewrite"}


@pytest.fixture(autouse=True)
def _ai_features_on(monkeypatch):
    """Every AI feature is on for the suite.

    In production only the Launch Deck is live (config.AI_FEATURES): nearly everything else the
    AI Studio wrote was the same answer for everyone in an industry, so it is written weekly by a
    person instead. The tests for what those features DO should not break because of a switch that
    says whether they are offered - a test about the invention guard is about the guard. Tests
    about the switch itself set C.AI_FEATURES explicitly and override this.
    """
    monkeypatch.setattr(C, "AI_FEATURES", set(ALL_AI))


# The suite's fixtures write content at real dates ("2026-11-13") because a calendar test has to
# know where its posts sit in the week. Those dates were "a few days ago" when the tests were
# written, and the app asks questions like "has anything gone out in the last 28 days?", so as the
# real calendar moved on the fixtures drifted out of every window and tests began failing for
# reasons that had nothing to do with the code. Nineteen of them were on course to fail within
# ninety days. The app itself was right each time: a calendar whose content is all in the past
# really is running low.
#
# So the clock is held still for the suite. The date below is the one the fixtures were written
# against, which keeps them meaning what their authors meant.
#
# This hides nothing about the app, because nothing in it depends on the real date being any
# particular day - but it does mean the suite cannot answer "will this still work in March?". For
# that, run it with the clock moved:
#
#     SHIFT_DAYS=90 python -m pytest tests/
#
# which moves today forward from the frozen date. Expect the nineteen calendar and insights tests
# to fail there: their fixtures are pinned, not the behaviour. Anything ELSE that fails under a
# shift is a real date bug worth chasing. The festival tests deliberately pass their own dates in,
# so they keep working under any clock - which is the point, since running out of festival dates is
# a fault that only shows up as time passes.
# One thing the freeze cannot reach: created_at is a SQL DEFAULT CURRENT_TIMESTAMP, filled in by
# the database's own clock. A test that asks "what happened this month?" must therefore set
# created_at on the rows it cares about, rather than trusting the insert to land in the frozen
# month. Three tests learned this the hard way; the comment is here so the fourth does not.
FROZEN_TODAY = dt.datetime(2026, 11, 13, 10, 30, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30)))


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch):
    if os.environ.get("REAL_CLOCK"):
        return
    shift = dt.timedelta(days=int(os.environ.get("SHIFT_DAYS", "0")))
    monkeypatch.setattr(S, "now_ist", lambda: FROZEN_TODAY + shift)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/t.db"
    from app import create_app
    a = create_app(config={"TESTING": True, "WTF_CSRF_ENABLED": False, "RATELIMIT_ENABLED": False}, database_url=url)
    if url.startswith("postgresql"):  # start every test from a clean slate (and reset ids)
        from modules import MODULES
        tables = ["webhook_events", "audit_log", "ai_usage", "invites", "memberships", "board_items", "boards", "comments", "notifications", "api_keys", "feedback", "pulse_runs", "reminders", "push_subs", "kv", "workspaces", "users"] + list(MODULES)
        with a.app_context():
            ex("TRUNCATE " + ",".join(tables) + " RESTART IDENTITY CASCADE")
    if app_has_js := True:
        _js = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "app.js"), encoding="utf-8").read()

        @a.after_request
        def _inline_app_js(r):
            # The shared page script moved into static/app.js. Tests that look for its code or data in the page still see it.
            if r.mimetype == "text/html" and not r.direct_passthrough and b"static/app.js" in r.get_data():
                import re as _re
                t = r.get_data(as_text=True)
                m = _re.search(r'"tools":(\[.*?\]),"hubnow":(".*?"),"vp"', t, _re.S)
                extra = ("<script>" + (f"window.TOOLS={m.group(1)};window.HUBNOW={m.group(2)};" if m else "") + _js + "</script>")
                r.set_data(t.replace("</body>", extra + "</body>", 1) if "</body>" in t else t + extra)
            return r
    yield a


@pytest.fixture()
def mails(monkeypatch):
    box = []
    monkeypatch.setattr(S, "send_email", lambda to, subject, body: box.append((to, subject, body)) or True)
    return box


def dbq(app, sql, args=(), one=False):
    with app.app_context():
        r = q(sql, args, one=one)
        return dict(r) if (one and r) else ([dict(x) for x in r] if not one else None)


def dbx(app, sql, args=()):
    with app.app_context():
        return ex(sql, args)


def signup(app, email, name="Tester", ws="Acme Foods", pw="Sup3rSecret!"):
    c = app.test_client()
    r = c.post("/signup", data=dict(name=name, email=email, workspace=ws, password=pw, agree="1", focus=["content", "launch", "results", "sales", "reach", "ai", "team"]))   # tests open the full menu; test_new_accounts_start_on_the_short_menu covers the default
    assert r.status_code == 302, r.data[:500]
    return c


def wid_of(app, email):
    return dbq(app, "SELECT w.id FROM workspaces w JOIN users u ON u.id=w.owner_id WHERE u.email=?", (email,), one=True)["id"]


def read_template(name):
    """Read a template by name. They live in templates/part1 or templates/part2 (GitHub's uploader
    takes 100 files at a time, and there are more than 100), so tests must not hardcode either."""
    import os
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for part in ("part1", "part2", ""):
        p = os.path.join(here, "templates", part, name)
        if os.path.exists(p):
            return open(p, encoding="utf-8").read()
    raise FileNotFoundError(f"template not found in either part: {name}")
