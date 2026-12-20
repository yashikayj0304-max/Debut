"""Rewriting a gallery template in the brand's own words, and the wall around it.

The point of the endpoint is what it refuses. A rewrite that quietly puts a price on a design, or
fills in a blank the owner left empty, is worse than the template it replaced, because it reads to
a customer as a fact about the business.
"""
import json

import studio
from conftest import signup, wid_of, dbx


FACTS = dict(prod="Kulhad Gift Box", price="₹899;;2 kulhads + 250g masala chai",
             feats="Thrown in Khurja;Fired twice;Packed by hand")
SLIDES = [dict(layout="cover", headline="Our new box", sub="Something worth gifting"),
          dict(layout="price", headline="[your price]", sub="Kulhad gift box")]


def _setup(app, monkeypatch, reply):
    import config as C
    import views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: (reply, []))
    c = signup(app, "rw@x.com")
    wid = wid_of(app, "rw@x.com")
    dbx(app, "UPDATE workspaces SET brand_facts=? WHERE id=?", (json.dumps(FACTS), wid))
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", ("rw@x.com",))
    return c


def _post(c, slides=None):
    return c.post("/studio/rewrite", json=dict(slides=slides or SLIDES, goal="Diwali gifting", channel="Instagram"))


def test_a_clean_rewrite_replaces_the_words(app, monkeypatch):
    reply = json.dumps({"slides": [
        {"i": 0, "headline": "Clay, chai, and a card", "sub": "Thrown in Khurja, packed by hand"},
        {"i": 1, "headline": "[your price]", "sub": "Kulhad gift box, two cups"}],
        "caption": "Fired twice in Khurja, packed by hand for shaadi season."})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j["ok"] and j["refused"] == 0
    assert j["slides"]["0"]["headline"] == "Clay, chai, and a card"
    assert j["caption"].startswith("Fired twice")


def test_an_invented_price_is_refused_and_the_template_kept(app, monkeypatch):
    reply = json.dumps({"slides": [
        {"i": 0, "headline": "Just ₹499 this week", "sub": "Limited stock"},
        {"i": 1, "headline": "[your price]", "sub": "Kulhad gift box"}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert "0" not in j["slides"], "a price the owner never gave reached the design"
    assert j["refused"] == 1
    assert j["slides"]["1"]["headline"] == "[your price]"


def test_a_filled_in_placeholder_is_refused(app, monkeypatch):
    reply = json.dumps({"slides": [
        {"i": 1, "headline": "₹899", "sub": "Kulhad gift box"}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    # ₹899 is a figure the owner DID give, so the invention check passes - but the slide carried a
    # placeholder, and a placeholder that comes back filled in is still a blank answered for them.
    # It was the only slide offered, so nothing survives and the template is kept whole.
    assert not j.get("ok")
    assert j.get("soft") and "not yours" in j["error"]


def test_a_price_the_owner_gave_is_allowed_through(app, monkeypatch):
    reply = json.dumps({"slides": [{"i": 0, "headline": "₹899 a box", "sub": "Two cups and the chai"}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j["slides"]["0"]["headline"] == "₹899 a box"


def test_an_invented_caption_is_dropped_without_dropping_good_slides(app, monkeypatch):
    reply = json.dumps({"slides": [{"i": 0, "headline": "Clay and chai", "sub": "Packed by hand"}],
                        "caption": "Over 5,000 families have ordered one."})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j["slides"]["0"]["headline"] == "Clay and chai"
    assert j["caption"] == ""
    assert j["refused"] == 1


def test_everything_refused_keeps_the_template_and_says_so(app, monkeypatch):
    reply = json.dumps({"slides": [{"i": 0, "headline": "Rated 4.9 by 800 customers", "sub": "₹299 only"}]})
    c = _setup(app, monkeypatch, reply)
    j = _post(c).get_json()
    assert j.get("soft") and "not yours" in j["error"]


def test_a_broken_reply_costs_nothing_and_says_so(app, monkeypatch):
    c = _setup(app, monkeypatch, "sorry, I cannot do that")
    j = _post(c).get_json()
    assert j.get("soft") and "no credits were used" in j["error"]


def test_no_slides_is_a_plain_error(app, monkeypatch):
    c = _setup(app, monkeypatch, "{}")
    r = c.post("/studio/rewrite", json=dict(slides=[]))
    assert r.status_code == 400


def test_the_demo_cannot_spend_credits(app, monkeypatch):
    import config as C
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "test-key")
    c = signup(app, "demo-rw@x.com")
    wid = wid_of(app, "demo-rw@x.com")
    dbx(app, "UPDATE users SET email=? WHERE email=?", ("someone@demo.debut.invalid", "demo-rw@x.com"))
    r = _post(c)
    assert r.status_code in (403, 302)
