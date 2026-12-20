"""A moodboard built from the brief, and what it refuses to put on the wall.

A generated board is pinned up and worked from, so a figure nobody gave Debut is worse here than
in a caption: it sits on the wall for a season looking like something the business decided.
"""
import json

from conftest import dbq, dbx, signup, wid_of

FACTS = dict(prod="Kulhad Gift Box", feats="Thrown in Khurja;Fired twice;Packed by hand",
             who="People buying shaadi gifts")

GOOD = json.dumps({
    "title": "Shaadi season wall",
    "colors": [{"hex": "#8c3b2a", "name": "Khurja clay, unglazed"},
               {"hex": "#e8d5b5", "name": "The packing paper"},
               {"hex": "#2f4a3c", "name": "Cardamom green"}],
    "voice": "Plain and warm. Say what it is made of and who made it.",
    "notes": ["Shoot on the terrace before 9am, the light is softer",
              "Show hands holding the cup, not the cup alone"],
    "avoid": ["Studio white backgrounds"],
    "shots": ["Two cups steaming", "The box half packed", "Clay before firing"],
    "ideas": [["Idea", "Channel", "When"], ["Kulhad box", "Instagram", "Sunday"]]})


def _setup(app, monkeypatch, reply, email="board@x.com"):
    import config as C
    import views as V
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(V, "claude_call", lambda *a, **k: (reply, []))
    c = signup(app, email)
    wid = wid_of(app, email)
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    dbx(app, "UPDATE workspaces SET brand_facts=? WHERE id=?", (json.dumps(FACTS), wid))
    dbx(app, "INSERT INTO boards (workspace_id, name) VALUES (?,?)", (wid, "Wall"))
    bid = dbq(app, "SELECT id FROM boards ORDER BY id DESC LIMIT 1", one=True)["id"]
    return c, wid, bid


def _items(app, bid):
    return dbq(app, "SELECT * FROM board_items WHERE board_id=? ORDER BY id", (bid,))


def test_a_board_comes_back_with_the_pieces_a_wall_needs(app, monkeypatch):
    c, wid, bid = _setup(app, monkeypatch, GOOD)
    c.post(f"/moodboards/{bid}/generate", data=dict(brief="shaadi gifting"))
    kinds = [i["kind"] for i in _items(app, bid)]
    assert kinds.count("color") == 3
    assert "heading" in kinds and "todo" in kinds and "table" in kinds
    assert kinds.count("note") >= 3          # voice, the notes, and what to avoid


def test_colours_are_real_hex_or_they_are_dropped(app, monkeypatch):
    bad = json.dumps({"title": "T", "colors": [{"hex": "clay brown", "name": "clay"},
                                               {"hex": "#112233", "name": "ink"}],
                      "notes": ["A note"], "shots": ["A shot"]})
    c, wid, bid = _setup(app, monkeypatch, bad, "hex@x.com")
    c.post(f"/moodboards/{bid}/generate", data=dict(brief=""))
    cols = [i["content"] for i in _items(app, bid) if i["kind"] == "color"]
    assert cols == ["#112233"], "a colour that is not a colour was guessed at rather than dropped"


def test_an_invented_price_never_reaches_the_wall(app, monkeypatch):
    bad = json.dumps({"title": "T", "colors": [{"hex": "#112233", "name": "ink"}],
                      "voice": "Plain and warm",
                      "notes": ["Boxes start at ₹499", "Shoot before 9am"],
                      "shots": ["Rated 4.8 by 900 customers", "The box half packed"]})
    c, wid, bid = _setup(app, monkeypatch, bad, "inv@x.com")
    c.post(f"/moodboards/{bid}/generate", data=dict(brief=""))
    blob = " ".join(i["content"] for i in _items(app, bid))
    assert "499" not in blob and "4.8" not in blob and "900" not in blob
    assert "Shoot before 9am" in blob and "half packed" in blob


def test_a_reply_that_does_not_parse_adds_nothing(app, monkeypatch):
    c, wid, bid = _setup(app, monkeypatch, "sorry, no", "junk@x.com")
    c.post(f"/moodboards/{bid}/generate", data=dict(brief=""))
    assert _items(app, bid) == []


def test_too_little_to_work_with_is_said_plainly(app, monkeypatch):
    thin = json.dumps({"title": "T", "colors": [], "notes": [], "shots": []})
    c, wid, bid = _setup(app, monkeypatch, thin, "thin@x.com")
    r = c.post(f"/moodboards/{bid}/generate", data=dict(brief=""), follow_redirects=True)
    assert _items(app, bid) == []
    assert b"could not build" in r.data


def test_a_viewer_cannot_spend_credits(app, monkeypatch):
    c, wid, bid = _setup(app, monkeypatch, GOOD, "vw@x.com")
    dbx(app, "UPDATE memberships SET role='viewer' WHERE workspace_id=?", (wid,))
    assert c.post(f"/moodboards/{bid}/generate", data=dict(brief="")).status_code in (403, 302)


def test_the_pieces_are_laid_out_rather_than_stacked(app, monkeypatch):
    c, wid, bid = _setup(app, monkeypatch, GOOD, "lay@x.com")
    c.post(f"/moodboards/{bid}/generate", data=dict(brief=""))
    rest = [i for i in _items(app, bid) if i["kind"] != "heading"]
    spots = {(i["x"], i["y"]) for i in rest}
    assert len(spots) == len(rest), "two pieces were put in the same place"
    head = [i for i in _items(app, bid) if i["kind"] == "heading"][0]
    assert head["y"] < min(i["y"] for i in rest), "the title is not at the top"


