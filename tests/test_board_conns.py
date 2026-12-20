"""Arrows that join two pieces rather than two points on a canvas.

The whole reason these are stored as a pair of item ids is that a board gets rearranged. These
tests are about what that buys: the arrow survives the move, and it never outlives either end.
"""
from conftest import dbq, dbx, signup, wid_of


def _board(app, email="conn@x.com"):
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Flow"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    ids = []
    for t in ("Shoot", "Write", "Schedule"):
        dbx(app, "INSERT INTO board_items (workspace_id, board_id, kind, content, x, y, w, h, z) "
                 "VALUES (?,?,?,?,?,?,?,?,?)", (wid, bid, "note", t, 10, 10, 240, 170, 1))
        ids.append(dbq(app, "SELECT id FROM board_items ORDER BY id DESC LIMIT 1", one=True)["id"])
    return c, wid, bid, ids


def test_two_pieces_can_be_joined(app):
    c, wid, bid, ids = _board(app)
    j = c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1], style="arrow", label="then")).get_json()
    assert j["ok"]
    row = dbq(app, "SELECT * FROM board_conns WHERE id=?", (j["id"],), one=True)
    assert (row["a_id"], row["b_id"], row["label"]) == (ids[0], ids[1], "then")


def test_an_arrow_is_stored_as_the_pieces_not_the_places(app):
    """Moving a piece must not need the arrow to be touched at all."""
    c, wid, bid, ids = _board(app)
    j = c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1])).get_json()
    c.post(f"/moodboards/item/{ids[0]}/place", json=dict(x=900, y=640, w=240, h=170, z=4))
    row = dbq(app, "SELECT * FROM board_conns WHERE id=?", (j["id"],), one=True)
    assert (row["a_id"], row["b_id"]) == (ids[0], ids[1])
    assert "x" not in row.keys() and "y" not in row.keys()


def test_a_piece_cannot_be_joined_to_itself(app):
    c, wid, bid, ids = _board(app)
    assert c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[0])).status_code == 400


def test_joining_the_same_pair_twice_does_not_stack_arrows(app):
    c, wid, bid, ids = _board(app)
    c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1]))
    j = c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1])).get_json()
    assert j.get("existing")
    assert dbq(app, "SELECT COUNT(*) n FROM board_conns", one=True)["n"] == 1


def test_an_arrow_to_another_board_is_refused(app):
    c, wid, bid, ids = _board(app)
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Other"))
    other = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    assert c.post(f"/moodboards/{other}/connect", json=dict(a=ids[0], b=ids[1])).status_code == 404


def test_deleting_a_piece_takes_its_arrows_with_it(app):
    c, wid, bid, ids = _board(app)
    c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1]))
    c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[1], b=ids[2]))
    assert dbq(app, "SELECT COUNT(*) n FROM board_conns", one=True)["n"] == 2
    c.post(f"/moodboards/item/{ids[1]}/delete")
    # Both arrows had that piece at one end; a line to nothing is not something to leave behind.
    assert dbq(app, "SELECT COUNT(*) n FROM board_conns", one=True)["n"] == 0


def test_an_arrow_can_be_removed_on_its_own(app):
    c, wid, bid, ids = _board(app)
    j = c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1])).get_json()
    c.post(f"/moodboards/conn/{j['id']}/delete", headers={"X-Requested-With": "fetch"})
    assert dbq(app, "SELECT COUNT(*) n FROM board_conns", one=True)["n"] == 0
    assert dbq(app, "SELECT COUNT(*) n FROM board_items", one=True)["n"] == 3


def test_someone_elses_board_is_not_reachable(app):
    c, wid, bid, ids = _board(app)
    o = signup(app, "other@x.com", ws="Other Co")
    assert o.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1])).status_code == 404


def test_a_viewer_cannot_draw_one(app):
    c, wid, bid, ids = _board(app)
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=?", (wid,))
    assert c.post(f"/moodboards/{bid}/connect", json=dict(a=ids[0], b=ids[1])).status_code in (403, 302)
