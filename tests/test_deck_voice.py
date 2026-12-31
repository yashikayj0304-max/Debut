"""The things that made a generated deck read like a template.

Four separate faults, all of which a person spots in about five seconds and no test was looking for:

- the one-liner arriving twice in one caption ("New: Masala chai gift box…" then "Meet our masala
  chai gift box…" two lines later);
- "Shop now" closing almost every piece, while the owner had already written down how ordering
  actually works and nobody read it;
- the same ✔ ✨ 👉 opening every bulleted caption, so fifteen posts carried one signature;
- the deck planning fifteen dated pieces without ever looking at what those dates were, which put
  "Before you buy" on Christmas Day and "3 reasons" on New Year's Day.

The caption engine is browser-side, so these check the parts that live on the server: the calendar
the deck is handed, and the per-industry examples. `sim/deckvoice.py` measures the captions
themselves in a real browser, where the code that writes them actually runs.
"""
import datetime as dt

import pytest

import festivals as FEST
import studio as ST
import fact_examples as FEG
import demo_brands as DB
import industries as IND
import modules as M
from conftest import dbq, dbx, signup, wid_of


# ---------------------------------------------------------------- the calendar the deck reads


def test_the_festive_window_around_a_new_year_launch_is_not_empty():
    """The exact gap behind the complaint: a 30 December launch saw no holidays at all."""
    got = {n for n, _d, _k in FEST.between("2026-12-20", "2027-01-05")}
    assert any("Christmas" in n for n in got), got
    assert any("New Year" in n for n in got), got


def test_the_deck_page_is_handed_the_calendar(app):
    c = signup(app, "deckfest@x.com")
    wid = wid_of(app, "deckfest@x.com")
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active' WHERE id=?", (wid,))
    body = c.get("/launch-deck").data.decode()
    assert '"fest"' in body, "the page config carries no festival list"
    assert "Christmas" in body or "Diwali" in body, "the list reached the page but holds nothing useful"


def test_every_year_is_in_date_order_and_really_covered():
    """A year present with one row looked covered, so the warning would never fire for it."""
    for year, rows in FEST.FESTIVALS.items():
        dates = [d for _n, d, _k, _v, _note in rows]
        assert dates == sorted(dates), f"{year} is out of order"
    assert 2026 in FEST.missing_years("2026-03-01"), "a year holding one date counted as covered"


@pytest.mark.parametrize("name", ["Dhanteras", "Makar Sankranti", "New Year's Day", "Valentine's Day"])
def test_the_commercial_dates_a_shop_plans_around_are_there(name):
    """The gazetted-holiday list has none of these, and they are the ones people buy on."""
    got = {n for n, _d, _k in FEST.between("2027-01-01", "2028-12-31")}
    assert any(name in n for n in got), f"{name} is in no year"


def test_no_festival_is_filed_under_the_wrong_year():
    for year, rows in FEST.FESTIVALS.items():
        for name, date, _k, _v, _note in rows:
            assert dt.date.fromisoformat(date).year == year, f"{name} filed under {year}, dated {date}"


# ---------------------------------------------------------------- the examples in "Your real details"


def test_the_examples_follow_the_industry(app):
    """Every box used to show the kulhad gift box, whatever the business was."""
    c = signup(app, "eg@x.com")
    wid = wid_of(app, "eg@x.com")
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active', industry='saas' WHERE id=?", (wid,))
    body = c.get("/launch-deck").data.decode()
    assert "Kulhad" not in body, "a SaaS workspace is still being shown the chai example"
    assert "clinic" in body.lower(), "the examples are not this industry's"


def test_each_industry_gets_its_own_examples():
    seen = {}
    for ind in IND.INDUSTRIES:
        fields = dict((k, e) for k, _n, _l, e in FEG.for_industry(ST.FACT_FIELDS, ind))
        seen[ind] = fields["prod"]
    named = [i for i in IND.INDUSTRIES if i != "general"]
    assert len({seen[i] for i in named}) == len(named), "two industries share an example"
    assert "Kulhad" not in " ".join(seen.values())


def test_every_field_still_has_an_example_after_the_swap():
    """A missing key must fall back, not render an empty placeholder."""
    for ind in list(IND.INDUSTRIES) + ["something_new"]:
        for key, _n, _l, eg in FEG.for_industry(ST.FACT_FIELDS, ind):
            assert eg and eg.strip(), f"{ind}/{key} has no example"


def test_the_swap_changes_only_the_example():
    """Keys, lengths and labels are what gets saved; they must be identical for everyone."""
    base = [(k, n, l) for k, n, l, _e in ST.FACT_FIELDS]
    for ind in IND.INDUSTRIES:
        assert [(k, n, l) for k, n, l, _e in FEG.for_industry(ST.FACT_FIELDS, ind)] == base, ind


# ---------------------------------------------------------------- the demo brands


def test_no_demo_is_called_sample_anything():
    for key in IND.INDUSTRIES:
        if key == "general":
            continue
        name, blurb = DB.brand(key)
        assert "Sample" not in name, f"{key} is still a placeholder: {name}"
        assert blurb and blurb.strip()


def test_the_demo_posts_belong_to_that_business():
    """Nine identical captions reading "Hook first, then the story." is what made these feel fake."""
    caps = [c for key in DB.BRANDS for _t, _ch, _f, c in DB.posts(key)]
    assert caps, "no demo posts at all"
    assert "Hook first, then the story." not in caps
    assert len(set(caps)) == len(caps), "two demo posts share a caption"


