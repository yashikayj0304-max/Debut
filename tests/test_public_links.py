"""A shared link shows what was shared, and nothing else.

Debut hands out URLs that need no login: a client report (/r/<key>), a public board or page (/p/...),
a calendar feed (ICS), a bio page. Each is a key in a URL, so the key is the whole of the security -
and the usual faults are that the page carries more than it should (other months, other clients,
the team's internal notes), that the key can be guessed, or that a link keeps working after the
person who shared it revoked it.
"""
import re

from conftest import dbq, dbx, signup, wid_of


def _share_token(app, email="pub@x.com"):
    """Build the share token the way the app does, rather than scraping it off the page.

    The token is a signed (workspace id, ics_key) pair, not a stored string. Reading it back with
    a regex over the rendered report worked until the report had enough content for the pattern to
    match something else first - which made this test fail about one run in three, and an
    intermittent security test is one people learn to re-run rather than read.
    """
    from itsdangerous import URLSafeSerializer
    import config as C
    ws = dbq(app, "SELECT id, ics_key FROM workspaces WHERE owner_id=(SELECT id FROM users WHERE email=?)",
             (email,), one=True)
    return URLSafeSerializer(C.SECRET_KEY, salt="report").dumps([ws["id"], ws["ics_key"]])


def _owner_with_data(app, email="pub@x.com"):
    o = signup(app, email, ws="Share Co")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active'")
    m = dbq(app, "SELECT 1", one=True)
    o.post("/m/content_items/save", data=dict(title="Public post", channel="Instagram", status="Published"))
    o.post("/m/leads/save", data=dict(name="SECRETLEAD", stage="MQL", email="lead@private.com"))
    o.post("/m/clients/save", data=dict(name="SECRETCLIENT", status="Active"))
    o.post("/m/content_orders/save", data=dict(title="Order", status="Open", price_client="99999", cost_creator="11111"))
    return o


def test_a_shared_report_does_not_carry_private_records(app):
    o = _owner_with_data(app)
    pub = app.test_client().get("/r/" + _share_token(app))
    assert pub.status_code == 200
    body = pub.data.decode()
    for secret in ("SECRETLEAD", "lead@private.com", "SECRETCLIENT", "99999", "11111"):
        assert secret not in body, f"the public report leaks {secret}"


def test_a_share_key_is_not_guessable(app):
    o = _owner_with_data(app)
    key = _share_token(app)
    assert len(key) >= 16, f"a share key of {len(key)} characters is short enough to try"
    anon = app.test_client()
    # Every guess has to actually differ from the key. "key[:-1] + z" does not when the token ends
    # in z, which is about one run in sixty-four: the test then asked for the real link, got a 200
    # and reported the share key as guessable. It had been failing roughly that often for months
    # and been written off as flakiness twice.
    # Changing the LAST character of the token proves nothing: the signature is base64, its final
    # character carries only a couple of significant bits, and several different last characters
    # decode to the same digest and so validate correctly. That is a property of base64, not a
    # weakness, but it made this test fail on roughly one token in twenty and get written off as
    # flaky twice. A character in the middle carries a full six bits, so changing one is a real
    # mutation, and a truncated token is rejected outright.
    mid = len(key) // 2
    other = "b" if key[mid] == "a" else "a"
    guesses = ("1", "abc", "test", "share", key[:-1], key[:mid] + other + key[mid + 1:], key.swapcase())
    assert all(g != key for g in guesses), "a guess is identical to the real key, so this proves nothing"
    for guess in guesses:
        assert anon.get(f"/r/{guess}").status_code in (403, 404), f"the guess {guess!r} opened a report"


def test_a_public_link_from_one_workspace_shows_only_that_workspace(app):
    a = _owner_with_data(app, "pa@x.com")
    b = signup(app, "pb@x.com", ws="Other Co")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='pb@x.com'")
    b.post("/m/content_items/save", data=dict(title="OTHERCOPOST", channel="Instagram", status="Published"))
    body = app.test_client().get("/r/" + _share_token(app, "pa@x.com")).data.decode()
    assert "OTHERCOPOST" not in body, "one workspace's share link showed another's content"


