"""Team management, activity log, account settings, data export and workspace deletion."""
import io, csv, json, re, secrets, zipfile, datetime as dt
import segno
import totp
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, session, abort, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import config as C
import services as S
import industries as IND
import brand_scan
import setupcheck
import usage
from db import q, ex, ins
from modules import MODULES
from auth import EMAIL_RE, check_password, send_verify, dev_link
from werkzeug.security import check_password_hash
from views import _csv_safe

bp = Blueprint("ws", __name__)


def _safe_back(url, default_endpoint="ws.account"):
    """Redirect back to wherever the request came from, kept to our own app (no open redirects)."""
    from urllib.parse import urlparse
    if url:
        p = urlparse(url)
        if not p.netloc or p.netloc == request.host:
            return p.path + (("?" + p.query) if p.query else "")
    return url_for(default_endpoint)


def _members(wid):
    return q("SELECT m.id AS mid, m.role, m.client_name, u.id AS uid, u.name, u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.workspace_id=? ORDER BY m.id", (wid,))


@bp.route("/team")
@S.roles(*C.TEAM_MANAGERS)
def team():
    wid = g.ws["id"]
    invites = q("SELECT * FROM invites WHERE workspace_id=? AND accepted=0 AND expires>=? ORDER BY id DESC", (wid, S.today().isoformat()))
    members = [dict(m, editable=C.RANK[g.role] > C.RANK[m["role"]]) for m in _members(wid)]
    return render_template("team.html", members=members, invites=invites, roles=[r for r in C.ROLES if S.can_assign(g.role, r)], seats=g.plan["seats"],
                           seats_used=S.seats_used(wid), clients_used=S.clients_used(wid), clients_allowed=g.plan["clients"])


def _invite_core(email, role, client_name):
    """Create one invite. Returns (ok, message). Plan seat limits are re-checked on every call, so bulk invites stop exactly at the limit."""
    wid = g.ws["id"]
    email = (email or "").strip().lower()
    role = (role or "").strip().lower()
    if not EMAIL_RE.match(email):
        return False, f"{email or '(blank)'}: not a valid email"
    if not S.can_assign(g.role, role):
        return False, f"{email}: you can't assign the role “{role}”"
    live = "workspace_id=? AND accepted=0 AND expires>=?"
    if any(m["email"] == email for m in _members(wid)):
        return False, f"{email}: already in this workspace"
    if q(f"SELECT 1 FROM invites WHERE {live} AND email=?", (wid, S.today().isoformat(), email), one=True):
        return False, f"{email}: already has a pending invite"
    if role == "client":
        if not client_name:
            return False, f"{email}: a client invite needs the client's name"
        used = S.clients_used(wid) + q(f"SELECT COUNT(*) c FROM invites WHERE {live} AND role='client'", (wid, S.today().isoformat()), one=True)["c"]
        if used >= g.plan["clients"]:
            return False, (f"{email}: your {g.plan['name']} plan includes {g.plan['clients']} client-portal seat(s) — upgrade to invite more" if g.plan["clients"] else f"{email}: the client portal is part of the Team and Agency plans")
    else:
        used = S.seats_used(wid) + q(f"SELECT COUNT(*) c FROM invites WHERE {live} AND role!='client'", (wid, S.today().isoformat()), one=True)["c"]
        if used >= g.plan["seats"]:
            return False, f"{email}: your {g.plan['name']} plan includes {g.plan['seats']} seat(s) — upgrade to invite more people"
    token = secrets.token_urlsafe(24)
    ins("invites", dict(workspace_id=wid, email=email, role=role, client_name=client_name if role == "client" else "", token_hash=S.sha(token), expires=(S.today() + dt.timedelta(days=7)).isoformat()))
    link = url_for("auth.invite", token=token)
    sent = S.send_email(email, f"{g.user['name']} invited you to {g.ws['name']} on {C.APP_NAME}", (f"You've been invited to the {C.APP_NAME} client portal for {client_name}, where you can review and approve your work.\n\nOpen it: {S.app_url()}{link}\n\nThe link expires in 7 days." if role == "client" else f"You've been invited as {role}.\n\nJoin: {S.app_url()}{link}\n\nThe link expires in 7 days."))
    dev_link(sent, link)
    S.audit("invite", f"{email} as {role}")
    return True, email


@bp.route("/team/invite", methods=["POST"])
@S.roles(*C.TEAM_MANAGERS)
def invite():
    # one role, many people: paste or type several emails (commas, spaces or new lines)
    role = request.form.get("role", "manager")
    client_name = S.clean_text(request.form.get("client_name"), 120)
    emails = [e for e in re.split(r"[\s,;]+", request.form.get("email", "")) if e][:100]
    if not emails:
        flash("Enter at least one email address.")
        return redirect(url_for("ws.team"))
    return _finish_invites([(e, role, client_name) for e in emails])


