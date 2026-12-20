"""The weekly review: collected without being asked, kept, and acted on.

The numbers were already arriving every morning and going nowhere. These tests are about the part
that makes them worth collecting — that a week adds up, that a week with nothing in it is left
alone rather than filled in, and that what the account measured changes what Debut proposes next.
"""
import datetime as dt
import json

import insights
import services as S
from conftest import dbq, dbx, signup, wid_of


def _post(app, wid, day, fmt="Reel", reach=1000, saves=0, title="A post"):
    dbx(app, "INSERT INTO content_items (workspace_id, title, channel, format, status, publish_date) "
             "VALUES (?,?,?,?,?,?)", (wid, title, "Instagram", fmt, "Published", day))
    cid = dbq(app, "SELECT id FROM content_items ORDER BY id DESC LIMIT 1", one=True)["id"]
    dbx(app, "INSERT INTO post_stats (workspace_id, content_id, platform, media_id, reach, likes, "
             "comments, saves, shares, views) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (wid, cid, "instagram", f"m{cid}", reach, 10, 1, saves, 0, 0))
    return cid


def test_a_week_is_compared_against_the_week_before(app):
    signup(app, "wk@x.com"); wid = wid_of(app, "wk@x.com")
    last = dt.date.fromisoformat(insights.week_start()) - dt.timedelta(days=7)
    before = last - dt.timedelta(days=7)
    with app.app_context():
        _post(app, wid, last.isoformat(), reach=1200)
        _post(app, wid, (last + dt.timedelta(days=2)).isoformat(), reach=800)
        _post(app, wid, before.isoformat(), reach=1000)
        r = insights.week_review(wid, last.isoformat())
    assert r["posts"] == 2 and r["reach"] == 2000
    assert r["prev_posts"] == 1 and r["prev_reach"] == 1000
    assert r["change"] == 100


def test_a_quiet_fortnight_is_not_written_up_as_a_week(app):
    # Nothing published either week. A review would be two zeroes and a percentage of nothing.
    signup(app, "quiet@x.com"); wid = wid_of(app, "quiet@x.com")
    with app.app_context():
        assert insights.save_week_review(wid) is None
    assert dbq(app, "SELECT COUNT(*) c FROM week_reviews", one=True)["c"] == 0


def test_collecting_the_same_week_twice_keeps_one_row(app):
    signup(app, "twice@x.com"); wid = wid_of(app, "twice@x.com")
    last = dt.date.fromisoformat(insights.week_start()) - dt.timedelta(days=7)
    with app.app_context():
        _post(app, wid, last.isoformat())
        insights.save_week_review(wid, last.isoformat())
        insights.save_week_review(wid, last.isoformat())
    assert dbq(app, "SELECT COUNT(*) c FROM week_reviews", one=True)["c"] == 1


def test_a_saved_week_can_be_read_back(app):
    signup(app, "back@x.com"); wid = wid_of(app, "back@x.com")
    last = dt.date.fromisoformat(insights.week_start()) - dt.timedelta(days=7)
    with app.app_context():
        _post(app, wid, last.isoformat(), reach=5555, title="The kulhad one")
        insights.save_week_review(wid, last.isoformat())
        got = insights.latest_week(wid)
    assert got["reach"] == 5555 and got["best"] == "The kulhad one" and got["made_at"]


def test_the_steer_stays_quiet_until_there_is_enough_to_go_on(app):
    signup(app, "few@x.com"); wid = wid_of(app, "few@x.com")
    with app.app_context():
        _post(app, wid, S_today(), fmt="Reel", reach=9000)
        assert insights.steer(wid) == {}, "three posts is not evidence"


def S_today():
    return S.today().isoformat()


def test_what_the_account_measured_changes_what_is_planned(app):
    import services as S
    signup(app, "steer@x.com"); wid = wid_of(app, "steer@x.com")
    with app.app_context():
        t = S.today()
        for i in range(6):          # Reels reach far more than Posts on this account
            _post(app, wid, (t - dt.timedelta(days=i * 3 + 2)).isoformat(), fmt="Reel", reach=9000)
        for i in range(6):
            _post(app, wid, (t - dt.timedelta(days=i * 3 + 3)).isoformat(), fmt="Post", reach=600)
        st = insights.steer(wid)
        assert st.get("format") == "Reel", st
        dbx(app, "DELETE FROM content_items WHERE status='Idea'")
        S.seed_suggested_posts(wid, "general", 6, ["Instagram"], begin=t)
    made = dbq(app, "SELECT format, notes FROM content_items WHERE workspace_id=? AND status='Idea'", (wid,))
    assert made, "nothing was planned"
    assert all(r["format"] == "Reel" for r in made), [r["format"] for r in made]
    assert any("average" in (r["notes"] or "") for r in made), "the reason was not recorded"


def test_the_switch_turns_the_weekly_collection_off(app):
    c = signup(app, "sw@x.com"); wid = wid_of(app, "sw@x.com")
    r = c.post("/analytics/weekly", data={"csrf_token": "x"}, follow_redirects=True)
    assert r.status_code == 200
    assert dbq(app, "SELECT auto_insights a FROM workspaces WHERE id=?", (wid,), one=True)["a"] == 0
    c.post("/analytics/weekly", data={"csrf_token": "x", "auto": "1"}, follow_redirects=True)
    assert dbq(app, "SELECT auto_insights a FROM workspaces WHERE id=?", (wid,), one=True)["a"] == 1


def test_a_workspace_that_switched_it_off_is_skipped_by_the_monday_job(app):
    import services as S
    signup(app, "off@x.com"); wid = wid_of(app, "off@x.com")
    last = dt.date.fromisoformat(insights.week_start()) - dt.timedelta(days=7)
    with app.app_context():
        _post(app, wid, last.isoformat())
        dbx(app, "INSERT INTO social_accounts (workspace_id, platform, token, status) VALUES (?,?,?,?)",
            (wid, "instagram", "t", "ok"))
        dbx(app, "UPDATE workspaces SET auto_insights=0 WHERE id=?", (wid,))
        assert S.weekly_reviews() == 0
        dbx(app, "UPDATE workspaces SET auto_insights=1 WHERE id=?", (wid,))
        assert S.weekly_reviews() == 1


def test_the_page_shows_the_week_and_says_where_it_came_from(app):
    c = signup(app, "page@x.com"); wid = wid_of(app, "page@x.com")
    last = dt.date.fromisoformat(insights.week_start()) - dt.timedelta(days=7)
    with app.app_context():
        _post(app, wid, last.isoformat(), reach=4321, title="Kulhad week")
        insights.save_week_review(wid, last.isoformat())
    body = c.get("/analytics").get_data(as_text=True)
    assert "4,321" in body and "Kulhad week" in body
    assert "Collect this every week" in body
    assert "Instagram's own reporting" in body
