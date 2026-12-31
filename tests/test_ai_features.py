"""Which AI features are switched on, and what the app does about the ones that are off.

Most of what the AI Studio wrote was the same answer for everybody in an industry — market
research, trends, the news brief, a festival content calendar, buyer personas. Paying per customer
for one answer is the wrong shape, so those are written once a week by a person and published.
What stays live is what cannot be written in advance because it is about one customer's own brand.

The gate has to be on the server. Hiding a button stops the button, not a POST.
"""
import json

import pytest

import config as C
from conftest import dbq, dbx, signup, wid_of


@pytest.fixture
def only(monkeypatch):
    """Switch on exactly these features, with a key present so nothing passes for the wrong reason."""
    def _set(*features):
        monkeypatch.setattr(C, "AI_FEATURES", set(features))
        monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "sk-test-not-real")
    return _set


def _board(app, email):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, bid


# ---------------------------------------------------------------- the switch itself


def test_the_default_is_the_deck_and_the_per_brand_tasks(monkeypatch):
    """What is live is what cannot be written in advance for a whole industry: the Launch Deck and
    the tasks about one customer's own brand. Read from a clean reload, because the suite's own
    fixture switches everything on for the tests that are about what the features do."""
    monkeypatch.delenv("AI_FEATURES", raising=False)
    import importlib
    cfg = importlib.reload(C)
    assert cfg.AI_FEATURES == {"launch_deck", "tasks"}


def test_a_feature_needs_both_a_key_and_the_switch(monkeypatch):
    monkeypatch.setattr(C, "AI_FEATURES", {"launch_deck", "board"})
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "sk-test-not-real")
    assert C.ai_live("launch_deck") and C.ai_live("board")
    assert not C.ai_live("tasks")
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
    assert not C.ai_live("launch_deck"), "no key means nothing is live, whatever the switch says"


def test_turning_the_mood_board_back_on_is_one_setting(monkeypatch):
    """She asked for the board builder to be addable later. It must not need a code change."""
    monkeypatch.setenv("AI_FEATURES", "launch_deck,board")
    import importlib
    cfg = importlib.reload(C)
    try:
        assert cfg.AI_FEATURES == {"launch_deck", "board"}
    finally:
        monkeypatch.delenv("AI_FEATURES", raising=False)
        importlib.reload(cfg)


# ---------------------------------------------------------------- the server gate


def test_a_switched_off_task_is_refused_even_when_posted_directly(app, only):
    """The whole point. A hidden button is not a gate."""
    only("launch_deck")
    c = signup(app, "aif1@t.in")
    r = c.post("/api/ai", json=dict(task="gtm_plan", product="x", audience="y"))
    assert r.status_code == 404
    assert "week" in r.get_json()["error"].lower()


def test_ask_debut_is_refused_when_off(app, only):
    only("launch_deck")
    c = signup(app, "aif2@t.in")
    assert c.post("/api/ask", json=dict(q="what should I post?")).status_code == 404


def test_building_a_mood_board_with_deb_is_refused_when_off(app, only):
    only("launch_deck")
    c, bid = _board(app, "aif3@t.in")
    r = c.post(f"/moodboards/{bid}/generate", json=dict(brief="diwali gifting"))
    assert r.status_code == 404


def test_the_market_pulse_brief_is_refused_when_off(app, only):
    only("launch_deck")
    c = signup(app, "aif4@t.in")
    assert c.post("/api/pulse/brief", json={}).status_code in (400, 404)


def test_the_studio_rewrite_is_refused_when_off(app, only):
    only("launch_deck")
    c = signup(app, "aif5@t.in")
    r = c.post("/studio/rewrite", json=dict(text="make this better", mode="shorter"))
    assert r.status_code in (404, 400)


def test_turning_a_feature_on_gets_it_past_the_feature_gate(app, only):
    """Switched on, it fails later for its own reasons (no real key) — not at this gate."""
    only("launch_deck", "board")
    c, bid = _board(app, "aif6@t.in")
    r = c.post(f"/moodboards/{bid}/generate", json=dict(brief="diwali gifting"))
    assert r.status_code != 404


def test_the_refusal_says_the_same_thing_with_or_without_a_key(app, monkeypatch):
    """A switched-off feature must not leak whether the server has a key configured."""
    monkeypatch.setattr(C, "AI_FEATURES", {"launch_deck"})
    c = signup(app, "aif7@t.in")
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "sk-test-not-real")
    with_key = c.post("/api/ask", json=dict(q="hi"))
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
    without = c.post("/api/ask", json=dict(q="hi"))
    assert with_key.status_code == without.status_code == 404
    assert with_key.get_json() == without.get_json()


