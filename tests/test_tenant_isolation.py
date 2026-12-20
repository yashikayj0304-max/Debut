MARK = "DATA7391"

"""One workspace must never reach another workspace's data.

This is the highest-severity class of bug a multi-tenant product can have: it is not recoverable by
an apology, it is reportable, and for a product sold to Indian small businesses it would be the end
of the business. The app has 81 routes that take a record id in the URL. Each one has to prove it
belongs to the caller's workspace, and "we wrote the WHERE clause correctly 81 times" is the sort of
claim that is true until someone adds the eighty-second route.

The method avoids guessing which id belongs to which route. Workspace B is created and filled first,
so it owns a record in every workspace-scoped table at the low ids. Workspace A is created second
and given nothing at all. Every id route is then called as A with B's ids. A owns no records, so
anything other than a refusal is A reaching into B.
"""
import re

import pytest

from conftest import dbq, dbx, signup

# Only routes carrying a RECORD id. A route whose only parameter is a module key ("/m/<key>") is
# not record-scoped: it lists the caller's own rows, so a 200 there is correct, not a leak.
ID_RE = re.compile(r"<(?:int:)?(?:id|rid|bid|cid|pid|tid|mid|iid|sid|wid|aid|nid)>")
# Routes that are deliberately not workspace-scoped: public pages, auth, the plan catalogue.
PUBLIC = ("/p/", "/share/", "/invite/", "/unsubscribe", "/verify", "/reset", "/i/", "/u/", "/go/")