# ------------------------------------------------------------------ her own spreadsheet as input
def _xlsx(rows, name="Prices"):
    import io
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet(name)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_the_sheet_she_attached_reaches_the_prompt(app, monkeypatch):
    """A board built from adjectives versus a board built from what she actually sells. The rows
    have to be in front of the model, or the attachment is decoration."""
    import io
    seen = {}
    c, wid, bid = _setup(app, monkeypatch, GOOD, "sheetin@x.com")
    import views as V
    monkeypatch.setattr(V, "claude_call", lambda sys, prompt, *a, **k: (seen.setdefault("p", prompt), GOOD)[1:] and (GOOD, []))
    data = _xlsx([["Item", "Price"], ["Clay bottle", 899]])
    c.post(f"/moodboards/{bid}/generate",
           data=dict(brief="winter range", sheet=(io.BytesIO(data), "prices.xlsx")),
           content_type="multipart/form-data")
    assert "Clay bottle" in seen["p"] and "899" in seen["p"]


def test_her_own_prices_survive_the_invention_guard(app, monkeypatch):
    """The guard strips any figure nobody gave Debut. A price out of her own uploaded sheet was
    given to Debut, so stripping it would be the guard working against her."""
    import io
    reply = json.dumps({
        "title": "Winter wall",
        "colors": [{"hex": "#8c3b2a", "name": "clay"}],
        "voice": "Plain and warm.",
        "notes": ["The clay bottle at 899 is the one to lead with"],
        "avoid": ["Studio white"],
        "shots": ["The bottle in daylight"],
        "ideas": [["Idea", "Channel"], ["Clay bottle at 899", "Instagram"]]})
    c, wid, bid = _setup(app, monkeypatch, reply, "guard2@x.com")
    data = _xlsx([["Item", "Price"], ["Clay bottle", 899]])
    c.post(f"/moodboards/{bid}/generate",
           data=dict(brief="winter range", sheet=(io.BytesIO(data), "p.xlsx")),
           content_type="multipart/form-data")
    blob = " ".join(i["content"] for i in _items(app, bid))
    assert "899" in blob


def test_a_figure_from_nowhere_is_still_refused_with_a_sheet_attached(app, monkeypatch):
    """The sheet widens what is true; it does not switch the guard off."""
    import io
    reply = json.dumps({
        "title": "Winter wall",
        "colors": [{"hex": "#8c3b2a", "name": "clay"}],
        "voice": "Trusted by 9,000 families every winter.",
        "notes": ["Rated 4.9 by our customers"],
        "avoid": ["Studio white"],
        "shots": ["The bottle in daylight"],
        "ideas": [["Idea", "Channel"], ["Clay bottle at 899", "Instagram"]]})
    c, wid, bid = _setup(app, monkeypatch, reply, "guard3@x.com")
    data = _xlsx([["Item", "Price"], ["Clay bottle", 899]])
    c.post(f"/moodboards/{bid}/generate",
           data=dict(brief="winter range", sheet=(io.BytesIO(data), "p.xlsx")),
           content_type="multipart/form-data")
    blob = " ".join(i["content"] for i in _items(app, bid))
    assert "9,000" not in blob and "4.9" not in blob


def test_the_sheet_itself_is_pinned_up_beside_the_ideas(app, monkeypatch):
    """A board that quotes her numbers while hiding the sheet they came from is one she has to take
    on trust."""
    import io
    c, wid, bid = _setup(app, monkeypatch, GOOD, "sheetpin@x.com")
    data = _xlsx([["Item", "Price"], ["Clay bottle", 899]], "Winter list")
    c.post(f"/moodboards/{bid}/generate",
           data=dict(brief="winter", sheet=(io.BytesIO(data), "p.xlsx")),
           content_type="multipart/form-data")
    caps = [i["caption"] for i in _items(app, bid) if i["kind"] == "table"]
    assert "Winter list" in caps


def test_an_unreadable_attachment_still_builds_the_board_and_says_why(app, monkeypatch):
    """Losing the whole board because the attachment was an old .xls would be the wrong trade."""
    import io
    c, wid, bid = _setup(app, monkeypatch, GOOD, "sheetbad@x.com")
    r = c.post(f"/moodboards/{bid}/generate",
               data=dict(brief="winter", sheet=(io.BytesIO(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1x"), "old.xls")),
               content_type="multipart/form-data", follow_redirects=True)
    assert [i["kind"] for i in _items(app, bid)].count("color") == 3
    assert b"without your spreadsheet" in r.data


def test_the_wide_pieces_do_not_sit_on_top_of_the_cards(app, monkeypatch):
    """A table is at least 420px and a column is 240, so a table placed in the grid covered the
    card beside it — the first thing anyone saw of a built board was two pieces overlapping."""
    c, wid, bid = _setup(app, monkeypatch, GOOD, "nolap@x.com")
    c.post(f"/moodboards/{bid}/generate", data=dict(brief="shaadi gifting"))
    boxes = [(i["x"], i["y"], i["w"], i["h"], i["kind"]) for i in _items(app, bid)]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            overlap = (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
                       and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])
            assert not overlap, f"{a} overlaps {b}"
