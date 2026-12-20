"""The canvas: selecting several pieces, moving them together, copying, deleting and undoing.

What these guard against is the quiet kind of failure. A bulk write that reaches a piece on another
board. A delete that cannot be taken back because the picture behind it has already gone. A copy
that comes back as markup the page does not know how to draw.
"""
import base64
import re
import json

from conftest import dbq, dbx, signup, wid_of


def _board(app, email="cv@x.com", name="Wall"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, name))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _piece(app, wid, bid, kind="note", content="Shoot the kulhads", caption="", x=0, y=0, w=240, h=180, z=1):
    dbx(app, "INSERT INTO board_items (workspace_id, board_id, kind, content, caption, x, y, w, h, z) "
             "VALUES (?,?,?,?,?,?,?,?,?,?)", (wid, bid, kind, content, caption, x, y, w, h, z))
    return dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"]


def _at(app, iid):
    r = dbq(app, "SELECT x, y, w, h, z FROM board_items WHERE id=?", (iid,), one=True)
    return (r["x"], r["y"], r["w"], r["h"], r["z"])


def test_several_pieces_move_in_one_request(app):
    c, wid, bid = _board(app)
    a = _piece(app, wid, bid, x=0, y=0)
    b = _piece(app, wid, bid, x=50, y=50)
    r = c.post(f"/moodboards/{bid}/place-many", json={"items": [
        dict(id=a, x=100, y=120, w=240, h=180, z=4),
        dict(id=b, x=400, y=120, w=240, h=180, z=5)]})
    assert r.status_code == 200 and r.get_json()["saved"] == 2
    assert _at(app, a) == (100, 120, 240, 180, 4)
    assert _at(app, b) == (400, 120, 240, 180, 5)


def test_a_bulk_move_cannot_reach_a_piece_on_another_board(app):
    """The ids come from the browser, so the board in the URL is the only thing that decides."""
    c, wid, bid = _board(app)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Other"))
    other = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    mine = _piece(app, wid, bid, x=0, y=0)
    theirs = _piece(app, wid, other, x=0, y=0)
    r = c.post(f"/moodboards/{bid}/place-many", json={"items": [
        dict(id=mine, x=90, y=90, w=240, h=180, z=2),
        dict(id=theirs, x=90, y=90, w=240, h=180, z=2)]})
    assert r.get_json()["saved"] == 1
    assert _at(app, mine)[:2] == (90, 90)
    assert _at(app, theirs)[:2] == (0, 0)


def test_a_bulk_move_cannot_reach_another_workspace(app):
    c, wid, bid = _board(app, "one@x.com")
    signup(app, "two@x.com")
    w2 = wid_of(app, "two@x.com")
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (w2, "Theirs"))
    b2 = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    theirs = _piece(app, w2, b2, x=7, y=7)
    r = c.post(f"/moodboards/{bid}/place-many", json={"items": [dict(id=theirs, x=90, y=90, w=240, h=180, z=2)]})
    assert r.get_json()["saved"] == 0
    assert _at(app, theirs)[:2] == (7, 7)


def test_a_bulk_move_clamps_the_same_way_one_drag_does(app):
    c, wid, bid = _board(app)
    a = _piece(app, wid, bid)
    c.post(f"/moodboards/{bid}/place-many", json={"items": [dict(id=a, x=-500, y=99999, w=4, h=4, z=-3)]})
    x, y, w, h, z = _at(app, a)
    assert x == 0 and y == 20000 and w == 80 and h == 60 and z == 0


def test_one_bad_row_does_not_lose_the_rest(app):
    c, wid, bid = _board(app)
    a, b = _piece(app, wid, bid), _piece(app, wid, bid)
    r = c.post(f"/moodboards/{bid}/place-many", json={"items": [
        dict(id=a, x="over there", y=1, w=240, h=180, z=1),
        dict(id=b, x=30, y=40, w=240, h=180, z=1)]})
    assert r.get_json()["saved"] == 1
    assert _at(app, b)[:2] == (30, 40)


def test_copying_pieces_hands_back_markup_the_page_can_draw(app):
    c, wid, bid = _board(app)
    a = _piece(app, wid, bid, "note", "Diya close-ups", x=10, y=10)
    r = c.post(f"/moodboards/{bid}/clone", json={"ids": [a]})
    j = r.get_json()
    assert j["ok"] and len(j["items"]) == 1
    html = j["items"][0]["html"]
    assert 'class="citem"' in html and 'data-kind="note"' in html and "Diya close-ups" in html
    assert 'class="citem-resize"' in html                      # the handles a person needs
    new = j["items"][0]["id"]
    assert new != a and _at(app, new)[:2] == (34, 34)          # offset, so the copy is visible
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 2


