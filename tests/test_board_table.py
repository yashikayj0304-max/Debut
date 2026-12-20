"""A table on the board that behaves like one.

Pasting out of a spreadsheet, changing one cell, growing and shrinking, and getting the thing back
out again. The failure this guards against is a table that can only be replaced, never edited.
"""
import json

from conftest import dbq, dbx, signup, wid_of


def _board(app, email="tab@x.com"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _grid(app, iid):
    return json.loads(dbq(app, "SELECT content FROM board_items WHERE id=?", (iid,), one=True)["content"])["rows"]


def _last_item(app):
    return dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"]


def test_a_selection_pasted_out_of_excel_arrives_as_columns(app):
    c, wid, bid = _board(app)
    # Excel, Sheets and Numbers all put tab-separated text on the clipboard.
    c.post(f"/moodboards/{bid}/add",
           data=dict(kind="table", content="Idea\tChannel\tWhen\nKulhad box\tInstagram\tSunday"))
    assert _grid(app, _last_item(app)) == [["Idea", "Channel", "When"], ["Kulhad box", "Instagram", "Sunday"]]


def test_typing_it_by_hand_with_pipes_still_works(app):
    c, wid, bid = _board(app, "tab2@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\nC | D"))
    assert _grid(app, _last_item(app)) == [["A", "B"], ["C", "D"]]


def test_one_cell_can_be_changed_where_it_sits(app):
    c, wid, bid = _board(app, "tab3@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\nC | D"))
    iid = _last_item(app)
    assert c.post(f"/moodboards/item/{iid}/cell", json=dict(r=1, c=1, v="Monday")).get_json()["ok"]
    assert _grid(app, iid) == [["A", "B"], ["C", "Monday"]]


def test_a_cell_outside_the_table_is_refused(app):
    c, wid, bid = _board(app, "tab4@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B"))
    iid = _last_item(app)
    assert c.post(f"/moodboards/item/{iid}/cell", json=dict(r=9, c=0, v="x")).status_code == 400


def test_rows_and_columns_grow_and_shrink(app):
    c, wid, bid = _board(app, "tab5@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\nC | D"))
    iid = _last_item(app)
    c.post(f"/moodboards/item/{iid}/grid", data=dict(op="row+"))
    assert len(_grid(app, iid)) == 3
    c.post(f"/moodboards/item/{iid}/grid", data=dict(op="col+"))
    assert all(len(r) == 3 for r in _grid(app, iid))
    c.post(f"/moodboards/item/{iid}/grid", data=dict(op="row-"))
    c.post(f"/moodboards/item/{iid}/grid", data=dict(op="col-"))
    assert _grid(app, iid) == [["A", "B"], ["C", "D"]]


def test_the_last_row_and_column_cannot_be_removed(app):
    c, wid, bid = _board(app, "tab6@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A"))
    iid = _last_item(app)
    assert c.post(f"/moodboards/item/{iid}/grid", data=dict(op="row-")).status_code == 400
    assert c.post(f"/moodboards/item/{iid}/grid", data=dict(op="col-")).status_code == 400
    assert _grid(app, iid) == [["A"]]


def test_it_comes_back_out_as_a_file_a_spreadsheet_opens(app):
    c, wid, bid = _board(app, "tab7@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="Idea\tWhen", caption="Plan"))
    r = c.get(f"/moodboards/item/{_last_item(app)}/table.csv")
    assert r.status_code == 200
    assert "Plan.csv" in r.headers["Content-Disposition"]
    assert r.get_data(as_text=True).lstrip("﻿").startswith("Idea,When")


def test_a_viewer_cannot_type_in_it(app):
    c, wid, bid = _board(app, "tab8@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B"))
    iid = _last_item(app)
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=?", (wid,))
    assert c.post(f"/moodboards/item/{iid}/cell", json=dict(r=0, c=0, v="x")).status_code in (403, 302)
