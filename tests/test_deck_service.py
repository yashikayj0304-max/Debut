"""The Launch Deck as a service (LAUNCH_DECK_MODE=service).

Two things have to hold, and the second is the one worth testing:

1. In service mode the page offers templates and a request form, and the request lands somewhere a
   person will see it.
2. Switching the mode changes nothing else. The deck builder, its API call, the fan-out onto the
   calendar, the plan page and the share link are all still there, because whoever fulfils a
   request uses exactly those, inside the customer's own workspace.

C.DECK_SERVICE is read at request time by the routes, so the mode is switched here with
monkeypatch rather than by re-importing the app. The menu labels in hubs.py are decided at import
and are checked through grouped()/the constant instead of through a page.
"""
import config as C
import services as S
import pytest
from conftest import signup, dbq, dbx, wid_of


def service(monkeypatch, on=True, price=None, requests=True):
    monkeypatch.setattr(C, "DECK_SERVICE", on)
    monkeypatch.setattr(C, "LAUNCH_DECK_MODE", "service" if on else "auto")
    # The "built for you" form ships CLOSED (config: DECK_REQUESTS=0) because a person has to
    # answer it. Tests of the request flow are testing what happens when it is open, so they
    # open it; the test that the closed page is right sets it back to False itself.
    monkeypatch.setattr(C, "DECK_REQUESTS", requests)
    if price is not None:
        monkeypatch.setattr(C, "DECK_PRICE", price)


def free(monkeypatch):
    """Service mode with no charge - the shape it had before there was a price, still supported
    by DECK_PRICE=0 and still worth testing, because that is what a free trial of the service
    would run as."""
    service(monkeypatch, price=0)


def paid(app, email):
    """A real paid plan, not the trial: 'growth' is not a plan key, and plan_key() quietly treats
    an unknown one as free - which is how the first draft of these tests passed nothing."""
    dbx(app, "UPDATE workspaces SET plan='starter', plan_status='active', trial_ends='' WHERE id=?",
        (wid_of(app, email),))
    assert "launch_deck" in C.PLANS["starter"]["features"]


# ---- the mode switch itself ---------------------------------------------------------------

def test_auto_mode_still_builds_on_the_spot(app, monkeypatch):
    # Set explicitly. What the default RESOLVES to, across editions and with or without a key,
    # is checked in test_prelaunch.py with a fresh interpreter per case.
    service(monkeypatch, on=False)
    o = signup(app, "dsv-auto@x.com")
    page = o.get("/launch-deck").data.decode()
    assert "Build my deck" in page                       # the builder, untouched
    assert "Send this to us" not in page
    # and the request route does not exist at all in this mode
    assert o.post("/launch-deck/request", data=dict(name="Thing")).status_code == 404


# Asserts the ₹ price is shown; the prelaunch edition charges nothing.
@pytest.mark.launch_only
def test_service_mode_swaps_the_builder_for_templates_and_a_form(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "dsv-svc@x.com")
    page = o.get("/launch-deck").data.decode()
    assert "Build my deck" not in page                   # the self-serve generator is gone
    assert "Use this" in page
    # With DECK_PRICE at 0 the plan is free and the page says nothing about money at all;
    # with a price set it has to say the amount rather than leave it to be discovered.
    if C.DECK_PRICE:
        assert f"\u20b9{C.DECK_PRICE}" in page
    else:
        assert "\u20b90" not in page, "a free plan should not advertise a price of zero"
    assert C.DECK_SLA in page                            # the promise is shown, not implied
    assert "Diwali campaign" in page and "Christmas gifting" in page


def test_the_sla_wording_lives_in_exactly_one_place(app, monkeypatch):
    """Changing the promise must be one environment variable, not a hunt through templates."""
    service(monkeypatch)
    monkeypatch.setattr(C, "DECK_SLA", "by this time tomorrow")
    o = signup(app, "dsv-sla@x.com")
    paid(app, "dsv-sla@x.com")
    page = o.get("/launch-deck").data.decode()
    assert "by this time tomorrow" in page and "within 1 hour" not in page
    r = o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    assert "by this time tomorrow" in r.data.decode()