# ---------------------------------------------------------------- what the pages show


def test_the_ai_page_does_not_blame_a_missing_key_when_the_key_is_there(app, only):
    """It said 'add the AI key' while a key was set — a message that sends someone to the server
    settings to fix something that is not broken."""
    only("launch_deck")
    c = signup(app, "aif8@t.in")
    page = c.get("/ai").data.decode()
    assert "ANTHROPIC_API_KEY" not in page
    assert "Generate" not in page, "a button that cannot work must not be on the page"
    assert "every week" in page.lower()


def test_the_ai_page_points_at_what_replaced_it(app, only):
    only("launch_deck")
    c = signup(app, "aif9@t.in")
    page = c.get("/ai").data.decode()
    for where in ("/pulse", "/ideas", "/templates"):
        assert where in page, f"no way through to {where}"
    assert "launch-deck" in page, "the one thing still written on demand should be offered"


def test_the_ask_box_goes_but_debs_free_answers_stay(app, only):
    """Deb's chips answer from the workspace's own calendar and cost nothing."""
    only("launch_deck")
    c = signup(app, "aifa@t.in")
    page = c.get("/app").data.decode()
    assert 'id="debQ"' not in page, "the question box would fail"
    assert 'id="debChips"' in page, "the free answers should stay"


def test_the_full_page_comes_back_when_tasks_are_switched_on(app, only):
    only("launch_deck", "tasks")
    c = signup(app, "aifb@t.in")
    page = c.get("/ai").data.decode()
    assert "Generate" in page
    assert "AI Marketing Studio" in page


def test_the_cheapest_model_is_the_default():
    """Sonnet 5 was $2/$10 per million tokens; Haiku 5.5 is $0.10/$0.50 — about twenty times less,
    on prompts well under the 100K threshold where that rate applies."""
    assert "haiku" in C.GTM_MODEL.lower(), C.GTM_MODEL


# ---------------------------------------------------------------- who pays for AI

def test_no_plan_advertises_credits_it_cannot_spend():
    """Free carried 5 credits and Spark 20, while neither could open the Launch Deck — the only
    thing AI still writes. The number on the pricing page has to be spendable."""
    for key, p in C.PLANS.items():
        can = p["features"] == C.ALL_FEATURES or "launch_deck" in p["features"]
        assert (p["ai_credits"] > 0) == can, (
            f"{key}: {p['ai_credits']} credits but Launch Deck access is {can}")


def test_the_free_plan_gets_no_ai_at_all():
    """AI is paid, for everybody. Free gets the templates, the ready-made boards, the Idea Bank
    and the weekly briefings, none of which cost anything to serve."""
    free = C.PLANS["free"]
    assert free["ai_credits"] == 0
    assert "launch_deck" not in free["features"] and free["features"] != C.ALL_FEATURES


def test_every_paid_plan_can_use_the_one_live_ai_feature():
    for key, p in C.PLANS.items():
        if p["price"] > 0:
            assert p["features"] == C.ALL_FEATURES or "launch_deck" in p["features"], key
            assert p["ai_credits"] > 0, key


def test_a_free_workspace_cannot_spend_anything_on_the_api(app, only):
    """The ceiling that matters: a free signup must not be able to reach a paid call."""
    only("launch_deck")
    c = signup(app, "aifc@t.in")
    dbx(app, "UPDATE workspaces SET plan='free' WHERE id=?", (wid_of(app, "aifc@t.in"),))
    r = c.post("/studio/draft", json=dict(kind="post", goal="diwali offer"))
    assert r.status_code in (200, 402, 403, 404)
    if r.status_code == 200:
        j = r.get_json() or {}
        assert not j.get("ai_used"), "a free workspace reached the API"


# ---------------------------------------------------------------- weekly vs generated

def test_the_industry_wide_tasks_are_not_generated_per_customer(app, only):
    """Each gives the same answer to everybody in an industry, so writing it again for each
    customer is paying fifty times for one answer."""
    only("launch_deck", "tasks")
    c = signup(app, "aifw1@t.in")
    for task in ("research_market", "calendar", "personas", "kpi"):
        r = c.post("/api/ai", json=dict(task=task, product="x", audience="y"))
        assert r.status_code == 404, task
        assert "week" in r.get_json()["error"].lower(), task


