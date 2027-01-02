"""Platform-owner console (only emails listed in ADMIN_EMAILS)."""
import csv
import datetime as dt
import io
from flask import (Blueprint, Response, render_template, request, redirect, url_for,
                   flash, g, abort, session)
import config as C
import services as S
import industries as IND
import festivals as FEST
from db import q, ex

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
def only_admins():
    if not S.is_platform_admin(g.get("user")):
        abort(404)


@bp.route("/")
def index():
    term = S.clean_text(request.args.get("q"), 80).lower()
    like = f"%{term}%"
    if term:
        rows = q("SELECT w.*, u.email AS owner_email, (SELECT COUNT(*) FROM memberships m WHERE m.workspace_id=w.id) AS members FROM workspaces w LEFT JOIN users u ON u.id=w.owner_id "
                 "WHERE LOWER(w.name) LIKE ? OR LOWER(w.slug) LIKE ? OR LOWER(u.email) LIKE ? ORDER BY w.id DESC LIMIT 500", (like, like, like))
        users = q("SELECT u.*, (SELECT COUNT(*) FROM memberships m WHERE m.user_id=u.id) AS n_ws FROM users u WHERE LOWER(u.email) LIKE ? OR LOWER(u.name) LIKE ? ORDER BY u.id DESC LIMIT 200", (like, like))
    else:
        rows = q("SELECT w.*, u.email AS owner_email, (SELECT COUNT(*) FROM memberships m WHERE m.workspace_id=w.id) AS members FROM workspaces w LEFT JOIN users u ON u.id=w.owner_id ORDER BY w.id DESC LIMIT 500")
        users = q("SELECT u.*, (SELECT COUNT(*) FROM memberships m WHERE m.user_id=u.id) AS n_ws FROM users u ORDER BY u.id DESC LIMIT 100")
    everything = q("SELECT plan, plan_status, period_end, trial_ends FROM workspaces")
    active = [r for r in everything if r["plan"] in C.PAID_PLANS and S.plan_key(r) == r["plan"]]
    mrr = sum(C.PLANS[r["plan"]]["price"] for r in active)
    n_trials = len([r for r in everything if S.plan_key(r) == "trial"])
    n_free = len([r for r in everything if S.plan_key(r) == "free"])
    total_users = q("SELECT COUNT(*) c FROM users", one=True)["c"]
    return render_template("admin.html", metrics=launch_metrics(), rows=rows, users=users, mrr=mrr, n_paid=len(active), n_trials=n_trials, n_free=n_free, n_users=total_users, n_ws=len(everything), plans=C.PLANS, term=term, industries=IND.INDUSTRIES)


def launch_metrics():
    """The numbers to watch during a launch: are people signing up, doing something, and paying?"""
    t = S.today()
    d7, d14, d30 = ((t - dt.timedelta(days=n)).isoformat() for n in (7, 14, 30))
    one = lambda sql, a=(): q(sql, a, one=True)["c"]
    signups = {}
    for r in q("SELECT created_at FROM users WHERE created_at>=?", (d14,)):
        signups[str(r["created_at"])[:10]] = signups.get(str(r["created_at"])[:10], 0) + 1
    ending = q("SELECT w.name, w.slug, w.trial_ends, u.email FROM workspaces w LEFT JOIN users u ON u.id=w.owner_id WHERE w.plan='trial' AND w.trial_ends BETWEEN ? AND ? ORDER BY w.trial_ends", (t.isoformat(), (t + dt.timedelta(days=3)).isoformat()))
    return dict(users_7=one("SELECT COUNT(*) c FROM users WHERE created_at>=?", (d7,)), users_30=one("SELECT COUNT(*) c FROM users WHERE created_at>=?", (d30,)),
                ws_7=one("SELECT COUNT(*) c FROM workspaces WHERE created_at>=?", (d7,)),
                active_7=one("SELECT COUNT(DISTINCT workspace_id) c FROM audit_log WHERE created_at>=? AND action IN ('create','update','delete','import','comment','api_create')", (d7,)),
                ai_today=one("SELECT COALESCE(SUM(credits),0) c FROM ai_usage WHERE created_at>=?", (t.isoformat(),)), ai_30=one("SELECT COALESCE(SUM(credits),0) c FROM ai_usage WHERE created_at>=?", (d30,)),
                subs_30=one("SELECT COUNT(*) c FROM audit_log WHERE action='subscribed' AND created_at>=?", (d30,)),
                open_feedback=one("SELECT COUNT(*) c FROM feedback WHERE resolved=0"), signups=sorted(signups.items()), ending=ending,
                # Launch-plan requests nobody has delivered yet. On the front page because this is
                # the one number with a person's promise attached to it.
                deck_waiting=one("SELECT COUNT(*) c FROM deck_requests WHERE status IN ('new','working')"),
                deck_unpaid=one("SELECT COUNT(*) c FROM deck_requests WHERE status='unpaid'"),
                demand_voices=one("SELECT COUNT(DISTINCT workspace_id) c FROM feedback WHERE kind IN ('want','wish')"),
                deck_earned=q("SELECT COALESCE(SUM(amount),0) c FROM deck_requests WHERE paid=1", one=True)["c"],
                # The festival dates are written out year by year because lunar dates cannot be
                # derived from a month and a day. When the file runs out, new accounts would
                # quietly open with no Diwali in them - the kind of fault nobody notices until a
                # customer does, in October. So it is said here, early and plainly.
                festivals_last_year=FEST.LAST_YEAR, festivals_missing=FEST.missing_years(t.isoformat()),
                festivals_left=len(FEST.between(t.isoformat(), f"{FEST.LAST_YEAR}-12-31")))


