"""One set of numbers, shown the same everywhere.

There were three ways to record how a post did and two tables to record it in, so the app could
hold two different answers to "what was my reach this week" and show each of them on a different
screen. These tests pin the thing that matters to someone using it: whichever screen you type a
number into, every screen that reports on posts moves, and they all say the same thing.
"""
import datetime as dt

import insights
from conftest import dbq, dbx, signup, wid_of
import services as S


def _published(app, wid, day, title="A post", fmt="Reel"):
    dbx(app, "INSERT INTO content_items (workspace_id, title, channel, format, status, publish_date) "
             "VALUES (?,?,?,?,?,?)", (wid, title, "Instagram", fmt, "Published", day))
    return dbq(app, "SELECT id FROM content_items ORDER BY id DESC LIMIT 1", one=True)["id"]


def _setup(app, email="agree@x.com"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    return c, wid


def test_typing_numbers_in_moves_every_post_surface(app):
    c, wid = _setup(app)
    today = S.today()
    cid = _published(app, wid, today.isoformat(), "Kulhad reel")
    with app.app_context():
        insights.record_post(wid, cid, dict(reach=4200, likes=310, saves=48), "instagram")

        assert insights.post_totals(wid, (today - dt.timedelta(days=7)).isoformat(),
                                    today.isoformat())["reach"] == 4200
        assert insights.post_series(wid)["reach"] == [dict(d=today.isoformat(), v=4200)]
        assert insights.has_any_numbers(wid)

    # Wrapped reads the same figure rather than the Results Log, which would have shown nothing.
    r = c.get("/wrapped")
    assert b"4,200" in r.data or b"4200" in r.data

    # And the analytics page charts it.
    r = c.get("/analytics")
    assert b"Post reach" in r.data


def test_the_studio_done_form_lands_where_the_rest_can_see_it(app):
    c, wid = _setup(app, "done@x.com")
    today = S.today().isoformat()
    cid = _published(app, wid, today, "Marked done")
    r = c.post("/studio/done", json=dict(rid=cid, reach=900, likes=40, saves=5))
    assert r.status_code == 200 and r.get_json()["logged"] == 1
    with app.app_context():
        # It used to go into the Results Log, where nothing about posts ever looked for it.
        assert insights.post_totals(wid, today, today)["reach"] == 900
        assert not dbq(app, "SELECT 1 FROM kpis WHERE workspace_id=? AND metric='Reach'", (wid,))


def test_saving_the_same_post_twice_replaces_rather_than_adds(app):
    c, wid = _setup(app, "twice@x.com")
    today = S.today().isoformat()
    cid = _published(app, wid, today)
    with app.app_context():
        insights.record_post(wid, cid, dict(reach=1000), "instagram")
        insights.record_post(wid, cid, dict(reach=2500), "instagram")
        assert insights.post_totals(wid, today, today)["reach"] == 2500


def test_the_same_post_on_two_platforms_counts_as_two(app):
    c, wid = _setup(app, "two@x.com")
    today = S.today().isoformat()
    cid = _published(app, wid, today)
    with app.app_context():
        insights.record_post(wid, cid, dict(reach=1000), "instagram")
        insights.record_post(wid, cid, dict(reach=400), "linkedin")
        assert insights.post_totals(wid, today, today)["reach"] == 1400


def test_all_zeroes_are_not_recorded(app):
    c, wid = _setup(app, "zero@x.com")
    today = S.today().isoformat()
    cid = _published(app, wid, today)
    with app.app_context():
        assert insights.record_post(wid, cid, dict(reach=0, likes=0), "instagram") is None
        assert insights.post_totals(wid, today, today)["posts"] == 0


def test_a_business_figure_is_not_mistaken_for_a_post_figure(app):
    """Followers and orders are about the business, not one post, and stay in the Results Log."""
    c, wid = _setup(app, "biz@x.com")
    today = S.today().isoformat()
    dbx(app, "INSERT INTO kpis (workspace_id, metric, channel, period, value) VALUES (?,?,?,?,?)",
        (wid, "Followers", "All", today, "2400"))
    with app.app_context():
        assert insights.post_totals(wid, today, today)["reach"] == 0
        assert insights.has_any_numbers(wid)
    assert b"Followers" in c.get("/analytics").data


def test_nothing_measured_means_nothing_claimed(app):
    c, wid = _setup(app, "empty@x.com")
    with app.app_context():
        assert not insights.has_any_numbers(wid)
        assert insights.post_series(wid) == {}
        assert insights.post_totals(wid)["posts"] == 0
    assert c.get("/analytics").status_code == 200
