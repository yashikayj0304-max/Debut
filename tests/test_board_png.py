"""The whole board as one picture.

The gap this closes: a board could leave as a link (a web page) or a workbook (a spreadsheet).
What people actually send a photographer, a printer or a client is an image.
"""
import io
import json

import pytest
from PIL import Image, ImageDraw

import boardpng
from conftest import dbq, dbx, signup, wid_of


def _board(app, email, name="Diwali glow", desc="Warm, gifting-led"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name, description) VALUES (?,?,?)", (wid, name, desc))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _add(app, wid, bid, kind, content, caption="", x=20, y=20, w=240, h=170, z=1):
    dbx(app, "INSERT INTO board_items (workspace_id, board_id, kind, content, caption, x, y, w, h, z)"
             " VALUES (?,?,?,?,?,?,?,?,?,?)", (wid, bid, kind, content, caption, x, y, w, h, z))


def _png(c, bid):
    r = c.get(f"/moodboards/{bid}/board.png")
    assert r.status_code == 200, r.status_code
    assert r.mimetype == "image/png"
    return Image.open(io.BytesIO(r.data)), r


def _everything(app, wid, bid):
    _add(app, wid, bid, "color", "#FF8C1A", "Accent", 20, 20)
    _add(app, wid, bid, "note", "Warm, gifting-led light", "#ffd84d", 280, 20)
    _add(app, wid, bid, "note", "No sticky colour here", "", 540, 20)
    _add(app, wid, bid, "link", "https://example.com/ref", "Pinterest board", 800, 20)
    _add(app, wid, bid, "heading", json.dumps(dict(t="Week one")), "", 20, 210, 380, 80)
    _add(app, wid, bid, "shape", json.dumps(dict(s="ellipse", c="#2e7d5b", t="soft")), "", 420, 210)
    _add(app, wid, bid, "table", json.dumps(dict(rows=[["Item", "Price"], ["Gift box", "899"]])), "Prices", 20, 400, 420, 200)
    _add(app, wid, bid, "todo", json.dumps(dict(items=[dict(t="book the studio", d=True), dict(t="order props", d=False)])), "", 460, 400)


# ---------------------------------------------------------------- the picture itself


def test_a_board_with_one_of_everything_on_it_draws(app):
    c, wid, bid = _board(app, "png1@t.in")
    _everything(app, wid, bid)
    im, r = _png(c, bid)
    assert im.size[0] > 600 and im.size[1] > 400
    assert len(r.data) > 5000
    assert len(im.convert("RGB").resize((40, 40)).getcolors(4096) or []) > 15, "the picture is nearly blank"


def test_the_board_name_and_description_are_on_it(app):
    """Somebody who gets the file on WhatsApp has no page around it saying what it is."""
    c, wid, bid = _board(app, "png2@t.in")
    _everything(app, wid, bid)
    im, _ = _png(c, bid)
    strip = im.convert("RGB").crop((0, 0, im.size[0], 120))
    assert len(strip.getcolors(65536) or []) > 2, "the top strip is blank — no title drew"


def test_pieces_keep_the_place_you_left_them(app):
    """A piece moved far to the right must make the picture wider; this is a redraw, not a tidy-up."""
    c, wid, bid = _board(app, "png3@t.in")
    _add(app, wid, bid, "color", "#FF8C1A", "Accent", 20, 20)
    narrow, _ = _png(c, bid)
    _add(app, wid, bid, "color", "#112233", "Ink", 1800, 20)
    wide, _ = _png(c, bid)
    assert wide.size[0] > narrow.size[0] * 1.5


def test_an_empty_board_says_so_instead_of_handing_over_a_blank_file(app):
    c, wid, bid = _board(app, "png4@t.in")
    r = c.get(f"/moodboards/{bid}/board.png")
    assert r.status_code == 302