def test_a_task_about_one_brand_is_still_generated(app, only):
    """GTM plan, ad copy, a landing page — these are about one customer and cannot be written in
    advance for an industry."""
    only("launch_deck", "tasks")
    c = signup(app, "aifw2@t.in")
    r = c.post("/api/ai", json=dict(task="gtm_plan", product="chai", audience="offices"))
    assert r.status_code != 404, "a per-brand task should reach the API, not the weekly refusal"


def test_the_weekly_ones_are_not_offered_on_the_page(app, only):
    """Offering a button that refuses is worse than not offering it."""
    only("launch_deck", "tasks")
    c = signup(app, "aifw3@t.in")
    page = c.get("/ai").data.decode()
    assert 'value="research_market"' not in page
    assert 'value="calendar"' not in page
    assert 'value="gtm_plan"' in page


@pytest.mark.launch_only
def test_a_free_plan_cannot_reach_the_generator_at_all(app, only):
    """AI generation is paid for everybody, so a free workspace meets the app's usual unlock page
    rather than a form it is not allowed to submit."""
    only("launch_deck", "tasks")
    c = signup(app, "aifw4@t.in")
    dbx(app, "UPDATE workspaces SET plan='free' WHERE id=?", (wid_of(app, "aifw4@t.in"),))
    r = c.get("/ai")
    assert r.status_code == 403
    page = r.data.decode()
    assert "Generate" not in page


def test_the_unlock_page_names_what_the_free_plan_already_has():
    """Somebody told they cannot have a thing should be told what they do have."""
    pitch = " ".join(C.FEATURE_PITCH["ai"])
    for free_thing in ("template", "weekly", "Idea Bank"):
        assert free_thing.lower() in pitch.lower(), free_thing


def test_every_weekly_task_is_a_real_task():
    """A typo in the weekly list would quietly leave a task generating per customer."""
    import modules
    unknown = C.AI_TASKS_WEEKLY - set(modules.AI_TASKS) - set(modules.HIDDEN_TASKS)
    assert not unknown, unknown


# ---------------------------------------------------------------------------
# The written pages have to agree with what the code actually does. The manual
# used to tell customers "Debut does not post to social platforms for you"
# while social.py publishes to the Meta Graph API and LinkedIn on a schedule.
# Both statements were in the product at once, on pages a customer reads to
# decide whether to trust it. These tests pin the claims, not the prose.
# ---------------------------------------------------------------------------

def _page(app, path, email="claims@x.com"):
    from conftest import signup, dbx
    c = signup(app, email)
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    return c.get(path).data.decode()


def test_no_page_claims_debut_never_posts_because_it_does(app):
    """Publishing is a real feature, so no page may promise the opposite."""
    import social
    assert hasattr(social, "publish") and hasattr(social, "publish_due")      # the feature exists
    for path in ("/manual", "/help", "/ai", "/features"):
        html = _page(app, path, f"c{abs(hash(path)) % 9999}@x.com").lower()
        for lie in ("does not post to social", "never posts to social",
                    "debut never posts for you", "we never post for you"):
            assert lie not in html, f"{path} claims Debut never posts, but social.publish exists"


def test_ai_pages_still_promise_the_ai_itself_posts_nothing(app, monkeypatch):
    """The true, narrower promise must survive: drafting never publishes."""
    import config as C
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
    assert "ever posted for you" in _page(app, "/ai", "a1@x.com")             # weekly state
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    assert "Nothing is posted anywhere" in _page(app, "/ai", "a2@x.com")      # generate state


def test_manual_does_not_offer_weekly_tasks_as_things_to_generate(app):
    """Customer-facing copy must not promise AI calendars or blogs on demand."""
    html = _page(app, "/manual", "a3@x.com")
    i = html.find("AI Studio</b>")
    assert i > 0
    claim = html[i:i + 260].lower()
    for weekly in ("calendar", "blog"):
        assert weekly not in claim, f"manual offers AI {weekly} on demand, but it ships weekly"


# ---------------------------------------------------------------------------
# Every path that spends money must be gated AND metered. ai_guard only checks
# the allowance; a call that is checked but never recorded is an uncapped call.
# Three were found by auditing the callers of claude_call rather than the
# routes: the scheduled publisher's caption writer was not gated at all, and
# the mood board and studio rewrite were gated but never wrote the spend down.
# ---------------------------------------------------------------------------