def _finish_invites(rows):
    done, failed = [], []
    for email, role, cn in rows:
        ok, msg = _invite_core(email, role, cn)
        (done if ok else failed).append(msg)
    if done:
        flash(f"Invite sent to {done[0]}." if len(done) == 1 and not failed else f"{len(done)} invite(s) created: " + ", ".join(done[:8]) + (" …" if len(done) > 8 else ""))
    for f in failed[:6]:
        flash("Not invited — " + f)
    if len(failed) > 6:
        flash(f"…and {len(failed) - 6} more were skipped.")
    return redirect(url_for("ws.team"))


INVITE_CSV_HEADER = ["email", "role", "client_name"]


@bp.route("/team/invite-template.csv")
@S.roles(*C.TEAM_MANAGERS)
def invite_template():
    import csv, io
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(INVITE_CSV_HEADER)
    w.writerow(["asha@yourcompany.com", "manager", ""])
    w.writerow(["ravi@yourcompany.com", "creator", ""])
    w.writerow(["priya@clientbrand.com", "client", "Client brand name"])
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=invite-people-template.csv"})


@bp.route("/team/invite-csv", methods=["POST"])
@S.roles(*C.TEAM_MANAGERS)
def invite_csv():
    import csv, io
    f = request.files.get("file")
    if not f or not f.filename:
        flash("Choose a CSV file first (download the template above to see the format).")
        return redirect(url_for("ws.team"))
    raw = f.read(300_000)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        if r.get("email"):
            rows.append((r["email"], r.get("role") or request.form.get("default_role", "manager"), S.clean_text(r.get("client_name", ""), 120)))
    if not rows:
        flash("No rows found. Start the first line with: email, role, client_name.")
        return redirect(url_for("ws.team"))
    return _finish_invites(rows[:200])


@bp.route("/team/role", methods=["POST"])
@S.roles(*C.TEAM_MANAGERS)
def change_role():
    m = q("SELECT * FROM memberships WHERE id=? AND workspace_id=?", (S.to_int(request.form.get("mid"), 0), g.ws["id"]), one=True) or abort(404)
    role = request.form.get("role", "")
    if not S.can_assign(g.role, role, m["role"]):
        abort(403)
    if role == "client" or m["role"] == "client":
        flash("Client access is set when you invite someone. Remove and re-invite to change it.")
        return redirect(url_for("ws.team"))
    ex("UPDATE memberships SET role=? WHERE id=?", (role, m["id"]))
    S.audit("role_change", f"user#{m['user_id']} -> {role}")
    return redirect(url_for("ws.team"))


@bp.route("/team/remove", methods=["POST"])
@S.roles(*C.TEAM_MANAGERS)
def remove_member():
    m = q("SELECT * FROM memberships WHERE id=? AND workspace_id=?", (S.to_int(request.form.get("mid"), 0), g.ws["id"]), one=True) or abort(404)
    if C.RANK[g.role] <= C.RANK[m["role"]]:
        abort(403)
    ex("DELETE FROM memberships WHERE id=?", (m["id"],))
    S.audit("member_removed", f"user#{m['user_id']}")
    flash("Member removed.")
    return redirect(url_for("ws.team"))


@bp.route("/team/revoke/<int:iid>", methods=["POST"])
@S.roles(*C.TEAM_MANAGERS)
def revoke_invite(iid):
    inv = q("SELECT * FROM invites WHERE id=? AND workspace_id=?", (iid, g.ws["id"]), one=True)
    ex("DELETE FROM invites WHERE id=? AND workspace_id=?", (iid, g.ws["id"]))
    if inv:
        S.audit("invite_revoked", f"{inv['email']} ({inv['role']})")
        flash(f"Invite for {inv['email']} revoked.")
    return redirect(url_for("ws.team"))


ACT_GROUPS = [("all", "Everything", None), ("create", "Added", ("create", "studio_save", "launch_deck", "import", "restore", "holidays_import", "kudos", "comment", "signup", "invite_accepted")),
              ("move", "Moved", ("move",)), ("update", "Edited", ("update", "bio_save", "brand_color_set", "ics_link_reset", "board_share_on", "board_share_off", "board_share_reset")),
              ("delete", "Deleted", ("delete", "reminder_delete", "board_delete")), ("login", "Sign-ins", ("login", "password_reset", "welcome_done")),
              ("client", "Clients", ("client_approved", "client_changes", "client_comment"))]
