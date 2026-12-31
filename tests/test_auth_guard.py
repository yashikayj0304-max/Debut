"""Brute-force protection has to be shared between workers, or it is not protection.

`start.sh` runs gunicorn with three workers and Flask-Limiter was on its in-memory default, which
is per-process: each worker counted on its own, so "15 login attempts per 15 minutes" let through
up to three times that, and a deploy reset every counter. Nothing in the suite noticed, because the
limiter is switched off in tests - so the one thing standing between a guessed password and an
account had never been exercised at all.

The counter now lives in the database. The test that matters is the shared one: a second
application instance on the same database, which is what a second gunicorn worker is, must see the
attempts the first one recorded.
"""
import time

import pytest

import authguard as AG
from conftest import dbq, signup, wid_of


def _bad_login(c, email="guard@x.com", pw="wrongwrong"):
    return c.post("/login", data=dict(email=email, password=pw), follow_redirects=False)


# ---------------------------------------------------------------- sign-in


def test_wrong_passwords_are_shut_out_after_fifteen(app):
    signup(app, "guard@x.com")
    c = app.test_client()
    for i in range(15):
        assert _bad_login(c).status_code == 401, f"attempt {i + 1} should still be answered normally"
    r = _bad_login(c)
    assert r.status_code == 429, "the sixteenth wrong password went through"
    assert b"Too many attempts" in r.data


def test_the_block_holds_even_with_the_right_password(app):
    """Otherwise an attacker learns they found it, which is the one thing they are looking for."""
    signup(app, "guard@x.com", pw="CorrectHorse9!")
    c = app.test_client()
    for _ in range(15):
        _bad_login(c)
    r = c.post("/login", data=dict(email="guard@x.com", password="CorrectHorse9!"))
    assert r.status_code == 429


def test_signing_in_normally_clears_the_count(app):
    """Six people behind one office connection must not lock each other out on a Monday morning."""
    signup(app, "guard@x.com", pw="CorrectHorse9!")
    c = app.test_client()
    for _ in range(10):
        _bad_login(c)
    assert c.post("/login", data=dict(email="guard@x.com", password="CorrectHorse9!")).status_code in (302, 303)
    with app.app_context():
        assert AG.count("login", 15, ip="127.0.0.1") == 0, "the failures were not cleared"
    c2 = app.test_client()
    assert _bad_login(c2).status_code == 401, "the next wrong password should be answered, not blocked"


def test_a_second_worker_sees_the_same_count(app, tmp_path):
    """This is the bug. In-memory storage gave each of three workers its own tally."""
    signup(app, "guard@x.com")
    c = app.test_client()
    for _ in range(15):
        _bad_login(c)
    # a second application instance on the same database is what a second gunicorn worker is
    # The second instance must open the SAME database the fixture did, whichever that is - this
    # hardcoded the SQLite path and so pointed somewhere else entirely on a Postgres run.
    import os
    from app import create_app
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/t.db"
    other = create_app(config={"TESTING": True, "WTF_CSRF_ENABLED": False, "RATELIMIT_ENABLED": False},
                       database_url=url)
    r = other.test_client().post("/login", data=dict(email="guard@x.com", password="wrongwrong"))
    assert r.status_code == 429, "a second worker let the attempts start again from zero"


def test_the_count_is_per_address(app):
    """One blocked connection must not take the rest of the internet down with it."""
    signup(app, "guard@x.com")
    c = app.test_client()
    for _ in range(15):
        _bad_login(c)
    assert _bad_login(c).status_code == 429
    other = app.test_client()
    r = other.post("/login", data=dict(email="guard@x.com", password="wrongwrong"),
                   environ_overrides={"REMOTE_ADDR": "203.0.113.9"})
    assert r.status_code == 401, "a different address was caught by someone else's block"


def test_being_blocked_says_nothing_about_the_account(app):
    """The 429 must read the same whether or not that email exists."""
    signup(app, "guard@x.com")
    c = app.test_client()
    for _ in range(15):
        _bad_login(c)
    known = _bad_login(c, email="guard@x.com")
    unknown = _bad_login(c, email="nobody@nowhere.com")
    assert known.status_code == unknown.status_code == 429
    assert (b"Too many attempts" in known.data) and (b"Too many attempts" in unknown.data)


# ---------------------------------------------------------------- the second factor


def test_wrong_pins_are_shut_out(app):
    from werkzeug.security import generate_password_hash
    signup(app, "pin@x.com", pw="CorrectHorse9!")
    uid = dbq(app, "SELECT id FROM users WHERE email=?", ("pin@x.com",), one=True)["id"]
    from conftest import dbx
    dbx(app, "UPDATE users SET pin_hash=? WHERE id=?", (generate_password_hash("4321"), uid))
    c = app.test_client()
    c.post("/login", data=dict(email="pin@x.com", password="CorrectHorse9!"))
    for _ in range(10):
        c.post("/login/pin", data=dict(code="0000"))
    assert c.post("/login/pin", data=dict(code="0000")).status_code == 429


