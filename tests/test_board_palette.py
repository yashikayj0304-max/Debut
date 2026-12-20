"""Reading the colours out of a photo that is already on a board.

The gap this closes: a palette had to be typed in one hex code at a time, from an eyedropper in
some other app. The photo is already on the board; the colours are already in the photo.
"""
import io
import json

import pytest
from PIL import Image, ImageDraw

import services as S
from conftest import dbq, dbx, signup, wid_of


def _board(app, email):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _photo(bg=(228, 214, 190), subject=(255, 140, 20), base=(38, 26, 18), fmt="JPEG"):
    """A stand-in for somebody's own product shot: a backdrop, one strong subject, a dark base."""
    im = Image.new("RGB", (600, 400), bg)
    d = ImageDraw.Draw(im)
    d.ellipse((220, 120, 420, 310), fill=subject)
    d.rectangle((0, 340, 600, 400), fill=base)
    buf = io.BytesIO()
    im.save(buf, fmt)
    return buf.getvalue()


def _put(c, bid, data, name="shot.jpg"):
    r = c.post(f"/moodboards/{bid}/add", data={"kind": "upload", "file": (io.BytesIO(data), name)},
               content_type="multipart/form-data", follow_redirects=True)
    assert r.status_code == 200
    return r


def _image_id(app, bid):
    return dbq(app, "SELECT id FROM board_items WHERE board_id=? AND kind='image' ORDER BY id DESC LIMIT 1",
               (bid,), one=True)["id"]


def _swatches(app, bid):
    return dbq(app, "SELECT * FROM board_items WHERE board_id=? AND kind='color' ORDER BY id", (bid,))


# ---------------------------------------------------------------- the reader itself


def test_the_subject_colour_survives_a_big_plain_background():
    """The whole point. A photo shot on a beige table is mostly beige; the saffron is what the
    picture is about, and a palette that drops it is the wrong palette."""
    pal = S.photo_palette(_photo())
    hexes = [h for h, _ in pal]
    assert len(pal) >= 4, pal
    assert any(h.startswith("#F") and int(h[1:3], 16) > 200 and int(h[5:7], 16) < 90 for h in hexes), hexes


def test_no_two_colours_come_back_near_identical():
    """Five beiges is a true answer and a useless palette."""
    pal = S.photo_palette(_photo())
    rgb = [(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) for h, _ in pal]
    for i, a in enumerate(rgb):
        for b in rgb[i + 1:]:
            assert sum(abs(x - y) for x, y in zip(a, b)) >= 90, pal


def test_every_colour_is_a_real_hex_code_with_a_role():
    pal = S.photo_palette(_photo())
    assert [r for _, r in pal] == sorted(set(r for _, r in pal), key=[r for _, r in pal].index)
    for hx, role in pal:
        assert len(hx) == 7 and hx[0] == "#" and int(hx[1:], 16) >= 0
        assert role in S.PALETTE_ROLES or role == "Colour"


def test_a_flat_single_colour_picture_gives_one_colour_not_five_of_the_same():
    im = Image.new("RGB", (200, 200), (20, 120, 200))
    buf = io.BytesIO(); im.save(buf, "PNG")
    pal = S.photo_palette(buf.getvalue())
    assert len(pal) == 1, pal


def test_a_transparent_png_does_not_invent_black():
    """RGBA flattened onto black would make every logo come back with an ink it does not have."""
    im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((40, 40, 160, 160), fill=(255, 90, 40, 255))
    buf = io.BytesIO(); im.save(buf, "PNG")
    pal = S.photo_palette(buf.getvalue())
    darks = [h for h, _ in pal if int(h[1:3], 16) + int(h[3:5], 16) + int(h[5:7], 16) < 120]
    assert not darks, pal


def test_rubbish_bytes_give_an_empty_palette_rather_than_an_exception():
    assert S.photo_palette(b"this is not a picture at all") == []


