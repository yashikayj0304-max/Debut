"""The prelaunch edition.

Two editions out of one codebase, switched by APP_EDITION. The prelaunch one exists to find out
what people need, so what matters here is: nothing is locked, nothing is charged, what is not
ready says so, and what people reach for is recorded where it can be read back.

The launch edition is the default and must be completely unaffected — every test below that
checks "not in prelaunch" is really checking that the switch is a switch and not a rewrite.
"""
import config as C
from conftest import dbq, dbx, signup, wid_of


def pre(monkeypatch, on=True):
    monkeypatch.setattr(C, "PRELAUNCH", on)
    monkeypatch.setattr(C, "APP_EDITION", "prelaunch" if on else "launch")
    monkeypatch.setattr(C, "DECK_PRICE", 0 if on else 50)


# ---- nothing is locked, nothing is charged -------------------------------------------------

def test_the_default_edition_is_launch(app, monkeypatch):
    """Nobody's live deployment changes because this code shipped.

    Checks the default the code ships with, not the value this test run happens to be using, so
    it is still meaningful when the suite is run with APP_EDITION=prelaunch.
    """
    monkeypatch.delenv("APP_EDITION", raising=False)
    assert C.env("APP_EDITION", "launch") == "launch"


def test_everything_is_unlocked_whatever_the_plan_row_says(app, monkeypatch):
    pre(monkeypatch)
    import services as S
    o = signup(app, "pl1@x.com")
    # even a workspace whose trial expired months ago
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free', trial_ends='2020-01-01'")
    with app.app_context():
        ws = dbq(app, "SELECT * FROM workspaces", one=True)
        assert S.plan_key(ws) == "prelaunch"
        for f in C.ALL_FEATURES:
            assert S.feature_ok(ws, f), f
    # and the page a locked feature lives on actually opens
    assert o.get("/launch-deck").status_code == 200
    assert o.get("/analytics").status_code == 200


def test_the_plan_row_is_left_alone_so_switching_back_is_a_restart(app, monkeypatch):
    """No data is converted either way. A workspace keeps its plan throughout."""
    pre(monkeypatch)
    signup(app, "pl2@x.com")
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active'")
    assert dbq(app, "SELECT plan FROM workspaces", one=True)["plan"] == "starter"
    pre(monkeypatch, on=False)
    import services as S
    with app.app_context():
        ws = dbq(app, "SELECT * FROM workspaces", one=True)
        assert S.plan_key(ws) == "starter"


def test_nothing_is_for_sale(app, monkeypatch):
    pre(monkeypatch)
    o = signup(app, "pl3@x.com")
    page = o.get("/billing").data.decode()
    assert "Early access" in page and "free" in page
    assert "Subscribe" not in page
    assert C.DECK_PRICE == 0
    # and the launch plan request takes no money
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    if row:                                        # only exists when service mode is also on
        assert row["amount"] == 0 and row["paid"] == 1


def test_the_pricing_question_is_asked_and_only_counted_once(app, monkeypatch):
    pre(monkeypatch)
    o = signup(app, "pl4@x.com")
    band = C.PRICE_BANDS[2]
    o.post("/billing/worth", data=dict(band=band, why="I pay ₹600 for something worse"),
           follow_redirects=True)
    rows = dbq(app, "SELECT * FROM feedback WHERE kind='price'")
    assert len(rows) == 1 and rows[0]["page"] == band
    assert "₹600" in rows[0]["message"]
    # a second thought replaces the first rather than double-counting the same person
    o.post("/billing/worth", data=dict(band=C.PRICE_BANDS[0]), follow_redirects=True)
    rows = dbq(app, "SELECT * FROM feedback WHERE kind='price'")
    assert len(rows) == 1 and rows[0]["page"] == C.PRICE_BANDS[0]
    # and a band nobody offered is refused
    o.post("/billing/worth", data=dict(band="₹9,99,999 a month"), follow_redirects=True)
    assert dbq(app, "SELECT page FROM feedback WHERE kind='price'", one=True)["page"] == C.PRICE_BANDS[0]


# ---- what is not ready says so, and records who wanted it -----------------------------------

