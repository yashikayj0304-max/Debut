"""How a ready-made or generated board arrives on the canvas.

The gap this closes: every piece used to get the same 240x170 rectangle in a four-wide grid, so a
mood board opened looking like a spreadsheet of identical cards. A board is meant to read as a
collage - one big photograph, the palette as a run of chips, notes filling the gaps.
"""
import json

import pytest

import boards_lib as BL
import views
from conftest import dbq, dbx, signup, wid_of


def _lay(kinds):
    return views._collage([dict(kind=k, content="x", caption="") for k in kinds])


def _overlap(a, b):
    return (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
            and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])


def test_nothing_ever_lands_on_top_of_anything_else():
    """The one thing a person cannot be asked to fix by hand on a 40-piece board."""
    kinds = ["heading", "image", "image", "image"] + ["color"] * 5 + ["note"] * 9 + ["link"] * 7 + ["table", "todo", "shape"]
    pieces = _lay(kinds)
    for i, a in enumerate(pieces):
        for b in pieces[i + 1:]:
            assert not _overlap(a, b), f"{a['kind']} at {a['x']},{a['y']} sits on {b['kind']} at {b['x']},{b['y']}"


def test_the_first_photo_is_the_biggest_thing_on_the_wall():
    pieces = _lay(["image", "image", "note", "color"])
    hero, second = pieces[0], pieces[1]
    assert hero["w"] * hero["h"] > second["w"] * second["h"] * 2


def test_the_palette_reads_as_one_run():
    """Five chips scattered into whatever holes existed read as five unrelated colours."""
    pieces = _lay(["image", "color", "color", "color", "color", "color", "note"])
    chips = [p for p in pieces if p["kind"] == "color"]
    assert len({p["y"] for p in chips}) == 1, [(p["x"], p["y"]) for p in chips]
    xs = sorted(p["x"] for p in chips)
    assert xs == [p["x"] for p in chips], "the palette should read left to right in its own order"


def test_the_whole_palette_fits_the_width_it_is_given():
    pieces = _lay(["color"] * 5)
    right = max(p["x"] + p["w"] for p in pieces)
    assert right <= views.COLLAGE_W + views.BOARD_GAP * 2


def test_a_heading_gets_a_clear_line_of_its_own():
    pieces = _lay(["note", "note", "heading", "note"])
    head = pieces[2]
    assert head["w"] == views.COLLAGE_W
    for p in pieces[:2]:
        assert p["y"] + p["h"] <= head["y"], "the heading should start below what came before it"


def test_a_wide_table_is_as_wide_as_its_columns_need():
    rows = [["a", "b", "c", "d", "e"], ["1", "2", "3", "4", "5"]]
    pieces = views._collage([dict(kind="table", content="x", caption="", data=dict(rows=rows))])
    assert pieces[0]["w"] > views.ITEM_W * 2


def test_a_link_is_one_line_tall_not_a_whole_card():
    pieces = _lay(["link", "note"])
    link = [p for p in pieces if p["kind"] == "link"][0]
    note = [p for p in pieces if p["kind"] == "note"][0]
    assert link["h"] < note["h"]


def test_an_empty_board_lays_out_without_falling_over():
    assert views._collage([]) == []


def test_a_board_of_one_piece_starts_at_the_top_left():
    p = _lay(["note"])[0]
    assert p["x"] == views.BOARD_GAP and p["y"] == views.BOARD_GAP


def test_the_gaps_get_filled_rather_than_left_as_empty_wall():
    """Next to a tall hero photo there is room for several cards, and a plain column packer would
    leave all of it as blank wall."""
    pieces = _lay(["image", "image", "image", "note", "note"])
    hero = pieces[0]
    beside = [p for p in pieces[1:] if p["y"] < hero["y"] + hero["h"] and p["x"] >= hero["x"] + hero["w"]]
    assert len(beside) >= 2, "nothing was packed into the space beside the hero photo"


def test_the_palette_takes_a_line_of_its_own_rather_than_being_split_round_a_photo():
    """Five chips do not fit beside a hero, and half a palette there and half below is worse than
    the whole run on a clear line."""
    pieces = _lay(["image"] + ["color"] * 5)
    hero = pieces[0]
    chips = [p for p in pieces if p["kind"] == "color"]
    assert len({p["y"] for p in chips}) == 1
    assert chips[0]["y"] >= hero["y"] + hero["h"]


# ---------------------------------------------------------------- end to end


def test_a_ready_made_board_opens_as_a_collage(app):
    c = signup(app, "col1@t.in")
    wid = wid_of(app, "col1@t.in")
    c.post("/moodboards/template/diwali", follow_redirects=True)
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    items = dbq(app, "SELECT * FROM board_items WHERE board_id=?", (bid,))
    assert len(items) > 20
    widths = {i["w"] for i in items}
    assert len(widths) > 2, "every piece is still the same size"
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            assert not _overlap(dict(a), dict(b)), f"{a['kind']} overlaps {b['kind']}"


def test_every_ready_made_board_in_the_library_lays_out_cleanly():
    """67 boards; one of them having a stray overlap is not something to find from a customer."""
    bad = []
    for key, row in BL.LIB.items():
        _, _, items = BL.build(row)
        pieces = views._collage([dict(kind=k, content=c, caption=cap) for k, c, cap in items])
        for i, a in enumerate(pieces):
            for b in pieces[i + 1:]:
                if _overlap(a, b):
                    bad.append(key)
                    break
            if bad and bad[-1] == key:
                break
    assert not bad, bad


def test_the_placeholder_picture_keeps_its_words_whatever_shape_the_card_is():
    """The cards are drawn object-fit: cover, so anything not near the centre line is cropped off."""
    import base64
    s = base64.b64decode(BL.svg("Texture and detail", "#fff", "#000", "✨").split(",", 1)[1]).decode()
    assert s.count('text-anchor="middle"') == 2
    assert 'x="240"' in s
