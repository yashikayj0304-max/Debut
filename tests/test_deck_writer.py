"""The deck written by Claude, and the wall between it and a real brand's feed.

A model asked to finish "our gift box is just " will happily write "₹499". These tests are about
what happens then: the piece is thrown away and the template kept, and nothing the owner did not
type reaches a caption.
"""
import json

import pytest

import studio
from conftest import signup, wid_of


FACTS = dict(prod="Kulhad Gift Box", price="₹899;;2 kulhads + 250g masala chai",
             rev="Guests asked where we got them.", revwho="Ritu, Jaipur", rating="4.8",
             proof="300+ wedding orders", code="SHAADI10",
             steps="Tell us how many;We confirm the date;We pack and ship")
PIECES = [dict(phase="Tease", label="Something is coming", kind="post", date="2026-12-01",
               caption="Something is coming.\n\n[your price] for the box."),
          dict(phase="Launch day", label="It is live", kind="reel", date="2026-12-10",
               caption="It is here.")]


def _setup(app, monkeypatch, reply):
    import config as C
    import views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: (reply, []))
    c = signup(app, "deck@x.com")
    wid = wid_of(app, "deck@x.com")
    from conftest import dbx
    dbx(app, "UPDATE workspaces SET brand_facts=? WHERE id=?", (json.dumps(FACTS), wid))
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", ("deck@x.com",))
    return c


def _post(c, pieces=None):
    return c.post("/launch-deck/write", json=dict(
        brief="masala chai gift box with 2 clay kulhads for weddings",
        plat="Instagram", pieces=pieces or PIECES))


def test_a_clean_draft_replaces_the_template_captions(app, monkeypatch):
    reply = json.dumps({"pieces": [
        {"i": 0, "title": "Something is brewing", "caption": "Something is brewing in Khurja.\n\n[your price] for the box."},
        {"i": 1, "title": "It is live", "caption": "The kulhads are out of the kiln. Shaadi season starts here."}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j["pieces"]["0"]["caption"].startswith("Something is brewing in Khurja")
    assert j["pieces"]["1"]["title"] == "It is live"
    assert j["refused"] == 0


def test_an_invented_price_is_thrown_away_not_shown(app, monkeypatch):
    reply = json.dumps({"pieces": [
        {"i": 0, "title": "Deal", "caption": "Yours for just ₹499 this week.\n\n[your price] for the box."},
        {"i": 1, "title": "Live", "caption": "The kulhads are out of the kiln."}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert "0" not in j["pieces"], "an invented price reached the deck"
    assert j["refused"] == 1
    assert "₹499" not in json.dumps(j)


@pytest.mark.parametrize("bad", [
    "Over 1 lakh boxes sold already.",
    "Save 40% this weekend only.",
    "Rated 4.9★ by our customers.",
    "Use code DIWALI25 at checkout.",
    "Join 5,000 customers who already order from us.",
])
def test_every_kind_of_invented_figure_is_refused(app, monkeypatch, bad):
    reply = json.dumps({"pieces": [{"i": 1, "title": "Live", "caption": bad}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j.get("soft") is True, f"this went through: {bad}"


def test_the_owners_own_figures_are_allowed_through(app, monkeypatch):
    reply = json.dumps({"pieces": [{"i": 1, "title": "Live",
                                    "caption": "₹899 for two kulhads and the chai. 300+ wedding orders so far."}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert "₹899" in j["pieces"]["1"]["caption"]


def test_a_placeholder_the_draft_quietly_filled_in_is_refused(app, monkeypatch):
    # The template left "[your price]" because nobody typed a price. A draft that answers it has
    # made the number up, however plausible it reads.
    reply = json.dumps({"pieces": [{"i": 0, "title": "Soon", "caption": "Something is brewing. A fair price for a real gift."}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j.get("soft") is True


def test_a_broken_answer_keeps_the_built_in_deck_and_charges_nothing(app, monkeypatch):
    c = _setup(app, monkeypatch, "I'm afraid I can't do that.")
    j = _post(c).get_json()
    assert j.get("soft") is True and "no credits" in j["error"].lower()
    from conftest import dbq
    assert dbq(app, "SELECT COUNT(*) c FROM ai_usage", one=True)["c"] == 0


def test_a_clean_draft_does_charge_credits(app, monkeypatch):
    reply = json.dumps({"pieces": [{"i": 1, "title": "Live", "caption": "The kulhads are out of the kiln."}]})
    c = _setup(app, monkeypatch, reply)
    _post(c)
    from conftest import dbq
    row = dbq(app, "SELECT task, credits FROM ai_usage", one=True)
    assert row["task"] == "deck" and row["credits"] >= 1


def test_the_demo_is_told_plainly_rather_than_spending_anything(app, monkeypatch):
    import config as C
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "test-key")
    c = app.test_client()
    c.get("/demo")
    r = c.post("/launch-deck/write", json=dict(brief="chai", plat="Instagram", pieces=PIECES))
    assert r.status_code == 403 and r.get_json()["demo"] is True


def test_a_short_run_costs_one_credit_not_four(app, monkeypatch):
    # A free plan only shows the first three pieces, so only three are sent and only one credit
    # is spent. Charging four for twelve captions nobody can read is charging for a locked door.
    reply = json.dumps({"pieces": [{"i": 1, "title": "Live", "caption": "The kulhads are out of the kiln."}]})
    c = _setup(app, monkeypatch, reply)
    _post(c)
    from conftest import dbq
    assert dbq(app, "SELECT credits FROM ai_usage", one=True)["credits"] == 1


def test_a_full_deck_costs_four(app, monkeypatch):
    reply = json.dumps({"pieces": [{"i": 0, "title": "Live", "caption": "The kulhads are out of the kiln."}]})
    c = _setup(app, monkeypatch, reply)
    _post(c, pieces=[dict(phase="Tease", label="x", kind="post", date="2026-12-01", caption="x")] * 15)
    from conftest import dbq
    assert dbq(app, "SELECT credits FROM ai_usage", one=True)["credits"] == 4