@bp.route("/people.csv")
def people_csv():
    """Everyone who has signed up, as a CSV.

    The console lists people on screen, but a list you can only read is not a list you can use -
    writing back to the first fifty people who tried a prelaunch app means having their
    addresses somewhere you can sort and tick off. Behind the same platform-admin guard as the
    rest of this console, which is the only place it should ever be.

    Real names and addresses: keep the file as carefully as you would expect someone to keep
    yours, and do not send to it anything those people did not sign up to hear.
    """
    rows = q("SELECT u.email, u.name, u.email_verified, u.created_at, "
             "w.name AS ws, w.industry, w.created_at AS ws_created, "
             "(SELECT MAX(created_at) FROM audit_log a WHERE a.workspace_id=w.id) AS last_seen "
             "FROM users u "
             "LEFT JOIN memberships m ON m.user_id=u.id "
             "LEFT JOIN workspaces w ON w.id=m.workspace_id "
             "ORDER BY u.id DESC")
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["email", "name", "verified", "signed_up", "workspace", "industry",
                 "workspace_created", "last_active"])
    for r in rows:
        wr.writerow([r["email"], r["name"] or "", "yes" if r["email_verified"] else "no",
                     str(r["created_at"] or "")[:19], r["ws"] or "", r["industry"] or "",
                     str(r["ws_created"] or "")[:19], str(r["last_seen"] or "")[:19]])
    S.audit("export_people", f"{len(rows)} row(s)")
    return Response(out.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f'attachment; filename="debut-people-{S.today().isoformat()}.csv"'})


@bp.route("/feedback")
def feedback_inbox():
    rows = q("SELECT f.*, u.email, u.name AS uname, w.name AS wname, w.plan FROM feedback f LEFT JOIN users u ON u.id=f.user_id LEFT JOIN workspaces w ON w.id=f.workspace_id ORDER BY f.resolved, f.id DESC LIMIT 200")
    return render_template("admin_feedback.html", rows=rows)


@bp.route("/feedback/<int:fid>/resolve", methods=["POST"])
def feedback_resolve(fid):
    ex("UPDATE feedback SET resolved=1 WHERE id=?", (fid,))
    return redirect(url_for("admin.feedback_inbox"))


