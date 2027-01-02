"""The prelaunch edition.

Two editions out of one codebase, switched by APP_EDITION. The prelaunch one exists to find out
what people need, so what matters here is: nothing is locked, nothing is charged, what is not
ready says so, and what people reach for is recorded where it can be read back.

The launch edition is the default and must be completely unaffected — every test below that
checks "not in prelaunch" is really checking that the switch is a switch and not a rewrite.
"""
import os

import config as C
from conftest import dbq, dbx, signup, wid_of


def pre(monkeypatch, on=True, price=None):
    monkeypatch.setattr(C, "PRELAUNCH", on)
    monkeypatch.setattr(C, "APP_EDITION", "prelaunch" if on else "launch")
    # The shipped default is 50 in BOTH editions: the app is free, the launch plan is not.
    # Tests that want the free-deck shape ask for it explicitly with pre(mp, price=0).
    monkeypatch.setattr(C, "DECK_PRICE", 50 if price is None else price)


# ---- nothing is locked, nothing is charged -------------------------------------------------

def test_the_package_decides_the_edition_and_an_env_var_still_wins(app, tmp_path, monkeypatch):
    """"The prelaunch version" has to be something you can download and deploy, not a setting
    you must remember to add in Render and could forget or lose when a service is recreated.
    So an EDITION file next to config.py names it. An environment variable still overrides,
    so nothing changes for a deployment that already sets one."""
    import os as _os
    import config as C2
    # the real file that ships in this package, checked before anything is monkeypatched
    real = _os.path.join(_os.path.dirname(_os.path.abspath(C2.__file__)), "EDITION")
    assert _os.path.exists(real), "the package must say which edition it is"
    assert open(real).read().strip() in ("prelaunch", "launch")

    f = tmp_path / "EDITION"
    monkeypatch.setattr(C2.os.path, "dirname", lambda _p: str(tmp_path))
    for word, want in (("prelaunch", "prelaunch"), ("launch", "launch"),
                       ("  PreLaunch \n", "prelaunch"), ("nonsense", "nonsense"), ("", "")):
        f.write_text(word)
        assert C2._edition_from_file() == want, word
    f.unlink()
    assert C2._edition_from_file() == ""            # no file at all is not an error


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
    # "Nothing is for sale" means no subscription. The launch plan still costs ₹50 here, on
    # purpose: the app being free is not the same as everything being free, and what someone
    # will actually pay for is the one thing a free trial can never tell you.
    assert C.DECK_PRICE == 50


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


def test_the_launch_plan_is_still_priced_in_the_prelaunch_edition(app, monkeypatch):
    """Free app, paid launch plan. Everybody says yes to free, so a free trial tells you nothing
    about who would pay; this is the one question it can answer."""
    pre(monkeypatch)
    monkeypatch.setattr(C, "DECK_SERVICE", True)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    o = signup(app, "pl-price@x.com")
    assert f"\u20b9{C.DECK_PRICE}" in o.get("/launch-deck").data.decode()
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["amount"] == 50 and row["paid"] == 0 and row["status"] == "unpaid"


def test_the_check_in_asks_three_short_questions_and_files_them(app, monkeypatch):
    pre(monkeypatch)
    o = signup(app, "pl-ci@x.com")
    page = o.get("/app").data.decode()
    assert "Can we borrow 30 seconds" in page and "ciModal" in page
    o.post("/checkin", data=dict(did="plan next month's posts", got="partly",
                                 worth="if it posted for me", page="/app"), follow_redirects=True)
    row = dbq(app, "SELECT * FROM feedback WHERE kind='checkin'", one=True)
    assert "plan next month" in row["message"] and "partly" in row["message"]
    assert "if it posted for me" in row["message"]
    # an empty one is not stored, and a made-up answer to the middle question is dropped
    o.post("/checkin", data=dict(did="", got="", worth=""), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM feedback WHERE kind='checkin'", one=True)["c"] == 1
    o.post("/checkin", data=dict(did="x", got="banana"), follow_redirects=True)
    rows = dbq(app, "SELECT message FROM feedback WHERE kind='checkin' ORDER BY id DESC")
    assert "banana" not in rows[0]["message"]


def test_the_check_in_is_only_in_the_prelaunch_edition(app, monkeypatch):
    pre(monkeypatch, on=False)
    o = signup(app, "pl-ci2@x.com")
    assert "Can we borrow 30 seconds" not in o.get("/app").data.decode()
    assert o.post("/checkin", data=dict(did="x")).status_code == 404


def test_the_check_in_carries_its_studio_guard(app, monkeypatch):
    """A modal over the Create studio would cover a half-finished design, so the script refuses
    to run there.

    This asserts the guard is PRESENT, not that it works: the decision is client-side and pytest
    never runs it. The behaviour itself is covered in the browser by sim/checkin.py, which loads
    the studio and confirms the dialog stays shut. Naming it this way so nobody reads a green
    tick here as proof of the behaviour.
    """
    pre(monkeypatch)
    o = signup(app, "pl-ci3@x.com")
    page = o.get("/studio").data.decode()
    assert 'location.pathname.indexOf("/studio") === 0' in page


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


# ---- the public pricing page, and the deck's mode ------------------------------------------

def test_the_public_pricing_page_sells_nothing_in_prelaunch(app, monkeypatch):
    """/billing was converted for this edition and /pricing was not.

    /pricing needs no login: it is the one page a stranger reads before deciding whether to
    sign up. It was still showing five plans with prices and a monthly AI credit allowance,
    in an edition where nothing is locked, nothing is charged and no credit can be spent.
    """
    pre(monkeypatch)
    p = app.test_client().get("/pricing").data.decode()
    # match the rendered price, not a bare "999": the page inlines CSS with z-index:9999
    assert "\u20b9999" not in p and "\u20b93,999" not in p, "a plan price is still on the page"
    assert "AI credit" not in p, "an AI credit allowance is advertised where none can be spent"
    assert "Everything, free" in p and "Start free" in p


def test_the_public_pricing_page_still_sells_plans_in_the_launch_edition(app, monkeypatch):
    pre(monkeypatch, on=False)
    p = app.test_client().get("/pricing").data.decode()
    assert "AI credits" in p and "\u20b9999" in p, "the launch edition lost its plan table"


def test_the_deck_never_points_at_an_api_that_cannot_answer(tmp_path):
    """The deck's mode is read before the edition is known, and defaulted to "auto".

    That was safe only while the edition came from deploy/env-prelaunch.txt, which sets
    LAUNCH_DECK_MODE=service next to it. With the EDITION file as the switch, a deployment
    that sets no variables got prelaunch with the deck still calling an API it has no key
    for -- the headline feature, dead for the first person who pressed it.

    Each case runs in its own interpreter: config resolves this once, at import.
    """
    import subprocess
    import sys
    code = ("import os;os.environ['SECRET_KEY']='x'*32\n"
            "import config as C;print(C.APP_EDITION, C.DECK_SERVICE)")

    def run(**env):
        e = {k: v for k, v in os.environ.items()
             if k not in ("APP_EDITION", "LAUNCH_DECK_MODE", "ANTHROPIC_API_KEY")}
        e.update(env)
        out = subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(C.__file__),
                             capture_output=True, text=True, env=e)
        assert out.returncode == 0, out.stderr
        ed, svc = out.stdout.split()
        return ed, svc == "True"

    # the EDITION file alone, no variables: the deck must be a queue, not a dead button
    assert run() == ("prelaunch", True)
    # launch edition before a key is added: same reasoning, it still cannot generate
    assert run(APP_EDITION="launch") == ("launch", True)
    # launch edition with a key: generate, as intended
    assert run(APP_EDITION="launch", ANTHROPIC_API_KEY="sk-test") == ("launch", False)
    # whoever says it explicitly still wins, in either edition
    assert run(APP_EDITION="prelaunch", LAUNCH_DECK_MODE="auto") == ("prelaunch", False)