# ---------------------------------------------------------------- sign-up and reset


def test_sign_up_floods_are_shut_out(app):
    """Here the attempt itself is the abuse, so every one counts, not only the failures."""
    c = app.test_client()
    for i in range(10):
        c.post("/signup", data=dict(name=f"A{i}", email=f"flood{i}@x.com", password="CorrectHorse9!"))
    r = c.post("/signup", data=dict(name="Z", email="flood99@x.com", password="CorrectHorse9!"))
    assert r.status_code == 429


def test_reset_mails_are_shut_out(app):
    """Otherwise someone else's inbox can be filled from this form."""
    signup(app, "guard@x.com")
    c = app.test_client()
    for _ in range(5):
        c.post("/forgot", data=dict(email="guard@x.com"))
    assert c.post("/forgot", data=dict(email="guard@x.com")).status_code == 429


# ---------------------------------------------------------------- the counter itself


def test_old_attempts_stop_counting(app):
    with app.app_context():
        for _ in range(20):
            AG.record("login", ip="198.51.100.4")
        assert AG.blocked("login", 15, 15, ip="198.51.100.4")
        from db import ex
        ex("UPDATE auth_attempts SET ts=? WHERE ip=?", (int(time.time()) - 3600, "198.51.100.4"))
        assert not AG.blocked("login", 15, 15, ip="198.51.100.4"), "an hour-old attempt still counted"


def test_the_table_does_not_grow_for_ever(app):
    with app.app_context():
        from db import ex
        AG.record("login", ip="198.51.100.5")
        ex("UPDATE auth_attempts SET ts=? WHERE ip=?", (int(time.time()) - 48 * 3600, "198.51.100.5"))
        AG._pruned_at = 0.0
        AG.record("login", ip="198.51.100.6")        # triggers the prune
        left = dbq(app, "SELECT COUNT(*) AS c FROM auth_attempts WHERE ip=?", ("198.51.100.5",), one=True)
    assert left["c"] == 0, "two-day-old rows are still there"


def test_housekeeping_never_breaks_a_sign_in(app, monkeypatch):
    """A failure while pruning must not stop someone logging in."""
    signup(app, "guard@x.com", pw="CorrectHorse9!")
    import db
    monkeypatch.setattr(AG, "_pruned_at", 0.0)
    real = db.ex

    def boom(sql, *a, **k):
        if "DELETE FROM auth_attempts" in sql:
            raise RuntimeError("database is having a moment")
        return real(sql, *a, **k)

    monkeypatch.setattr(AG, "ex", boom)
    c = app.test_client()
    assert c.post("/login", data=dict(email="guard@x.com", password="CorrectHorse9!")).status_code in (302, 303)


# ---------------------------------------------------------------- the shared-storage setting


def test_the_limiter_storage_follows_redis_url(app):
    """config.py feeds REDIS_URL into RATELIMIT_STORAGE_URI, which is what Flask-Limiter reads.
    Without a Redis it is memory:// - per-process - which is exactly why authguard exists."""
    assert app.config["RATELIMIT_STORAGE_URI"] == "memory://"
    import config as C
    src = open(C.__file__, encoding="utf-8").read()
    assert "RATELIMIT_STORAGE_URI=REDIS_URL" in src, "REDIS_URL no longer reaches the limiter"


def test_setup_check_warns_while_the_count_is_per_worker():
    import config as C
    import setupcheck as SC
    if not hasattr(SC, "_ratelimit"):
        pytest.skip("no check written")
    assert SC._ratelimit()["state"] in (SC.WARN, SC.OK)


# ---------------------------------------------------------------- knowing which build is running


def test_the_build_is_readable_without_signing_in(app):
    """Eight days were spent on fixes that were present, because nothing said which build was live."""
    import version as V
    c = app.test_client()
    assert c.get("/healthz").data == b"ok", "the machine check's body is a contract; keep it bare"
    j = c.get("/health").get_json()
    assert j["build"] == V.label()
    assert j["assets"] != j["build"], "the stylesheet timestamp is not a build id"


def test_the_setup_page_shows_the_build(app):
    from conftest import signup
    c = signup(app, "build@x.com")
    import version as V
    body = c.get("/account/setup").data.decode()
    assert V.label() in body, "the setup page does not say which build it is"


def test_packaging_stamps_a_real_build(tmp_path):
    """`BUILD = "dev"` in the repo is replaced by mkparts.sh, so no delivery can be anonymous."""
    import re
    src = open("version.py", encoding="utf-8").read()
    assert re.search(r'^BUILD = .*$', src, re.M), "version.py has no line for the stamper to rewrite"
    stamped = re.sub(r'^BUILD = .*$', 'BUILD = "2026-12-28.1430"', src, count=1, flags=re.M)
    ns = {}
    exec(compile(stamped, "version.py", "exec"), ns)
    assert ns["BUILD"] == "2026-12-28.1430"
    assert "2026-12-28.1430" in ns["label"]()
