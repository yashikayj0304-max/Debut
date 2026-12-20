"""The festivals an Indian business actually plans around, with real dates.

Why this file exists
--------------------
`modules.KEY_DATES` carries fixed-date events only, and says so: "add moving festivals yourself
(Diwali, Holi, Eid...)". That was honest but it meant a marketing calendar sold to Indian small
businesses opened with no Diwali in it - the single biggest commercial season of the year - and left
the shopkeeper to type it in. The AI task that could have written the calendar is published weekly
rather than generated per customer, which made it the owner's job every week instead.

These dates do not move once the year is known, so they belong in the product, not in a weekly
chore and not in a paid API call. They are written out year by year because the lunar festivals
cannot be derived from a month-and-day pattern: Diwali is 29 October in 2027 and 17 October in 2028.
Any attempt to store them as "10-29" would be wrong for every other year.

Where these came from
---------------------
2027: the DoPT central-government gazetted list for Delhi/New Delhi, cross-checked across several
      independent published lists, which agreed on every date used here.
2028: published Hindu-calendar and public-holiday lists, cross-checked the same way.

Two honest caveats are carried in the data rather than hidden:

* `verify=True` marks a date that depends on sighting the moon - the two Eids and Muharram. The
  government list itself prints "subject to change depending on the sighting of the Moon". The name
  shown to the customer says to confirm it nearer the time.
* `note` carries a real disagreement between sources, so the customer sees it instead of trusting a
  date that may not match their own calendar. Holi 2027 is the example: the central list puts the
  holiday on 23 March with Holika Dahan on 22 March, while several panchangs put the day of colours
  on the 22nd.

Extending it
------------
LAST_YEAR is the last year covered. `missing_years()` reports when the product is about to run out,
and `admin.py` surfaces that, so the calendar never silently loses Diwali the way it would if this
were a pattern that quietly produced a wrong date. Add a year by adding a list below; nothing else
needs changing.
"""

# name, ISO date, kind, verify, note
FESTIVALS = {
    2027: [
        ("Republic Day", "2027-01-26", "Festival", False, ""),
        ("Id-ul-Fitr (Ramzan Eid)", "2027-03-10", "Festival", True, ""),
        ("Holika Dahan", "2027-03-22", "Festival", False, "Some calendars mark the day of colours here instead of the 23rd"),
        ("Holi", "2027-03-23", "Festival", False, "Central holiday list date; some panchangs say 22 March"),
        ("Good Friday", "2027-03-26", "Festival", False, ""),
        ("Ram Navami", "2027-04-15", "Festival", False, ""),
        ("Mahavir Jayanti", "2027-04-19", "Festival", False, ""),
        ("Id-ul-Zuha (Bakrid)", "2027-05-17", "Festival", True, ""),
        ("Buddha Purnima", "2027-05-20", "Festival", False, ""),
        ("Muharram", "2027-06-16", "Festival", True, ""),
        ("Independence Day", "2027-08-15", "Festival", False, ""),
        ("Raksha Bandhan", "2027-08-17", "Festival", False, ""),
        ("Janmashtami", "2027-08-25", "Festival", False, ""),
        ("Ganesh Chaturthi", "2027-09-04", "Festival", False, ""),
        ("Gandhi Jayanti", "2027-10-02", "Festival", False, ""),
        ("Dussehra (Vijaya Dashami)", "2027-10-09", "Festival", False, ""),
        ("Naraka Chaturdashi (Choti Diwali)", "2027-10-28", "Festival", False, "Observed as Deepavali in Tamil Nadu"),
        ("Diwali (Deepavali)", "2027-10-29", "Festival", False, "Tamil Nadu and parts of Karnataka observe 28 October"),
        ("Guru Nanak Jayanti", "2027-11-14", "Festival", False, ""),
        ("Christmas", "2027-12-25", "Festival", False, ""),
    ],
    2028: [
        ("Republic Day", "2028-01-26", "Festival", False, ""),
        ("Maha Shivaratri", "2028-02-23", "Festival", False, ""),
        ("Id-ul-Fitr (Ramzan Eid)", "2028-02-27", "Festival", True, ""),
        ("Holika Dahan", "2028-03-10", "Festival", False, ""),
        ("Holi", "2028-03-11", "Festival", False, ""),
        ("Gudi Padwa / Ugadi", "2028-03-27", "Festival", False, "Also the first day of Chaitra Navratri"),
        ("Ram Navami", "2028-04-03", "Festival", False, ""),
        ("Mahavir Jayanti", "2028-04-07", "Festival", False, ""),
        ("Good Friday", "2028-04-14", "Festival", False, ""),
        ("Id-ul-Zuha (Bakrid)", "2028-05-06", "Festival", True, ""),
        ("Buddha Purnima", "2028-05-08", "Festival", False, ""),
        ("Muharram", "2028-06-04", "Festival", True, ""),
        ("Raksha Bandhan", "2028-08-05", "Festival", False, "A minority of calendars say 4 August"),
        ("Janmashtami", "2028-08-13", "Festival", False, ""),
        ("Independence Day", "2028-08-15", "Festival", False, ""),
        ("Ganesh Chaturthi", "2028-08-23", "Festival", False, ""),
        ("Sharad Navratri begins", "2028-09-19", "Festival", False, ""),
        ("Dussehra (Vijaya Dashami)", "2028-09-27", "Festival", False, ""),
        ("Gandhi Jayanti", "2028-10-02", "Festival", False, ""),
        ("Karva Chauth", "2028-10-07", "Festival", False, ""),
        ("Dhanteras", "2028-10-15", "Festival", False, ""),
        ("Diwali (Deepavali)", "2028-10-17", "Festival", False, "Narak Chaturdashi falls on the same day this year"),
        ("Bhai Dooj", "2028-10-19", "Festival", False, ""),
        ("Chhath Puja", "2028-10-23", "Festival", False, ""),
        ("Christmas", "2028-12-25", "Festival", False, ""),
    ],
}