def test_copying_stops_at_the_board_limit(app):
    c, wid, bid = _board(app)
    ids = [_piece(app, wid, bid) for _ in range(3)]
    dbx(app, "INSERT INTO board_items (workspace_id, board_id, kind, content, caption, x, y, w, h, z) "
             "SELECT ?,?, 'note', 'filler', '', 0,0,240,180,1 FROM board_items LIMIT 1", (wid, bid))
    for _ in range(296):
        _piece(app, wid, bid, content="filler")
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 300
    r = c.post(f"/moodboards/{bid}/clone", json={"ids": ids})
    assert r.status_code == 400 and "full" in r.get_json()["error"]


def test_a_delete_hands_back_enough_to_undo_it(app):
    c, wid, bid = _board(app)
    a = _piece(app, wid, bid, "note", "Rangoli from above", x=20, y=30)
    b = _piece(app, wid, bid, "color", "#ff8c1a", caption="Accent", x=60, y=30)
    r = c.post(f"/moodboards/{bid}/remove", json={"ids": [a, b]})
    gone = r.get_json()["removed"]
    assert len(gone) == 2
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 0

    back = c.post(f"/moodboards/{bid}/restore", json={"items": gone}).get_json()
    assert back["ok"] and len(back["items"]) == 2
    rows = dbq(app, "SELECT kind, content, caption, x, y FROM board_items WHERE board_id=? ORDER BY id", (bid,))
    assert [(r["kind"], r["content"], r["caption"], r["x"], r["y"]) for r in rows] == [
        ("note", "Rangoli from above", "", 20, 30), ("color", "#ff8c1a", "Accent", 60, 30)]
    assert "Rangoli from above" in back["items"][0]["html"]


def test_deleting_an_arrows_piece_takes_the_arrow_with_it(app):
    c, wid, bid = _board(app)
    a, b = _piece(app, wid, bid), _piece(app, wid, bid)
    dbx(app, "INSERT INTO board_conns (workspace_id, board_id, a_id, b_id, style, label) VALUES (?,?,?,?,?,?)",
        (wid, bid, a, b, "arrow", ""))
    c.post(f"/moodboards/{bid}/remove", json={"ids": [a]})
    assert dbq(app, "SELECT COUNT(*) c FROM board_conns WHERE board_id=?", (bid,), one=True)["c"] == 0


