"""Subscriptions via Razorpay (INR, UPI AutoPay, cards). Demo mode lets you test plan changes locally without any payment gateway."""
import os, json, hmac, hashlib, datetime as dt
import requests
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, jsonify, abort
from sqlalchemy.exc import IntegrityError
import config as C
import db as D
import services as S
from db import q, ex, ins
from extensions import csrf

bp = Blueprint("billing", __name__)
API = "https://api.razorpay.com/v1"


def _rzp(method, path, **kw):
    r = requests.request(method, API + path, auth=(C.RAZORPAY_KEY_ID, C.RAZORPAY_KEY_SECRET), timeout=20, **kw)
    if r.status_code >= 400:
        raise RuntimeError(r.text[:300])
    return r.json()


def deck_payment_link(req_id, rupees, label, email="", phone=""):
    """A Razorpay payment link for one launch-plan request. Returns (short_url, link_id).

    Returns ("", "") when this server is not set up to take money - demo mode, or no keys. The
    caller records the request as unpaid and says so on the page; nothing is ever charged on a
    server that has not been deliberately switched to live billing.
    """
    if C.BILLING_MODE != "razorpay" or not (C.RAZORPAY_KEY_ID and C.RAZORPAY_KEY_SECRET):
        return "", ""
    body = {
        "amount": int(rupees) * 100,                 # Razorpay counts paise
        "currency": "INR",
        "accept_partial": False,
        "description": label[:255],
        "reference_id": f"deck-{req_id}",            # unique per request; Razorpay rejects a repeat
        "notify": {"sms": bool(phone), "email": bool(email)},
        "reminder_enable": True,
        "notes": {"deck_request": str(req_id)},      # comes back on the webhook
        "callback_url": S.app_url() + "/launch-deck",
        "callback_method": "get",
    }
    who = {}
    if email:
        who["email"] = email[:120]
    if phone:
        who["contact"] = phone[:20]
    if who:
        body["customer"] = who
    try:
        r = _rzp("POST", "/payment_links", json=body)
        return r.get("short_url", ""), r.get("id", "")
    except Exception:
        # A gateway that is down must not lose the request. The caller keeps it as unpaid with no
        # link, and the queue shows it so somebody can chase it by hand.
        S.log.exception("deck payment link failed")
        return "", ""


def _hmac(secret, msg):
    return hmac.new(secret.encode(), msg if isinstance(msg, bytes) else msg.encode(), hashlib.sha256).hexdigest()


def _ts_date(ts):
    try:
        return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).date().isoformat()
    except Exception:
        return ""


@bp.route("/billing")
@S.roles("owner", "admin")
def billing():
    ws = g.ws
    # Nothing is for sale in the prelaunch edition, so a page of plan cards with Subscribe buttons
    # would be a lie. It asks the pricing question instead, which is the thing worth learning.
    if C.PRELAUNCH:
        mine = q("SELECT message FROM feedback WHERE workspace_id=? AND kind='price' "
                 "ORDER BY id DESC LIMIT 1", (ws["id"],), one=True)
        return render_template("billing_prelaunch.html", said=(mine or {}).get("message", ""),
                               bands=C.PRICE_BANDS)
    seats = S.seats_used(ws["id"])
    return render_template("billing.html", plans=C.PLANS, mode=C.BILLING_MODE, key_id=C.RAZORPAY_KEY_ID, seats=seats, clients=S.clients_used(ws["id"]),
                           used=S.credits_used(ws["id"]), records=S.record_count(ws["id"]),
                           configured={k: bool(os.environ.get(C.PLANS[k].get("rzp_env", ""), "")) for k in C.PAID_PLANS})


@bp.route("/billing/worth", methods=["POST"])
def worth():
    """What they would pay. One answer per workspace, replaceable — a second thought is usually
    the more honest one, and keeping both would double-count the same person."""
    if not C.PRELAUNCH:
        abort(404)
    band = (request.form.get("band") or "").strip()
    if band not in C.PRICE_BANDS:
        flash("Pick one of the options and we will note it.")
        return redirect(url_for("billing.billing"))
    why = S.clean_text(request.form.get("why"), 600)
    ex("DELETE FROM feedback WHERE workspace_id=? AND kind='price'", (g.ws["id"],))
    ins("feedback", dict(workspace_id=g.ws["id"], user_id=g.user["id"], kind="price",
                         page=band, message=(band + (" — " + why if why else ""))))
    S.audit("price_said", band)
    flash("Thank you. That is genuinely useful — it is the hardest thing to guess from outside.")
    return redirect(url_for("billing.billing"))