# ---- sending a request ---------------------------------------------------------------------

def test_a_request_is_stored_and_emailed(app, monkeypatch, mails):
    free(monkeypatch)
    o = signup(app, "dsv-req@x.com")
    paid(app, "dsv-req@x.com")
    r = o.post("/launch-deck/request", data=dict(
        name="Glow Serum", one_line="vitamin C face serum", launch_date="2026-12-20",
        channel="Instagram", contact="98765 43210", notes="Do not mention the old pricing."),
        follow_redirects=True)
    assert C.DECK_SLA in r.data.decode()
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["name"] == "Glow Serum" and row["status"] == "new" and row["plan_id"] == 0
    assert row["launch_date"] == "2026-12-20" and row["contact"] == "98765 43210"
    assert row["workspace_id"] == wid_of(app, "dsv-req@x.com")
    assert any("Launch plan request" in m[1] for m in mails), "nobody was told a request arrived"


def test_a_request_needs_something_to_launch(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "dsv-empty@x.com")
    paid(app, "dsv-empty@x.com")
    r = o.post("/launch-deck/request", data=dict(name="  "), follow_redirects=True)
    assert "what you are launching" in r.data.decode()
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0


def test_a_rubbish_launch_date_is_dropped_not_stored(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "dsv-date@x.com")
    paid(app, "dsv-date@x.com")
    o.post("/launch-deck/request", data=dict(name="Thing", launch_date="not-a-date"),
           follow_redirects=True)
    assert dbq(app, "SELECT launch_date FROM deck_requests", one=True)["launch_date"] == ""