def test_a_delete_leaves_the_picture_alone_until_the_undo_offer_runs_out(app):
    """Restoring a piece whose file had already been deleted would put an empty frame on the board."""
    import services as S
    c, wid, bid = _board(app)
    with app.app_context():
        path = S.store_file(wid, "png", base64.b64decode(
            b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="))
    a = _piece(app, wid, bid, "image", path)
    gone = c.post(f"/moodboards/{bid}/remove", json={"ids": [a]}).get_json()["removed"]
    assert c.get(path).status_code == 200, "the file went before the undo could use it"

    c.post(f"/moodboards/{bid}/restore", json={"items": gone})
    assert c.get(path).status_code == 200

    # ...and once the offer is over, the picture behind a piece nothing points at any more can go.
    again = c.post(f"/moodboards/{bid}/remove", json={"ids": [
        dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"]]}).get_json()
    c.post(f"/moodboards/{bid}/forget", json={"paths": [r["content"] for r in again["removed"]]})
    assert c.get(path).status_code == 404


def test_forget_will_not_take_a_file_another_piece_is_still_using(app):
    """A duplicated board shares its files, so the count has to be checked, not assumed."""
    import services as S
    c, wid, bid = _board(app)
    with app.app_context():
        path = S.store_file(wid, "png", base64.b64decode(
            b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="))
    a = _piece(app, wid, bid, "image", path)
    _piece(app, wid, bid, "image", path)               # a second piece on the same picture
    c.post(f"/moodboards/{bid}/remove", json={"ids": [a]})
    c.post(f"/moodboards/{bid}/forget", json={"paths": [path]})
    assert c.get(path).status_code == 200


def test_forget_only_takes_paths_that_look_like_stored_files(app):
    c, wid, bid = _board(app)
    r = c.post(f"/moodboards/{bid}/forget", json={"paths": ["/etc/passwd", "../../secrets", 7, None]})
    assert r.status_code == 200 and r.get_json()["ok"]


def test_a_sticky_colour_is_a_colour_and_only_on_a_note(app):
    c, wid, bid = _board(app)
    note = _piece(app, wid, bid, "note", "Family at the table")
    swatch = _piece(app, wid, bid, "color", "#1b1033")
    assert c.post(f"/moodboards/item/{note}/tint", json={"colour": "#FFD84D"}).status_code == 200
    assert dbq(app, "SELECT caption FROM board_items WHERE id=?", (note,), one=True)["caption"] == "#ffd84d"
    assert c.post(f"/moodboards/item/{note}/tint", json={"colour": "yellow-ish"}).status_code == 400
    # A valid hex that is not one of the six is refused too: a sticky is drawn with dark ink on it,
    # and #101010 would make the writing on the note invisible with nothing to say why.
    assert c.post(f"/moodboards/item/{note}/tint", json={"colour": "#101010"}).status_code == 400
    assert c.post(f"/moodboards/item/{swatch}/tint", json={"colour": "#ffd84d"}).status_code == 400
    # ...and clearing it is allowed, so a sticky can go back to being a plain note.
    assert c.post(f"/moodboards/item/{note}/tint", json={"colour": ""}).status_code == 200
    assert dbq(app, "SELECT caption FROM board_items WHERE id=?", (note,), one=True)["caption"] == ""


def test_a_note_whose_caption_is_a_colour_is_drawn_as_a_sticky(app):
    c, wid, bid = _board(app)
    _piece(app, wid, bid, "note", "Warm, a little funny", caption="#ffd84d")
    _piece(app, wid, bid, "note", "Plain one", caption="Not a colour")
    # Seven characters, starts with a hash, and is not a colour. A length-and-first-character test
    # would paint this note whatever the browser made of "#diwali".
    _piece(app, wid, bid, "note", "Diwali push", caption="#diwali")
    page = c.get(f"/moodboards/{bid}").data.decode()
    assert 'citem-note sticky" style="--sticky:#ffd84d"' in page
    assert page.count("citem-note sticky") == 1
    assert "--sticky:#diwali" not in page


def test_the_canvas_script_is_on_the_page_after_the_one_that_sets_up_its_globals(app):
    """board.js reads mbDrawConns and mbStartEdit, which the inline script hands over. Load it
    first and both are undefined, which is silent: dragging simply stops working."""
    c, wid, bid = _board(app)
    _piece(app, wid, bid)
    page = c.get(f"/moodboards/{bid}").data.decode()
    assert "window.mbDrawConns" in page and "window.mbStartEdit" in page
    tag = re.search(r'<script src="[^"]*board\.js[^"]*"></script>', page)
    assert tag and page.index("window.mbDrawConns") < tag.start()


def test_a_shared_board_shows_the_pictures_a_ready_made_template_came_with(app):
    """Every ready-made board's placeholder pictures are data: URIs, and this route used to answer
    with a redirect to one. A browser refuses to follow a redirect from <img> to data:, so a board
    started from a template and then shared — the whole point of the templates — was a row of
    broken frames."""
    c, wid, bid = _board(app)
    png = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z"
           "8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    iid = _piece(app, wid, bid, "image", png)
    c.post(f"/moodboards/{bid}/share")
    token = dbq(app, "SELECT share_token FROM boards WHERE id=?", (bid,), one=True)["share_token"]
    r = c.get(f"/b/{token}/img/{iid}")
    assert r.status_code == 200, "a redirect here is a broken picture in every browser"
    assert r.mimetype == "image/png" and r.data[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_shared_board_will_not_serve_a_data_uri_that_is_not_a_picture(app):
    c, wid, bid = _board(app)
    iid = _piece(app, wid, bid, "image", "data:text/html;base64," + base64.b64encode(b"<script>x()</script>").decode())
    c.post(f"/moodboards/{bid}/share")
    token = dbq(app, "SELECT share_token FROM boards WHERE id=?", (bid,), one=True)["share_token"]
    assert c.get(f"/b/{token}/img/{iid}").status_code == 404


def test_both_boards_draw_a_piece_from_the_same_macro(app):
    """The editable board and the shared board had their own copy of the markup for a piece, and so
    did the clone endpoint. Three copies of one definition is three chances to draw it differently."""
    c, wid, bid = _board(app)
    _piece(app, wid, bid, "note", "One wall, two views")
    c.post(f"/moodboards/{bid}/share")
    token = dbq(app, "SELECT share_token FROM boards WHERE id=?", (bid,), one=True)["share_token"]
    mine = c.get(f"/moodboards/{bid}").data.decode()
    theirs = app.test_client().get(f"/b/{token}").data.decode()
    for page in (mine, theirs):
        assert 'class="citem"' in page and 'data-kind="note"' in page and "One wall, two views" in page
    assert 'class="citem-resize"' in mine and 'class="citem-resize"' not in theirs
    assert "citem-del" in mine and "citem-del" not in theirs


def test_a_viewer_cannot_use_any_of_the_new_canvas_routes(app):
    c, wid, bid = _board(app, "owner@x.com")
    a = _piece(app, wid, bid)
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=?", (wid,))
    for url, body in ((f"/moodboards/{bid}/place-many", {"items": [dict(id=a, x=5, y=5, w=240, h=180, z=1)]}),
                      (f"/moodboards/{bid}/clone", {"ids": [a]}),
                      (f"/moodboards/{bid}/remove", {"ids": [a]}),
                      (f"/moodboards/{bid}/restore", {"items": [dict(kind="note", content="x", x=0, y=0, w=240, h=180, z=1)]}),
                      (f"/moodboards/item/{a}/tint", {"colour": "#ffd84d"})):
        assert c.post(url, json=body).status_code in (302, 403), url
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 1


# ---------------------------------------------------------------- the gallery of ready-made boards

def test_every_ready_made_board_previews_its_own_palette(app):
    """The card used to be a diagonal stripe of three of the five colours with a large emoji on it.
    It showed neither what the board holds nor what its palette is."""
    import boards_lib
    c = signup(app, "gal@x.com")
    page = c.get("/moodboards").data.decode()
    assert "mbl-sw" not in page, "the old swatch markup is still being drawn"
    assert page.count('class="mbl-mini"') == len(boards_lib.B)
    for key, _cat, _emoji, name, palette, *_rest in boards_lib.B[:6]:
        cs = palette.split()
        assert len(cs) == 5
        assert "--c0:%s;--c1:%s;--c2:%s;--c3:%s;--c4:%s" % tuple(cs) in page, name
    # all five chips, so the palette on a card is the palette
    assert page.count("mm-p0") == len(boards_lib.B) and page.count("mm-p4") == len(boards_lib.B)


def test_every_card_says_which_board_it_is_without_reading_the_name(app):
    """Sixty-seven cards drawn to the same diagram meant the only way to find the right board was
    to read sixty-seven names. The emoji and the mood line are what tell them apart."""
    import boards_lib
    c = signup(app, "gal2@x.com")
    page = c.get("/moodboards").data.decode()
    for key, _cat, emoji, name, _pal, mood, *_rest in boards_lib.B[:10]:
        assert emoji in page, f"{name} has no emoji on its card"
        assert mood[:40] in page, f"{name} has no mood line on its card"


def test_the_category_is_not_repeated_on_every_card(app):
    """It is already the row of filter chips above, and it said nothing the name did not."""
    import boards_lib
    c = signup(app, "gal3@x.com")
    page = c.get("/moodboards").data.decode()
    body = page[page.index('id="mbl-grid"'):page.index('id="mbl-none"')]
    # once per card as the filter attribute, never again as a line of text under the name
    assert body.count(">Festival<") == 0


def test_the_board_toolbar_is_a_row_not_a_list(app):
    """Eleven buttons across the top of a board filled four rows on a phone and pushed the wall
    itself below the fold. Five stay out; the rest fold away behind one button, on every screen."""
    c, wid, bid = _board(app, "tb@x.com")
    page = c.get(f"/moodboards/{bid}").data.decode()
    head, _, rest = page.partition('<div class="mb-secondary"')
    toolbar = head[head.index('class="mb-toolbar"'):]
    assert toolbar.count("<button") <= 6, "too many buttons left in the open row"
    for inline in ("Note", "Colour", "More tools"):
        assert inline in toolbar, inline
    for folded in ("Link", "Shape", "Table", "Checklist", "Heading", "Image URL"):
        assert folded in rest and folded not in toolbar, folded


def test_zoom_sits_on_the_board_and_still_works_the_same_way(app):
    c, wid, bid = _board(app, "zm@x.com")
    page = c.get(f"/moodboards/{bid}").data.decode()
    assert 'id="zoomLabel"' in page and 'type="number"' in page and "zoomTo(" in page
    # inside the stage that holds the canvas, not in a row of its own above it
    assert 'class="mb-stage"' in page
    assert page.index('class="mb-stage"') < page.index('class="mb-zoombar"')


def test_the_sticky_colours_on_the_board_are_the_ones_the_server_takes():
    """Two lists of six colours, one in Python and one in JavaScript. Left to drift, the board
    offers a swatch and the server answers "that isn't one of the sticky colours"."""
    import re, os, views
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "board.js"), encoding="utf-8").read()
    line = re.search(r"var tints = \[(.*?)\];", js, re.S).group(1)
    in_js = [c.lower() for c in re.findall(r'"(#[0-9a-fA-F]{6})"', line)]
    assert in_js == list(views.STICKY_TINTS)


def test_the_markup_a_copy_comes_back_with_is_the_markup_the_page_would_have_drawn(app):
    """The whole reason the macro exists. If these two ever differ, a copied piece looks or behaves
    slightly differently from every other piece until the page is reloaded — the kind of fault
    nobody reports because it fixes itself."""
    c, wid, bid = _board(app, "same@x.com")
    for kind, content, caption in (("note", "Hands exchanging gifts", ""),
                                   ("note", "Warm, a little funny", "#ffd84d"),
                                   ("color", "#ff8c1a", "Accent"),
                                   ("link", "https://example.in/lookbook", "Lookbook"),
                                   ("heading", "Shot list", "")):
        src = _piece(app, wid, bid, kind, content, caption=caption)
        j = c.post(f"/moodboards/{bid}/clone", json={"ids": [src]}).get_json()
        assert j["ok"], (kind, j)
        html = j["items"][0]["html"].strip()
        page = c.get(f"/moodboards/{bid}").data.decode()
        assert html in page, "the endpoint and the page disagree about what a %s looks like" % kind


# ---------------------------------------------------------------- a freelancer on a board

def test_a_creator_can_actually_use_the_board_they_are_allowed_to_open(app, mails):
    """A creator could open a mood board and add a card, and then almost nothing else worked:
    Ctrl+V did nothing, picking several cards and lining them up failed, undo could not bring a
    delete back, a table cell would not take a value, a sticky would not take a colour, and every
    ready-made board was refused. The canvas asks for all of these over fetch, so each one failed
    silently - no message, no clue, just a card that would not move."""
    from test_app import _join
    o = signup(app, "crb-own@x.com")
    wid = wid_of(app, "crb-own@x.com")
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    o.post(f"/moodboards/{bid}/add", data={"kind": "note", "content": "hello"}, follow_redirects=True)
    iid = dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"]
    cr = _join(app, o, mails, "crb@x.com", "creator", "Cy")

    assert cr.get(f"/moodboards/{bid}").status_code == 200
    # None of these may be a 403: a 400 for an empty request is the route's own answer, which means
    # the creator reached it.
    for what, r in [
        ("copy the ones I picked", cr.post(f"/moodboards/{bid}/clone", json={"ids": [iid]})),
        ("move several at once", cr.post(f"/moodboards/{bid}/place-many", json={"items": []})),
        ("delete several", cr.post(f"/moodboards/{bid}/remove", json={"ids": []})),
        ("undo a delete", cr.post(f"/moodboards/{bid}/restore", json={"items": []})),
        ("colour a sticky", cr.post(f"/moodboards/item/{iid}/tint", json={"colour": "#ffd84d"})),
        ("paste a picture", cr.post(f"/moodboards/{bid}/paste-image", data={})),
        ("start from a ready-made board", cr.post("/moodboards/template/diwali")),
        ("download it as Excel", cr.get(f"/moodboards/{bid}/board.xlsx")),
        ("save it as a picture", cr.get(f"/moodboards/{bid}/board.png")),
    ]:
        assert r.status_code != 403, f"a creator cannot {what}"


def test_a_creator_still_cannot_spend_the_workspaces_ai_credits_or_publish_a_board(app, mails):
    """Being able to use the canvas is not the same as being able to spend money or publish."""
    from test_app import _join
    o = signup(app, "crb2-own@x.com")
    wid = wid_of(app, "crb2-own@x.com")
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    cr = _join(app, o, mails, "crb2@x.com", "creator", "Cy")
    assert cr.post(f"/moodboards/{bid}/generate", data={"brief": "diwali"}).status_code == 403
    assert cr.post(f"/moodboards/{bid}/share", data={"do": "on"}).status_code == 403
    assert cr.post(f"/moodboards/{bid}/save-colours").status_code == 403


def test_a_viewer_still_cannot_change_a_board(app, mails):
    from test_app import _join
    o = signup(app, "vwb-own@x.com")
    wid = wid_of(app, "vwb-own@x.com")
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    o.post(f"/moodboards/{bid}/add", data={"kind": "note", "content": "hello"}, follow_redirects=True)
    iid = dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"]
    vw = _join(app, o, mails, "vwb@x.com", "viewer", "Vee")
    assert vw.post(f"/moodboards/{bid}/clone", json={"ids": [iid]}).status_code == 403
    assert vw.post(f"/moodboards/item/{iid}/colours", json={}).status_code == 403
    assert vw.post("/moodboards/template/diwali").status_code == 403