def test_demo_posts_use_channels_and_formats_the_app_has():
    """A format outside the list files the row where the filter cannot show it."""
    for key, b in DB.BRANDS.items():
        for title, ch, fmt, _c in b["posts"]:
            assert ch in M.CHANNELS, f"{key}: {ch}"
            assert fmt in M.FORMATS, f"{key}: {fmt}"
            assert title and len(title) <= 120


def test_a_generated_demo_workspace_gets_its_own_posts(app):
    import demo as D
    with app.app_context():
        _uid, wid = D.ensure_demo("fmcg")
        rows = dbq(app, "SELECT title, copy FROM content_items WHERE workspace_id=?", (wid,))
    assert rows, "the demo has no content"
    assert any("Roasted" in r["title"] for r in rows), [r["title"] for r in rows][:5]
    assert not all(r["copy"] == "Hook first, then the story." for r in rows)


# ---------------------------------------------------------------- the idea lists behind them


def test_no_idea_title_still_carries_a_template_marker():
    """"Bundle builder: save more when you pair X with Y" went out to real customers."""
    import re
    bad = [(k, i[1]) for k, v in IND.INDUSTRIES.items()
           for i in (v.get("ideas") or []) if re.search(r"\bX\b|\bY\b|\[", i[1])]
    assert not bad, bad


# ---------------------------------------------------------------- the placeholder company name


def test_the_public_footer_never_prints_a_placeholder(app):
    body = app.test_client().get("/").data.decode()
    assert "Your Company Pvt Ltd" not in body


def test_setup_check_asks_for_the_registered_name(monkeypatch):
    import config as C
    import setupcheck as SC
    monkeypatch.setattr(C, "COMPANY_NAME", "Your Company Pvt Ltd")
    assert SC._company()["state"] == SC.BAD
    monkeypatch.setattr(C, "COMPANY_NAME", C.APP_NAME)
    assert SC._company()["state"] == SC.WARN       # better than a placeholder, still not registered
    monkeypatch.setattr(C, "COMPANY_NAME", "Acme Labs Pvt Ltd")
    assert SC._company()["state"] == SC.OK


# ---------------------------------------------------------------- Home


def test_home_does_not_say_the_count_twice(app):
    """The headline counted what was due and the card right below it listed those same things."""
    c = signup(app, "home@x.com")
    wid = wid_of(app, "home@x.com")
    import services as S
    with app.app_context():
        today = S.today().isoformat()
    dbx(app, "INSERT INTO content_items (workspace_id, title, status, publish_date, channel) VALUES (?,?,?,?,?)",
        (wid, "A post due today", "Planned", today, "Instagram"))
    body = c.get("/app").data.decode()
    import re
    heads = re.findall(r'class="dash-h".*?</div>', body, re.S)
    assert heads, "no headline on Home"
    if "due today" in heads[0]:
        assert body.count("📋 Today</b>") == 0, "the headline counts it and the card heads it too"


def test_the_first_step_does_not_say_gtm(app):
    c = signup(app, "jargon@x.com")
    body = c.get("/app").data.decode()
    assert "GTM plan" not in body, "the setup checklist is still speaking marketer"


def test_no_screen_says_gtm_to_a_customer(app):
    """Reported twice. The module is called Launch Plans on screen; nothing else should disagree -
    including the instructions Ask Deb follows, which were still sending people to "GTM Plans"."""
    import pathlib
    import re
    bad = []
    for f in list(pathlib.Path("templates").rglob("*.html")) + [pathlib.Path("config.py"),
                                                                pathlib.Path("modules.py"),
                                                                pathlib.Path("views.py")]:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"GTM [Pp]lan", line):
                bad.append(f"{f}:{i}")
    assert not bad, bad


# ---------------------------------------------------------------- Hinglish


def test_the_deck_page_offers_a_caption_language(app):
    """English-only captions in a product for Indian small businesses. The register people
    actually post in is Hinglish: Roman script, Hindi grammar, English nouns left alone."""
    c = signup(app, "hing@x.com")
    wid = wid_of(app, "hing@x.com")
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active' WHERE id=?", (wid,))
    body = c.get("/launch-deck").data.decode()
    assert 'name="ld-lang"' in body and "Hinglish" in body, "no language choice on the deck page"
    assert "hinglish.js" in body, "the phrase table is not loaded"


def test_the_phrase_table_is_hand_written_and_not_a_no_op():
    """Every entry has to actually change something, and none may be machine-translated later."""
    import re
    src = open("static/hinglish.js", encoding="utf-8").read()
    pairs = re.findall(r'^\s*"([^"]+)":\s*"([^"]+)",?\s*$', src, re.M)
    assert len(pairs) > 40, f"only {len(pairs)} phrases"
    useless = [a for a, b in pairs if a == b and a not in ("Merry Christmas", "Happy New Year")]
    assert not useless, f"entries that change nothing: {useless}"


def test_every_capture_rule_uses_what_it_captured():
    """A rule that captures the launch name and then drops it would silently lose it."""
    import re
    src = open("static/hinglish.js", encoding="utf-8").read()
    block = src[src.index("HINGLISH_RE = ["):src.index("];", src.index("HINGLISH_RE = ["))]
    rules = re.findall(r'\[/(.+?)/,\s*"([^"]*)"\]', block)
    assert len(rules) >= 10, f"only {len(rules)} capture rules"
    for pattern, repl in rules:
        groups = pattern.count("(") - pattern.count("(?:")
        for n in range(1, groups + 1):
            assert f"${n}" in repl, f"rule /{pattern}/ captures ${n} and never uses it"