def test_the_roles_land_the_way_the_ready_made_boards_label_theirs():
    pal = dict((r, h) for h, r in S.photo_palette(_photo()))
    assert "Ink" in pal and "Soft tint" in pal and "Accent" in pal
    lum = lambda h: .299 * int(h[1:3], 16) + .587 * int(h[3:5], 16) + .114 * int(h[5:7], 16)
    assert lum(pal["Ink"]) < lum(pal["Soft tint"])


# ---------------------------------------------------------------- the route


def test_colours_land_on_the_board_under_their_photo(app):
    c, wid, bid = _board(app, "pal1@t.in")
    _put(c, bid, _photo())
    iid = _image_id(app, bid)
    img = dbq(app, "SELECT * FROM board_items WHERE id=?", (iid,), one=True)
    r = c.post(f"/moodboards/item/{iid}/colours", json={})
    assert r.status_code == 200 and r.get_json()["ok"]
    sw = _swatches(app, bid)
    assert 4 <= len(sw) <= 5
    assert all(s["y"] > img["y"] for s in sw), "swatches should sit below the picture, not on it"
    assert all(s["content"].startswith("#") for s in sw)
    assert sorted(s["x"] for s in sw) == [s["x"] for s in sw], "they should read left to right"


def test_the_swatches_come_back_as_markup_the_canvas_can_mount(app):
    c, wid, bid = _board(app, "pal2@t.in")
    _put(c, bid, _photo())
    j = c.post(f"/moodboards/item/{_image_id(app, bid)}/colours", json={}).get_json()
    assert 4 <= len(j["items"]) <= 5
    for it in j["items"]:
        assert 'class="citem' in it["html"] and str(it["id"]) in it["html"]


def test_a_note_is_not_a_photo(app):
    c, wid, bid = _board(app, "pal3@t.in")
    c.post(f"/moodboards/{bid}/add", data={"kind": "note", "content": "warm, gifting-led"},
           follow_redirects=True)
    nid = dbq(app, "SELECT id FROM board_items WHERE board_id=? ORDER BY id DESC LIMIT 1", (bid,), one=True)["id"]
    assert c.post(f"/moodboards/item/{nid}/colours", json={}).status_code == 404


def test_another_workspace_cannot_read_your_photo(app):
    c, wid, bid = _board(app, "pal4@t.in")
    _put(c, bid, _photo())
    iid = _image_id(app, bid)
    other = signup(app, "pal5@t.in")
    assert other.post(f"/moodboards/item/{iid}/colours", json={}).status_code == 404


def test_a_full_board_says_so_instead_of_going_over_the_cap(app):
    c, wid, bid = _board(app, "pal6@t.in")
    _put(c, bid, _photo())
    iid = _image_id(app, bid)
    for i in range(299):
        dbx(app, "INSERT INTO board_items (workspace_id, board_id, kind, content) VALUES (?,?,?,?)",
            (wid, bid, "note", f"n{i}"))
    r = c.post(f"/moodboards/item/{iid}/colours", json={})
    assert r.status_code == 400 and "full" in r.get_json()["error"].lower()
    assert dbq(app, "SELECT COUNT(*) c FROM board_items WHERE board_id=?", (bid,), one=True)["c"] == 300


def test_a_signed_out_visitor_cannot_add_colours_to_a_board(app):
    """Same guard the rest of the board writes go through, not a new one."""
    c, wid, bid = _board(app, "pal7@t.in")
    _put(c, bid, _photo())
    iid = _image_id(app, bid)
    anon = app.test_client()
    assert anon.post(f"/moodboards/item/{iid}/colours", json={}).status_code in (302, 401, 403, 404)


def test_read_media_refuses_somebody_elses_url():
    """The colour reader must never be a way to make the server fetch an arbitrary address."""
    raw, wid = S.read_media("https://example.com/whatever.jpg")
    assert raw is None and wid is None