ACT_WORDS = {"create": "added", "update": "edited", "move": "moved", "delete": "deleted", "studio_save": "saved a design", "launch_deck": "built a launch deck", "login": "signed in",
             "signup": "joined", "import": "imported", "restore": "restored", "bio_save": "updated the link in bio page", "comment": "commented on", "kudos": "sent kudos", "brand_color_set": "changed the brand colours",
             "reminder_done": "finished a reminder", "reminder_delete": "deleted a reminder", "client_approved": "approved", "client_changes": "asked for changes on", "client_comment": "commented on",
             "holidays_import": "added public holidays", "invite_accepted": "accepted an invite", "dpdp_consent": "accepted the terms", "bio_click": "tapped a link in bio", "bio_view": "opened the link in bio page"}
ACT_PAGE = 100


def _act_rows(args, limit=None, offset=0):
    where, ps = ["a.workspace_id=?", "a.action NOT IN ('bio_click','bio_view','dpdp_consent')"], [g.ws["id"]]
    grp = args.get("a", "all")
    acts = next((x[2] for x in ACT_GROUPS if x[0] == grp), None)
    if acts:
        where.append("a.action IN (%s)" % ",".join("?" * len(acts)))
        ps += list(acts)
    who = S.to_int(args.get("who"), 0)
    if who:
        where.append("a.user_id=?")
        ps.append(who)
    t = (args.get("q") or "").strip()[:60]
    if t:
        where.append("(LOWER(a.detail) LIKE ? OR LOWER(a.action) LIKE ?)")
        ps += ["%" + t.lower() + "%"] * 2
    sql = "SELECT a.*, u.name AS uname FROM audit_log a LEFT JOIN users u ON u.id=a.user_id WHERE " + " AND ".join(where) + " ORDER BY a.id DESC"
    if limit:
        sql += " LIMIT %d OFFSET %d" % (limit, offset)
    return q(sql, ps)


def _act_text(r):
    """'Asha moved Post “Diwali reel”: Status: Planned → Scheduled' as one readable line."""
    import re as _re
    d = r["detail"] or ""
    m = _re.match(r"^(\w+)#(\d+)\s*(.*)$", d)
    what = ACT_WORDS.get(r["action"], (r["action"] or "").replace("_", " "))
    if m:
        from modules import MODULES
        mod = MODULES.get(m.group(1))
        SING = {"content_items": "post", "tasks": "task", "leads": "lead", "clients": "client", "campaigns": "campaign", "influencers": "influencer", "kpis": "result", "key_dates": "key date", "gtm_plans": "launch plan", "personas": "ideal customer", "competitors": "competitor", "assets": "library item", "feeds": "news source", "payments": "payment", "creators": "creator", "board": "mood board"}
        kind = SING.get(m.group(1)) or (mod["title"].lower() if mod else m.group(1).replace("_", " "))
        rest = m.group(3)
        if not rest.startswith("“"):
            rest = ""
        return what, f"{kind} {rest}".strip()
    return what, d


@bp.route("/activity")
@S.roles(*C.TEAM_MANAGERS)
def activity():
    page = max(1, S.to_int(request.args.get("p"), 1))
    rows = _act_rows(request.args, ACT_PAGE + 1, (page - 1) * ACT_PAGE)
    more = len(rows) > ACT_PAGE
    rows = [dict(r, what=_act_text(r)) for r in rows[:ACT_PAGE]]
    people = q("SELECT DISTINCT u.id, u.name FROM audit_log a JOIN users u ON u.id=a.user_id WHERE a.workspace_id=? ORDER BY u.name", (g.ws["id"],))
    return render_template("activity.html", rows=rows, groups=ACT_GROUPS, cur=request.args.get("a", "all"), who=S.to_int(request.args.get("who"), 0), people=people, t=(request.args.get("q") or "")[:60], page=page, more=more)


@bp.route("/activity/export.csv")
@S.roles(*C.TEAM_MANAGERS)
def activity_export():
    import csv, io
    rows = _act_rows(request.args, 20000)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["When", "Who", "Action", "Detail"])
    for r in rows:
        w.writerow([_csv_safe(str(x or "")) for x in (r["created_at"], r["uname"] or "system", r["action"], r["detail"])])
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=activity-log.csv"})


@bp.route("/account")
def account():
    cands = [m for m in _members(g.ws["id"]) if m["uid"] != g.user["id"] and m["role"] in ("admin", "lead", "manager")] if g.role == "owner" else []
    return render_template("account.html", industries=IND.CHOICES, candidates=cands)


@bp.route("/account/language", methods=["POST"])
@S.roles("owner", "admin", "lead", "manager")
def account_language():
    import i18n
    lang = (request.form.get("lang") or "en").strip()
    if lang not in dict(i18n.LANGUAGES):
        abort(400)
    ex("UPDATE workspaces SET lang=? WHERE id=?", (lang, g.ws["id"]))
    S.audit("language", lang)
    flash("भाषा बदल दी गई। मेन्यू और मुख्य बटन अब हिन्दी में हैं। 🪔" if lang == "hi"
          else "Language set to English.")
    return redirect(url_for("ws.account") + "#comfort")