@bp.route("/demand")
def demand():
    """What people asked for, ranked. The point of the prelaunch edition.

    Three sources, most useful first: what they tapped "I want this" on (unprompted, so the
    strongest signal), what they typed into the wish box, and ordinary feedback. Kept together on
    one page because reading them apart is how you convince yourself of whatever you already
    believed.
    """
    import comingsoon as CS
    wants = q("SELECT page, COUNT(*) c FROM feedback WHERE kind='want' GROUP BY page ORDER BY c DESC")
    ranked = [dict(key=r["page"], label=CS.label(r["page"]), n=r["c"]) for r in wants]
    # Items nobody has asked for are as interesting as the popular ones, so they are listed too.
    asked = {r["page"] for r in wants}
    ranked += [dict(key=i["key"], label=i["label"], n=0) for i in CS.ITEMS if i["key"] not in asked]
    wishes = q("SELECT f.*, w.name AS wname, w.industry, u.email FROM feedback f "
               "LEFT JOIN workspaces w ON w.id=f.workspace_id LEFT JOIN users u ON u.id=f.user_id "
               "WHERE f.kind='wish' ORDER BY f.id DESC LIMIT 200")
    notes = q("SELECT f.*, w.name AS wname, w.industry, u.email FROM feedback f "
              "LEFT JOIN workspaces w ON w.id=f.workspace_id LEFT JOIN users u ON u.id=f.user_id "
              "WHERE f.kind='want' AND f.message NOT LIKE 'Wants: %' ORDER BY f.id DESC LIMIT 100")
    # Thumbs, per page. The most useful column is the dislikes: a page three people pressed 👎 on
    # is somewhere to go and look, which a satisfaction score never tells you.
    rate = {}
    for r in q("SELECT page, kind, COUNT(*) c FROM feedback WHERE kind IN ('like','dislike') "
               "GROUP BY page, kind"):
        row = rate.setdefault(r["page"], {"page": r["page"], "up": 0, "down": 0})
        row["up" if r["kind"] == "like" else "down"] = r["c"]
    pages = sorted(rate.values(), key=lambda x: (-x["down"], -x["up"]))
    gripes = q("SELECT f.*, w.name AS wname FROM feedback f LEFT JOIN workspaces w ON w.id=f.workspace_id "
               "WHERE f.kind='dislike' AND f.message<>'' ORDER BY f.id DESC LIMIT 60")
    # What they would pay, and what the ten-minute pop-up got back. Both were being written and
    # neither was being shown anywhere but the raw inbox, mixed in with everything else - so the
    # two questions the prelaunch edition exists to ask had no answer you could read. The price
    # bands are stored one per workspace (a second thought replaces the first), so counting rows
    # counts people.
    bands = {r["page"]: r["c"] for r in
             q("SELECT page, COUNT(*) c FROM feedback WHERE kind='price' GROUP BY page")}
    price = [dict(band=b, n=bands.get(b, 0)) for b in C.PRICE_BANDS]
    whys = q("SELECT f.*, w.name AS wname, w.industry FROM feedback f "
             "LEFT JOIN workspaces w ON w.id=f.workspace_id "
             "WHERE f.kind='price' AND f.message LIKE '%— %' ORDER BY f.id DESC LIMIT 60")

    # "managed it" is the nearest thing to an activation number: someone who came to do a thing
    # and did not manage it is the whole reason for shipping this edition.
    got = {r["page"]: r["c"] for r in
           q("SELECT page, COUNT(*) c FROM feedback WHERE kind='checkin' GROUP BY page")}
    checkin = [dict(answer=a, n=got.get(a, 0)) for a in ("yes", "partly", "no")]
    checkin_said = q("SELECT f.*, w.name AS wname, w.industry, u.email FROM feedback f "
                     "LEFT JOIN workspaces w ON w.id=f.workspace_id "
                     "LEFT JOIN users u ON u.id=f.user_id "
                     "WHERE f.kind='checkin' ORDER BY f.id DESC LIMIT 80")

    active = q("SELECT COUNT(DISTINCT workspace_id) c FROM feedback "
               "WHERE kind IN ('want','wish','like','dislike','price','checkin')", one=True)["c"]
    return render_template("admin_demand.html", ranked=ranked, wishes=wishes, notes=notes,
                           pages=pages, gripes=gripes, price=price, whys=whys,
                           checkin=checkin, checkin_said=checkin_said,
                           n_price=sum(p["n"] for p in price),
                           n_checkin=sum(c["n"] for c in checkin),
                           active=active, edition=C.APP_EDITION,
                           n_ws=q("SELECT COUNT(*) c FROM workspaces", one=True)["c"])


@bp.route("/deck-queue")
def deck_queue():
    """The "build my launch plan for me" queue (LAUNCH_DECK_MODE=service).

    Open ones first and oldest first inside that, because the promise on the request form is a
    turnaround and the oldest one is the one closest to breaking it.
    """
    rows = q("SELECT d.*, u.email, u.name AS uname, w.name AS wname, w.slug, w.plan, w.industry "
             "FROM deck_requests d LEFT JOIN users u ON u.id=d.user_id "
             "LEFT JOIN workspaces w ON w.id=d.workspace_id "
             "ORDER BY CASE WHEN d.status='done' THEN 1 ELSE 0 END, d.id LIMIT 200")
    # Three lists, not one. An unpaid request is not work: doing it is giving the plan away, and
    # a single list sorted by age puts it right next to the ones that have been paid for.
    waiting = [r for r in rows if r["status"] in ("new", "working")]
    unpaid = [r for r in rows if r["status"] == "unpaid"]
    done = [r for r in rows if r["status"] == "done"]
    return render_template("admin_deck_queue.html", waiting=waiting, unpaid=unpaid, done=done,
                           n_waiting=len(waiting), sla=C.DECK_SLA, service=C.DECK_SERVICE,
                           price=C.DECK_PRICE,
                           earned=sum(r["amount"] or 0 for r in rows if r["paid"]),
                           owed=sum(r["amount"] or 0 for r in unpaid))