def test_the_price_answers_and_the_check_in_are_readable_back(app, monkeypatch):
    """Both were written to the database and shown on no page.

    The prelaunch edition exists to ask two questions -- what would you pay, and did you manage
    what you came to do -- and the answers were landing in the raw feedback inbox, interleaved
    with thumbs and wishes and indistinguishable from them. Collecting an answer nobody can
    read back is the same as not asking.
    """
    import html as _h
    pre(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss2@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)

    band = C.PRICE_BANDS[0]
    a = signup(app, "pc-a@x.com", ws="A Co")
    a.post("/billing/worth", data=dict(band=band, why="already pay for something worse"),
           follow_redirects=True)
    a.post("/checkin", data=dict(did="plan next month", got="no",
                                  worth="not until it posts for me"), follow_redirects=True)
    b = signup(app, "pc-b@x.com", ws="B Co")
    b.post("/billing/worth", data=dict(band=C.PRICE_BANDS[-1]), follow_redirects=True)
    b.post("/checkin", data=dict(did="", got="yes", worth=""), follow_redirects=True)

    boss = signup(app, "boss2@x.com", ws="Boss2 Co")
    dbx(app, "UPDATE users SET email_verified=1, totp_on=1 WHERE email='boss2@x.com'")
    page = _h.unescape(boss.get("/admin/demand").data.decode())

    money = page.split("What it would be worth to them")[1].split('<h2')[0]
    assert band in money and C.PRICE_BANDS[-1] in money
    assert "already pay for something worse" in money, "the reason they gave is not shown"

    ci = page.split("The ten-minute check-in")[1].split('<h2')[0]
    assert "plan next month" in ci and "not until it posts for me" in ci
    assert "Managed what they came for" in ci

    # a second answer replaces the first rather than counting the same person twice
    a.post("/billing/worth", data=dict(band=C.PRICE_BANDS[-1]), follow_redirects=True)
    money = _h.unescape(boss.get("/admin/demand").data.decode()
                        ).split("What it would be worth to them")[1].split('<h2')[0]
    rows = dict(zip(C.PRICE_BANDS, [None] * len(C.PRICE_BANDS)))
    assert len(rows) >= 2
    assert "2</b>" in money, "two people on one band should count as two"


def test_the_signup_list_downloads_and_only_for_the_platform_owner(app, monkeypatch):
    """Reading addresses off a screen is not a list you can write back to.

    And because this is every real address the app holds, the test that matters is the one
    that proves an ordinary signed-in customer cannot fetch it.
    """
    pre(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss3@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)

    nosy = signup(app, "nosy@x.com", ws="Nosy Co")
    assert nosy.get("/admin/people.csv").status_code == 404, \
        "an ordinary customer could download every address in the app"

    signup(app, "member@x.com", ws="Member Co")
    boss = signup(app, "boss3@x.com", ws="Boss3 Co")
    dbx(app, "UPDATE users SET email_verified=1, totp_on=1 WHERE email='boss3@x.com'")
    r = boss.get("/admin/people.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["Content-Type"]
    assert "attachment" in r.headers["Content-Disposition"]

    body = r.data.decode()
    assert body.splitlines()[0].startswith("email,name,verified,signed_up")
    assert "member@x.com" in body and "Member Co" in body
    assert "nosy@x.com" in body
