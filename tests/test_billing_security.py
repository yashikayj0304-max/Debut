"""Nobody gets a paid plan without paying for it.

The payment webhook is the one endpoint that hands out paid plans and is, by necessity, exempt from
CSRF and open to the internet. Its only defence is the signature. The handler gets this right today:
a timing-safe HMAC, and a secret that is missing fails closed. Neither of those is pinned by a test,
and both are the kind of thing a later refactor flips by accident — "fail open when no secret is
configured so staging works" is a one-line change that silently gives every plan away.

These tests also cover the two ways a correct signature check still loses money: a replayed event
granting a second period, and a webhook for someone else's subscription moving this workspace.
"""
import hashlib
import hmac
import json

import config as C
from conftest import dbq, dbx, signup

SECRET = "whsec-for-tests"


def _sig(body, secret=SECRET):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _event(sub_id, event="subscription.activated", current_end=1893456000):
    return json.dumps({
        "event": event,
        "payload": {"subscription": {"entity": {"id": sub_id, "current_end": current_end}}},
    }).encode()


def _post(app, body, sig=None, event_id="evt_1"):
    c = app.test_client()
    return c.post("/webhooks/razorpay", data=body, headers={
        "X-Razorpay-Signature": _sig(body) if sig is None else sig,
        "X-Razorpay-Event-Id": event_id,
        "Content-Type": "application/json",
    })


def _ws_on_a_pending_upgrade(app, email="payer@x.com", sub="sub_real_1"):
    signup(app, email)
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='free', pending_plan='agency', rzp_subscription_id=?"
             " WHERE owner_id=(SELECT id FROM users WHERE email=?)", (sub, email))
    return dbq(app, "SELECT * FROM workspaces WHERE rzp_subscription_id=?", (sub,), one=True)


def test_a_forged_webhook_grants_nothing(app, monkeypatch):
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    ws = _ws_on_a_pending_upgrade(app)
    body = _event("sub_real_1")

    assert _post(app, body, sig="deadbeef").status_code == 400
    assert _post(app, body, sig="").status_code == 400
    assert _post(app, body, sig=_sig(body, "the-wrong-secret")).status_code == 400

    after = dbq(app, "SELECT plan, plan_status FROM workspaces WHERE id=?", (ws["id"],), one=True)
    assert after["plan"] == "free" and after["plan_status"] == "free", "a forged webhook changed the plan"


def test_a_missing_secret_fails_closed(app, monkeypatch):
    """Deploying without RAZORPAY_WEBHOOK_SECRET must refuse everything, not accept everything."""
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", "")
    ws = _ws_on_a_pending_upgrade(app, "nosecret@x.com", "sub_real_2")
    body = _event("sub_real_2")
    # Every shape of request, including one carrying a signature computed with an empty secret.
    for sig in (None, "", "deadbeef", _sig(body, "")):
        assert _post(app, body, sig=sig).status_code == 400, "the webhook accepted a request with no secret set"
    after = dbq(app, "SELECT plan, plan_status FROM workspaces WHERE id=?", (ws["id"],), one=True)
    assert after["plan"] == "free" and after["plan_status"] == "free"


def test_a_properly_signed_webhook_does_grant_the_plan(app, monkeypatch):
    """The counterpart: the check must not be so strict that real payments fail."""
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    ws = _ws_on_a_pending_upgrade(app, "good@x.com", "sub_real_3")
    r = _post(app, _event("sub_real_3"), event_id="evt_good_1")
    assert r.status_code == 200
    after = dbq(app, "SELECT plan, plan_status, pending_plan FROM workspaces WHERE id=?", (ws["id"],), one=True)
    assert after["plan"] == "agency", "a real payment did not grant the plan"
    assert after["plan_status"] == "active"
    assert not after["pending_plan"], "pending_plan was not cleared, so a later event could re-apply it"


def test_the_same_event_replayed_is_ignored(app, monkeypatch):
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    ws = _ws_on_a_pending_upgrade(app, "replay@x.com", "sub_real_4")
    body = _event("sub_real_4")
    first = _post(app, body, event_id="evt_same")
    assert first.status_code == 200
    second = _post(app, body, event_id="evt_same")
    assert second.status_code == 200 and b"duplicate" in second.data, "a replayed event was processed again"
    assert dbq(app, "SELECT COUNT(*) n FROM webhook_events WHERE event_id='evt_same'", one=True)["n"] == 1


def test_a_webhook_for_another_subscription_moves_nobody(app, monkeypatch):
    """A correctly signed event for a subscription id this server does not know must do nothing."""
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    ws = _ws_on_a_pending_upgrade(app, "bystander@x.com", "sub_real_5")
    r = _post(app, _event("sub_belongs_to_someone_else"), event_id="evt_other")
    assert r.status_code == 200
    after = dbq(app, "SELECT plan, plan_status FROM workspaces WHERE id=?", (ws["id"],), one=True)
    assert after["plan"] == "free" and after["plan_status"] == "free", "another subscription's event moved this workspace"


def test_a_cancelled_subscription_does_not_keep_the_paid_plan(app, monkeypatch):
    monkeypatch.setattr(C, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    signup(app, "quit@x.com")
    dbx(app, "UPDATE workspaces SET plan='agency', plan_status='active', pending_plan='', rzp_subscription_id='sub_real_6'"
             " WHERE owner_id=(SELECT id FROM users WHERE email='quit@x.com')")
    wid = dbq(app, "SELECT id FROM workspaces WHERE rzp_subscription_id='sub_real_6'", one=True)["id"]
    r = _post(app, _event("sub_real_6", event="subscription.cancelled"), event_id="evt_cancel")
    assert r.status_code == 200
    after = dbq(app, "SELECT plan_status FROM workspaces WHERE id=?", (wid,), one=True)
    assert after["plan_status"] != "active", "a cancelled subscription still reads as active"


def test_a_member_cannot_change_the_plan_themselves(app):
    """Nothing in the app may set a plan except the signed webhook and the owner's checkout."""
    o = signup(app, "owner9@x.com")
    dbx(app, "UPDATE users SET email_verified=1 WHERE email='owner9@x.com'")
    wid = dbq(app, "SELECT id FROM workspaces WHERE owner_id=(SELECT id FROM users WHERE email='owner9@x.com')", one=True)["id"]
    before = dbq(app, "SELECT plan FROM workspaces WHERE id=?", (wid,), one=True)["plan"]
    for payload in ({"plan": "agency"}, {"plan_status": "active"}, {"plan": "agency", "plan_status": "active"}):
        for path in ("/billing", "/billing/subscribe", "/account", "/workspace/settings"):
            o.post(path, data=payload)
    after = dbq(app, "SELECT plan FROM workspaces WHERE id=?", (wid,), one=True)["plan"]
    assert after == before, f"posting a plan to an ordinary form changed it: {before} -> {after}"