def _spent(app):
    from conftest import dbq
    return dbq(app, "SELECT COALESCE(SUM(credits),0) c FROM ai_usage", one=True)["c"]


def test_every_caller_of_the_api_is_gated(app):
    """No new call site may reach claude_call without passing a gate first."""
    import inspect, autofill, studio, views
    seen = set()
    for mod in (views, studio, autofill):
        src = inspect.getsource(mod)
        for fn_name, fn in inspect.getmembers(mod, inspect.isfunction):
            if fn.__module__ != mod.__name__:
                continue
            try:
                body = inspect.getsource(fn)
            except (OSError, TypeError):
                continue
            if "claude_call(" in body and "def claude_call" not in body:
                gated = ("ai_guard(" in body) or ("ai_allowed_for(" in body)
                seen.add(fn_name)
                assert gated, f"{mod.__name__}.{fn_name} calls the API with no gate"
    assert len(seen) >= 6, f"expected to find the known call sites, found {sorted(seen)}"


def test_the_scheduled_publisher_does_not_write_captions_with_ai_by_default(app, monkeypatch):
    """The publisher runs on a timer with nobody watching; "caption" is off unless switched on."""
    import autofill, views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    called = []
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: (called.append(1), ("written by ai", {}))[1])
    signup(app, "pub@x.com")
    from conftest import dbq
    ws = dbq(app, "SELECT * FROM workspaces LIMIT 1", one=True)
    item = dict(title="New flavour", channel="Instagram", format="Post", copy="", hashtags="", notes="", asset_url="")
    with app.app_context():
        assert autofill._ai_caption(item, ws) == ""
        assert not called, "the publisher called the API for a caption with the feature switched off"


@pytest.mark.launch_only
def test_a_free_workspace_never_triggers_a_paid_caption(app, monkeypatch):
    """Even with the feature on, a plan with no AI credits must not spend the server's money."""
    import autofill, views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(C, "AI_FEATURES", set(C.AI_FEATURES) | {"caption"})
    called = []
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: (called.append(1), ("written by ai", {}))[1])
    signup(app, "poor@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free'")
    from conftest import dbq
    ws = dbq(app, "SELECT * FROM workspaces LIMIT 1", one=True)
    assert C.PLANS["free"]["ai_credits"] == 0
    item = dict(title="New flavour", channel="Instagram", format="Post", copy="", hashtags="", notes="", asset_url="")
    with app.app_context():
        assert autofill._ai_caption(item, ws) == ""
        assert not called, "a Free workspace triggered a paid API call"


def test_a_caption_that_does_run_is_counted(app, monkeypatch):
    import autofill, views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(C, "AI_FEATURES", set(C.AI_FEATURES) | {"caption"})
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: ("a fine caption", {}))
    signup(app, "paid@x.com")
    dbx(app, "UPDATE workspaces SET plan='team', plan_status='active'")
    from conftest import dbq
    ws = dbq(app, "SELECT * FROM workspaces LIMIT 1", one=True)
    item = dict(title="New flavour", channel="Instagram", format="Post", copy="", hashtags="", notes="", asset_url="")
    before = _spent(app)
    with app.app_context():
        assert autofill._ai_caption(item, ws) == "a fine caption"
    assert _spent(app) - before == C.AI_COST["caption"], "the caption ran but was never counted"


def test_the_studio_rewrite_records_what_it_spends(app, monkeypatch):
    import views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: ('{"slides":[{"i":0,"headline":"Fresh tea","sub":"Every morning"}]}', {}))
    o = signup(app, "rw@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    before = _spent(app)
    r = o.post("/studio/rewrite", json=dict(slides=[{"headline": "Old words", "sub": "more"}]))
    assert r.status_code == 200
    assert _spent(app) - before == C.AI_COST["studio"], "the rewrite spent credits it never recorded"


def test_a_switched_off_feature_does_not_reveal_whether_a_key_is_set(app, monkeypatch):
    """Rewrite checked the key before the gate, so the error told you the server's configuration."""
    monkeypatch.setattr(C, "AI_FEATURES", set())
    o = signup(app, "leak2@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    body = dict(slides=[{"headline": "x", "sub": "y"}])
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
    without = o.post("/studio/rewrite", json=body)
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "k")
    with_key = o.post("/studio/rewrite", json=body)
    assert without.status_code == with_key.status_code, "the reply differs depending on whether a key is set"
