"""Ready-made launch plans.

Launch Plans was thirteen empty boxes. The templates only earn their place if they land as a
real record the person can edit, so that is what these check - not that the library exists.
"""
import config as C
import plan_templates as PT
import pytest
from conftest import dbq, dbx, signup, wid_of


def test_every_template_is_complete_and_unique():
    """A template with a blank 'positioning' is worse than no template: the person still faces
    the empty box, but now believes they have a starting point."""
    assert len(PT.PLANS) >= 15
    keys = [p["key"] for p in PT.PLANS]
    assert len(keys) == len(set(keys))
    for p in PT.PLANS:
        for f in ("key", "icon", "tag", "title", "blurb", "budget") + PT.FIELDS:
            assert p.get(f), (p["key"], f)
        assert isinstance(p["budget"], int) and p["budget"] > 0, p["key"]
        # the long fields are meant to be paragraphs of real guidance, not labels
        for f in ("goal", "target_market", "positioning", "pricing", "channels", "risks"):
            assert len(p[f]) > 80, (p["key"], f, len(p[f]))


def test_a_template_lands_as_an_editable_plan(app):
    o = signup(app, "pt1@x.com")
    r = o.post("/m/gtm_plans/from/cafe", follow_redirects=True)
    assert r.status_code == 200
    row = dbq(app, "SELECT * FROM gtm_plans", one=True)
    assert row["name"] == PT.BY_KEY["cafe"]["title"]
    assert row["positioning"] and row["pricing"] and row["channels"] and row["risks"]
    assert int(row["budget"]) == PT.BY_KEY["cafe"]["budget"]   # stored as text
    assert row["workspace_id"] == wid_of(app, "pt1@x.com")
    # and it opens in the editor, where the first edit happens
    assert "Positioning" in r.data.decode()


def test_every_template_can_actually_be_created(app):
    o = signup(app, "pt2@x.com")
    for p in PT.PLANS:
        assert o.post(f"/m/gtm_plans/from/{p['key']}", follow_redirects=True).status_code == 200, p["key"]
    assert dbq(app, "SELECT COUNT(*) c FROM gtm_plans", one=True)["c"] == len(PT.PLANS)
    assert o.post("/m/gtm_plans/from/not-a-plan").status_code == 404


def test_the_gallery_leads_with_the_right_industry_but_hides_nothing(app):
    """A cafe owner may well want the subscription plan. Ordering is help; hiding is not."""
    o = signup(app, "pt3@x.com")
    dbx(app, "UPDATE workspaces SET industry='food'")
    # unescaped, because Jinja writes an apostrophe as &#39; and html.escape writes &#x27;
    import html as _h
    page = _h.unescape(o.get("/m/gtm_plans").data.decode())
    for p in PT.PLANS:
        assert p["title"] in page, p["key"]
    mine, rest = PT.for_industry("food")
    assert "cafe" in [p["key"] for p in mine] and mine and rest
    assert len(mine) + len(rest) == len(PT.PLANS)
    # an industry nobody tagged still sees every plan
    mine2, rest2 = PT.for_industry("something-new")
    assert not mine2 and len(rest2) == len(PT.PLANS)


def test_a_viewer_is_not_offered_them_and_cannot_create_one(app):
    """The 403 here comes from app.py's global block on viewer writes, not from this route's own
    decorator — removing the decorator leaves this test green. test_a_creator_cannot_create_one
    is the one that actually covers the decorator."""
    o = signup(app, "pt4@x.com")
    dbx(app, "UPDATE memberships SET role='viewer'")
    assert "Start from a ready-made plan" not in o.get("/m/gtm_plans").data.decode()
    assert o.post("/m/gtm_plans/from/cafe").status_code == 403
    assert dbq(app, "SELECT COUNT(*) c FROM gtm_plans", one=True)["c"] == 0


def test_who_may_start_a_plan_matches_who_may_build_a_campaign(app):
    """A manager who can put a whole dated campaign on the calendar can start a launch plan; a
    creator cannot. The protection is layered — app.py blocks these roles from writes anyway —
    so this asserts the outcome rather than claiming which layer produced it."""
    for role, allowed in (("manager", True), ("lead", True), ("creator", False), ("client", False)):
        o = signup(app, f"pt7-{role}@x.com", ws=f"{role} Co")
        wid = wid_of(app, f"pt7-{role}@x.com")
        dbx(app, "UPDATE memberships SET role=? WHERE workspace_id=?", (role, wid))
        o.post("/m/gtm_plans/from/cafe", follow_redirects=True)
        n = dbq(app, "SELECT COUNT(*) c FROM gtm_plans WHERE workspace_id=?", (wid,), one=True)["c"]
        assert n == (1 if allowed else 0), role


@pytest.mark.launch_only
def test_the_record_limit_still_applies(app):
    o = signup(app, "pt5@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free', trial_ends=''")
    n = C.PLANS["free"]["records"]
    dbx(app, "DELETE FROM content_items")
    for i in range(n):
        dbx(app, "INSERT INTO gtm_plans (workspace_id, name) VALUES (?, ?)",
            (wid_of(app, "pt5@x.com"), f"Filler {i}"))
    r = o.post("/m/gtm_plans/from/cafe", follow_redirects=True)
    assert "record limit" in r.data.decode()
    assert dbq(app, "SELECT COUNT(*) c FROM gtm_plans", one=True)["c"] == n


def test_one_workspace_cannot_see_anothers_plans(app):
    """Tested on the record, not on the library text: every workspace sees the same templates,
    so finding "cafe" on B's page proves nothing. A renamed record is the real check."""
    a = signup(app, "pt6a@x.com", ws="A Co")
    a.post("/m/gtm_plans/from/cafe", follow_redirects=True)
    dbx(app, "UPDATE gtm_plans SET name='Asha private cafe plan'")
    b = signup(app, "pt6b@x.com", ws="B Co")
    assert "Asha private cafe plan" not in b.get("/m/gtm_plans").data.decode()
    assert dbq(app, "SELECT COUNT(*) c FROM gtm_plans WHERE workspace_id=?",
               (wid_of(app, "pt6b@x.com"),), one=True)["c"] == 0
