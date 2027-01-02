"""The step-by-step path, and the tab bar.

Debut grew as a website: ten menu sections, 43 destinations, and making one post meant knowing
to visit Brand & Ideas, then Moodboards, then Create studio, then Calendar - four places, in an
order nothing told you. These tests hold the shape of the replacement.
"""
import re

import config as C
from conftest import signup


def _tok(o, path):
    return re.search(r'name="csrf_token" value="([^"]+)"', o.get(path).data.decode()).group(1)


def test_the_flow_asks_one_question_per_screen(app):
    o = signup(app, "one@x.com")
    for n, (step, heading) in enumerate([("idea", "What is this post about?"),
                                         ("look", "How should it look?"),
                                         ("words", "Here it is"),
                                         ("when", "When does it go out?")]):
        # walk in, rather than jumping, so the guard lets each step render
        if step != "idea":
            o.post("/make/idea", data=dict(csrf_token=_tok(o, "/make/idea"), idea=0),
                   follow_redirects=True)
        b = o.get(f"/make/{step}").data.decode()
        if step != "idea":
            assert heading in b, f"{step} did not render its own question"
        assert f"Step {n + 1} of 4" in b, f"{step} does not say where you are"
        assert b.count("<h1") == 1, f"{step} asks more than one thing"


def test_every_step_offers_a_way_out(app):
    """A flow is a gift the first five times and a cage the fiftieth.

    Someone who already knows what they want must never be walked through four screens, so the
    skip is on every step, in the same place, worded as a choice rather than an escape.
    """
    o = signup(app, "skip@x.com")
    o.post("/make/idea", data=dict(csrf_token=_tok(o, "/make/idea"), idea=0), follow_redirects=True)
    for step in ("idea", "look", "words", "when"):
        b = o.get(f"/make/{step}").data.decode()
        assert "Go straight to the studio" in b, f"{step} traps you in the flow"
        assert "/studio" in b and "calendar" in b


def test_the_flow_makes_a_real_post_on_a_real_date(app):
    o = signup(app, "real@x.com")
    o.post("/make/idea", data=dict(csrf_token=_tok(o, "/make/idea"), idea=0), follow_redirects=True)
    o.post("/make/look", data=dict(csrf_token=_tok(o, "/make/look"), look="brand"), follow_redirects=True)
    o.post("/make/words", data=dict(csrf_token=_tok(o, "/make/words"),
                                    title="Inside the unit", caption="Ninety seconds on the floor."),
           follow_redirects=True)
    r = o.post("/make/when", data=dict(csrf_token=_tok(o, "/make/when"), when="tomorrow"),
               follow_redirects=True)
    assert "Scheduled for" in r.data.decode()
    assert "Inside the unit" in o.get("/m/content_items").data.decode(), "the post never arrived"


def test_the_ideas_offered_match_the_business(app):
    """The reason a mill is offered 'what we reject, and why' and a consultancy is offered a
    case study, instead of both being offered the same six."""
    o = signup(app, "mill@x.com", ws="Meghdoot Mills")
    w = __import__("conftest").wid_of(app, "mill@x.com")
    __import__("conftest").dbx(app, "UPDATE workspaces SET industry='manufacturing' WHERE id=?", (w,))
    b = o.get("/make/idea").data.decode()
    assert "reject" in b.lower() or "unit" in b.lower(), "a factory is being offered someone else's ideas"
    assert "roundtable" not in b.lower(), "still offering a mill an executive roundtable"


def test_half_a_post_survives_a_refresh(app):
    o = signup(app, "half@x.com")
    o.post("/make/idea", data=dict(csrf_token=_tok(o, "/make/idea"), idea=1), follow_redirects=True)
    first = o.get("/make/words").data.decode()
    again = o.get("/make/words").data.decode()
    assert "value=" in first and first.count("<h1") == again.count("<h1")
    # and arriving mid-flow with nothing chosen sends you to the start rather than erroring
    o2 = signup(app, "cold@x.com", ws="Cold Co")
    r = o2.get("/make/when", follow_redirects=True)
    assert "What is this post about?" in r.data.decode()


def test_the_tab_bar_is_the_five_places_that_matter(app):
    """Five tabs on a phone, instead of a hamburger hiding ten sections and 43 pages."""
    o = signup(app, "tabs@x.com")
    b = o.get("/app").data.decode()
    assert 'class="tabbar"' in b
    for label in ("Home", "Plan", "Make", "Results", "Deb"):
        assert ">%s</a>" % label in b or "%s</a>" % label in b, f"no {label} tab"
    assert 'url_for' not in b
    assert "/make" in b, "the Make tab goes nowhere"