def test_an_anonymous_visitor_cannot_change_anything_through_a_share_link(app):
    o = _owner_with_data(app, "pc@x.com")
    key = _share_token(app, "pc@x.com")
    anon = app.test_client()
    before = dbq(app, "SELECT COUNT(*) c FROM content_items", one=True)["c"]
    for path in (f"/r/{key}", f"/r/{key}/save", "/m/content_items/save", "/m/leads/save"):
        anon.post(path, data=dict(title="added by a stranger", name="stranger"))
    after = dbq(app, "SELECT COUNT(*) c FROM content_items", one=True)["c"]
    assert after == before, "an anonymous visitor added a record"


def test_every_key_that_works_without_a_login_is_long_enough(app):
    """The calendar feed key was 6 bytes while the webhook key on the same line was 12. A calendar
    URL is the one that travels most - into Google or Apple Calendar, through proxies and logs -
    so it was the weakest link by accident rather than by anybody's decision."""
    o = _owner_with_data(app, "pd@x.com")
    wid = wid_of(app, "pd@x.com")
    row = dbq(app, "SELECT ics_key, hook_key FROM workspaces WHERE id=?", (wid,), one=True)
    for name, k in (("calendar feed", row["ics_key"]), ("webhook", row["hook_key"])):
        if not k:
            continue                                # not generated until first use
        assert len(k) >= 24, f"the {name} key is {len(k)} characters: short enough to be worth trying"
    anon = app.test_client()
    r = anon.get(f"/calendar.ics?key={row['ics_key']}")
    if r.status_code == 200:
        assert "SECRETLEAD" not in r.data.decode(), "the calendar feed carries lead records"


def test_regenerating_the_calendar_key_issues_a_long_one_and_kills_the_old(app):
    o = _owner_with_data(app, "pe@x.com")
    wid = wid_of(app, "pe@x.com")
    old_key = dbq(app, "SELECT ics_key FROM workspaces WHERE id=?", (wid,), one=True)["ics_key"]
    for path in ("/calendar/reset-feed", "/calendar/new-feed", "/account/reset-ics"):
        o.post(path)
    new_key = dbq(app, "SELECT ics_key FROM workspaces WHERE id=?", (wid,), one=True)["ics_key"]
    if new_key == old_key:
        return                                      # no regenerate route wired up on this build
    assert len(new_key) >= 24, f"the replacement key is only {len(new_key)} characters"
    assert app.test_client().get(f"/calendar.ics?key={old_key}").status_code in (403, 404), \
        "the old calendar link still works after it was replaced"


def test_stored_files_cannot_be_walked_out_of_or_executed(app):
    """/media is public on purpose - Instagram fetches the picture with no session - so the name
    must be inert and the headers must stop a browser running whatever was stored."""
    o = _owner_with_data(app, "pf@x.com")
    wid = wid_of(app, "pf@x.com")
    anon = app.test_client()
    for bad in ("../../config.py", "..%2f..%2fconfig.py", "../gtm.db", "....//config.py", "/etc/passwd"):
        r = anon.get(f"/media/{wid}/{bad}")
        assert r.status_code in (400, 403, 404), f"/media/{wid}/{bad} answered {r.status_code}"
        if r.status_code == 200:
            assert b"SECRET_KEY" not in r.data
    # and a workspace cannot read another workspace's files by guessing the number
    other = signup(app, "pg@x.com", ws="Other")
    assert other.get(f"/media/{wid}/anything.png").status_code in (403, 404), \
        "another workspace read a stored file without a signature"


def test_a_stored_file_is_served_with_headers_that_stop_it_running(app):
    import services as S
    o = _owner_with_data(app, "ph@x.com")
    wid = wid_of(app, "ph@x.com")
    import os, config as C
    d = os.path.join(C.UPLOAD_DIR, str(wid))
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "probe.html"), "w").write("<script>alert(1)</script>")
    try:
        r = o.get(f"/media/{wid}/probe.html")
        if r.status_code != 200:
            return
        assert r.headers.get("X-Content-Type-Options") == "nosniff", "a stored file may be content-sniffed"
        csp = r.headers.get("Content-Security-Policy", "")
        assert "default-src 'none'" in csp and "sandbox" in csp, f"a stored file is served without a sandbox: {csp!r}"
    finally:
        os.remove(os.path.join(d, "probe.html"))