def _fill(app, email):
    """Give this workspace one row in every workspace-scoped table, so it owns the low ids."""
    o = signup(app, email)
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active' WHERE owner_id=(SELECT id FROM users WHERE email=?)", (email,))
    wid = dbq(app, "SELECT id FROM workspaces WHERE owner_id=(SELECT id FROM users WHERE email=?)", (email,), one=True)["id"]
    uid = dbq(app, "SELECT id FROM users WHERE email=?", (email,), one=True)["id"]
    tables = [r["name"] for r in dbq(app, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    made = 0
    for t in tables:
        cols = dbq(app, f"PRAGMA table_info({t})")
        names = {c["name"] for c in cols}
        if "workspace_id" not in names:
            continue
        if dbq(app, f"SELECT COUNT(*) n FROM {t} WHERE workspace_id=?", (wid,), one=True)["n"]:
            continue                                   # signup already seeded this one
        vals = {"workspace_id": wid}
        for c in cols:
            n, typ, notnull, dflt = c["name"], (c["type"] or "").upper(), c["notnull"], c["dflt_value"]
            if n in ("id", "workspace_id") or dflt is not None or not notnull:
                continue
            if n.endswith("_id") or n in ("user_id", "owner_id", "author_id"):
                vals[n] = uid
            elif "INT" in typ:
                vals[n] = 1
            elif "REAL" in typ or "NUM" in typ:
                vals[n] = 1.0
            else:
                vals[n] = "VICTIM" + MARK
        q = f"INSERT INTO {t} ({','.join(vals)}) VALUES ({','.join('?' * len(vals))})"
        try:
            dbx(app, q, tuple(vals.values()))
            made += 1
        except Exception:
            pass                                       # a table with a constraint we cannot guess
    return o, wid, made


def _id_routes(app):
    out = []
    for r in app.url_map.iter_rules():
        if r.endpoint == "static" or not ID_RE.search(str(r)):
            continue
        path = str(r)
        if any(p in path for p in PUBLIC):
            continue
        out.append(r)
    return out


def test_one_workspace_cannot_reach_another_workspaces_records(app):
    victim, b_wid, made = _fill(app, "victim@x.com")
    assert made >= 20, f"the victim workspace was not filled enough to be a real test (only {made} tables)"

    attacker = signup(app, "attacker@x.com")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", ("attacker@x.com",))
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active' WHERE owner_id=(SELECT id FROM users WHERE email=?)", ("attacker@x.com",))
    a_wid = dbq(app, "SELECT id FROM workspaces WHERE owner_id=(SELECT id FROM users WHERE email=?)", ("attacker@x.com",), one=True)["id"]
    assert a_wid != b_wid

    leaks, checked = [], 0
    for r in _id_routes(app):
        path = str(r)
        # Substitute the victim's ids. Its rows are at the low ids because it was created first.
        url = re.sub(r"<(?:int:)?(?:id|rid|bid|cid|pid|tid|mid|iid|sid|wid|aid|nid)>", "1", path)
        url = re.sub(r"<(?:string:)?(?:key|kind|slug|tab|name)>", "content_items", url)
        if "<" in url:
            continue
        for method in ("GET", "POST"):
            if method not in r.methods:
                continue
            checked += 1
            res = attacker.get(url) if method == "GET" else attacker.post(url, json={})
            if method == "POST" and res.status_code == 415:
                res = attacker.post(url, data={})
            # A refusal is right. A redirect to a listing is the app's own "not yours" handling.
            if res.status_code in (403, 404, 400, 405, 302, 429, 409, 422):
                continue
            body = res.data.decode(errors="ignore")
            if "VICTIM" + MARK in body:
                leaks.append(f"{method} {url} -> {res.status_code} LEAKED THE VICTIM'S DATA")
            elif res.status_code == 200:
                leaks.append(f"{method} {url} -> 200 (reached another workspace's record)")

    assert checked > 60, f"only {checked} route/method pairs were exercised"
    assert not leaks, "cross-workspace access:\n  " + "\n  ".join(sorted(leaks))


def test_a_write_to_another_workspace_changes_nothing(app):
    """Even where a route answers politely, the victim's rows must be untouched afterwards."""
    victim, b_wid, made = _fill(app, "victim2@x.com")
    attacker = signup(app, "attacker2@x.com")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", ("attacker2@x.com",))
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active' WHERE owner_id=(SELECT id FROM users WHERE email=?)", ("attacker2@x.com",))

    before = dbq(app, "SELECT COUNT(*) n FROM content_items WHERE workspace_id=?", (b_wid,), one=True)["n"]
    titles = {r["title"] for r in dbq(app, "SELECT title FROM content_items WHERE workspace_id=?", (b_wid,))}

    for r in _id_routes(app):
        path = str(r)
        if "POST" not in r.methods and "DELETE" not in r.methods:
            continue
        url = re.sub(r"<(?:int:)?(?:id|rid|bid|cid|pid|tid|mid|iid|sid|wid|aid|nid)>", "1", path)
        url = re.sub(r"<(?:string:)?(?:key|kind|slug|tab|name)>", "content_items", url)
        if "<" in url:
            continue
        payload = {"title": "owned by the attacker", "name": "owned", "status": "Published"}
        r1 = attacker.post(url, json=payload)
        if r1.status_code in (415, 400):
            attacker.post(url, data=payload)

    after = dbq(app, "SELECT COUNT(*) n FROM content_items WHERE workspace_id=?", (b_wid,), one=True)["n"]
    now = {r["title"] for r in dbq(app, "SELECT title FROM content_items WHERE workspace_id=?", (b_wid,))}
    assert after == before, f"the attacker changed how many records the victim has: {before} -> {after}"
    assert now == titles, f"the attacker altered the victim's records: {titles ^ now}"


def test_the_victims_data_never_appears_in_any_listing_page(app):
    """Not just id routes: no listing, search or export may include another workspace's rows."""
    victim, b_wid, made = _fill(app, "victim3@x.com")
    attacker = signup(app, "attacker3@x.com")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", ("attacker3@x.com",))
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active' WHERE owner_id=(SELECT id FROM users WHERE email=?)", ("attacker3@x.com",))

    pages = ["/app", "/calendar", "/moodboards", "/ideas", "/pulse", "/team", "/analytics", "/report",
             "/search?q=VICTIM", "/search?q=" + MARK, "/discover", "/content-ops", "/notifications"]
    pages += [f"/m/{k}" for k in ("content_items", "tasks", "leads", "campaigns", "clients", "accounts",
                                  "personas", "kpis", "competitors", "payments", "creators", "influencers")]
    found = []
    for p in pages:
        res = attacker.get(p)
        if res.status_code == 200 and "VICTIM" + MARK in res.data.decode(errors="ignore"):
            found.append(p)
    assert not found, "another workspace's data appeared on: " + ", ".join(found)
