"""Saving a Launch Deck has to fill in the rest of the app, not just the calendar.

A deck is fifteen dated pieces. Putting them on the calendar records WHEN each one goes out and
nothing about getting it made: the shoot, the approval, connecting the account it publishes from,
the review afterwards. Those live in Tasks, the Launch Checklist and Key Dates, and until this was
written the user had to retype them there herself - which, for fifteen pieces, nobody does.

So the save fans out. What these check is the part that is easy to get wrong: that a task falls due
BEFORE the day its piece has to go out, that saving the same deck twice does not double everything,
and that turning a destination off really stops the writing rather than just hiding a tick.
"""
import datetime as dt
import json

import pytest

from conftest import dbq, dbx, signup, wid_of


def _paid(app, email="deck@x.com"):
    """A workspace on a plan that has the deck, with the role that may save one."""
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active' WHERE id=?", (wid,))
    return c, wid


def _items(start, kinds=("reel", "post", "story")):
    """A small deck starting `start` days from today, one piece a day."""
    import services as S
    base = S.today() + dt.timedelta(days=start)
    return [dict(title=f"Piece {i + 1}", kind=k, channel="Instagram",
                 date=(base + dt.timedelta(days=i)).isoformat(), caption=f"Caption {i + 1}",
                 hashtags=["#x"], board=dict(slides=[], theme="auto", size="", trans=""))
            for i, k in enumerate(kinds)]


def _save(c, items, send=None, campaign="Diwali launch"):
    body = dict(campaign=campaign, items=items)
    if send is not None:
        body["send"] = send
    r = c.post("/launch-deck/create", data=json.dumps(body), content_type="application/json")
    return r, (r.get_json() or {})


# ---------------------------------------------------------------- it reaches all four places


def test_one_save_fills_calendar_tasks_checklist_and_key_dates(app):
    c, wid = _paid(app)
    r, j = _save(c, _items(20))
    assert r.status_code == 200 and j.get("ok"), j
    assert len(dbq(app, "SELECT id FROM content_items WHERE workspace_id=?", (wid,))) == 3
    assert dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,)), "no tasks were made"
    assert dbq(app, "SELECT id FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali launch%'", (wid,))
    assert dbq(app, "SELECT id FROM key_dates WHERE workspace_id=? AND name=?", (wid, "Diwali launch goes live"))


def test_the_reply_counts_what_it_actually_wrote(app):
    """The page shows these numbers, so they have to be the rows and not the pieces."""
    c, wid = _paid(app)
    _, j = _save(c, _items(20))
    also = j["also"]
    assert also["tasks"] == len(dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,)))
    assert also["checklist"] == len(dbq(app, "SELECT id FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,)))
    assert also["dates"] == 1
    for k in ("tasks", "checklist", "dates"):
        assert j["links"][k].startswith("/m/"), j["links"]


# ---------------------------------------------------------------- the due dates are the point


def test_a_task_is_due_before_the_day_its_piece_goes_out(app):
    """A to-do that falls due the morning the post has to be live is already late."""
    c, wid = _paid(app)
    _save(c, _items(20))
    for t in dbq(app, "SELECT title, due_date FROM tasks WHERE workspace_id=?", (wid,)):
        n = int(t["title"].rsplit(" ", 1)[1])
        piece = dbq(app, "SELECT publish_date FROM content_items WHERE workspace_id=? AND title=?",
                    (wid, f"Piece {n}"), one=True)["publish_date"]
        assert t["due_date"] < piece, f"{t['title']} is due {t['due_date']}, goes out {piece}"


def test_a_reel_gets_a_longer_run_up_than_a_story(app):
    """A reel is shot, cut and captioned; a story is a phone photo on the day."""
    c, wid = _paid(app)
    _save(c, _items(30, kinds=("reel", "story")))
    rows = {r["title"]: r for r in dbq(app, "SELECT title, due_date FROM tasks WHERE workspace_id=?", (wid,))}
    reel = dbq(app, "SELECT publish_date FROM content_items WHERE workspace_id=? AND title='Piece 1'", (wid,), one=True)
    story = dbq(app, "SELECT publish_date FROM content_items WHERE workspace_id=? AND title='Piece 2'", (wid,), one=True)
    reel_lead = (dt.date.fromisoformat(reel["publish_date"]) - dt.date.fromisoformat(rows["Make: Piece 1"]["due_date"])).days
    story_lead = (dt.date.fromisoformat(story["publish_date"]) - dt.date.fromisoformat(rows["Make: Piece 2"]["due_date"])).days
    assert reel_lead > story_lead, f"reel {reel_lead}d, story {story_lead}d"


def test_a_run_up_that_has_already_passed_is_due_today_not_in_the_past(app):
    """Saving a deck that starts tomorrow must not file a task that was due last week."""
    import services as S
    c, wid = _paid(app)
    _save(c, _items(1, kinds=("reel",)))
    due = dbq(app, "SELECT due_date FROM tasks WHERE workspace_id=?", (wid,), one=True)["due_date"]
    assert due == S.today().isoformat(), due


# ---------------------------------------------------------------- saving twice, and turning it off


def test_saving_the_same_deck_twice_does_not_double_the_tasks(app):
    c, wid = _paid(app)
    items = _items(20)
    _save(c, items)
    before = len(dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,)))
    _, j = _save(c, items)
    assert j["also"]["tasks"] == 0 and j["also"]["checklist"] == 0 and j["also"]["dates"] == 0, j["also"]
    assert len(dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,))) == before