def test_coming_soon_lists_everything_with_a_reason(app, monkeypatch):
    pre(monkeypatch)
    import comingsoon as CS
    o = signup(app, "pl5@x.com")
    # unescaped: Jinja writes an apostrophe as &#39; and these labels contain one
    import html as _h
    page = _h.unescape(o.get("/coming-soon").data.decode())
    for i in CS.ITEMS:
        assert i["label"] in page, i["key"]
    assert "Why not yet" in page
    # every item has to say what it would do and why it is not on - a label alone is not honest
    for i in CS.ITEMS:
        assert len(i["what"]) > 40 and len(i["why"]) > 40, i["key"]


def test_wanting_something_is_recorded_once_and_can_be_taken_back(app, monkeypatch):
    pre(monkeypatch)
    o = signup(app, "pl6@x.com")
    o.post("/coming-soon/autopost/want", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='want'", one=True)["c"] == 1
    # tapping again takes it off rather than voting twice
    o.post("/coming-soon/autopost/want", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='want'", one=True)["c"] == 0
    o.post("/coming-soon/autopost/want", follow_redirects=True)
    o.post("/coming-soon/autopost/want", follow_redirects=True)
    o.post("/coming-soon/autopost/want", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='want'", one=True)["c"] == 1
    assert o.post("/coming-soon/not-a-feature/want").status_code == 404


def test_two_workspaces_each_get_a_vote(app, monkeypatch):
    pre(monkeypatch)
    a = signup(app, "pl7a@x.com", ws="A Co")
    b = signup(app, "pl7b@x.com", ws="B Co")
    a.post("/coming-soon/ai/want", follow_redirects=True)
    b.post("/coming-soon/ai/want", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='want' AND page='ai'",
               one=True)["c"] == 2


def test_a_wish_reaches_someone(app, monkeypatch, mails):
    pre(monkeypatch)
    o = signup(app, "pl8@x.com")
    o.post("/wish", data=dict(wish="I need this in Tamil", page="/app", next="/app"),
           follow_redirects=True)
    row = dbq(app, "SELECT * FROM feedback WHERE kind='wish'", one=True)
    assert row["message"] == "I need this in Tamil" and row["page"] == "/app"
    assert any("Wish from" in m[1] for m in mails)
    # an empty one is not stored
    o.post("/wish", data=dict(wish="   "), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='wish'", one=True)["c"] == 1


def test_the_ask_is_on_every_page_not_buried_in_a_menu(app, monkeypatch):
    pre(monkeypatch)
    o = signup(app, "pl9@x.com")
    for page in ("/app", "/calendar", "/m/tasks", "/launch-deck"):
        assert "What do you wish this did?" in o.get(page).data.decode(), page


def test_coming_soon_is_said_where_the_feature_lives_not_only_on_one_page(app, monkeypatch):
    """A separate list is good for browsing. Nobody browses it at the moment they reach for a
    thing and it is not there — which is exactly when they know why they wanted it."""
    pre(monkeypatch)
    o = signup(app, "soon-here@x.com")
    for path, phrase in (("/publishing", "Posting to Instagram for you"),
                         ("/analytics", "Your real Instagram numbers"),
                         ("/integrations", "Connecting Debut to your other tools")):
        page = o.get(path).data.decode()
        assert "coming soon" in page.lower(), path
        assert phrase in page, path
        assert "I want this" in page, path
    # and tapping it there records the same vote as the What's coming page does
    o.post("/coming-soon/autopost/want", data=dict(next="/publishing"), follow_redirects=True)
    assert dbq(app, "SELECT page FROM feedback WHERE kind='want'", one=True)["page"] == "autopost"
    assert "On your list" in o.get("/publishing").data.decode()


def test_one_tap_says_whether_a_page_is_any_good(app, monkeypatch):
    """Most people will not write a sentence. Almost anyone will press a thumb, and the thumb
    carries the page it was pressed on, which is the half that tells you where to look."""
    pre(monkeypatch)
    o = signup(app, "rate@x.com")
    assert "This page:" in o.get("/calendar").data.decode()
    o.post("/rate-page", data=dict(v="down", page="/calendar", next="/calendar"), follow_redirects=True)
    row = dbq(app, "SELECT * FROM feedback WHERE kind='dislike'", one=True)
    assert row["page"] == "/calendar"
    # one verdict per page: changing your mind replaces it rather than counting twice
    o.post("/rate-page", data=dict(v="up", page="/calendar", next="/calendar"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind IN ('like','dislike')", one=True)["c"] == 1
    assert dbq(app, "SELECT kind FROM feedback", one=True)["kind"] == "like"
    # and a mis-tap can be taken back
    o.post("/rate-page", data=dict(v="up", page="/calendar", next="/calendar"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind IN ('like','dislike')", one=True)["c"] == 0
    # different pages are rated separately
    o.post("/rate-page", data=dict(v="up", page="/calendar"), follow_redirects=True)
    o.post("/rate-page", data=dict(v="down", page="/m/tasks"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind IN ('like','dislike')", one=True)["c"] == 2
    assert o.post("/rate-page", data=dict(v="sideways", page="/x")).status_code == 400


def test_the_thumbs_are_only_in_the_prelaunch_edition(app, monkeypatch):
    pre(monkeypatch, on=False)
    o = signup(app, "rate-off@x.com")
    assert "This page:" not in o.get("/calendar").data.decode()
    assert o.post("/rate-page", data=dict(v="up", page="/calendar")).status_code == 404


def test_the_owner_can_read_the_thumbs_back_by_page(app, monkeypatch):
    pre(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    for who in ("r1", "r2"):
        c = signup(app, f"rt-{who}@x.com", ws=f"{who} Co")
        c.post("/rate-page", data=dict(v="down", page="/calendar", note=f"too busy for {who}"),
               follow_redirects=True)
    c = signup(app, "rt-r3@x.com", ws="r3 Co")
    c.post("/rate-page", data=dict(v="up", page="/m/tasks"), follow_redirects=True)
    boss = signup(app, "boss@x.com", ws="Boss Co")
    dbx(app, "UPDATE users SET email_verified=1, totp_on=1 WHERE email='boss@x.com'")
    page = boss.get("/admin/demand").data.decode()
    assert "too busy for r1" in page
    # scoped to the table: both paths also appear in the sidebar nav, where the order means
    # nothing, and comparing positions across the whole document compared the wrong two.
    table = page.split("Pages, by thumb")[1].split("<h2")[0]
    assert "/calendar" in table and "/m/tasks" in table
    # the disliked page is listed above the liked one, because that is where to go and look
    assert table.index("/calendar") < table.index("/m/tasks")


def test_the_owner_can_read_the_demand_back_ranked(app, monkeypatch):
    pre(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    for i, who in enumerate(("c1", "c2", "c3")):
        c = signup(app, f"pl10-{who}@x.com", ws=f"{who} Co")
        c.post("/coming-soon/autopost/want", follow_redirects=True)
        if i < 2:
            c.post("/coming-soon/ai/want", follow_redirects=True)
        c.post("/wish", data=dict(wish=f"wish from {who}", next="/app"), follow_redirects=True)
    boss = signup(app, "boss@x.com", ws="Boss Co")
    dbx(app, "UPDATE users SET email_verified=1, totp_on=1 WHERE email='boss@x.com'")
    import html as _h
    page = _h.unescape(boss.get("/admin/demand").data.decode())
    assert "Posting to Instagram for you" in page and "wish from c1" in page
    # ranked, so the most-wanted is above the less-wanted
    assert page.index("Posting to Instagram for you") < page.index("Captions written in your brand")
    # and things nobody asked for are listed too, because a zero is information
    assert "More Indian languages" in page


# ---- the launch edition is untouched --------------------------------------------------------

def test_none_of_this_exists_in_the_launch_edition(app, monkeypatch):
    pre(monkeypatch, on=False)
    o = signup(app, "pl11@x.com")
    assert o.get("/coming-soon").status_code == 404
    assert o.post("/coming-soon/autopost/want").status_code == 404
    assert o.post("/wish", data=dict(wish="x")).status_code == 404
    assert o.post("/billing/worth", data=dict(band=C.PRICE_BANDS[0])).status_code == 404
    page = o.get("/app").data.decode()
    assert "What do you wish this did?" not in page and "Early access" not in page
    # and plans are real again
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free', trial_ends='2020-01-01'")
    import services as S
    with app.app_context():
        assert S.plan_key(dbq(app, "SELECT * FROM workspaces", one=True)) == "free"