FIRST_YEAR = min(FESTIVALS)
LAST_YEAR = max(FESTIVALS)

# The handful a shop plans a real campaign around, used to decide what a new account sees first.
BIG = {"Diwali (Deepavali)", "Dhanteras", "Holi", "Raksha Bandhan", "Ganesh Chaturthi",
       "Dussehra (Vijaya Dashami)", "Id-ul-Fitr (Ramzan Eid)", "Id-ul-Zuha (Bakrid)",
       "Sharad Navratri begins", "Christmas", "Independence Day"}


def between(start, end, big_only=False):
    """Festivals with a date in [start, end], both ISO strings, in date order.

    Returns (name, date, kind) ready for the key_dates table. A name whose date depends on the moon
    carries that in the name itself, because the row the customer reads is the only place they will
    see it - there is nowhere else in the calendar to put a footnote.
    """
    out = []
    for year in sorted(FESTIVALS):
        for name, date, kind, verify, note in FESTIVALS[year]:
            if not (start <= date <= end):
                continue
            if big_only and name not in BIG:
                continue
            label = name + (" (confirm nearer the time - depends on the moon)" if verify else "")
            out.append((label, date, kind))
    return sorted(out, key=lambda r: r[1])


def note_for(name, date):
    """The source disagreement or regional variation for one festival on one date.

    The date is required, not optional. Matching on the name alone looked tidy and was wrong: the
    note "a minority of calendars say 4 August" belongs to Raksha Bandhan 2028, and a name-only
    lookup printed it against Raksha Bandhan 2027, telling the customer a caveat about a date that
    was never in question.
    """
    base = name.split(" (confirm nearer")[0]
    for n, d, _k, _v, note in FESTIVALS.get(int(date[:4]), []):
        if n == base and d == date:
            return note
    return ""


def missing_years(today_iso):
    """Years still ahead that this file does not cover.

    A calendar that quietly stops including Diwali is worse than one that says it has run out, so
    this is reported in /admin rather than left to be noticed by a customer in October.

    The current year only counts as missing while enough of it is left to matter. Without that, a
    build running in mid-December raised "the festival calendar has run out" because there was no
    list for the eighteen days remaining in the year - a false alarm, and the fixed-date list
    already carries Christmas and New Year's Eve. A warning that cries wolf gets ignored, and this
    one needs to be believed the year it is real.
    """
    import datetime as _dt
    d = _dt.date.fromisoformat(today_iso)
    needed = {d.year + 1}
    if (_dt.date(d.year, 12, 31) - d).days > 45:
        needed.add(d.year)
    return sorted(y for y in needed if y not in FESTIVALS)
