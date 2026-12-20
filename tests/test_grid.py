"""The Instagram grid preview.

The page exists for one reason: to show what a profile will look like before anything is posted.
A profile grid crops every thumbnail to 3:4 whatever shape the post was, so a 4:5 feed post loses
a strip off each side there and nowhere else. The preview used to show the full 4:5 — the one view
in which that cannot be seen — so the page could not do the job it was for.

Source: Instagram's 2025 profile-grid change, 3:4 (1012x1350) thumbnails.
"""
import os
import re

import pytest

from conftest import dbq, dbx, signup, wid_of


def _posts(c, n, status="Idea"):
    for i in range(n):
        c.post("/m/content_items/save", data=dict(title=f"Post {i}", channel="Instagram",
                                                  format="Post", status=status,
                                                  publish_date=f"2026-12-{(i % 27) + 1:02d}"))


def _css(name="studio.css"):
    here = os.path.join(os.path.dirname(__file__), "..", "static", name)
    return open(here, encoding="utf-8").read()


# ---------------------------------------------------------------- the crop


def test_a_tile_is_the_shape_instagram_actually_shows():
    css = _css()
    assert re.search(r"\.itile\{aspect-ratio:3/4\}", css), "tiles must be 3:4, the profile-grid crop"


def test_the_designed_shape_is_what_the_trim_view_opens_back_out_to():
    css = _css()
    assert ".igrid.showtrim .itile{aspect-ratio:4/5}" in css


def test_the_trimmed_strip_is_the_width_instagram_really_takes():
    """A 4:5 design is 0.8 of its height wide and the 3:4 grid keeps 0.75, so 3.125% goes each
    side. Drawn wider it would be a better warning and a worse preview."""
    css = _css()
    m = re.search(r"\.igrid\.showtrim \.itile::before,[^{]*\{[^}]*?width:([\d.]+)%", css, re.S)
    assert m, "no width on the trim strips"
    want = (0.8 - 0.75) / 0.8 / 2 * 100
    assert abs(float(m.group(1)) - want) < 0.01, f"{m.group(1)}% drawn, {want:.3f}% is the truth"


def test_the_page_offers_a_way_to_see_what_is_trimmed(app):
    c = signup(app, "grid1@t.in")
    _posts(c, 2)
    page = c.get("/grid").data.decode()
    assert 'id="igfull"' in page
    assert "trims" in page.lower()
    assert "3:4" in page


# ---------------------------------------------------------------- the first nine


def test_the_first_nine_slots_are_shown_even_when_most_are_empty(app):
    """Somebody landing on a profile sees the first three rows before deciding to follow. With
    three posts and nothing else, a profile looked finished."""
    c = signup(app, "grid2@t.in")
    _posts(c, 3)
    page = c.get("/grid").data.decode()
    assert page.count("igslot") >= 6
    assert "Plan a post" in page
    assert "6 still open" in page


def test_a_full_first_nine_is_not_padded(app):
    c = signup(app, "grid3@t.in")
    _posts(c, 9)
    page = c.get("/grid").data.decode()
    assert "igslot" not in page
    assert "still open" not in page


def test_the_open_slots_lead_somewhere(app):
    c = signup(app, "grid4@t.in")
    _posts(c, 1)
    page = c.get("/grid").data.decode()
    slot = page[page.index("igslot"):]
    assert "/studio" in page


def test_a_reader_is_not_invited_to_plan_a_post(app, mails):
    """An empty slot is an invitation to act, and a viewer cannot act."""
    from test_app import _join
    o = signup(app, "grid5-own@t.in")
    _posts(o, 2)
    vw = _join(app, o, mails, "grid5@t.in", "viewer", "Vee")
    page = vw.get("/grid").data.decode()
    assert "igslot" not in page
    assert "Plan a post" not in page


def test_an_empty_profile_still_gets_the_empty_state_not_nine_blank_slots(app):
    """Nine empty boxes and no explanation is worse than one clear invitation."""
    c = signup(app, "grid6@t.in")
    page = c.get("/grid").data.decode()
    assert "Your grid is empty" in page
    assert "igslot" not in page


# ---------------------------------------------------------------- the canvas guide


def test_the_design_canvas_marks_the_strip_the_profile_grid_takes():
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "studio.js"), encoding="utf-8").read()
    assert "crop34" in js
    # the kept width is 3/4 of the height, centred
    assert re.search(r"keep\s*=\s*Math\.round\(h\s*\*\s*0\.75\)", js), "the kept strip must be 3:4"


def test_the_guide_is_only_claimed_where_it_is_true():
    """A square loses nothing to a 3:4 crop and a story is never on the grid."""
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "studio.js"), encoding="utf-8").read()
    m = re.search(r"function crop34On\(\)\s*\{([^}]*)\}", js)
    assert m, "no crop34On"
    body = m.group(1)
    assert '"4:5"' in body and "safeOn()" in body


def test_an_exported_image_is_never_drawn_with_guides():
    """A guide baked into a customer's post would be the worst outcome this page could have."""
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "studio.js"), encoding="utf-8").read()
    m = re.search(r"function frame\(s, i, size\)[^\n]*\n?", js)
    assert m
    line = js[m.start():m.start() + 400]
    assert "safe: false" in line
    assert "crop34" not in line, "the export path must not pass the crop guide"