@bp.route("/billing/subscribe/<plan>", methods=["POST"])
@S.roles("owner")
def subscribe(plan):
    if plan not in C.PAID_PLANS:
        abort(404)
    if plan in C.HIDDEN_PRICE and C.BILLING_MODE != "demo":     # demo mode lets you try every plan; real billing sends Agency buyers to the enquiry form
        return jsonify(error=f"{C.PLANS[plan]['name']} is set up with our team. Send an enquiry from the pricing page and we will come back with a quote."), 400
    ws, info = g.ws, C.PLANS[plan]
    cycle = "yearly" if (request.get_json(silent=True) or {}).get("cycle") == "yearly" else "monthly"
    seats, clients = S.seats_used(ws["id"]), S.clients_used(ws["id"])
    if seats > info["seats"]:
        return jsonify(error=f"You have {seats} team members but {info['name']} allows {info['seats']}. Remove members first."), 400
    if clients > info["clients"]:
        return jsonify(error=f"You have {clients} client-portal members but {info['name']} allows {info['clients']}. Remove some first."), 400
    if C.BILLING_MODE == "demo":
        ex("UPDATE workspaces SET plan=?, plan_status='active', period_end=?, cancel_at_period_end=0, pending_plan='' WHERE id=?",
           (plan, (S.today() + dt.timedelta(days=30)).isoformat(), ws["id"]))
        S.audit("plan_demo", plan)
        return jsonify(demo=True)
    if C.BILLING_MODE != "razorpay":
        return jsonify(error="Billing is not configured yet."), 400
    if ws["rzp_subscription_id"] and ws["plan_status"] in S.ACTIVE_STATUSES and ws["plan"] in C.PAID_PLANS:
        return jsonify(error="You already have an active subscription. Cancel it first (it stays active until the period ends) or email support to change plans."), 400
    env_name = info["rzp_env"] + ("_YEARLY" if cycle == "yearly" else "")
    plan_id = os.environ.get(env_name, "")
    if not plan_id:
        return jsonify(error=f"Razorpay plan ID for {info['name']} ({cycle}) is not set (env {env_name})."), 400
    try:
        sub = _rzp("POST", "/subscriptions", json={"plan_id": plan_id, "total_count": 120, "customer_notify": 1,
                                                   "notes": {"workspace_id": str(ws["id"]), "plan": plan}})
    except Exception as e:
        return jsonify(error="Could not start checkout: " + str(e)), 502
    ex("UPDATE workspaces SET rzp_subscription_id=?, pending_plan=? WHERE id=?", (sub["id"], plan, ws["id"]))
    return jsonify(key_id=C.RAZORPAY_KEY_ID, subscription_id=sub["id"], name=C.APP_NAME, description=f"{info['name']} plan", email=g.user["email"])


@bp.route("/billing/verify", methods=["POST"])
@S.roles("owner")
def verify():
    d = request.get_json(silent=True) or request.form
    pid, sid, sig = d.get("razorpay_payment_id", ""), d.get("razorpay_subscription_id", ""), d.get("razorpay_signature", "")
    if not (C.RAZORPAY_KEY_SECRET and pid and sid and sig) or sid != g.ws["rzp_subscription_id"]:
        return jsonify(error="Invalid payment response."), 400
    if not hmac.compare_digest(_hmac(C.RAZORPAY_KEY_SECRET, f"{pid}|{sid}"), sig):
        return jsonify(error="Signature mismatch."), 400
    ex("UPDATE workspaces SET plan=CASE WHEN pending_plan!='' THEN pending_plan ELSE plan END, plan_status='active', period_end=?, pending_plan='', cancel_at_period_end=0 WHERE id=?",
       ((S.today() + dt.timedelta(days=31)).isoformat(), g.ws["id"]))
    S.audit("subscribed", pid)
    return jsonify(ok=True)


@bp.route("/billing/cancel", methods=["POST"])
@S.roles("owner")
def cancel():
    ws = g.ws
    if S.plan_key(ws) not in C.PAID_PLANS:
        flash("There is no paid subscription to cancel.")
        return redirect(url_for("billing.billing"))
    if C.BILLING_MODE == "demo":
        ex("UPDATE workspaces SET plan_status='cancelled', period_end=?, cancel_at_period_end=1 WHERE id=?", ((S.today() - dt.timedelta(days=1)).isoformat(), ws["id"]))  # demo: ends immediately
    elif ws["rzp_subscription_id"]:
        try:
            _rzp("POST", f"/subscriptions/{ws['rzp_subscription_id']}/cancel", json={"cancel_at_cycle_end": 1})
        except Exception as e:
            flash("Could not cancel: " + str(e))
            return redirect(url_for("billing.billing"))
        ex("UPDATE workspaces SET cancel_at_period_end=1 WHERE id=?", (ws["id"],))
    S.audit("cancel_requested")
    flash("Cancellation scheduled. Your plan stays active until the end of the paid period.")
    return redirect(url_for("billing.billing"))


