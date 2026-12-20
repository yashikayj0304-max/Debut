"""Boxes, arrows, tables and checklists on the moodboard.

The board could hold references but not reasoning: images, notes, colours and links, and no way to
say that one thing leads to another or to put two options side by side. These cover the pieces
that were added, and the shapes of input that would otherwise store nonsense.
"""
import json

import pytest

from conftest import dbq, signup, wid_of


def _items(app, kind=None):
    sql = "SELECT * FROM board_items" + (" WHERE kind=?" if kind else "")
    return dbq(app, sql, (kind,) if kind else ())


@pytest.fixture
def board(app):
    c = signup(app, "bd@x.com")
    c.post("/moodboards/new", data={"csrf_token": "x", "name": "Wall"}, follow_redirects=True)
    row = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)
    assert row, "the board was not created"
    return c, row["id"]


def test_a_table_keeps_its_rows_and_pads_nothing_extra(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "table",
           "content": "Idea | Channel | When\nKulhad box | Instagram | Sunday"}, follow_redirects=True)
    rows = json.loads(_items(app, "table")[0]["content"])["rows"]
    assert rows == [["Idea", "Channel", "When"], ["Kulhad box", "Instagram", "Sunday"]], rows


def test_a_ragged_table_is_squared_off_to_the_widest_row(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "table",
           "content": "A | B | C\nonly one"}, follow_redirects=True)
    rows = json.loads(_items(app, "table")[0]["content"])["rows"]
    assert rows == [["A", "B", "C"], ["only one", "", ""]]


def test_a_checklist_reads_the_done_marker(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "todo",
           "content": "Shoot the kulhads\n[x] Write the caption\n[ ] Book the courier"}, follow_redirects=True)
    items = json.loads(_items(app, "todo")[0]["content"])["items"]
    assert [(i["t"], i["d"]) for i in items] == [
        ("Shoot the kulhads", False), ("Write the caption", True), ("Book the courier", False)]


def test_ticking_a_box_saves_and_only_touches_that_line(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "todo",
           "content": "one\ntwo\nthree"}, follow_redirects=True)
    iid = _items(app, "todo")[0]["id"]
    r = c.post(f"/moodboards/{iid}/todo", json={"i": 1})
    assert r.get_json()["done"] is True
    items = json.loads(_items(app, "todo")[0]["content"])["items"]
    assert [i["d"] for i in items] == [False, True, False]
    c.post(f"/moodboards/{iid}/todo", json={"i": 1})        # tick it off again
    assert [i["d"] for i in json.loads(_items(app, "todo")[0]["content"])["items"]] == [False, False, False]


def test_ticking_a_line_that_is_not_there_is_refused(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "todo", "content": "one"},
           follow_redirects=True)
    iid = _items(app, "todo")[0]["id"]
    assert c.post(f"/moodboards/{iid}/todo", json={"i": 9}).status_code == 400
    assert c.post(f"/moodboards/{iid}/todo", json={"i": -1}).status_code == 400


def test_a_shape_keeps_its_kind_colour_and_label(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "shape", "shape": "arrow",
           "colour": "#ff0066", "label": "leads to"}, follow_redirects=True)
    d = json.loads(_items(app, "shape")[0]["content"])
    assert d == {"s": "arrow", "c": "#ff0066", "t": "leads to"}


def test_a_made_up_shape_is_refused_rather_than_drawn_as_a_box(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "shape", "shape": "octagon"},
           follow_redirects=True)
    assert not _items(app, "shape")


def test_a_bad_colour_falls_back_instead_of_reaching_the_page(app, board):
    # The colour goes straight into an SVG attribute, so anything that is not a hex colour stops here.
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "shape", "shape": "rect",
           "colour": 'red" onload="alert(1)'}, follow_redirects=True)
    assert json.loads(_items(app, "shape")[0]["content"])["c"] == "#7c5cd6"


def test_an_empty_table_or_list_is_not_stored(app, board):
    c, bid = board
    for kind in ("table", "todo", "heading"):
        c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": kind, "content": "   \n  "},
               follow_redirects=True)
    assert not _items(app, "table") and not _items(app, "todo") and not _items(app, "heading")


def test_the_new_kinds_can_be_edited_on_the_canvas(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "table", "content": "A | B"},
           follow_redirects=True)
    iid = _items(app, "table")[0]["id"]
    r = c.post(f"/moodboards/item/{iid}/edit", json={"content": "A | B\nC | D", "caption": "Options"})
    assert r.get_json().get("ok")
    row = _items(app, "table")[0]
    assert json.loads(row["content"])["rows"] == [["A", "B"], ["C", "D"]]
    assert row["caption"] == "Options"


def test_another_workspace_cannot_tick_your_list(app, board):
    c, bid = board
    c.post(f"/moodboards/{bid}/add", data={"csrf_token": "x", "kind": "todo", "content": "mine"},
           follow_redirects=True)
    iid = _items(app, "todo")[0]["id"]
    other = signup(app, "nosy@x.com")
    assert other.post(f"/moodboards/{iid}/todo", json={"i": 0}).status_code == 404
    assert json.loads(_items(app, "todo")[0]["content"])["items"][0]["d"] is False


def test_the_toolbar_offers_them(app, board):
    c, bid = board
    body = c.get(f"/moodboards/{bid}").get_data(as_text=True)
    # "Shape or arrow" became plain "Shape" when arrows that stay joined to two pieces became
    # their own tool: a drawn shape and a connector are different things with no controls in common.
    for label in ("Shape", "Connect two", "Table", "Checklist", "Heading"):
        assert label in body, label
