"""Nothing a visitor types reaches the database as instructions.

Table and column names cannot be passed as SQL parameters, so the app interpolates them into the
query string. That is correct and unavoidable - but it means the allowlist in `mod()` and the
column check behind `?sort=` are load-bearing, and a new route that interpolates something else is
how injection arrives. These tests throw the usual payloads at every place a name reaches SQL and
then check the database is still intact.
"""
import pytest

from conftest import dbq, dbx, signup

PAYLOADS = [
    "content_items; DROP TABLE content_items;--",
    "content_items' OR '1'='1",
    "content_items UNION SELECT password_hash FROM users",
    'content_items"; DELETE FROM users WHERE "1"="1',
    "../../etc/passwd",
    "users",                                   # a real table, but not a module
    "sqlite_master",
    "content_items\x00",
    "%27%20OR%201%3D1",
]


def _tables(app):
    return {r["name"] for r in dbq(app, "SELECT name FROM sqlite_master WHERE type='table'")}


def test_a_made_up_module_name_never_reaches_sql(app):
    o = signup(app, "inj@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    o.post("/m/content_items/save", data=dict(title="Keep me", channel="Instagram"))
    before_tables, before_users = _tables(app), dbq(app, "SELECT COUNT(*) c FROM users", one=True)["c"]

    for p in PAYLOADS:
        for url in (f"/m/{p}", f"/m/{p}/new", f"/m/{p}/export", f"/m/{p}/save", f"/m/{p}/1/edit", f"/kanban/{p}"):
            r = o.get(url)
            assert r.status_code in (301, 302, 400, 403, 404, 405), f"GET {url} answered {r.status_code}"
            o.post(url, data=dict(title="x"))

    assert _tables(app) == before_tables, "a table was created or dropped"
    assert dbq(app, "SELECT COUNT(*) c FROM users", one=True)["c"] == before_users, "users were deleted"
    assert dbq(app, "SELECT COUNT(*) c FROM content_items", one=True)["c"] >= 1, "records were deleted"


def test_the_sort_parameter_cannot_name_an_arbitrary_column(app):
    """?sort=col:X reaches ORDER BY, so X has to be checked against the module's own fields."""
    o = signup(app, "inj2@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    o.post("/m/content_items/save", data=dict(title="Keep me", channel="Instagram"))
    before = _tables(app)
    for bad in ("col:password_hash", "col:(SELECT password_hash FROM users)", "col:1;DROP TABLE users;--",
                "col:title--", "col:*", "col:../x", "col:" + "a" * 500):
        for d in ("asc", "desc", "'; DROP TABLE users;--"):
            r = o.get(f"/m/content_items?sort={bad}&dir={d}")
            assert r.status_code in (200, 400, 404), f"sort={bad} answered {r.status_code}"
            if r.status_code == 200:
                assert "password_hash" not in r.data.decode(), f"sort={bad} exposed a password column"
    assert _tables(app) == before


def test_a_record_id_that_is_not_a_number_is_refused(app):
    o = signup(app, "inj3@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    for bad in ("1 OR 1=1", "1;DROP TABLE users;--", "-1", "0", "99999999999999999999", "abc", "1.5"):
        for url in (f"/m/content_items/{bad}/edit", f"/m/content_items/{bad}/delete", f"/boards/{bad}"):
            r = o.get(url)
            assert r.status_code in (301, 302, 400, 403, 404, 405), f"{url} answered {r.status_code}"
    assert dbq(app, "SELECT COUNT(*) c FROM users", one=True)["c"] >= 1


def test_what_someone_types_is_shown_as_text_not_run_as_markup(app):
    """Stored XSS: a title with a script tag must come back escaped wherever it is displayed."""
    o = signup(app, "xss@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    bomb = "<script>alert(1)</script>"
    o.post("/m/content_items/save", data=dict(title=bomb, channel="Instagram", notes=f"img <img src=x onerror={bomb}>"))
    for p in ("/m/content_items", "/app", "/calendar", "/search?q=script"):
        r = o.get(p)
        if r.status_code != 200:
            continue
        body = r.data.decode()
        assert "<script>alert(1)</script>" not in body, f"{p} rendered a script tag from a record"
        assert "onerror=<script>" not in body, f"{p} rendered an event handler from a record"
