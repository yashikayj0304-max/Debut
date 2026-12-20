"""Nobody promotes themselves, and a client sees only their own.

The app has seven roles ranked by `config.RANK`, from owner down to client, and the rule is that an
actor may only touch roles strictly below their own. That rule is written once in the role-changing
code, which means every other way to change a role - the invite flow, an accepted invite, a
self-service profile save - has to respect it without being told.

Two classes of fault matter here and neither is recoverable by an apology:

  * escalation: a manager, creator or viewer who ends up with more than they were given;
  * a client of one agency reading another client's work, or the agency's own margins.

The second is the money one: `HIDDEN_FOR_CREATOR` keeps price_client and cost_creator away from
freelancers, because that is the agency's margin.
"""
import re

import config as C
from conftest import dbq, dbx, signup, wid_of

LOWER = ("admin", "lead", "manager", "creator", "viewer", "client")


def _member(app, owner_client, owner_email, email, role):
    """Put a second person in the owner's workspace with a given role, and sign them in."""
    wid = wid_of(app, owner_email)
    signup(app, email, ws=f"Own {email}")
    uid = dbq(app, "SELECT id FROM users WHERE email=?", (email,), one=True)["id"]
    dbx(app, "DELETE FROM memberships WHERE workspace_id=? AND user_id=?", (wid, uid))
    dbx(app, "INSERT INTO memberships (workspace_id, user_id, role) VALUES (?,?,?)", (wid, uid, role))
    mid = dbq(app, "SELECT id FROM memberships WHERE workspace_id=? AND user_id=?", (wid, uid), one=True)["id"]
    dbx(app, "UPDATE users SET email_verified=1 WHERE email=?", (email,))
    c = app.test_client()
    c.post("/login", data=dict(email=email, password="Sup3rSecret!"))
    # Switch into the owner's workspace. Without this the client starts in the workspace its own
    # signup created, where it is the owner - so every permission check passes and the test proves
    # nothing. Two findings in this file were my own mistake before this line existed.
    c.post(f"/switch/{wid}")
    return c, uid, wid, mid


def _role_of(app, wid, uid):
    r = dbq(app, "SELECT role FROM memberships WHERE workspace_id=? AND user_id=?", (wid, uid), one=True)
    return r["role"] if r else None


def test_nobody_can_promote_themselves(app):
    o = signup(app, "own@x.com", ws="Agency")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own@x.com'")
    for role in LOWER:
        email = f"{role}@x.com"
        c, uid, wid, mid = _member(app, o, "own@x.com", email, role)
        for target in ("owner", "admin", "lead", "manager"):
            if C.RANK.get(target, -9) <= C.RANK.get(role, -9):
                continue                                  # not a promotion, skip
            c.post("/team/role", data=dict(mid=mid, role=target))
            assert _role_of(app, wid, uid) == role, f"a {role} promoted itself to {target}"


def test_nobody_can_promote_a_peer_to_their_own_level_or_above(app):
    o = signup(app, "own2@x.com", ws="Agency2")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own2@x.com'")
    mgr, mgr_uid, wid, _mmid = _member(app, o, "own2@x.com", "mgr2@x.com", "manager")
    _peer, peer_uid, _w, peer_mid = _member(app, o, "own2@x.com", "peer2@x.com", "creator")
    for target in ("owner", "admin", "lead", "manager"):
        mgr.post("/team/role", data=dict(mid=peer_mid, role=target))
        got = _role_of(app, wid, peer_uid)
        assert got == "creator", f"a manager made a creator into {got}"


def test_the_owner_role_is_never_handed_out(app):
    """RANK says owner is never assignable, by anyone, including the owner."""
    o = signup(app, "own3@x.com", ws="Agency3")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own3@x.com'")
    _c, uid, wid, mid = _member(app, o, "own3@x.com", "other3@x.com", "admin")
    o.post("/team/role", data=dict(mid=mid, role="owner"))
    assert _role_of(app, wid, uid) == "admin", "the owner role was given away"
    owner_uid = dbq(app, "SELECT owner_id FROM workspaces WHERE id=?", (wid,), one=True)["owner_id"]
    assert owner_uid != uid


def test_a_freelancer_never_sees_the_agencys_margin(app):
    """HIDDEN_FOR_CREATOR exists because price_client minus cost_creator is the agency's business."""
    o = signup(app, "own4@x.com", ws="Agency4")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own4@x.com'")
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active'")
    o.post("/m/content_orders/save", data=dict(title="Reel pack", status="Open",
                                               price_client="25000", cost_creator="9000"))
    free, _uid, _wid, _mid = _member(app, o, "own4@x.com", "free4@x.com", "creator")
    # The test asks about VALUES, not field names: a sort link carries "price_client" in its query
    # string on any table with that column, which looks alarming and leaks nothing.
    seen = []
    for p in ("/m/content_orders", "/m/content_orders/1/edit", "/app", "/m/content_orders?sort=col:price_client&dir=desc"):
        r = free.get(p)
        if r.status_code != 200:
            continue
        body = r.data.decode()
        for secret in ("25000", "25,000", "9000", "9,000"):
            if secret in body:
                seen.append(f"{p} shows {secret}")
    assert not seen, "a freelancer can see the agency's margin: " + "; ".join(seen)
    # and the bulk route is refused outright, so there is no way to take the numbers away either
    assert free.get("/m/content_orders/export").status_code in (403, 404), \
        "a freelancer can export the orders table, margins and all"


def test_a_client_cannot_reach_the_teams_pages(app):
    o = signup(app, "own5@x.com", ws="Agency5")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own5@x.com'")
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active'")
    cl, _uid, _wid, _mid = _member(app, o, "own5@x.com", "client5@x.com", "client")
    for p in ("/team", "/team-hub", "/billing", "/admin/", "/m/payments", "/m/rate_card",
              "/m/creators", "/m/leads", "/analytics", "/account/api-keys"):
        assert cl.get(p).status_code in (403, 404, 302), f"a client reached {p}"


def test_a_viewer_cannot_change_anything(app):
    o = signup(app, "own6@x.com", ws="Agency6")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own6@x.com'")
    o.post("/m/content_items/save", data=dict(title="Original title", channel="Instagram", status="Idea"))
    v, _uid, _wid, _mid = _member(app, o, "own6@x.com", "viewer6@x.com", "viewer")
    v.post("/m/content_items/save", data=dict(id=1, title="Changed by a viewer", channel="Instagram"))
    v.post("/m/content_items/1/delete")
    row = dbq(app, "SELECT title FROM content_items WHERE id=1", one=True)
    assert row and row["title"] == "Original title", f"a viewer changed a record: {row}"


def test_removing_a_member_does_not_remove_their_workspace(app):
    """A membership row and a workspace are different things; deleting one must not cascade."""
    o = signup(app, "own7@x.com", ws="Agency7")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='own7@x.com'")
    _c, uid, wid, mid = _member(app, o, "own7@x.com", "gone7@x.com", "manager")
    own_ws = wid_of(app, "gone7@x.com")
    o.post("/team/remove", data=dict(mid=mid))
    assert _role_of(app, wid, uid) is None, "the owner could not remove a manager"
    assert dbq(app, "SELECT id FROM workspaces WHERE id=?", (own_ws,), one=True), \
        "removing a member deleted the workspace they own themselves"
