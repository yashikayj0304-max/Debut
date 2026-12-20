"""Excel in and out of a mood board.

The gap this closes: a board could hold a table, but only one you typed or pasted. The data a small
business has is in a file, and a wall you cannot get a workbook into or out of is a picture of
someone else's spreadsheet.
"""
import datetime as dt
import io
import json

import pytest
from openpyxl import Workbook, load_workbook

import sheetio
from conftest import dbq, dbx, signup, wid_of


def _board(app, email):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _xlsx(sheets):
    """sheets: {name: [[cell, ...], ...]} -> the bytes of a real workbook."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _tables(app, bid):
    return dbq(app, "SELECT * FROM board_items WHERE board_id=? AND kind='table' ORDER BY id", (bid,))


def _grid(it):
    return json.loads(it["content"])["rows"]


# --------------------------------------------------------------------------- reading a file

def test_a_whole_number_does_not_arrive_with_a_decimal_point():
    """Excel stores a quantity of 12 as the float 12.0. A price list where every number ends in
    '.0' is the first thing anyone would notice, and would look like the import had broken."""
    grids, err = sheetio.read_grids(_xlsx({"S": [["Item", "Qty"], ["Kulhad box", 12.0]]}), "p.xlsx")
    assert not err
    assert grids[0]["rows"] == [["Item", "Qty"], ["Kulhad box", "12"]]


def test_a_date_cell_does_not_arrive_with_a_midnight_timestamp():
    grids, _ = sheetio.read_grids(_xlsx({"S": [["When"], [dt.datetime(2026, 11, 20)]]}), "d.xlsx")
    assert grids[0]["rows"] == [["When"], ["2026-11-20"]]


def test_the_thousand_empty_rows_under_the_data_are_dropped():
    rows = [["A"], ["1"]] + [[None] for _ in range(50)]
    grids, _ = sheetio.read_grids(_xlsx({"S": rows}), "e.xlsx")
    assert grids[0]["rows"] == [["A"], ["1"]]


def test_every_sheet_in_the_workbook_comes_through():
    grids, _ = sheetio.read_grids(_xlsx({"Prices": [["A"], ["1"]], "Stock": [["B"], ["2"]]}), "w.xlsx")
    assert [g["name"] for g in grids] == ["Prices", "Stock"]


def test_a_hidden_sheet_is_left_alone():
    """A hidden tab is nearly always a lookup table feeding formulas, not something to pin up."""
    wb = Workbook()
    wb.remove(wb.active)
    wb.create_sheet("Shown").append(["A"])
    hid = wb.create_sheet("Lookup")
    hid.append(["x"])
    hid.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    grids, _ = sheetio.read_grids(buf.getvalue(), "h.xlsx")
    assert [g["name"] for g in grids] == ["Shown"]


@pytest.mark.parametrize("text,sep", [("A;B\n1;2", ";"), ("A\tB\n1\t2", "tab"), ("A,B\n1,2", ",")])
def test_a_csv_is_read_whatever_separator_the_machine_used(text, sep):
    """A sheet saved out of Excel on an Indian Windows machine is as likely to be semicolon
    separated as comma separated. Guessing wrong gives one fat column of text."""
    grids, err = sheetio.read_grids(text.encode(), "x.csv")
    assert not err and grids[0]["rows"] == [["A", "B"], ["1", "2"]]


def test_an_old_xls_says_what_to_do_about_it():
    _, err = sheetio.read_grids(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1padding", "old.xls")
    assert "Save as" in err and ".xlsx" in err


def test_a_file_of_empty_cells_is_not_silently_accepted():
    grids, err = sheetio.read_grids(b",,\n,,\n", "blank.csv")
    assert not grids and "no filled-in cells" in err


def test_a_tab_inside_one_cell_cannot_split_that_cell():
    """The grid is written out as tab-separated text in places. A wrapped address with a tab in it
    would otherwise read as the end of the cell."""
    grids, _ = sheetio.read_grids(_xlsx({"S": [["Where"], ["Hauz Khas\tNew Delhi"]]}), "t.xlsx")
    assert grids[0]["rows"] == [["Where"], ["Hauz Khas New Delhi"]]


def test_more_rows_than_a_table_holds_are_reported_not_hidden():
    rows = [["A"]] + [[str(i)] for i in range(sheetio.MAX_ROWS + 20)]
    grids, _ = sheetio.read_grids(_xlsx({"S": rows}), "big.xlsx")
    assert len(grids[0]["rows"]) == sheetio.MAX_ROWS
    assert grids[0]["over_rows"] > 0


# --------------------------------------------------------------------------- onto the board

def test_an_uploaded_workbook_becomes_one_table_per_sheet(app):
    c, wid, bid = _board(app, "xl1@x.com")
    data = _xlsx({"Prices": [["Item", "Price"], ["Kulhad box", 649]], "Stock": [["SKU", "Left"], ["KB-2", 40]]})
    r = c.post(f"/moodboards/{bid}/add", data=dict(
        kind="upload", file=(io.BytesIO(data), "shop.xlsx")), content_type="multipart/form-data",
        follow_redirects=True)
    assert r.status_code == 200
    ts = _tables(app, bid)
    assert len(ts) == 2
    assert _grid(ts[0]) == [["Item", "Price"], ["Kulhad box", "649"]]
    assert [t["caption"] for t in ts] == ["Prices", "Stock"]


def test_a_generically_named_sheet_borrows_the_file_name(app):
    """"Sheet1" six weeks later tells you nothing about which file it came out of."""
    c, wid, bid = _board(app, "xl2@x.com")
    c.post(f"/moodboards/{bid}/add",
           data=dict(kind="upload", file=(io.BytesIO(_xlsx({"Sheet1": [["A"], ["1"]]})), "diwali orders.xlsx")),
           content_type="multipart/form-data")
    assert _tables(app, bid)[0]["caption"] == "diwali orders"


def test_a_picture_and_a_spreadsheet_can_be_dropped_together(app):
    """One handler for both, because that is how it gets used: a folder of shots and a price list,
    dragged onto the wall in one go."""
    c, wid, bid = _board(app, "xl3@x.com")
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    r = c.post(f"/moodboards/{bid}/add", data={
        "kind": "upload",
        "file": [(io.BytesIO(_xlsx({"P": [["A"], ["1"]]})), "p.xlsx"), (io.BytesIO(png), "shot.png")],
    }, content_type="multipart/form-data", follow_redirects=True)
    assert r.status_code == 200
    kinds = [x["kind"] for x in dbq(app, "SELECT kind FROM board_items WHERE board_id=?", (bid,))]
    assert "table" in kinds


def test_a_broken_file_names_itself_in_the_message(app):
    """'Upload failed' with four files chosen tells her nothing about which one to fix."""
    c, wid, bid = _board(app, "xl4@x.com")
    r = c.post(f"/moodboards/{bid}/add",
               data=dict(kind="upload", file=(io.BytesIO(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1x"), "old.xls")),
               content_type="multipart/form-data", follow_redirects=True)
    assert b"old.xls" in r.data
    assert not _tables(app, bid)


def test_an_imported_table_is_wide_enough_to_read(app):
    """A six-column sheet in a 240px card is unreadable. The item is sized to its contents."""
    c, wid, bid = _board(app, "xl5@x.com")
    wide = [[f"C{i}" for i in range(6)], [str(i) for i in range(6)]]
    c.post(f"/moodboards/{bid}/add", data=dict(kind="upload", file=(io.BytesIO(_xlsx({"W": wide})), "w.xlsx")),
           content_type="multipart/form-data")
    assert _tables(app, bid)[0]["w"] > 420


# --------------------------------------------------------------------------- back out again

def test_one_table_comes_back_as_a_workbook_excel_can_open(app):
    c, wid, bid = _board(app, "xl6@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="Item | Price\nKulhad | 649",
                                               caption="Prices"))
    iid = _tables(app, bid)[0]["id"]
    r = c.get(f"/moodboards/item/{iid}/table.xlsx")
    assert r.status_code == 200 and r.mimetype == sheetio.XLSX_MIME
    ws = load_workbook(io.BytesIO(r.data)).active
    assert [[c.value for c in row] for row in ws.iter_rows()] == [["Item", "Price"], ["Kulhad", "649"]]
    assert ws["A1"].font.bold and ws.freeze_panes == "A2"


def test_the_whole_board_comes_back_as_one_workbook(app):
    """Four tables on a board used to mean four separate downloads, and no record at all of the
    palette, the notes or the shot list."""
    c, wid, bid = _board(app, "xl7@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\n1 | 2", caption="First"))
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="C | D\n3 | 4", caption="Second"))
    c.post(f"/moodboards/{bid}/add", data=dict(kind="color", content="#ff8c1a", caption="Diya gold"))
    c.post(f"/moodboards/{bid}/add", data=dict(kind="note", content="Shoot before 9am"))
    r = c.get(f"/moodboards/{bid}/board.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ["First", "Second", "On the board"]
    flat = " ".join(str(c.value) for row in wb["On the board"].iter_rows() for c in row)
    assert "#ff8c1a" in flat and "Diya gold" in flat and "Shoot before 9am" in flat


def test_two_tables_with_the_same_name_do_not_collide(app):
    """Excel refuses two tabs with one name, and two tables on a board are quite often both
    called "Prices"."""
    c, wid, bid = _board(app, "xl8@x.com")
    for _ in range(2):
        c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\n1 | 2", caption="Prices"))
    wb = load_workbook(io.BytesIO(c.get(f"/moodboards/{bid}/board.xlsx").data))
    assert wb.sheetnames == ["Prices", "Prices (2)"]


def test_a_caption_excel_would_reject_is_cleaned_not_crashed(app):
    """Excel sheet names cannot hold \\ / * [ ] : or ?. A board table called "Prices / 2026" used to
    be a 500."""
    c, wid, bid = _board(app, "xl9@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\n1 | 2",
                                               caption="Prices / 2026 [draft]"))
    r = c.get(f"/moodboards/{bid}/board.xlsx")
    assert r.status_code == 200
    assert load_workbook(io.BytesIO(r.data)).sheetnames[0] == "Prices - 2026 -draft-"


def test_an_empty_board_says_so_rather_than_sending_a_blank_file(app):
    c, wid, bid = _board(app, "xl10@x.com")
    r = c.get(f"/moodboards/{bid}/board.xlsx", follow_redirects=True)
    assert b"nothing on this board" in r.data


def test_a_board_in_another_workspace_is_not_downloadable(app):
    c, wid, bid = _board(app, "xl11@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="A | B\n1 | 2"))
    iid = _tables(app, bid)[0]["id"]
    other = signup(app, "nosy@x.com")
    assert other.get(f"/moodboards/{bid}/board.xlsx").status_code == 404
    assert other.get(f"/moodboards/item/{iid}/table.xlsx").status_code == 404


def test_a_round_trip_through_excel_keeps_every_cell(app):
    """Download, re-upload, and the numbers are the ones she started with."""
    c, wid, bid = _board(app, "xl12@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="Item | Price\nKulhad box | 649",
                                               caption="Prices"))
    iid = _tables(app, bid)[0]["id"]
    out = c.get(f"/moodboards/item/{iid}/table.xlsx").data
    c.post(f"/moodboards/{bid}/add", data=dict(kind="upload", file=(io.BytesIO(out), "again.xlsx")),
           content_type="multipart/form-data")
    ts = _tables(app, bid)
    assert _grid(ts[-1]) == _grid(ts[0]) == [["Item", "Price"], ["Kulhad box", "649"]]


def test_a_file_that_is_neither_a_picture_nor_a_sheet_is_refused(app):
    """Anything that decodes as text would otherwise arrive as a one-cell table — an SVG, a stray
    note, half a script. A spreadsheet has to say it is one rather than be guessed at from bytes
    that happen to be readable."""
    c, wid, bid = _board(app, "xl13@x.com")
    for blob, fname in [(b"<svg onload=alert(1)>", "x.svg"), (b"not an image", "x.png"),
                        (b"#!/bin/sh\necho hi", "run.sh")]:
        c.post(f"/moodboards/{bid}/add", data=dict(kind="upload", file=(io.BytesIO(blob), fname)),
               content_type="multipart/form-data")
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 0


def test_a_csv_renamed_to_xlsx_says_what_to_do(app):
    _, err = sheetio.read_grids(b"A,B\n1,2\n", "pretend.xlsx")
    assert "Save as" in err


# --------------------------------------------------------------------------- the shared board

def test_a_shared_board_shows_a_real_table_not_raw_json(app):
    """The read-only page knew how to draw a picture, a colour and a note; everything else fell
    through to its "anything else is a link" branch. A client opening a shared board saw her
    imported spreadsheet as a broken link with the JSON as its text."""
    c, wid, bid = _board(app, "pub1@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="table", content="Item | Price\nKulhad | 649",
                                               caption="Prices"))
    c.post(f"/moodboards/{bid}/share", data=dict(do="on"))
    tok = dbq(app, "SELECT share_token FROM boards WHERE id=?", (bid,), one=True)["share_token"]
    r = app.test_client().get(f"/b/{tok}")
    assert r.status_code == 200
    body = r.data.decode()
    assert '{"rows"' not in body.split("citem-body")[1][:400]   # not shown as a link's text
    assert 'data-kind="table"' in body


def test_a_swatch_on_either_board_carries_its_own_colour(app):
    """With the `background` shorthand some values - #ff8c1a and #fff1d6 among them - painted as
    the card's own dark colour, so a palette came out with holes in it."""
    c, wid, bid = _board(app, "pub2@x.com")
    c.post(f"/moodboards/{bid}/add", data=dict(kind="color", content="#ff8c1a", caption="Diya gold"))
    c.post(f"/moodboards/{bid}/share", data=dict(do="on"))
    tok = dbq(app, "SELECT share_token FROM boards WHERE id=?", (bid,), one=True)["share_token"]
    for body in (c.get(f"/moodboards/{bid}").data.decode(),
                 app.test_client().get(f"/b/{tok}").data.decode()):
        assert "background-color:#ff8c1a" in body
        assert "background:#ff8c1a" not in body


def test_only_one_thing_decides_a_swatch_label_colour(app):
    """Two functions used to do this job and the older, wrong one won by writing inline styles."""
    c, wid, bid = _board(app, "pub3@x.com")
    body = c.get(f"/moodboards/{bid}").data.decode()
    assert "fixSwatchText" not in body
    assert "paintSwatches" in body
