"""A calendar for Indian businesses has to contain the Indian selling season.

Before this, `modules.KEY_DATES` held fixed-date events only and said so in a comment, so a new
workspace opened with Christmas and Valentine's Day but no Diwali, Holi, Eid, Raksha Bandhan or
Ganesh Chaturthi. The AI task that could have written them is published weekly rather than per
customer, which made it the owner's job every week forever.

These tests pin three things: the dates are there, they are *correct* for the year rather than a
month-and-day pattern, and the product says so out loud when the data runs out instead of quietly
dropping the biggest festival of the year.
"""
import datetime as dt

import pytest

import festivals as FEST
from conftest import dbq, signup

# The two dates every one of these businesses plans around, and the proof that a month-and-day
# pattern cannot work: the same festival, nineteen days apart in consecutive years.
DIWALI = {2027: "2027-10-29", 2028: "2028-10-17"}
HOLI = {2027: "2027-03-23", 2028: "2028-03-11"}


def _dates(app):
    return {r["name"]: r["date"] for r in dbq(app, "SELECT name, date FROM key_dates WHERE workspace_id=1")}


def test_diwali_is_on_a_different_day_each_year(app):
    """If this ever passes with equal month-days, someone has turned these back into a pattern."""
    for year, date in DIWALI.items():
        assert any(d == date for _n, d, _k, _v, _o in FESTIVALS_OF(year) if _n == "Diwali (Deepavali)"), \
            f"Diwali {year} is not {date}"
    assert DIWALI[2027][5:] != DIWALI[2028][5:], "the two years share a month-day, so a pattern would have worked"
    assert HOLI[2027][5:] != HOLI[2028][5:]


def FESTIVALS_OF(year):
    return FEST.FESTIVALS[year]


def test_a_new_workspace_opens_with_the_selling_season_in_it(app):
    signup(app, "shop@x.com")
    names = _dates(app)
    joined = " | ".join(names)
    for must in ("Diwali", "Holi", "Raksha Bandhan", "Ganesh Chaturthi", "Dussehra", "Id-ul-Fitr"):
        assert must in joined, f"a new calendar has no {must}"


def test_the_dates_a_new_workspace_gets_are_the_real_ones(app):
    signup(app, "shop2@x.com")
    rows = dbq(app, "SELECT name, date FROM key_dates WHERE workspace_id=1")
    for r in rows:
        base = r["name"].split(" (confirm nearer")[0]
        for year, lst in FEST.FESTIVALS.items():
            for n, d, _k, _v, _o in lst:
                if n == base and d[:4] == r["date"][:4]:
                    assert r["date"] == d, f"{base} seeded as {r['date']}, should be {d}"


def test_no_date_is_seeded_twice_under_two_names(app):
    """"Independence Day (India)" and "Independence Day" are one event; 15 August was in twice."""
    signup(app, "dup@x.com")
    import services as S
    rows = dbq(app, "SELECT name, date FROM key_dates WHERE workspace_id=1")
    seen = {}
    for r in rows:
        k = (S.date_name_key(r["name"]), r["date"])
        assert k not in seen, f"{r['name']} on {r['date']} duplicates {seen.get(k)}"
        seen[k] = r["name"]


def test_a_note_never_leaks_from_one_year_to_another(app):
    """note_for matched on the name alone and printed 2028's caveat against the 2027 date."""
    assert FEST.note_for("Raksha Bandhan", "2028-08-05"), "the 2028 note is missing"
    assert not FEST.note_for("Raksha Bandhan", "2027-08-17"), "a 2028 caveat appeared on the 2027 date"
    assert "Tamil Nadu" in FEST.note_for("Diwali (Deepavali)", "2027-10-29")
    assert not FEST.note_for("Diwali (Deepavali)", "2028-10-17").startswith("Tamil")


def test_moon_dependent_dates_say_so_where_the_customer_reads_them(app):
    """A row in a calendar has nowhere to put a footnote, so the caveat goes in the name."""
    rows = FEST.between("2027-01-01", "2028-12-31")        # a list, not a dict: the same festival
    moon = [n for n, _d, _k in rows if "confirm nearer the time" in n]   # recurs each year
    assert len(moon) >= 6, f"both Eids and Muharram, in both years, should carry a caveat: {moon}"
    for n in moon:
        assert any(w in n for w in ("Id-ul-Fitr", "Id-ul-Zuha", "Muharram")), n
    # and a date that is certain must NOT carry one
    assert not any("confirm nearer" in n for n, _d, _k in rows if "Diwali" in n)