def test_only_one_open_request_at_a_time(app, monkeypatch):
    """A double tap on a phone sent two, and the queue showed the same job twice."""
    service(monkeypatch)
    o = signup(app, "dsv-dupe@x.com")
    paid(app, "dsv-dupe@x.com")
    o.post("/launch-deck/request", data=dict(name="First"), follow_redirects=True)
    r = o.post("/launch-deck/request", data=dict(name="Second"), follow_redirects=True)
    assert "already have a request" in r.data.decode()
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 1
    # once it is delivered, they can ask for the next one
    dbx(app, "UPDATE deck_requests SET status='done'")
    o.post("/launch-deck/request", data=dict(name="Third"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 2


@pytest.mark.launch_only
def test_having_it_built_for_you_is_the_paid_part_the_templates_are_not(app, monkeypatch):
    """A free signup can use every template, but cannot spend a person's afternoon."""
    service(monkeypatch)
    o = signup(app, "dsv-free@x.com")
    dbx(app, "UPDATE workspaces SET plan='free', plan_status='active', trial_ends=''")
    page = o.get("/launch-deck").data.decode()
    assert "Use this" in page and "on paid plans" in page
    r = o.post("/launch-deck/request", data=dict(name="Thing"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0
    assert "paid plans" in r.data.decode()
    # the free plan can still build a template's whole campaign
    r = o.post("/templates/use/christmas", data=dict(date="2026-12-25"), follow_redirects=True)
    assert "on your calendar" in r.data.decode()


def test_the_demo_cannot_put_a_job_in_a_real_persons_queue(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "demo-x@demo.debut.invalid")
    paid(app, "demo-x@demo.debut.invalid")
    page = o.get("/launch-deck").data.decode()
    assert "Send this to us" not in page and "read-only demo" in page
    assert "Use this" in page                             # templates still work in the demo
    # Blocked before the route runs, by the global demo write guard in app.py. The route has its
    # own check too, but this is the one a demo visitor meets.
    assert o.post("/launch-deck/request", data=dict(name="Imaginary thing")).status_code == 403
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0


def test_a_viewer_cannot_send_a_request(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "dsv-view@x.com")
    paid(app, "dsv-view@x.com")
    dbx(app, "UPDATE memberships SET role='viewer'")
    assert o.post("/launch-deck/request", data=dict(name="Thing")).status_code == 403
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0


def test_the_customer_can_see_where_their_request_is(app, monkeypatch):
    free(monkeypatch)
    o = signup(app, "dsv-track@x.com")
    paid(app, "dsv-track@x.com")
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    assert "We are on it" in o.get("/launch-deck").data.decode()
    dbx(app, "UPDATE deck_requests SET status='working'")
    assert "building your plan now" in o.get("/launch-deck").data.decode()
    dbx(app, "UPDATE deck_requests SET status='done'")
    page = o.get("/launch-deck").data.decode()
    assert "We are on it" not in page and "Delivered" in page


# ---- the queue ------------------------------------------------------------------------------

def _admin(app, email="boss@x.com"):
    o = signup(app, email)
    import config as C2
    dbx(app, "UPDATE users SET email_verified=1, totp_on=1 WHERE email=?", (email,))
    return o


def test_the_queue_is_invisible_to_everyone_but_the_platform_owner(app, monkeypatch):
    service(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    stranger = signup(app, "dsv-nosy@x.com")
    assert stranger.get("/admin/deck-queue").status_code == 404
    assert stranger.post("/admin/deck-queue/1/status", data=dict(status="done")).status_code == 404


def test_the_queue_lists_what_is_waiting_and_can_move_it(app, monkeypatch):
    free(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "dsv-cust@x.com")
    paid(app, "dsv-cust@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum", notes="No old pricing."),
              follow_redirects=True)
    boss = _admin(app)
    page = boss.get("/admin/deck-queue").data.decode()
    assert "Glow Serum" in page and "No old pricing." in page
    assert "Paid, waiting on you" in page
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    boss.post(f"/admin/deck-queue/{rid}/status", data=dict(status="working"))
    assert dbq(app, "SELECT status FROM deck_requests", one=True)["status"] == "working"
    assert boss.post(f"/admin/deck-queue/{rid}/status", data=dict(status="nonsense")).status_code == 400


def test_marking_it_delivered_links_the_plan_that_was_actually_built(app, monkeypatch):
    """The queue must not be able to claim a plan exists when none does."""
    service(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "dsv-link@x.com")
    paid(app, "dsv-link@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    boss = _admin(app)
    # delivered with nothing built: no plan to point at, and it says so rather than inventing one
    boss.post(f"/admin/deck-queue/{rid}/status", data=dict(status="done"))
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["status"] == "done" and row["plan_id"] == 0 and row["done_at"]
    assert "no plan found" in boss.get("/admin/deck-queue").data.decode()
    # now a plan exists in their workspace, and re-delivering picks it up
    wid = wid_of(app, "dsv-link@x.com")
    dbx(app, "INSERT INTO gtm_plans (workspace_id, name) VALUES (?, ?)", (wid, "Glow Serum launch"))
    boss.post(f"/admin/deck-queue/{rid}/status", data=dict(status="done"))
    assert dbq(app, "SELECT plan_id FROM deck_requests", one=True)["plan_id"]


def test_one_workspaces_plan_is_never_linked_to_anothers_request(app, monkeypatch):
    service(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    a = signup(app, "dsv-a@x.com", ws="A Co")
    paid(app, "dsv-a@x.com")
    a.post("/launch-deck/request", data=dict(name="A thing"), follow_redirects=True)
    # a newer plan in a DIFFERENT workspace must not be what gets linked
    other = signup(app, "dsv-b@x.com", ws="B Co")
    dbx(app, "INSERT INTO gtm_plans (workspace_id, name) VALUES (?, ?)",
        (wid_of(app, "dsv-b@x.com"), "B Co plan"))
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    _admin(app).post(f"/admin/deck-queue/{rid}/status", data=dict(status="done"))
    assert dbq(app, "SELECT plan_id FROM deck_requests", one=True)["plan_id"] == 0


# ---- the ₹50 a plan --------------------------------------------------------------------

def test_with_no_gateway_a_request_is_recorded_as_owing_not_quietly_done_for_free(app, monkeypatch, mails):
    """A server with a price set but no Razorpay must not silently hand out free work, and must
    not silently swallow the request either. It records what is owed and says so."""
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    o = signup(app, "pay-none@x.com")
    paid(app, "pay-none@x.com")
    r = o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    assert "not switched on" in r.data.decode() and "50" in r.data.decode()
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["status"] == "unpaid" and row["paid"] == 0 and row["amount"] == 50
    assert not row["pay_link"]
    # the email still goes out: an unpaid request is the one most worth chasing
    assert any("Launch plan request" in m[1] for m in mails)
    assert any("OWING" in m[2] for m in mails)


def test_an_unpaid_request_is_not_in_the_work_queue(app, monkeypatch):
    """The whole point of charging. Doing an unpaid one is giving the plan away."""
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "pay-queue@x.com")
    paid(app, "pay-queue@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    boss = _admin(app)
    page = boss.get("/admin/deck-queue").data.decode()
    assert "Asked, but not paid for" in page and "Glow Serum" in page
    assert "build these yet" in page
    # and it is NOT in the paid list: the section that says "waiting on you" must be empty
    paid_section = page.split(">Paid, waiting on you</h2>")[1].split("<h2")[0]
    assert "Glow Serum" not in paid_section and "Nothing waiting" in paid_section


def test_paying_moves_it_into_the_queue(app, monkeypatch):
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "razorpay")
    monkeypatch.setattr(C, "RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setattr(C, "RAZORPAY_KEY_SECRET", "secret")
    import billing as BILL
    monkeypatch.setattr(BILL, "_rzp", lambda m, p, **kw: dict(short_url="https://rzp.io/i/abc", id="plink_1"))
    o = signup(app, "pay-ok@x.com")
    paid(app, "pay-ok@x.com")
    r = o.post("/launch-deck/request", data=dict(name="Glow Serum", contact="9876543210"))
    assert r.status_code == 302 and "rzp.io" in r.headers["Location"], "not sent to pay"
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["status"] == "unpaid" and row["pay_link"] == "https://rzp.io/i/abc"
    assert row["pay_ref"] == "plink_1"
    _webhook(app, monkeypatch, row["id"], "plink_1")
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["paid"] == 1 and row["status"] == "new" and row["paid_at"]


def _webhook(app, monkeypatch, rid, link_id, event="payment_link.paid"):
    import json, hmac, hashlib
    import config as C2
    monkeypatch.setattr(C2, "RAZORPAY_WEBHOOK_SECRET", "whsec")
    body = json.dumps(dict(event=event, payload=dict(payment_link=dict(entity=dict(
        id=link_id, notes={"deck_request": str(rid)}))))).encode()
    sig = hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
    return app.test_client().post("/webhooks/razorpay", data=body,
                                  content_type="application/json",
                                  headers={"X-Razorpay-Signature": sig,
                                           "X-Razorpay-Event-Id": f"evt-{rid}-{event}"})


def test_a_replayed_payment_webhook_cannot_drag_finished_work_back_to_the_start(app, monkeypatch):
    """Razorpay retries. A webhook arriving late must not reset a plan already delivered."""
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    o = signup(app, "pay-replay@x.com")
    paid(app, "pay-replay@x.com")
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    dbx(app, "UPDATE deck_requests SET status='done', pay_ref='plink_9' WHERE id=?", (rid,))
    _webhook(app, monkeypatch, rid, "plink_9")
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["status"] == "done", "a late webhook reopened finished work"
    assert row["paid"] == 1
    # and a second delivery of the same event changes nothing further
    _webhook(app, monkeypatch, rid, "plink_9")
    assert dbq(app, "SELECT status FROM deck_requests", one=True)["status"] == "done"


def test_a_webhook_for_something_else_is_ignored_quietly(app, monkeypatch):
    service(monkeypatch, price=50)
    signup(app, "pay-other@x.com")
    r = _webhook(app, monkeypatch, 99999, "plink_unknown")
    assert r.status_code == 200
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0


def test_an_abandoned_payment_does_not_lock_them_out_for_ever(app, monkeypatch):
    """An unpaid request counts as open, so without a way to drop it a customer who closed the
    payment page could never ask for anything again."""
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    o = signup(app, "pay-stuck@x.com")
    paid(app, "pay-stuck@x.com")
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    assert "Cancel this request" in o.get("/launch-deck").data.decode()
    o.post(f"/launch-deck/request/{rid}/cancel", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0
    o.post("/launch-deck/request", data=dict(name="Second go"), follow_redirects=True)
    assert dbq(app, "SELECT name FROM deck_requests", one=True)["name"] == "Second go"


def test_paid_work_cannot_be_cancelled_away_by_the_customer(app, monkeypatch):
    service(monkeypatch, price=50)
    monkeypatch.setattr(C, "BILLING_MODE", "demo")
    o = signup(app, "pay-keep@x.com")
    paid(app, "pay-keep@x.com")
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    dbx(app, "UPDATE deck_requests SET paid=1, status='working' WHERE id=?", (rid,))
    o.post(f"/launch-deck/request/{rid}/cancel", follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 1
    # and nobody else's, paid or not
    other = signup(app, "pay-nosy@x.com", ws="Other Co")
    assert other.post(f"/launch-deck/request/{rid}/cancel").status_code == 404


def test_no_price_means_no_payment_step_at_all(app, monkeypatch):
    free(monkeypatch)
    o = signup(app, "pay-free@x.com")
    paid(app, "pay-free@x.com")
    r = o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    assert "not switched on" not in r.data.decode()
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["status"] == "new" and row["paid"] == 1 and row["amount"] == 0


def test_the_owner_sees_a_count_wherever_they_are_and_a_customer_never_does(app, monkeypatch):
    """Email is the obvious way to hear about a request and the one that fails silently when
    SMTP is not set up, so the count has to live somewhere she cannot miss it."""
    free(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "badge-cust@x.com")
    paid(app, "badge-cust@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    boss = _admin(app)
    for page in ("/app", "/calendar", "/m/tasks"):
        assert "1 launch plan waiting" in boss.get(page).data.decode(), page
    assert "launch plan waiting" not in cust.get("/app").data.decode()
    # it counts work, not money owed
    dbx(app, "UPDATE deck_requests SET status='unpaid', paid=0")
    assert "launch plan waiting" not in boss.get("/app").data.decode()


# ---- the five on-demand generators, switched the same way --------------------------------

FIVE = ("gtm_plan", "competitor", "report", "event_plan", "problem_assessment")


def test_auto_mode_still_generates_the_five(app, monkeypatch):
    """They are the only other places in the app a customer can spend money, so what they do in
    each mode is worth pinning down. In auto mode the endpoint reaches the paywall, not a refusal."""
    service(monkeypatch, on=False)
    o = signup(app, "five-auto@x.com")
    paid(app, "five-auto@x.com")
    r = o.post("/api/ai", json=dict(task="gtm_plan", product="Glow Serum"))
    body = r.get_json() or {}
    assert not body.get("service"), "auto mode must not refuse with the service message"


def test_service_mode_refuses_every_one_of_the_five_at_the_endpoint(app, monkeypatch):
    """Hiding the button is not enough: a stale tab or a saved fetch would still start a paid
    call. The endpoint itself has to refuse, before any credit is counted."""
    service(monkeypatch)
    o = signup(app, "five-svc@x.com")
    paid(app, "five-svc@x.com")
    for task in FIVE:
        r = o.post("/api/ai", json=dict(task=task, product="Glow Serum"))
        body = r.get_json() or {}
        assert r.status_code == 404, task
        assert body.get("service") and C.DECK_SLA in body.get("error", ""), task
    assert dbq(app, "SELECT COUNT(*) c FROM ai_usage", one=True)["c"] == 0, "a credit was spent"


def test_service_mode_offers_the_five_as_requests(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "five-page@x.com")
    paid(app, "five-page@x.com")
    page = o.get("/ai").data.decode()
    assert "Generate" not in page and "Ask us for this" in page and C.DECK_SLA in page
    r = o.post("/ai/request", data=dict(kind="report", name="November numbers",
                                        audience="me", extra="Sales dropped after Diwali."),
               follow_redirects=True)
    assert C.DECK_SLA in r.data.decode()
    row = dbq(app, "SELECT * FROM deck_requests", one=True)
    assert row["kind"] == "report" and row["name"] == "November numbers"
    assert "Sales dropped after Diwali." in row["notes"]


def test_a_request_for_something_that_is_not_one_of_the_five_is_refused(app, monkeypatch):
    service(monkeypatch)
    o = signup(app, "five-bad@x.com")
    paid(app, "five-bad@x.com")
    for kind in ("calendar", "research_market", "", "deck", "../etc"):
        assert o.post("/ai/request", data=dict(kind=kind, name="x")).status_code == 400, kind
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests", one=True)["c"] == 0


def test_the_deck_and_a_report_can_be_open_at_the_same_time(app, monkeypatch):
    """One open request per KIND, not one per workspace - otherwise asking for a report would
    block asking for a launch plan, which is two different people's jobs."""
    service(monkeypatch)
    o = signup(app, "five-both@x.com")
    paid(app, "five-both@x.com")
    o.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    o.post("/ai/request", data=dict(kind="report", name="November numbers"), follow_redirects=True)
    o.post("/ai/request", data=dict(kind="competitor", name="Local rivals"), follow_redirects=True)
    kinds = {r["kind"] for r in dbq(app, "SELECT kind FROM deck_requests")}
    assert kinds == {"deck", "report", "competitor"}
    # but not two of the same kind
    o.post("/ai/request", data=dict(kind="report", name="December numbers"), follow_redirects=True)
    assert dbq(app, "SELECT COUNT(*) c FROM deck_requests WHERE kind='report'", one=True)["c"] == 1


def test_a_written_request_is_never_linked_to_a_launch_plan(app, monkeypatch):
    """Only a deck request has a plan to point at. A report marked done must not borrow one."""
    service(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "five-link@x.com")
    paid(app, "five-link@x.com")
    cust.post("/ai/request", data=dict(kind="report", name="November numbers"), follow_redirects=True)
    wid = wid_of(app, "five-link@x.com")
    dbx(app, "INSERT INTO gtm_plans (workspace_id, name) VALUES (?, ?)", (wid, "Unrelated plan"))
    rid = dbq(app, "SELECT id FROM deck_requests", one=True)["id"]
    boss = _admin(app)
    boss.post(f"/admin/deck-queue/{rid}/status", data=dict(status="done"))
    assert dbq(app, "SELECT plan_id FROM deck_requests", one=True)["plan_id"] == 0
    assert "report" in boss.get("/admin/deck-queue").data.decode()


def test_with_no_api_key_service_mode_costs_nothing_anywhere(app, monkeypatch):
    """The whole point of the switch: with no key set, no route in the app calls the API."""
    service(monkeypatch)
    monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
    o = signup(app, "five-nokey@x.com")
    paid(app, "five-nokey@x.com")
    import views as V
    def boom(*a, **k):
        raise AssertionError("the app called the Anthropic API with no key and service mode on")
    monkeypatch.setattr(V, "claude_call", boom)
    for task in FIVE:
        o.post("/api/ai", json=dict(task=task, product="x"))
    o.post("/launch-deck/write", json=dict(brief="x", pieces=[dict(label="a")]))
    o.post("/api/ask", json=dict(q="what should I post?"))
    assert dbq(app, "SELECT COUNT(*) c FROM ai_usage", one=True)["c"] == 0


def test_the_builder_stays_open_to_whoever_fulfils_the_request(app, monkeypatch):
    """Service mode hides the generator from customers, not from the person doing the work -
    otherwise the only way to fulfil a request would be to turn the mode off for everybody."""
    service(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "bld-cust@x.com")
    paid(app, "bld-cust@x.com")
    # a customer cannot reach the builder by guessing the parameter
    assert "Build my deck" not in cust.get("/launch-deck?build=1").data.decode()
    assert (cust.post("/api/ai", json=dict(task="report")).get_json() or {}).get("service")
    # the platform owner can, in their own workspace and in a customer's
    boss = _admin(app)
    assert "Build my deck" in boss.get("/launch-deck?build=1").data.decode()
    assert not (boss.post("/api/ai", json=dict(task="report")).get_json() or {}).get("service")
    # and without the parameter even they get the customer's view, so the page is never confusing
    assert "Build my deck" not in boss.get("/launch-deck").data.decode()


def test_the_queue_can_actually_build_the_thing_it_queues(app, monkeypatch):
    """The end-to-end that was missing, and whose absence let a dead end ship.

    Support view blocks every write, by design. So "open their workspace, then the builder" gave
    a builder whose every save was refused: the deck got built and the save 403'd with nothing
    explaining why. Opening a page is not the test; saving from it is.
    """
    free(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "ful-cust@x.com", ws="Cust Co")
    paid(app, "ful-cust@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    wid = wid_of(app, "ful-cust@x.com")
    boss = _admin(app)

    # support view: can look, cannot write. That stays true.
    boss.post(f"/admin/ws/{wid}/support", follow_redirects=True)
    assert boss.post("/launch-deck/create", json=dict(campaign="X", items=[])).status_code == 403

    # fulfil mode: can write, into THEIR workspace
    boss.post(f"/admin/ws/{wid}/fulfil", follow_redirects=True)
    r = boss.post("/launch-deck/create", json=dict(
        campaign="Glow Serum launch",
        items=[dict(title="Teaser", kind="post", channel="Instagram", date="2027-01-20",
                    caption="Something new.", hashtags=["#a"],
                    board=dict(slides=[], theme="auto", size="", trans=""))]))
    assert r.status_code == 200, r.data[:300]
    rows = dbq(app, "SELECT workspace_id FROM content_items WHERE campaign='Glow Serum launch'")
    assert rows and all(x["workspace_id"] == wid for x in rows), "saved into the wrong workspace"
    # entering is marked on the request and written to the customer's own activity log
    assert dbq(app, "SELECT status FROM deck_requests", one=True)["status"] == "working"
    assert dbq(app, "SELECT COUNT(*) c FROM audit_log WHERE action='admin_fulfil_start' AND workspace_id=?",
               (wid,), one=True)["c"] == 1


def test_fulfil_mode_is_only_for_the_platform_owner_and_only_where_work_is_waiting(app, monkeypatch):
    free(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    other = signup(app, "ful-other@x.com", ws="Other Co")
    wid = wid_of(app, "ful-other@x.com")
    assert other.post(f"/admin/ws/{wid}/fulfil").status_code == 404      # not an admin: no such route
    boss = _admin(app)
    # nothing queued for that workspace, so the door does not open
    boss.post(f"/admin/ws/{wid}/fulfil", follow_redirects=True)
    # refused, so the boss is still in their OWN workspace - where building a deck is of course
    # allowed. What must be true is that nothing reached the customer's account.
    boss.post("/launch-deck/create", json=dict(
        campaign="X", items=[dict(title="t", kind="post", channel="Instagram", date="2027-01-20",
                                  caption="c", hashtags=[], board=dict(slides=[], theme="auto", size="", trans=""))]))
    assert dbq(app, "SELECT COUNT(*) c FROM content_items WHERE workspace_id=?", (wid,), one=True)["c"] == 0


def test_leaving_fulfil_mode_puts_you_back_in_your_own_workspace(app, monkeypatch):
    free(monkeypatch)
    monkeypatch.setattr(C, "ADMIN_EMAILS", ["boss@x.com"])
    monkeypatch.setattr(C, "REQUIRE_ADMIN_2FA", False)
    cust = signup(app, "ful-exit@x.com", ws="Cust Co")
    paid(app, "ful-exit@x.com")
    cust.post("/launch-deck/request", data=dict(name="Glow Serum"), follow_redirects=True)
    boss = _admin(app, "boss@x.com")
    wid = wid_of(app, "ful-exit@x.com")
    boss.post(f"/admin/ws/{wid}/fulfil", follow_redirects=True)
    assert "Building for Cust Co" in boss.get("/app").data.decode()
    boss.post("/admin/exit-support", follow_redirects=True)
    page = boss.get("/app").data.decode()
    assert "Building for Cust Co" not in page and "Cust Co" not in page


# ---- nothing else moved ----------------------------------------------------------------------

def test_the_deck_builder_is_untouched_by_service_mode(app, monkeypatch):
    """Whoever fulfils a request uses the builder, so it has to keep working in service mode."""
    service(monkeypatch)
    o = signup(app, "dsv-still@x.com")
    paid(app, "dsv-still@x.com")
    r = o.post("/launch-deck/create", json=dict(
        campaign="Glow Serum launch",
        items=[dict(title="Teaser", kind="reel", channel="Instagram", date="2026-12-18",
                    caption="Something new.", hashtags=["#a"], cta="Shop now",
                    board=dict(slides=[], theme="auto", size="", trans=""))]))
    assert r.status_code == 200, r.data[:400]
    assert dbq(app, "SELECT COUNT(*) c FROM content_items", one=True)["c"] >= 1
    plan = dbq(app, "SELECT * FROM gtm_plans", one=True)
    assert plan, "the deck no longer records a plan"
    # and the plan page, print view and share link all still work
    assert o.get(f"/plan/{plan['id']}").status_code == 200
    assert o.get(f"/plan/{plan['id']}/print").status_code == 200
    o.post(f"/plan/{plan['id']}/share", follow_redirects=True)
    tok = dbq(app, "SELECT share_token FROM gtm_plans", one=True)["share_token"]
    assert tok and app.test_client().get(f"/p/{tok}").status_code == 200


def test_setup_page_says_which_mode_is_on(app, monkeypatch):
    import setupcheck as SC
    with app.app_context():
        monkeypatch.setattr(C, "DECK_SERVICE", False)
        assert "Self-serve" in SC._deck_mode()["detail"]
        monkeypatch.setattr(C, "DECK_SERVICE", True)
        assert C.DECK_SLA in SC._deck_mode()["detail"]


def test_the_pricing_card_describes_the_mode_actually_in_force(app, monkeypatch):
    """The deck's label used to be frozen at import while the mode could change afterwards.

    A plan card promising "Complete Launch Deck" - press a button, get a deck - beside an app
    that instead asks the customer to wait an hour is a refund waiting to happen, and it is the
    kind of mismatch nobody notices because each half is correct on its own.
    """
    service(monkeypatch, on=False)
    labels = dict(C.feature_labels())
    assert labels["launch_deck"].startswith("Complete Launch Deck")

    service(monkeypatch, on=True)
    labels = dict(C.feature_labels())
    assert "built for you" in labels["launch_deck"] and C.DECK_SLA in labels["launch_deck"]
    assert "Complete Launch Deck" not in labels["launch_deck"]


def test_the_plans_can_be_searched_by_name(app, monkeypatch):
    """Twenty-eight cards is too many to scan for "Diwali".

    The filter chips narrow by kind, which does not help when you know the name but not the
    kind it was filed under.
    """
    service(monkeypatch)
    o = signup(app, "find@x.com")
    p = o.get("/launch-deck").data.decode()
    assert 'id="tplFind"' in p, "no search box on the launch plans"
    assert 'type="search"' in p
    assert 'aria-label="Search plans by name"' in p, "the box is unlabelled for a screen reader"
    assert 'id="tplNone"' in p, "nothing tells you when a search matches nothing"
    # it must filter the cards, not just the group headings
    assert ".tpl-card" in p and "list.hidden" in p


def test_the_built_for_you_form_is_closed_until_someone_can_answer_it(app, monkeypatch):
    """A person builds these by hand, so the form is only honest when somebody is ready.

    A request form nobody picks up is worse than no form: it takes a real intention from a
    real customer and drops it. Closed, the page says coming soon and keeps the "I want this"
    button, which records the same interest without promising anything back in 60 minutes.
    """
    service(monkeypatch)
    monkeypatch.setattr(C, "DECK_PRICE", 0)

    monkeypatch.setattr(C, "DECK_REQUESTS", False)
    o = signup(app, "shut@x.com", ws="Shut Co")
    shut = o.get("/launch-deck").data.decode()
    assert "Send this to us" not in shut, "the form is open with nobody to answer it"
    assert "Coming soon" in shut and "custom_deck" in shut, "no way left to say you want it"
    assert C.DECK_SLA not in shut, "a turnaround is still being promised"
    assert shut.count('class="card tpl-card"') > 25, "the ready-made plans went with it"

    monkeypatch.setattr(C, "DECK_REQUESTS", True)
    o2 = signup(app, "open@x.com", ws="Open Co")
    now = o2.get("/launch-deck").data.decode()
    assert "Send this to us" in now and C.DECK_SLA in now
    assert now.count('class="card tpl-card"') > 25