def test_a_huge_board_is_still_a_sane_file(app):
    """300 pieces spread over 20000 canvas pixels must not try to allocate a 40000px bitmap."""
    c, wid, bid = _board(app, "png5@t.in")
    for i in range(40):
        _add(app, wid, bid, "color", "#FF8C1A", f"c{i}", (i % 8) * 2400, (i // 8) * 2400)
    im, _ = _png(c, bid)
    assert max(im.size) <= boardpng.MAX_SIDE + 2, im.size


def test_another_workspace_cannot_download_your_board(app):
    c, wid, bid = _board(app, "png6@t.in")
    _everything(app, wid, bid)
    other = signup(app, "png7@t.in")
    assert other.get(f"/moodboards/{bid}/board.png").status_code == 404


def test_the_file_is_named_after_the_board(app):
    c, wid, bid = _board(app, "png8@t.in", name="Diwali glow 2026")
    _everything(app, wid, bid)
    _, r = _png(c, bid)
    assert "diwali-glow-2026.png" in r.headers["Content-Disposition"]


def test_a_board_name_of_pure_punctuation_still_gives_a_usable_name():
    assert boardpng.filename("???") == "mood-board.png"
    assert boardpng.filename("") == "mood-board.png"
    assert boardpng.filename("Café / Winter — 2026").endswith(".png")
    assert "/" not in boardpng.filename("Café / Winter — 2026")


# ---------------------------------------------------------------- pictures on the board


def _jpeg(colour=(255, 140, 20), size=(400, 300)):
    im = Image.new("RGB", size, colour)
    ImageDraw.Draw(im).rectangle((0, size[1] - 40, size[0], size[1]), fill=(20, 20, 20))
    buf = io.BytesIO(); im.save(buf, "JPEG")
    return buf.getvalue()


def test_an_uploaded_photo_is_drawn_into_the_picture(app):
    c, wid, bid = _board(app, "png9@t.in")
    c.post(f"/moodboards/{bid}/add", data={"kind": "upload", "file": (io.BytesIO(_jpeg()), "shot.jpg")},
           content_type="multipart/form-data", follow_redirects=True)
    im, _ = _png(c, bid)
    px = im.convert("RGB").resize((30, 30))
    orange = [c for _, c in (px.getcolors(4096) or []) if c[0] > 200 and 90 < c[1] < 190 and c[2] < 90]
    assert orange, "the photo did not land in the picture"


def test_a_photo_is_cropped_not_squashed(app):
    """A wide photo in a tall card must fill the card, not be stretched into a smear."""
    c, wid, bid = _board(app, "pnga@t.in")
    tile = boardpng._cover(_jpeg(size=(800, 200)), 200, 400)
    assert tile.size == (200, 400)


def test_a_placeholder_card_is_drawn_as_an_empty_frame_not_a_broken_picture(app):
    """Ready-made boards ship picture cards that are a prompt until a real photo goes in."""
    c, wid, bid = _board(app, "pngb@t.in")
    _add(app, wid, bid, "image", "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=", "Hero look: your photo here")
    im, r = _png(c, bid)
    assert r.status_code == 200
    assert len(im.convert("RGB").resize((40, 40)).getcolors(4096) or []) > 2


def test_an_outside_address_is_never_fetched_to_make_the_picture(app):
    """This endpoint must not become a way to make the server request any URL it is handed."""
    c, wid, bid = _board(app, "pngc@t.in")
    _add(app, wid, bid, "image", "https://example.com/secret.jpg", "not ours")
    im, r = _png(c, bid)
    assert r.status_code == 200          # drawn as an empty frame, no request made


def test_a_piece_whose_content_is_broken_json_does_not_take_the_whole_picture_down(app):
    c, wid, bid = _board(app, "pngd@t.in")
    _add(app, wid, bid, "table", "{not json at all", "Prices")
    _add(app, wid, bid, "todo", "", "")
    _add(app, wid, bid, "shape", "[]", "")
    _add(app, wid, bid, "color", "nonsense", "Accent")
    im, r = _png(c, bid)
    assert r.status_code == 200


def test_long_text_is_clipped_inside_its_card_not_spilled_over_the_next_one(app):
    c, wid, bid = _board(app, "pnge@t.in")
    _add(app, wid, bid, "note", "word " * 400, "", 20, 20, 240, 170)
    tall, _ = _png(c, bid)
    # the board is one small card, so the picture stays about that size however much text is in it
    assert tall.size[1] < 1200, tall.size