@bp.route("/account/profile", methods=["POST"])
def account_profile():
    ex("UPDATE users SET name=? WHERE id=?", (S.clean_text(request.form.get("name"), 80), g.user["id"]))
    flash("Profile updated ✨")
    return redirect(url_for("ws.account"))


@bp.route("/account/password", methods=["POST"])
def account_password():
    f = request.form
    if not check_password_hash(g.user["password_hash"], f.get("current", "")):
        flash("Current password is incorrect.")
    elif check_password(f.get("new", ""), g.user["email"]):
        flash(check_password(f.get("new", ""), g.user["email"]))
    else:
        ex("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(f["new"]), g.user["id"]))
        S.audit("password_change")
        flash("Password changed. Nice and secure 🔒")
    return redirect(url_for("ws.account"))


@bp.route("/account/verify", methods=["POST"])
def account_verify():
    if not g.user["email_verified"]:
        send_verify(g.user)
        # send_verify -> dev_link already puts the link on screen when nothing was sent. Saying
        # "check your inbox" on top of that sends the person to a mailbox that will stay empty.
        if C.SMTP_HOST:
            flash("Verification email sent. Check your inbox 📬")
    # Stay on whatever page the "Resend link" button was clicked from (the banner shows on every
    # page) instead of forcing a jump to the Account page - the click should just confirm it was sent.
    return redirect(_safe_back(request.referrer, "dashboard"))


@bp.route("/account/pin", methods=["POST"])
def account_pin():
    f = request.form
    if f.get("remove"):
        ex("UPDATE users SET pin_hash='' WHERE id=?", (g.user["id"],))
        flash("PIN sign-in removed.")
        return redirect(url_for("ws.account"))
    if not check_password_hash(g.user["password_hash"], f.get("current", "")):
        flash("Current password is incorrect.")
        return redirect(url_for("ws.account"))
    pin = S.clean_text(f.get("pin"), 6)
    if not re.fullmatch(r"\d{4,6}", pin or ""):
        flash("PIN needs to be 4 to 6 digits.")
        return redirect(url_for("ws.account"))
    ex("UPDATE users SET pin_hash=? WHERE id=?", (generate_password_hash(pin), g.user["id"]))
    S.audit("pin_set")
    flash("PIN sign-in is on. You'll be asked for it at your next login.")
    return redirect(url_for("ws.account"))


@bp.route("/account/logo", methods=["POST"])
@S.roles("owner", "admin")
def account_logo():
    f = request.files.get("file")
    data = f.read(5 * 1024 * 1024 + 1) if f else b""
    ext = S.sniff_image(data) if data and len(data) <= 5 * 1024 * 1024 else None
    if not ext:
        flash("Choose a PNG, JPG, GIF or WebP logo up to 5 MB.")
        return redirect(url_for("ws.account"))
    old = g.ws["logo_url"]
    ex("UPDATE workspaces SET logo_url=? WHERE id=?", (S.store_file(g.ws["id"], ext, data), g.ws["id"]))
    if old:
        S.delete_file(old)
    S.audit("logo_set")
    flash("Logo updated. Looking good ✨")
    return redirect(url_for("ws.account"))


# ----------------------------------------------------------------- connected accounts (not yet wired to real platforms - see integrations.html)
INTEGRATIONS = [
    dict(key="instagram", icon="📷", name="Instagram", needs="a Meta developer app + Instagram Graph API access for your account"),
    dict(key="facebook_ads", icon="📘", name="Facebook / Meta Ads", needs="a Meta developer app with Marketing API access and an ad account ID"),
    dict(key="google_ads", icon="🔍", name="Google Ads", needs="a Google Cloud project, a Google Ads developer token and an ad account (customer) ID"),
    dict(key="linkedin_ads", icon="💼", name="LinkedIn Ads", needs="a LinkedIn developer app approved for the Marketing API"),
]


@bp.route("/account/connected-accounts")
def connected_accounts():
    """Where real social/ads accounts will connect so Marketing Health can show actual reach, spend and
    engagement instead of only what's logged by hand in Debut. Each platform needs its OWN developer app and
    API access set up directly with that platform (Meta, Google, LinkedIn) before Debut can pull live numbers
    from it - that's a one-time setup only the business owner can do, not something built into this screen
    yet. Listed honestly as 'Not connected' rather than faking a connection, so nothing here misleads anyone."""
    return render_template("connected_accounts.html", integrations=INTEGRATIONS)


@bp.route("/usage")
@S.roles(*C.TEAM_MANAGERS)
def usage_page():
    """What people here actually open, so cutting a feature is a decision based on a count.

    Deliberately rolled up: how many opens and how many people, never who. The question being
    answered is which screens earn their place, and that needs no names.
    """
    days = 30 if S.to_int(request.args.get("d"), 30) != 90 else 90
    return render_template("usage.html", r=usage.report(g.ws["id"], days), days=days)


@bp.route("/account/setup")
@S.roles("owner")
def setup():
    """Which of the things Debut depends on are actually switched on.

    Every one of these fails silently: no mail server means invitations never arrive, no S3 means
    pictures vanish on the next redeploy and Instagram posting breaks with them, an expired
    Instagram token looks exactly like a working one until a post is due. Only the owner sees it,
    because the fixes are server settings and the detail would worry anyone else for no reason.
    """
    rows = setupcheck.checks(g.ws["id"])
    state, line = setupcheck.summary(rows)
    import version as V
    return render_template("setup.html", rows=rows, state=state, line=line, words=setupcheck.WORDS, build=V.label())


@bp.route("/account/setup/test-email", methods=["POST"])
@S.roles("owner")
def setup_test_email():
    """The only check that cannot be done by reading settings: whether mail actually leaves."""
    to = g.user["email"]
    sent = S.send_email(to, f"Test email from {C.APP_NAME}",
                        f"If you are reading this, {C.APP_NAME} can send email from your server.\n\n"
                        f"Nothing else to do - this was only a test.\n")
    S.audit("setup_test_email", "sent" if sent else "not sent")
    flash(f"Test email sent to {to}. If it does not arrive in a few minutes, check your spam folder and "
          f"your mail provider's logs." if sent else
          "Debut could not send it, so no mail server is set up yet (or it refused the connection). "
          "Nothing is broken for your customers - the links people need are shown on screen instead.")
    return redirect(url_for("ws.setup"))


@bp.route("/account/brand-deck", methods=["POST"])
@S.roles("owner", "admin")
def account_brand_deck():
    """Upload an existing brand deck (.pptx or .pdf) and scan it automatically (no AI service, no cost) for
    the colours, font and logo it already uses - then apply them to the workspace theme and logo, and save
    everything found to the Brand Kit so nothing detected is lost even if it wasn't used as the primary pick."""
    f = request.files.get("file")
    name = (f.filename or "") if f else ""
    # kept safely under Flask's global MAX_CONTENT_LENGTH (25 MB, see config.py) so an oversized deck gets
    # this friendly message instead of a generic server error
    data = f.read(20 * 1024 * 1024 + 1) if f else b""
    if not f or not data or len(data) > 20 * 1024 * 1024 or not name.lower().endswith((".pptx", ".pdf")):
        flash("Upload your brand deck as a PowerPoint (.pptx) or PDF file, up to 20 MB.")
        return redirect(url_for("ws.account"))
    try:
        result = brand_scan.scan_deck(data, name)
    except ValueError:
        flash("Couldn't read that file — make sure it's a valid, unprotected .pptx or .pdf and try again.")
        return redirect(url_for("ws.account"))
    applied, saved_extra = [], 0
    if result["colors"] and g.ws["industry"] != "personal_brand":
        primary = "#" + result["colors"][0]
        secondary = ("#" + result["colors"][1]) if len(result["colors"]) > 1 else ""
        ex("UPDATE workspaces SET brand_color=?, secondary_color=? WHERE id=?", (primary, secondary, g.ws["id"]))
        applied.append("brand colours")
    if result["logo_bytes"]:
        old = g.ws["logo_url"]
        ex("UPDATE workspaces SET logo_url=? WHERE id=?", (S.store_file(g.ws["id"], result["logo_ext"], result["logo_bytes"]), g.ws["id"]))
        if old:
            S.delete_file(old)
        applied.append("logo")
    for font in result["fonts"][:3]:
        if not q("SELECT id FROM brand_kit WHERE workspace_id=? AND kind='Font' AND value=?", (g.ws["id"], font), one=True):
            ins("brand_kit", dict(workspace_id=g.ws["id"], name="Font (from brand deck)", kind="Font", value=font, notes=f"Auto-detected from {name}"))
            saved_extra += 1
    for i, c in enumerate(result["colors"][:4]):
        hexv = "#" + c
        if not q("SELECT id FROM brand_kit WHERE workspace_id=? AND kind='Colour' AND value=?", (g.ws["id"], hexv), one=True):
            label = ["Primary colour (from brand deck)", "Secondary colour (from brand deck)"][i] if i < 2 else f"Accent colour {i - 1} (from brand deck)"
            ins("brand_kit", dict(workspace_id=g.ws["id"], name=label, kind="Colour", value=hexv, notes=f"Auto-detected from {name}"))
            saved_extra += 1
    S.audit("brand_deck_scanned", name)
    if applied or saved_extra:
        bits = []
        if applied:
            bits.append(" and ".join(applied) + " applied to your workspace")
        if saved_extra:
            bits.append(f"{saved_extra} item(s) saved to your Brand Kit for reference")
        flash("Brand deck scanned — " + ", ".join(bits) + ".")
    else:
        flash("Scanned the deck but couldn't confidently detect colours, fonts or a logo — try a deck with a clear cover slide and a logo repeated across slides.")
    return redirect(url_for("ws.account"))


@bp.route("/account/logo/remove", methods=["POST"])
@S.roles("owner", "admin")
def account_logo_remove():
    if g.ws["logo_url"]:
        S.delete_file(g.ws["logo_url"])
        ex("UPDATE workspaces SET logo_url='' WHERE id=?", (g.ws["id"],))
    return redirect(url_for("ws.account"))


@bp.route("/workspace/rename", methods=["POST"])
@S.roles("owner", "admin")
def rename():
    name = S.clean_text(request.form.get("name"), 80)
    if not name:
        flash("Enter a workspace name.")
    else:
        ex("UPDATE workspaces SET name=? WHERE id=?", (name, g.ws["id"]))
    return redirect(url_for("ws.account"))


@bp.route("/industry", methods=["POST"])
@S.roles("owner", "admin")
def industry_update():
    key = request.form.get("industry", "")
    if key not in IND.INDUSTRIES:
        abort(400)
    ex("UPDATE workspaces SET industry=? WHERE id=?", (key, g.ws["id"]))
    S.audit("industry", key)
    if request.form.get("kit"):
        n = S.apply_industry(g.ws["id"], key, personas=True)
        flash(f"Starter kit loaded: {n['checklist']} checklist items, {n['dates']} key dates, {n['personas']} personas.")
    else:
        flash("Industry updated. The Idea Bank and AI Studio now use it. Use “Save & load starter kit” to add its checklist, key dates, feeds and personas.")
    return redirect(url_for("ideas") if request.form.get("kit") else url_for("ws.account"))


@bp.route("/export.zip")
@S.roles("owner", "admin", "lead", "manager")
def export_zip():
    """Full workspace export (data portability)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for key, m in MODULES.items():
            names = [f[0] for f in m["fields"]]
            s = io.StringIO()
            w = csv.writer(s)
            w.writerow(names)
            for r in q(f"SELECT * FROM {key} WHERE workspace_id=? ORDER BY id", (g.ws["id"],)):
                w.writerow([_csv_safe(r[n]) for n in names])
            z.writestr(f"{key}.csv", s.getvalue())
        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(["board", "kind", "content", "caption"])
        for r in q("SELECT b.name AS board, i.kind, i.content, i.caption FROM board_items i JOIN boards b ON b.id=i.board_id WHERE i.workspace_id=?", (g.ws["id"],)):
            w.writerow([_csv_safe(r["board"]), r["kind"], _csv_safe(r["content"]), _csv_safe(r["caption"])])
        z.writestr("moodboards.csv", s.getvalue())
    S.audit("export")
    return Response(buf.getvalue(), mimetype="application/zip", headers={"Content-Disposition": f"attachment; filename={g.ws['slug']}-export.zip"})


@bp.route("/workspace/delete", methods=["POST"])
@S.roles("owner")
def delete_workspace():
    if request.form.get("confirm", "").strip() != g.ws["slug"]:
        flash("Type the workspace URL name exactly to confirm.")
        return redirect(url_for("ws.account"))
    S.delete_workspace_data(g.ws["id"])
    session.pop("ws", None)
    flash("Workspace and all its data were permanently deleted.")
    return redirect(url_for("dashboard"))


@bp.route("/workspace/reset", methods=["POST"])
@S.roles("owner")
def reset_workspace():
    """Start over: wipe every record but keep the account, the team and the plan; reload the starter kit and the welcome tour."""
    if request.form.get("confirm", "").strip().upper() != "START OVER":
        flash("Type START OVER exactly to confirm.")
        return redirect(url_for("ws.account") + "#danger")
    wid = g.ws["id"]
    S.wipe_workspace_data(wid, keep_members=True)
    S.seed_workspace(wid, g.ws["industry"] or "general")
    ex("UPDATE users SET onboarded=0 WHERE id=?", (g.user["id"],))
    flash("Fresh start. Everything was cleared and the starter checklist is back.")
    return redirect(url_for("dashboard"))


@bp.route("/account/delete", methods=["POST"])
def delete_account():
    """Delete this person's account for good, plus every workspace they own."""
    u = g.user
    ok = check_password_hash(u["password_hash"], request.form.get("password", "")[:200])
    if ok and u["totp_on"]:
        ok = totp.verify(u["totp_secret"], request.form.get("code", ""), u["totp_last"] or 0) is not None
    if not ok or request.form.get("confirm", "").strip().upper() != "DELETE":
        flash("Password (or code) incorrect, or you didn't type DELETE. Nothing was deleted.")
        return redirect(url_for("ws.account") + "#danger")
    S.delete_user(u["id"])
    session.clear()
    flash("Your account and everything you owned was permanently deleted. You can sign up again any time.")
    return redirect(url_for("landing"))


# ----------------------------------------------------------------- two-factor login, digest preference
@bp.route("/account/2fa")
def twofa():
    if g.user["totp_on"]:
        return render_template("twofa.html", on=True)
    secret = session.get("totp_setup") or totp.new_secret()
    session["totp_setup"] = secret
    uri = totp.uri(secret, g.user["email"], C.APP_NAME)
    return render_template("twofa.html", on=False, secret=secret, qr=segno.make(uri, error="m").svg_inline(scale=5, dark="#3b2a78", border=2))


@bp.route("/account/2fa/enable", methods=["POST"])
def twofa_enable():
    secret = session.get("totp_setup")
    step = totp.verify(secret, request.form.get("code", "")) if secret else None
    if step is None:
        flash("That code didn't match. Check the time on your phone and try the newest code.")
        return redirect(url_for("ws.twofa"))
    codes = totp.new_recovery_codes()
    ex("UPDATE users SET totp_secret=?, totp_on=1, totp_last=?, recovery=? WHERE id=?", (secret, step, json.dumps([S.sha(c) for c in codes]), g.user["id"]))
    session.pop("totp_setup", None)
    S.audit("2fa_enabled")
    return render_template("recovery_codes.html", codes=codes)


@bp.route("/account/2fa/disable", methods=["POST"])
def twofa_disable():
    u = g.user
    ok = check_password_hash(u["password_hash"], request.form.get("password", "")[:200]) and totp.verify(u["totp_secret"], request.form.get("code", ""), u["totp_last"] or 0) is not None
    if not ok:
        flash("Password or code incorrect. Two-factor is still on.")
        return redirect(url_for("ws.twofa"))
    ex("UPDATE users SET totp_on=0, totp_secret='', recovery='', totp_last=0 WHERE id=?", (u["id"],))
    S.audit("2fa_disabled")
    flash("Two-factor login turned off.")
    return redirect(url_for("ws.account"))


@bp.route("/account/digest", methods=["POST"])
def account_digest():
    ex("UPDATE users SET digest=? WHERE id=?", (1 if request.form.get("on") == "1" else 0, g.user["id"]))
    flash("Daily digest " + ("on." if request.form.get("on") == "1" else "off."))
    return redirect(url_for("ws.account"))


# ----------------------------------------------------------------- integrations: lead capture, report/calendar links, API keys
@bp.route("/integrations")
@S.roles("owner", "admin", "lead", "manager")
def integrations():
    ws = g.ws
    keys = q("SELECT * FROM api_keys WHERE workspace_id=? ORDER BY id DESC", (ws["id"],))
    hook = ws["hook_key"]
    if not hook:
        hook = secrets.token_hex(12)
        ex("UPDATE workspaces SET hook_key=? WHERE id=?", (hook, ws["id"]))
    return render_template("integrations.html", keys=keys, has_api="api" in g.plan["features"], form_url=S.app_url() + url_for("lead_form", slug=ws["slug"]),
                           hook_url=S.app_url() + url_for("lead_hook", key=hook), base=S.app_url())


@bp.route("/integrations/hook-reset", methods=["POST"])
@S.roles("owner", "admin", "lead", "manager")
def hook_reset():
    ex("UPDATE workspaces SET hook_key=? WHERE id=?", (secrets.token_hex(12), g.ws["id"]))
    S.audit("hook_key_reset")
    flash("Webhook URL reset. Update it in any form or automation that used the old one.")
    return redirect(url_for("ws.integrations"))


@bp.route("/integrations/api-keys", methods=["POST"])
@S.roles("owner", "admin")
def api_key_create():
    if "api" not in g.plan["features"]:
        flash("API access is included in the Team and Agency plans.")
        return redirect(url_for("ws.integrations"))
    if q("SELECT COUNT(*) c FROM api_keys WHERE workspace_id=?", (g.ws["id"],), one=True)["c"] >= 10:
        flash("You already have 10 API keys. Revoke one first.")
        return redirect(url_for("ws.integrations"))
    key = "gtm_" + secrets.token_urlsafe(32)
    scope = "write" if request.form.get("scope") == "write" else "read"
    ins("api_keys", dict(workspace_id=g.ws["id"], user_id=g.user["id"], name=S.clean_text(request.form.get("name"), 60) or "API key", prefix=key[:8], key_hash=S.sha(key), scope=scope))
    S.audit("api_key_created", scope)
    return render_template("api_key_created.html", key=key, scope=scope, base=S.app_url())     # shown once; only a hash is stored


@bp.route("/integrations/api-keys/<int:kid>/revoke", methods=["POST"])
@S.roles("owner", "admin")
def api_key_revoke(kid):
    ex("DELETE FROM api_keys WHERE id=? AND workspace_id=?", (kid, g.ws["id"]))
    S.audit("api_key_revoked")
    flash("API key revoked.")
    return redirect(url_for("ws.integrations"))


# ----------------------------------------------------------------- ownership transfer
@bp.route("/workspace/transfer", methods=["POST"])
@S.roles("owner")
def transfer_ownership():
    """Hand the workspace (and its billing) to another member. The old owner becomes an Admin."""
    f, u = request.form, g.user
    target = q("SELECT m.id AS mid, m.role, u.id AS uid, u.name, u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.id=? AND m.workspace_id=?",
               (S.to_int(f.get("mid"), 0), g.ws["id"]), one=True)
    ok = target and target["role"] in ("admin", "lead", "manager") and target["uid"] != u["id"] and f.get("confirm", "").strip() == "TRANSFER" \
        and check_password_hash(u["password_hash"], f.get("password", "")[:200])
    if ok and u["totp_on"]:
        ok = totp.verify(u["totp_secret"], f.get("code", ""), u["totp_last"] or 0) is not None
    if not ok:
        flash("Ownership was not transferred. Choose a teammate (Admin, Lead or Manager), type TRANSFER, and enter your password" + (" and a current two-factor code." if u["totp_on"] else "."))
        return redirect(url_for("ws.account"))
    me = q("SELECT id FROM memberships WHERE workspace_id=? AND user_id=?", (g.ws["id"], u["id"]), one=True)
    ex("UPDATE memberships SET role='admin' WHERE id=?", (me["id"],))
    ex("UPDATE memberships SET role='owner' WHERE id=?", (target["mid"],))
    ex("UPDATE workspaces SET owner_id=? WHERE id=?", (target["uid"], g.ws["id"]))
    S.audit("ownership_transferred", f"{u['email']} -> {target['email']}")
    S.send_email(target["email"], f"You are now the owner of {g.ws['name']} on {C.APP_NAME}", f"{u['name'] or u['email']} transferred ownership of the workspace \"{g.ws['name']}\" to you.\nYou can now manage billing and settings under Plan and Account.\n{S.app_url()}/app")
    flash(f"Ownership transferred to {target['name'] or target['email']}. You are now an Admin.")
    return redirect(url_for("dashboard"))


# ----------------------------------------------------------------- brand theming (business workspaces; not for personal-brand industry)
@bp.route("/account/theme", methods=["POST"])
@S.roles("owner", "admin")
def account_theme():
    color = S.clean_text(request.form.get("color"), 10)
    if not S.HEX_RE.match(color):
        flash("Enter a primary colour as a 6-digit hex code, e.g. #1E88E5.")
        return redirect(url_for("ws.account"))
    secondary = S.clean_text(request.form.get("secondary"), 10)
    if secondary and not S.HEX_RE.match(secondary):
        flash("Enter a secondary colour as a 6-digit hex code, e.g. #1E88E5, or leave it blank to pick one automatically.")
        return redirect(url_for("ws.account"))
    ex("UPDATE workspaces SET brand_color=?, secondary_color=? WHERE id=?", (color, secondary, g.ws["id"]))
    S.audit("brand_color_set", f"{color} / {secondary or 'auto'}")
    ex("UPDATE users SET pal='' WHERE id=?", (g.user["id"],))     # a freshly picked vibe must win over a palette picked earlier
    flash("Brand colours applied across your workspace.")
    return redirect(url_for("ws.account", cleared=1) + "#vibe")


@bp.route("/account/theme/reset", methods=["POST"])
@S.roles("owner", "admin")
def account_theme_reset():
    ex("UPDATE workspaces SET brand_color='', secondary_color='' WHERE id=?", (g.ws["id"],))
    S.audit("brand_color_reset")
    ex("UPDATE users SET pal='' WHERE id=?", (g.user["id"],))
    flash("Back to the default Debut theme.")
    return redirect(url_for("ws.account", cleared=1) + "#vibe")


# ----------------------------------------------------------------- first-time onboarding tour
@bp.route("/account/onboarded", methods=["POST"])
def onboarded():
    ex("UPDATE users SET onboarded=1 WHERE id=?", (g.user["id"],))
    return jsonify(ok=True)