@bp.route("/billing/resume", methods=["POST"])
@S.roles("owner")
def resume():
    """Undo a cancellation - the way back that was missing.

    Demo mode simply switches the plan back on. With Razorpay there are two different
    situations and it is worth being straight about both: a *paused* subscription can be
    resumed through the API, but a cancellation that is already scheduled cannot be
    withdrawn, so the honest answer there is to say so and send the owner to the plan
    cards to start a fresh one. Either way nothing in the workspace is ever deleted.
    """
    ws = g.ws
    if not (ws["cancel_at_period_end"] or ws["plan_status"] in ("cancelled", "completed", "paused")):
        flash("Nothing to bring back - your plan is already running.")
        return redirect(url_for("billing.billing"))
    if C.BILLING_MODE == "demo":
        ex("UPDATE workspaces SET plan_status='active', period_end=?, cancel_at_period_end=0 WHERE id=?",
           ((S.today() + dt.timedelta(days=30)).isoformat(), ws["id"]))
        S.audit("subscription_resumed")
        flash("Your plan is back on. Nothing was lost.")
        return redirect(url_for("billing.billing"))
    if ws["rzp_subscription_id"] and ws["plan_status"] == "paused":
        try:
            _rzp("POST", f"/subscriptions/{ws['rzp_subscription_id']}/resume", json={"resume_at": "now"})
        except Exception as e:
            flash("Could not bring the plan back: " + str(e))
            return redirect(url_for("billing.billing"))
        ex("UPDATE workspaces SET plan_status='active', cancel_at_period_end=0 WHERE id=?", (ws["id"],))
        S.audit("subscription_resumed")
        flash("Your plan is back on.")
        return redirect(url_for("billing.billing"))
    flash("Razorpay cannot undo a cancellation once it is scheduled. Choose your plan below to start again - everything in your workspace stays exactly where it is.")
    return redirect(url_for("billing.billing", restart=1))


STATUS_MAP = {"subscription.activated": "active", "subscription.charged": "active", "subscription.resumed": "active", "subscription.authenticated": "authenticated",
              "subscription.pending": "pending", "subscription.halted": "halted", "subscription.cancelled": "cancelled",
              "subscription.completed": "completed", "subscription.paused": "paused"}


@bp.route("/webhooks/razorpay", methods=["POST"])
@csrf.exempt
def webhook():
    body = request.get_data()
    sig = request.headers.get("X-Razorpay-Signature", "")
    if not C.RAZORPAY_WEBHOOK_SECRET or not hmac.compare_digest(_hmac(C.RAZORPAY_WEBHOOK_SECRET, body), sig):
        return "bad signature", 400
    ev = json.loads(body or b"{}")
    typ, eid = ev.get("event", ""), request.headers.get("X-Razorpay-Event-Id", "")
    if eid:
        try:
            ins("webhook_events", dict(event_id=eid, type=typ))
        except IntegrityError:
            D.conn().rollback()
            return "duplicate", 200
    # A paid launch-plan link. This is what moves a request from "not paid" into the work queue,
    # so it is handled before the subscription events and returns on its own: a payment link is
    # not a subscription and must not fall through into that branch.
    if typ in ("payment_link.paid", "payment_link.partially_paid"):
        link = ev.get("payload", {}).get("payment_link", {}).get("entity", {})
        rid = (link.get("notes") or {}).get("deck_request") or ""
        ref = str(link.get("id") or "")
        row = None
        if str(rid).isdigit():
            row = q("SELECT * FROM deck_requests WHERE id=?", (int(rid),), one=True)
        if row is None and ref:
            row = q("SELECT * FROM deck_requests WHERE pay_ref=?", (ref,), one=True)
        if row is None:
            return "ok", 200                      # a link for something else, or already gone
        if not row["paid"]:
            # status only moves out of 'unpaid': a request already being worked on, or finished,
            # must not be dragged back to the start by a late or replayed webhook.
            new_status = "new" if row["status"] == "unpaid" else row["status"]
            ex("UPDATE deck_requests SET paid=1, status=?, paid_at=?, pay_ref=? WHERE id=?",
               (new_status, S.now_ist().strftime("%Y-%m-%d %H:%M"), ref or row["pay_ref"], row["id"]))
            S.audit("deck_paid", f"#{row['id']} ₹{row['amount']}", wid=row["workspace_id"], uid=0)
        return "ok", 200

    sub = ev.get("payload", {}).get("subscription", {}).get("entity", {})
    ws = q("SELECT * FROM workspaces WHERE rzp_subscription_id=?", (sub.get("id", ""),), one=True) if sub.get("id") else None
    if ws and typ in STATUS_MAP:
        status = STATUS_MAP[typ]
        end = _ts_date(sub.get("current_end")) or ws["period_end"]
        new_plan = ws["pending_plan"] if (status == "active" and ws["pending_plan"]) else ws["plan"]
        ex("UPDATE workspaces SET plan_status=?, period_end=?, plan=?, pending_plan=CASE WHEN ?='active' THEN '' ELSE pending_plan END WHERE id=?",
           (status, end, new_plan, status, ws["id"]))
        S.audit("billing_" + status, typ, wid=ws["id"], uid=0)
    return "ok", 200
