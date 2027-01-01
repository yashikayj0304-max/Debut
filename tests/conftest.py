import os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import config as C
import services as S
import db as D
from db import q, ex


ALL_AI = {"launch_deck", "board", "tasks", "ask", "pulse", "studio", "rewrite"}


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "launch_only: asserts a plan lock, a credit limit or a seat limit. The prelaunch edition "
        "deliberately has none of those, so these are skipped when APP_EDITION=prelaunch. Mark a "
        "test with this ONLY when the thing it checks is the lock itself — never to quieten a "
        "failure whose cause you have not read.")


@pytest.fixture(autouse=True)
def _deck_mode_is_explicit(monkeypatch):
    """Pin the launch deck to auto for every test unless the test says otherwise.

    Until the deck's mode was tied to the edition, the suite inherited whatever config resolved
    at import, so the same test exercised the builder under one edition and the request queue
    under another. That is how two dozen AI tests came to pass in the prelaunch edition: they
    were quietly testing a configuration that will never be deployed, because prelaunch with a
    live generator is the broken combination, not a supported one.

    Tests that want the queue ask for it (service(monkeypatch) / pre(monkeypatch)). Whether auto
    is the right DEFAULT is settled in test_prelaunch.py, in a fresh interpreter per case --
    config resolves it once at import, so asserting it in-process only reads this fixture back.
    """
    import config as C
    monkeypatch.setattr(C, "DECK_SERVICE", False)
    monkeypatch.setattr(C, "LAUNCH_DECK_MODE", "auto")


@pytest.fixture(autouse=True)
def _skip_lock_tests_in_prelaunch(request):
    """Run the whole suite in both editions without pretending the editions are the same.

    The prelaunch edition unlocks every feature and charges nothing, so a test whose subject is
    "this is refused on the Free plan" has nothing to assert there. Each one is marked rather
    than filtered by filename, so the list of what does not apply is visible in the test files
    themselves - and anything NOT marked still has to pass in both editions.
    """
    if C.PRELAUNCH and request.node.get_closest_marker("launch_only"):
        pytest.skip("asserts a plan lock; the prelaunch edition has none")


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
        # This was a hand-written list of table names, and twenty tables had been added to the app
        # since it was written: post_stats, week_reviews, chat_messages, reactions and the rest were
        # never cleared, so data leaked from one test into the next and the Postgres run came out
        # with 39 failures that looked like app bugs and were not. Asking the database which tables
        # it has cannot fall behind the database.
        with a.app_context():
            names = [r["tablename"] for r in q("SELECT tablename FROM pg_tables WHERE schemaname='public'")]
            if names:
                # TRUNCATE takes an ACCESS EXCLUSIVE lock on every table at once, and the previous
                # test's engine may still have pooled connections holding locks of their own. When
                # the two want them in different orders Postgres picks a victim and the run dies
                # with "deadlock detected" in teardown - about one run in ten, on a different test
                # each time, which is exactly as hard to diagnose as it sounds. Two fixes: the
                # fixture now disposes its engine when the test ends (below), and this retries
                # rather than taking the whole suite down with it.
                import time as _t
                sql = "TRUNCATE " + ",".join('"%s"' % n for n in names) + " RESTART IDENTITY CASCADE"
                for attempt in range(4):
                    try:
                        ex(sql)
                        break
                    except Exception:
                        try:
                            D.conn().rollback()
                        except Exception:
                            pass
                        D.close_conn()
                        try:
                            D.engine.dispose()
                        except Exception:
                            pass
                        if attempt == 3:
                            raise
                        _t.sleep(0.3 * (attempt + 1))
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
    # Close this test's connections rather than leaving them pooled. A connection left open with
    # an uncommitted transaction is what the next test's TRUNCATE deadlocks against.
    try:
        with a.app_context():
            D.close_conn()
        D.engine.dispose()
    except Exception:
        pass


@pytest.fixture()
def mails(monkeypatch):
    box = []
    monkeypatch.setattr(S, "send_email", lambda to, subject, body: box.append((to, subject, body)) or True)
    return box


def all_tables(app):
    """Every table in the database, on SQLite or Postgres.

    These two tests used to read sqlite_master directly, so on Postgres - the database the app
    actually deploys to - they failed before asserting anything. The tenant-isolation audit was
    one of them.
    """
    with app.app_context():
        from db import q
        import db as _db
        # db.IS_PG is set when the engine is built, so it is true for the database this app is
        # actually using. config.DATABASE_URL is not: the tests pass the URL to create_app and
        # never touch the config value, so branching on it sent Postgres runs to sqlite_master.
        if _db.IS_PG:
            return [r["tablename"] for r in q("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")]
        return [r["name"] for r in q("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def columns_of(app, table):
    """Column names of one table, on SQLite or Postgres.

    `PRAGMA table_info(...)` is SQLite's own and is a syntax error on Postgres, which is how the
    tenant-isolation audit came to be SQLite-only without anyone noticing.
    """
    with app.app_context():
        from db import q
        import db as _db
        if _db.IS_PG:
            # Same shape as PRAGMA table_info, so callers do not care which database they are on.
            return [dict(name=r["column_name"], type=r["data_type"],
                         notnull=1 if r["is_nullable"] == "NO" else 0, dflt_value=r["column_default"])
                    for r in q("SELECT column_name, data_type, is_nullable, column_default "
                               "FROM information_schema.columns WHERE table_schema='public' AND table_name=? "
                               "ORDER BY ordinal_position", (table,))]
        return [dict(name=r["name"], type=r["type"], notnull=r["notnull"], dflt_value=r["dflt_value"])
                for r in q(f"PRAGMA table_info({table})")]


def days_ago(n):
    """An ISO date n days before the (frozen, shiftable) clock.

    Tests used to write "2026-11-10" and mean "a few days ago". That is true for about a fortnight
    and then the post falls outside whatever window the page looks at, so the test fails on a day
    nobody is looking rather than on the day the mistake was made. SHIFT_DAYS in CI finds these.
    """
    return (S.today() - dt.timedelta(days=n)).isoformat()


def days_ahead(n):
    return (S.today() + dt.timedelta(days=n)).isoformat()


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
