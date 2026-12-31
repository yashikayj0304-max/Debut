"""Nothing on a page may quietly lead to a door that will not open.

The app deliberately shows paid features to people who do not have them: that is how anyone finds
out a plan has more in it. The sidebar marks each one with a padlock, so the person can see what
will happen before they tap. Everywhere else, that marking was missing.

A Free workspace's home page carried six links to pages that answer 403 with nothing to say so.
Two of them were in the first-run path itself: step 4 of "getting started" ("Check results") and a
setup checklist item ("Add influencer prospects"). The one place a brand-new person is told exactly
what to do next ended on an upgrade page. Deb offered "Write with AI" the same way, and the
four-item "Basics" sidebar -- the narrowest, most focused view the product offers -- held AI Studio
on a plan with no AI credits.

These tests do not ask for fewer paid features on the page. They ask that every link to one looks
like what it is.
"""
import re

import config as C
import pytest
from conftest import dbx, signup

PAGES = ("/app", "/calendar", "/moodboards", "/ideas", "/pulse")
PLANS = (("free", "free", "free"), ("creator", "creator", "active"), ("trial", "trial", "trialing"))
# Pages that are not navigation: a download, a sign-out, an upload.
NOT_A_PAGE = ("/static", "/media", "/manifest", "/logout", "/export")


def _looks_locked(html, end):
    """Is this link visibly marked as needing a better plan?"""
    seg = html[end:end + 300].split("</a>")[0]
    return "ic-lock" in seg or "\U0001f512" in seg


def _silent_dead_ends(client, plan_pages):
    """Every link that answers 403/404 while looking like an ordinary link."""
    out = []
    for page in plan_pages:
        r = client.get(page)
        if r.status_code != 200:
            continue
        html = r.data.decode()
        for href in sorted(set(re.findall(r'href="(/[^"#?]*)"', html))):
            if href.startswith(NOT_A_PAGE):
                continue
            if client.get(href).status_code not in (403, 404):
                continue
            for m in re.finditer(r'href="%s"' % re.escape(href), html):
                if not _looks_locked(html, m.end()):
                    out.append(f"{page} -> {href}")
    return sorted(set(out))


def test_no_page_hides_a_locked_door_behind_an_ordinary_link(app):
    for key, plan, status in PLANS:
        o = signup(app, f"{key}@x.com")
        dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (f"{key}@x.com",))
        dbx(app, "UPDATE workspaces SET plan=?, plan_status=? WHERE owner_id=(SELECT id FROM users WHERE email=?)",
            (plan, status, f"{key}@x.com"))
        bad = _silent_dead_ends(o, PAGES)
        assert not bad, f"on {key}, these links answer 403/404 with no padlock: {bad}"


def test_the_everyday_sidebar_never_holds_a_page_this_plan_cannot_open(app):
    """"Basics" is the shortest menu the product offers. A locked item there is pure obstruction."""
    for key, plan, status in PLANS:
        email = f"ess{key}@x.com"
        o = signup(app, email)
        dbx(app, "UPDATE workspaces SET plan=?, plan_status=? WHERE owner_id=(SELECT id FROM users WHERE email=?)",
            (plan, status, email))
        html = o.get("/app").data.decode()
        # the essentials strip marks its level with data-lv; level 1 is "Basics"
        for href in re.findall(r'<a class="esstool[^"]*" href="(/[^"#?]*)" data-lv="1"', html):
            assert o.get(href).status_code == 200, f"{key}: Basics offers {href}, which it cannot open"


@pytest.mark.launch_only
def test_a_plan_without_ai_is_offered_a_way_to_start_that_works(app):
    """Taking AI Studio out of the everyday list must leave something in its place, not a gap."""
    o = signup(app, "noai@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free'")
    html = o.get("/app").data.decode()
    assert C.PLANS["free"]["ai_credits"] == 0
    assert o.get("/ai").status_code == 403
    assert 'href="/ideas"' in html                      # the free alternative took the slot
    assert o.get("/ideas").status_code == 200


def test_deb_does_not_offer_an_action_this_plan_cannot_do(app):
    """Deb's chips are offers to act; one that 403s is worse than one that is absent."""
    o = signup(app, "deb@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free'")
    html = o.get("/app").data.decode()
    chips = re.search(r'<div class="deb-chips".*?</div>', html, re.S)
    assert chips, "Deb's chip row is missing"
    for href in re.findall(r'href="(/[^"#?]*)"', chips.group(0)):
        assert o.get(href).status_code == 200, f"Deb offers {href}, which this plan cannot open"


def test_the_setup_checklist_only_lists_steps_this_plan_can_finish(app):
    """The same rule the email step already followed: do not show a step nobody can finish."""
    for plan, status in (("free", "free"), ("creator", "active")):
        email = f"chk{plan}@x.com"
        o = signup(app, email)
        dbx(app, "UPDATE workspaces SET plan=?, plan_status=? WHERE owner_id=(SELECT id FROM users WHERE email=?)",
            (plan, status, email))
        html = o.get("/app").data.decode()
        block = re.search(r"Add content to the calendar.{0,4000}", html, re.S)
        assert block
        for href in re.findall(r'href="(/[^"#?]*)"', block.group(0)[:2500]):
            if href.startswith(NOT_A_PAGE):
                continue
            assert o.get(href).status_code != 403, f"{plan}: checklist step {href} cannot be finished"


@pytest.mark.launch_only
def test_a_one_seat_plan_is_not_told_to_invite_a_teammate(app):
    o = signup(app, "seat@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free'")
    assert C.PLANS["free"]["seats"] == 1
    assert "Invite a teammate" not in o.get("/app").data.decode()
    dbx(app, "UPDATE workspaces SET plan='team', plan_status='active'")
    assert C.PLANS["team"]["seats"] > 1
    assert "Invite a teammate" in o.get("/app").data.decode()


def test_a_section_opens_its_first_unlocked_tab(app):
    """"AI & Market News" leads with AI Studio but holds three tabs that work on every plan."""
    o = signup(app, "hub@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free'")
    html = o.get("/app").data.decode()
    hub = re.search(r'<a class="hub[^"]*" href="(/[^"#?]*)" data-hub="news"', html)
    if hub:                                              # only when that section is in the sidebar
        assert o.get(hub.group(1)).status_code == 200, "the AI & Market News section opens a locked page"
