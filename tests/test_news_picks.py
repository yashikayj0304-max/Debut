"""The hand-picked headlines must actually reach the page, and admit their age.

`news_snapshot.py` opened with "shown on Latest Updates above your live feeds (so the page is
useful even when a feed is slow or blocked)". Nothing imported it. For however long that was true,
the page it was written to rescue had nothing on it whenever the RSS feeds failed - which, on a
host that blocks outbound feeds, is always.

The list is also a weekly job, so these tests hold two promises: that it is rendered, and that an
old one says so on the page instead of passing itself off as "latest".
"""
import datetime as dt
import html as _html
import re

import pytest

import news_snapshot as NEWS
from conftest import dbx, signup


def test_the_picks_are_actually_on_the_page(app):
    o = signup(app, "picks@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    # Unescape before comparing: Jinja renders "ASCI's" as "ASCI&#39;s", so a raw-text match fails
    # on a page that is in fact correct.
    html = _html.unescape(o.get("/pulse").data.decode())
    assert "checked by hand" in html, "the hand-picked list is not rendered at all"
    first = NEWS.SNAPSHOT[0]
    assert first["title"][:40] in html, "the first pick is missing from the page"
    assert first["source"] in html and first["url"] in html


def test_every_pick_is_well_formed(app):
    assert len(NEWS.SNAPSHOT) >= 8, "too few headlines to be worth a section"
    seen = set()
    for p in NEWS.SNAPSHOT:
        for key in ("title", "url", "source", "category", "date", "summary"):
            assert p.get(key), f"{p.get('title', '?')[:30]}: missing {key}"
        assert p["url"].startswith("https://"), f"{p['title'][:30]}: not an https link"
        assert len(p["summary"]) > 40, f"{p['title'][:30]}: summary too thin to be useful"
        assert p["title"] not in seen, f"duplicate headline: {p['title'][:40]}"
        seen.add(p["title"])


def test_the_page_shows_how_old_the_list_is(app):
    """A months-old list that reads as "latest" misleads; the date is printed next to it."""
    o = signup(app, "age@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    html = o.get("/pulse").data.decode()
    assert NEWS.AS_OF in html, "the page does not say when the list was last checked"


def test_an_old_list_warns_on_the_page(app, monkeypatch):
    o = signup(app, "old@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    monkeypatch.setattr(NEWS, "AS_OF_DATE", dt.date(2026, 1, 1))
    monkeypatch.setattr(NEWS, "AS_OF", "1 Jan 2026")
    html = o.get("/pulse").data.decode()
    assert "has not been checked in" in html, "a very old list does not warn the reader"
    assert "days old" in html


def test_a_fresh_list_does_not_cry_wolf(app, monkeypatch):
    o = signup(app, "fresh@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    import services as S
    monkeypatch.setattr(NEWS, "AS_OF_DATE", S.today())
    html = o.get("/pulse").data.decode()
    assert "has not been checked in" not in html, "a list checked today warned that it was stale"
    assert "days old" not in html


def test_stale_days_counts_from_the_date_in_the_file(app):
    assert NEWS.stale_days(NEWS.AS_OF_DATE) == 0
    assert NEWS.stale_days(NEWS.AS_OF_DATE + dt.timedelta(days=30)) == 30
    # and the printed AS_OF agrees with the date it is counted from
    assert str(NEWS.AS_OF_DATE.year) in NEWS.AS_OF


def test_the_picks_survive_the_feeds_being_dead(app, monkeypatch):
    """The whole reason the list exists: the page must still carry something when RSS fails."""
    import services as S
    monkeypatch.setattr(S, "latest_pulse", lambda *a, **k: None)
    o = signup(app, "dead@x.com")
    dbx(app, "UPDATE users SET email_verified=1")
    r = o.get("/pulse")
    assert r.status_code == 200
    html = _html.unescape(r.data.decode())
    assert "checked by hand" in html, "with the feeds dead, the page has nothing on it"
    assert NEWS.SNAPSHOT[0]["title"][:40] in html