@bp.route("/deck-queue/<int:rid>/status", methods=["POST"])
def deck_queue_status(rid):
    want = (request.form.get("status") or "").strip()
    if want not in ("new", "working", "done"):
        abort(400)
    row = q("SELECT * FROM deck_requests WHERE id=?", (rid,), one=True) or abort(404)
    done_at = S.now_ist().strftime("%Y-%m-%d %H:%M") if want == "done" else ""
    ex("UPDATE deck_requests SET status=?, done_at=? WHERE id=?", (want, done_at, rid))
    if want == "done":
        # Link the plan that was actually delivered, so the queue cannot claim one exists when it
        # does not. Matched by workspace, not by name: the person building it names it themselves.
        plan = q("SELECT id FROM gtm_plans WHERE workspace_id=? ORDER BY id DESC LIMIT 1",
                 (row["workspace_id"],), one=True) if (row["kind"] or "deck") == "deck" else None
        if plan:
            ex("UPDATE deck_requests SET plan_id=? WHERE id=?", (plan["id"], rid))
    S.audit("deck_request_status", f"#{rid} → {want}", wid=row["workspace_id"])
    return redirect(url_for("admin.deck_queue"))


@bp.route("/ws/<int:wid>/support", methods=["POST"])
def support(wid):
    """Read-only look at a customer workspace, for support. Logged in the customer's activity log."""
    q("SELECT 1 FROM workspaces WHERE id=?", (wid,), one=True) or abort(404)
    session["support_ws"] = wid
    S.audit("admin_support_view", g.user["email"], wid=wid)
    return redirect(url_for("dashboard"))


@bp.route("/exit-support", methods=["POST"])
def exit_support():
    session.pop("support_ws", None)
    session.pop("fulfil_ws", None)
    return redirect(url_for("admin.index"))


@bp.route("/ws/<int:wid>/fulfil", methods=["POST"])
def fulfil(wid):
    """Enter a customer's workspace to BUILD the thing they asked for, with writing allowed.

    Support view is read-only on purpose, and it should stay that way: looking at someone's
    account to answer a question is not the same as changing it. But fulfilling a paid request
    means writing a launch plan into their calendar, and until this existed the queue's "Open the
    builder" button led somewhere that refused every save - the deck was built, the save was
    forbidden, and nothing said why.

    So this is the separate, deliberate door. It is only open where there is a request to work
    on, it says so in a banner on every page, and entering is written to the customer's own
    activity log where they can see it.
    """
    q("SELECT 1 FROM workspaces WHERE id=?", (wid,), one=True) or abort(404)
    want = q("SELECT id FROM deck_requests WHERE workspace_id=? AND status IN ('new','working')",
             (wid,), one=True)
    if not want:
        flash("Nothing is waiting for that workspace. Open it in support view to look around.")
        return redirect(url_for("admin.deck_queue"))
    session.pop("support_ws", None)
    session["fulfil_ws"] = wid
    ex("UPDATE deck_requests SET status='working' WHERE id=?", (want["id"],))
    S.audit("admin_fulfil_start", g.user["email"], wid=wid)
    return redirect(url_for("studio.launch_deck", build=1))


@bp.route("/user/<int:uid>/verify", methods=["POST"])
def verify_user(uid):
    ex("UPDATE users SET email_verified=1 WHERE id=?", (uid,))
    flash("Email marked as verified.")
    return redirect(url_for("admin.index"))


@bp.route("/ws/<int:wid>", methods=["POST"])
def act(wid):
    action = request.form.get("action")
    if action == "extend":
        ws = q("SELECT * FROM workspaces WHERE id=?", (wid,), one=True) or abort(404)
        base = max(S.today(), dt.date.fromisoformat(ws["trial_ends"] or S.today().isoformat()))
        ex("UPDATE workspaces SET trial_ends=? WHERE id=?", ((base + dt.timedelta(days=14)).isoformat(), wid))
    elif action == "set_plan" and request.form.get("plan") == "free":
        ex("UPDATE workspaces SET plan='free', plan_status='free', cancel_at_period_end=0 WHERE id=?", (wid,))
    elif action == "set_plan" and request.form.get("plan") in C.PAID_PLANS:
        ex("UPDATE workspaces SET plan=?, plan_status='active', period_end=? WHERE id=?", (request.form["plan"], (S.today() + dt.timedelta(days=3650)).isoformat(), wid))
    S.audit("admin_" + str(action), f"ws#{wid}", wid=wid)
    flash("Done.")
    return redirect(url_for("admin.index"))