def test_turning_a_destination_off_stops_the_writing(app):
    """The tick is not decoration: the server must honour it."""
    c, wid = _paid(app)
    _save(c, _items(20), send=dict(tasks=False, checklist=False, dates=False))
    assert dbq(app, "SELECT id FROM content_items WHERE workspace_id=?", (wid,)), "the calendar is not optional"
    assert not dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,))
    assert not dbq(app, "SELECT id FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,))
    assert not dbq(app, "SELECT id FROM key_dates WHERE workspace_id=? AND name=?", (wid, "Diwali launch goes live"))


def test_one_destination_off_leaves_the_others_alone(app):
    c, wid = _paid(app)
    _save(c, _items(20), send=dict(tasks=False))
    assert not dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,))
    assert dbq(app, "SELECT id FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,))


# ---------------------------------------------------------------- the checklist's own shape


def test_the_checklist_covers_approval_accounts_launch_and_review(app):
    c, wid = _paid(app)
    _save(c, _items(20))
    rows = dbq(app, "SELECT item, phase, due_date FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,))
    phases = {r["phase"] for r in rows}
    assert {"Content", "Channels", "Launch", "Post-launch"} <= phases, phases
    first = min(r["publish_date"] for r in dbq(app, "SELECT publish_date FROM content_items WHERE workspace_id=?", (wid,)))
    review = [r for r in rows if r["phase"] == "Post-launch"][0]
    assert review["due_date"] > first, "the review cannot be due before the launch"


def test_every_checklist_phase_is_one_the_app_offers(app):
    """A phase the Phase filter does not list would file the row where nobody can see it."""
    import modules as M
    c, wid = _paid(app)
    _save(c, _items(20))
    for r in dbq(app, "SELECT phase FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,)):
        assert r["phase"] in M.PHASES, r["phase"]


def test_every_task_priority_and_status_is_one_the_app_offers(app):
    import modules as M
    c, wid = _paid(app)
    _save(c, _items(20))
    for r in dbq(app, "SELECT priority, status FROM tasks WHERE workspace_id=?", (wid,)):
        assert r["priority"] in M.PRIORITY and r["status"] in M.TASK_STATUS, dict(r)


def test_the_tasks_are_tied_to_the_campaign(app):
    """Without `related`, fifteen tasks arrive in the list with nothing saying where from."""
    c, wid = _paid(app)
    _save(c, _items(20))
    for r in dbq(app, "SELECT related FROM tasks WHERE workspace_id=?", (wid,)):
        assert r["related"] == "Diwali launch", r["related"]


# ---------------------------------------------------------------- who may do it


@pytest.mark.launch_only
def test_a_free_workspace_gets_nothing_anywhere(app):
    """The deck is paid. A 402 must not leave tasks or checklist rows behind it."""
    c = signup(app, "free@x.com")
    wid = wid_of(app, "free@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='active' WHERE id=?", (wid,))
    r, _ = _save(c, _items(20))
    assert r.status_code == 402
    assert not dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,))
    assert not dbq(app, "SELECT id FROM launch_checklist WHERE workspace_id=? AND notes LIKE '%Diwali%'", (wid,))


def test_a_viewer_cannot_send_a_deck_anywhere(app):
    c, wid = _paid(app)
    uid = dbq(app, "SELECT id FROM users WHERE email=?", ("deck@x.com",), one=True)["id"]
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=? AND user_id=?", (wid, uid))
    r, _ = _save(c, _items(20))
    assert r.status_code == 403
    assert not dbq(app, "SELECT id FROM tasks WHERE workspace_id=?", (wid,))