def test_the_product_says_when_it_has_run_out_of_festivals(app):
    assert FEST.missing_years("2027-06-01") == [], "2027 and 2028 are covered, so nothing is missing"
    assert FEST.missing_years(f"{FEST.LAST_YEAR}-06-01") == [FEST.LAST_YEAR + 1], \
        "the last covered year must report the following year as missing"
    far = FEST.missing_years("2040-01-01")
    assert far == [2040, 2041], f"a year with no data must be reported, got {far}"


def test_the_warning_does_not_cry_wolf_at_the_end_of_a_year(app):
    """A build running in mid-December said the calendar had run out, because 2026 was not listed -
    for the eighteen days left in it, which the fixed-date list already covered. A warning nobody
    can act on teaches the owner to ignore the one that matters."""
    assert FEST.missing_years("2026-12-13") == [2027] or FEST.missing_years("2026-12-13") == [], \
        f"mid-December should not report the dying year: {FEST.missing_years('2026-12-13')}"
    assert 2026 not in FEST.missing_years("2026-12-13"), "the all-but-over year was reported as missing"
    assert 2026 not in FEST.missing_years("2026-11-20"), "six weeks left is still too little to act on"
    # but early in an uncovered year it must still shout
    assert 2026 in FEST.missing_years("2026-03-01"), "a year with ten months left must be reported"


def test_the_admin_page_warns_before_the_calendar_goes_empty(app, monkeypatch):
    """The warning has to be visible to the owner, not just true in a function."""
    import config as C
    from conftest import dbx
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    signup(app, "boss@x.com", ws="Boss")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='boss@x.com'")   # the console needs a
    o = app.test_client()                                                   # verified mailbox too
    o.post("/login", data=dict(email="boss@x.com", password="Sup3rSecret!"))
    assert o.get("/admin/").status_code == 200, "the test could not reach the console at all"
    monkeypatch.setattr(FEST, "FESTIVALS", {2020: []})
    monkeypatch.setattr(FEST, "LAST_YEAR", 2020)
    html = o.get("/admin/").data.decode()
    assert "festival calendar has run out" in html.lower(), "the owner is not told the dates ran out"
    assert "Diwali" in html, "the warning should name what customers will be missing"


def test_every_festival_row_is_well_formed():
    """Cheap guard against a typo in a hand-written date table."""
    for year, rows in FEST.FESTIVALS.items():
        assert rows, f"{year} has no festivals"
        for name, date, kind, verify, note in rows:
            assert name and name.strip() == name, f"{year}: bad name {name!r}"
            d = dt.date.fromisoformat(date)                       # raises on a malformed date
            assert d.year == year, f"{name} is filed under {year} but dated {date}"
            assert kind in ("Festival", "Awareness day"), f"{name}: odd kind {kind!r}"
            assert isinstance(verify, bool) and isinstance(note, str)
        dates = [r[1] for r in rows]
        assert dates == sorted(dates), f"{year} is not in date order, which makes review harder"


def test_the_calendar_still_reaches_a_year_ahead():
    """A deliberate alarm clock, and the only honest way to carry a hand-maintained list.

    The festival dates are typed in by a person, because the lunar ones cannot be computed and must
    be read off a panchang. That work has to happen before the list runs out, not after - once a
    launch is planned past the last entry the deck simply stops noticing holidays, and nothing
    anywhere says so. The posts land on Diwali as though it were a Tuesday.

    So this fails while there is still most of a year to act in. If it is failing, that is not a
    broken test: it is the reminder, and the fix is to add next year's dates to festivals.py.
    """
    months = FEST.months_covered()
    assert months >= 12, (
        f"Only {months} months of festivals are left. Add next year's dates to festivals.py - the "
        "notes at the top of that file say where they come from and which ones need checking "
        "against a panchang.")


def test_coverage_is_measured_from_the_last_date_not_the_year_list():
    """months_covered has to look at real dates; a year key with one date in it is not coverage."""
    import datetime as _dt
    last = _dt.date.fromisoformat(max(d for _n, d, _k in FEST.between("2020-01-01", "2099-12-31")))
    for start in ("2027-03-01", "2028-07-01"):
        s = _dt.date.fromisoformat(start)
        want = (last.year - s.year) * 12 + (last.month - s.month)
        assert FEST.months_covered(start) == want, start
    assert FEST.months_covered("2099-01-01") == 0, "past the end of the list, coverage is zero"
