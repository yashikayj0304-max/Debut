"""A launch plan you can open, print and send to somebody.

The deck fanned out into the calendar, Tasks, the checklist and Key Dates and then stopped
existing. That is enough to work through it alone and no use at all for the thing people actually
do with a plan: show it to the person who has to shoot the photographs, or to whoever is paying.

The design decision worth protecting is that the plan does NOT keep its own copy of the posts. It
records the header and reads the pieces back from content_items by campaign name. A stored copy
would be a second version of every caption, and the first time anyone edited a post the printed
plan and the calendar would disagree with no way to tell which was right.
"""
import datetime as dt
import json

import pytest

from conftest import dbq, dbx, days_ahead, signup, wid_of


def _paid(app, email="plan@x.com"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active' WHERE id=?", (wid,))
    return c, wid


def _items(n=3, start=20):
    return [dict(title=f"Piece {i}", kind="post", channel="Instagram", date=days_ahead(start + i),
                 caption=f"Caption {i}", hashtags=["#a"], board=dict(slides=[], theme="auto", size="", trans=""))
            for i in range(n)]


def _save(c, campaign="Spring launch", n=3):
    r = c.post("/launch-deck/create", data=json.dumps(dict(campaign=campaign, items=_items(n))),
               content_type="application/json")
    return r, (r.get_json() or {})


def _plan_id(app, wid, name):
    row = dbq(app, "SELECT id FROM gtm_plans WHERE workspace_id=? AND name=?", (wid, name), one=True)
    return row["id"] if row else None


# ---------------------------------------------------------------- the plan exists, once


def test_saving_a_deck_leaves_exactly_one_plan(app):
    """Two functions once wrote this row and the workspace ended up with the plan twice."""
    c, wid = _paid(app)
    _save(c)
    rows = dbq(app, "SELECT id, name FROM gtm_plans WHERE workspace_id=? AND name=?", (wid, "Spring launch"))
    assert len(rows) == 1, [dict(r) for r in rows]


def test_saving_the_same_campaign_twice_does_not_make_a_second_plan(app):
    c, wid = _paid(app)
    _save(c)
    _save(c)
    rows = dbq(app, "SELECT id FROM gtm_plans WHERE workspace_id=? AND name=?", (wid, "Spring launch"))
    assert len(rows) == 1


def test_the_reply_points_at_the_plan(app):
    c, wid = _paid(app)
    _, j = _save(c)
    assert j.get("plan", "").startswith("/plan/"), j


# ---------------------------------------------------------------- it shows the real posts


def test_the_plan_lists_its_posts_with_captions(app):
    c, wid = _paid(app)
    _save(c)
    body = c.get(f"/plan/{_plan_id(app, wid, 'Spring launch')}").data.decode()
    for i in range(3):
        assert f"Piece {i}" in body and f"Caption {i}" in body


def test_editing_a_post_changes_the_plan(app):
    """The anti-drift property. With a stored copy this test fails and nobody notices for months."""
    c, wid = _paid(app)
    _save(c)
    dbx(app, "UPDATE content_items SET title='Renamed piece', copy='New words' WHERE workspace_id=? AND title='Piece 0'", (wid,))
    body = c.get(f"/plan/{_plan_id(app, wid, 'Spring launch')}").data.decode()
    assert "Renamed piece" in body and "New words" in body
    # "Piece 0" still appears as the name of the task that makes it, which is correct; what must
    # be gone is the post's own old caption.
    assert "Caption 0" not in body, "the plan is showing a stale copy of the post"


def test_the_plan_carries_the_checklist_and_the_jobs(app):
    c, wid = _paid(app)
    _save(c)
    body = c.get(f"/plan/{_plan_id(app, wid, 'Spring launch')}").data.decode()
    assert "Approve the captions" in body, "the checklist steps are missing"
    assert "Make: Piece 0" in body, "the production tasks are missing"


# ---------------------------------------------------------------- sharing


def test_a_plan_is_not_shared_until_you_ask(app):
    c, wid = _paid(app)
    _save(c)
    row = dbq(app, "SELECT share_token FROM gtm_plans WHERE workspace_id=? AND name=?", (wid, "Spring launch"), one=True)
    assert (row["share_token"] or "") == ""


def test_a_share_link_opens_for_someone_with_no_account(app):
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    c.post(f"/plan/{pid}/share")
    tok = dbq(app, "SELECT share_token FROM gtm_plans WHERE id=?", (pid,), one=True)["share_token"]
    assert tok
    anon = app.test_client()
    r = anon.get(f"/p/{tok}")
    assert r.status_code == 200, "a signed-out visitor was turned away"
    body = r.data.decode()
    assert "Piece 0" in body and "Caption 0" in body


def test_the_shared_page_has_no_way_into_the_app(app):
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    c.post(f"/plan/{pid}/share")
    tok = dbq(app, "SELECT share_token FROM gtm_plans WHERE id=?", (pid,), one=True)["share_token"]
    body = app.test_client().get(f"/p/{tok}").data.decode()
    for leak in ("Get a share link", "Stop sharing", "All launch plans", "Print or save as PDF"):
        assert leak not in body, f"the public page offers {leak!r}"


def test_stopping_the_share_closes_the_link(app):
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    c.post(f"/plan/{pid}/share")
    tok = dbq(app, "SELECT share_token FROM gtm_plans WHERE id=?", (pid,), one=True)["share_token"]
    assert app.test_client().get(f"/p/{tok}").status_code == 200
    c.post(f"/plan/{pid}/share", data=dict(off="1"))
    assert app.test_client().get(f"/p/{tok}").status_code == 404, "the withdrawn link still opens"


def test_a_guessed_token_opens_nothing(app):
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    c.post(f"/plan/{pid}/share")
    tok = dbq(app, "SELECT share_token FROM gtm_plans WHERE id=?", (pid,), one=True)["share_token"]
    anon = app.test_client()
    mid = len(tok) // 2
    for guess in ("", "x", "share", tok[:-1], tok[:mid] + ("b" if tok[mid] == "a" else "a") + tok[mid + 1:]):
        assert anon.get(f"/p/{guess}").status_code in (403, 404), f"{guess!r} opened a plan"


def test_an_empty_token_is_not_a_key_to_every_unshared_plan(app):
    """Every unshared plan carries share_token=''. One empty string must not open all of them.

    Tested against the lookup rather than through a URL, because Flask will not currently route an
    empty path segment - so going through the URL proves only that the router said no, and would
    keep passing if the guard were deleted.
    """
    import studio as ST
    c, wid = _paid(app)
    _save(c)
    with app.test_request_context():
        for empty in ("", " ", "\t"):
            assert ST._plan_by_token(empty) is None, f"{empty!r} matched an unshared plan"


# ---------------------------------------------------------------- who may see and do what


def test_another_workspace_cannot_open_the_plan(app):
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    other = signup(app, "other@x.com")
    assert other.get(f"/plan/{pid}").status_code == 404
    assert other.post(f"/plan/{pid}/share").status_code == 404


def test_a_viewer_cannot_start_or_stop_sharing(app):
    """Two layers stop this: the role check in plan_share, and the global viewer write guard in
    app.py. Removing either on its own leaves the behaviour correct, so this asserts the behaviour
    and not which layer delivered it."""
    c, wid = _paid(app)
    _save(c)
    pid = _plan_id(app, wid, "Spring launch")
    uid = dbq(app, "SELECT id FROM users WHERE email=?", ("plan@x.com",), one=True)["id"]
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=? AND user_id=?", (wid, uid))
    assert c.post(f"/plan/{pid}/share").status_code == 403
    assert (dbq(app, "SELECT share_token FROM gtm_plans WHERE id=?", (pid,), one=True)["share_token"] or "") == ""


# ---------------------------------------------------------------- print and WhatsApp


def test_the_print_view_drops_the_app_furniture(app):
    c, wid = _paid(app)
    _save(c)
    body = c.get(f"/plan/{_plan_id(app, wid, 'Spring launch')}/print").data.decode()
    assert "Piece 0" in body
    assert "Get a share link" not in body


def test_the_whatsapp_link_is_a_plain_wa_me_link(app):
    """Deliberately not the Business API: no provider, no approval, no per-message charge."""
    c, wid = _paid(app)
    _save(c)
    body = c.get(f"/plan/{_plan_id(app, wid, 'Spring launch')}").data.decode()
    assert "https://wa.me/?text=" in body
    assert "graph.facebook.com" not in body
    from urllib.parse import unquote
    start = body.index("https://wa.me/?text=") + len("https://wa.me/?text=")
    text = unquote(body[start:body.index('"', start)])
    assert "Spring launch" in text and "Piece 0" in text
