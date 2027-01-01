"""Shared helpers: plans & limits, audit log, email, storage, URL safety, workspace seeding."""
import collections, functools, hmac, os, re, uuid, socket, ipaddress, hashlib, secrets, smtplib, logging, datetime as dt
from email.message import EmailMessage
from urllib.parse import urlparse, urljoin
import requests
from flask import g, request, abort
import config as C
import db as D
import festivals as FEST
from db import q, ex, ins
from modules import MODULES, CHECKLIST, KEY_DATES, OUTREACH, SEED_TABLES
import industries as IND

log = logging.getLogger("gtm")


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))     # India has no daylight saving, so a fixed offset is exact


def now_ist():
    return dt.datetime.now(IST)


def now_utc():
    """The same clock as now_ist, expressed as UTC.

    Anything comparing against a stored created_at has to read the clock the rows were written by -
    db.ins now writes created_at from now_ist - or it is comparing two clocks that only happen to
    agree. The daily AI cap was doing exactly that: dt.datetime.now(UTC) against rows timestamped by
    the application, which is invisible in production and silently wrong under test.
    """
    return now_ist().astimezone(dt.timezone.utc)



def day_start_utc():
    """Midnight of today-in-India, written as the UTC timestamp the database stores.

    created_at is CURRENT_TIMESTAMP, which SQLite and Postgres both write in UTC. Comparing it against
    an Indian calendar date is wrong for the five and a half hours between IST midnight and UTC
    midnight: between 00:00 and 05:30 IST every "once a day" check thinks it has never run today, and
    sends again. This returns the right boundary to compare against.
    """
    start_ist = dt.datetime.combine(today(), dt.time.min, tzinfo=IST)
    return start_ist.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def today():
    """Today's date in India. The server runs in UTC, so a plain date.today() is still "yesterday" until 5:30 am IST."""
    return now_ist().date()


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


# ------------------------------------------------------------------ plans
ACTIVE_STATUSES = {"active", "authenticated", "pending"}


def plan_key(ws):
    """The plan a workspace is *currently* entitled to. Expired trials and lapsed subscriptions fall back to Free (nothing is deleted)."""
    # In the prelaunch edition everybody is on Early access, whatever their plan row says. The row
    # is left untouched: switching the edition back is a restart, not a data migration, and a
    # trial that quietly expired while the app was free must not lock someone out on the way back.
    if C.PRELAUNCH:
        return "prelaunch"
    t = today().isoformat()
    p = ws["plan"]
    if p == "trial":
        return "trial" if (ws["trial_ends"] or "") >= t else "free"
    if p in C.PAID_PLANS:
        st = ws["plan_status"]
        if st in ACTIVE_STATUSES or (st in ("cancelled", "completed") and (ws["period_end"] or "") >= t):
            return p
    return "free"


def plan_of(ws):
    # PRELAUNCH_PLAN is not in C.PLANS (see the note there), so it is resolved here rather
    # than by key. Everything that wants a plan goes through this function.
    return C.PRELAUNCH_PLAN if C.PRELAUNCH else C.PLANS[plan_key(ws)]


def feature_ok(ws, feature):
    return feature in plan_of(ws)["features"]


def month_key():
    return today().strftime("%Y-%m")


def credits_used(wid):
    r = q("SELECT COALESCE(SUM(credits),0) c FROM ai_usage WHERE workspace_id=? AND month=?", (wid, month_key()), one=True)
    return int(r["c"] or 0)


def ai_allowed_for(ws, feature, cost):
    """May this workspace spend `cost` credits on `feature` right now? No request context needed.

    `ai_guard` in views.py is the gate for anything a person clicks, but it reads g.user and g.plan,
    so it cannot be used by the scheduled publisher, which runs with no request at all. That is
    exactly where an ungated call is worst: nobody is watching, it repeats on a timer, and the bill
    arrives later. This is the same five checks against an explicit workspace row.
    """
    if not C.ai_live(feature):
        return False
    # Two different namespaces: `feature` is a key in C.AI_FEATURES (which call sites the server
    # allows at all), while a plan grants the blanket "ai" entitlement plus a credit allowance.
    p = plan_of(ws)
    if "ai" not in p["features"] or p["ai_credits"] <= 0:
        return False
    if C.AI_DAILY_CAP:
        spent_today = q("SELECT COALESCE(SUM(credits),0) c FROM ai_usage WHERE created_at>=?",
                        (now_utc().date().isoformat(),), one=True)["c"]
        if spent_today + cost > C.AI_DAILY_CAP:
            audit("ai_daily_cap_hit")
            return False
    return credits_used(ws["id"]) + cost <= p["ai_credits"]


def ai_record(wid, task, cost, user_id=None):
    """Write the spend down. A call that is checked but never recorded is an uncapped call."""
    ins("ai_usage", dict(workspace_id=wid, user_id=user_id, task=task, credits=cost, month=month_key()))


def record_count(wid):
    return sum(q(f"SELECT COUNT(*) c FROM {k} WHERE workspace_id=?", (wid,), one=True)["c"] for k in MODULES if k not in SEED_TABLES)


def trial_days_left(ws):
    if plan_key(ws) != "trial" or not ws["trial_ends"]:
        return None
    try:
        return (dt.date.fromisoformat(ws["trial_ends"]) - today()).days
    except ValueError:
        return None


# ------------------------------------------------------------------ audit / email
def rec_label(row, m=None):
    """A short human name for a record: its first field (title, name, metric...)."""
    try:
        first = m["fields"][0][0] if m else None
        for k in ([first] if first else []) + ["title", "name", "metric", "item", "handle", "text"]:
            if k and k in row.keys() and row[k]:
                return str(row[k])[:60]
    except Exception:
        pass
    return ""


def change_summary(m, old, data, limit=5):
    """['Status: Planned → Scheduled', ...] for the fields that really changed."""
    out = []
    if not old:
        return out
    for n, label, _typ, _opts in m["fields"]:
        if n in data and str(old[n] if old[n] is not None else "").strip() != str(data[n] if data[n] is not None else "").strip():
            a, b = str(old[n] or "empty")[:30], str(data[n] or "empty")[:30]
            out.append(f"{label}: {a} → {b}")
    return out[:limit]


def audit(action, detail="", wid=None, uid=None):
    try:
        ins("audit_log", dict(workspace_id=wid if wid is not None else (g.ws["id"] if g.get("ws") else None),
                              user_id=uid if uid is not None else (g.user["id"] if g.get("user") else None), action=action, detail=detail[:300]))
    except Exception:  # auditing must never break a request
        log.exception("audit failed")


def send_email(to, subject, body):
    """Returns True if sent. Without SMTP configured, logs the message (dev) and returns False."""
    if not C.SMTP_HOST:
        log.info("EMAIL (not sent, no SMTP configured) to=%s subject=%s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = C.SMTP_FROM, to, subject
    # Reply-To, always. Without a domain of your own, every relay rewrites the From address to
    # one of theirs (Brevo uses brevosend.com) because a free-mail From cannot be authenticated
    # and would be filtered as spoofing. The mail still arrives - but a customer who presses
    # reply is writing to the relay, and nobody reads that. Reply-To is what carries their
    # answer back to a mailbox you actually open, whatever the From was rewritten to.
    if C.SUPPORT_EMAIL and "@" in C.SUPPORT_EMAIL:
        msg["Reply-To"] = C.SUPPORT_EMAIL
    msg.set_content(body)
    try:
        # Port 465 is implicit TLS from the first byte (no STARTTLS handshake); everything else
        # (587, 25, custom) is plaintext-then-upgrade, and only upgraded if the server actually
        # advertises STARTTLS - some internal/trusted relays don't, and forcing it would just
        # crash the whole send instead of degrading gracefully.
        if C.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(C.SMTP_HOST, C.SMTP_PORT, timeout=15) as s:
                if C.SMTP_USER:
                    s.login(C.SMTP_USER, C.SMTP_PASSWORD)
                s.send_message(msg)
        else:
            with smtplib.SMTP(C.SMTP_HOST, C.SMTP_PORT, timeout=15) as s:
                s.ehlo()
                if s.has_extn("STARTTLS"):
                    s.starttls()
                    s.ehlo()
                if C.SMTP_USER:
                    s.login(C.SMTP_USER, C.SMTP_PASSWORD)
                s.send_message(msg)
        return True
    except Exception:
        log.exception("email failed")
        return False


# ------------------------------------------------------------------ URL safety
def clean_url(v):
    v = (v or "").strip()
    if not v:
        return ""
    if re.match(r"^https?://[^\s]+$", v, re.I):
        return v[:2000]
    if re.match(r"^[\w-]+(\.[\w-]+)+(/[^\s]*)?$", v):
        return ("https://" + v)[:2000]
    return ""


def _blocked_ip(ip):
    ip = ipaddress.ip_address(ip)
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified


def assert_public_url(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("bad url")
    for info in socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80)):
        if _blocked_ip(info[4][0]):
            raise ValueError("blocked address")


def safe_get(url, timeout=8, limit=2_000_000, hops=3):
    """Fetch a user-supplied URL without letting it reach internal services (SSRF guard). Follows a few redirects, re-checking each."""
    for _ in range(hops + 1):
        assert_public_url(url)
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (GTM-Studio feed reader)"}, timeout=timeout, allow_redirects=False, stream=True)
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308):
            url = urljoin(url, r.headers.get("Location", ""))
            continue
        r.raise_for_status()
        data = b""
        for chunk in r.iter_content(65536):
            data += chunk
            if len(data) > limit:
                break
        return data
    raise ValueError("too many redirects")


# ------------------------------------------------------------------ files
_S3 = None


def s3():
    global _S3
    if _S3 is None:
        import boto3  # optional dependency, only needed when S3_BUCKET is set
        _S3 = boto3.client("s3", region_name=C.S3_REGION, endpoint_url=C.S3_ENDPOINT or None)
    return _S3


IMG_SIG = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif")]


def sniff_image(data):
    for sig, ext in IMG_SIG:
        if data.startswith(sig):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def store_file(wid, ext, data):
    name = f"{uuid.uuid4().hex}.{ext}"
    if C.S3_BUCKET:
        s3().put_object(Bucket=C.S3_BUCKET, Key=f"{wid}/{name}", Body=data, ContentType=f"image/{'jpeg' if ext == 'jpg' else ext}")
        return f"s3:{wid}/{name}"
    d = os.path.join(C.UPLOAD_DIR, str(wid))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)
    return f"/media/{wid}/{name}"



def read_media(content):
    """The bytes of one of our own stored files, and the workspace it belongs to.

    Both the JPEG conversion and the colour picker need the file itself rather than its URL, and
    each had grown its own copy of this three-way walk over s3: / /media/ / somebody else's URL.
    Returns (None, None) for anything we did not store, which is the caller's signal to give up
    rather than to reach out to another site.
    """
    content = content or ""
    try:
        if content.startswith("s3:"):
            key = content[3:]
            return s3().get_object(Bucket=C.S3_BUCKET, Key=key)["Body"].read(), key.split("/", 1)[0]
        if content.startswith("/media/"):
            _, _, wid, name = content.split("/", 3)
            with open(os.path.join(C.UPLOAD_DIR, wid, os.path.basename(name)), "rb") as f:
                return f.read(), wid
    except Exception:
        log.exception("could not read stored file")
    return None, None


def as_jpeg(content):
    """Instagram accepts JPEG and nothing else - a PNG design is refused with a download error that
    tells the person nothing. Convert our own stored file once and keep the JPEG beside it."""
    content = content or ""
    if not content or content.lower().rsplit(".", 1)[-1] in ("jpg", "jpeg"):
        return content
    try:
        from PIL import Image
        import io as _io
        raw, wid = read_media(content)
        if raw is None:
            return content                       # someone else's URL: we cannot rewrite it
        im = Image.open(_io.BytesIO(raw))
        if im.mode in ("RGBA", "LA", "P"):       # a transparent background becomes white, not black
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im = im.convert("RGBA")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        out = _io.BytesIO()
        im.save(out, "JPEG", quality=92, optimize=True)
        return store_file(wid, "jpg", out.getvalue())
    except Exception:
        log.exception("jpeg conversion failed")
        return content


def media_sig(path):
    """A signature that makes one stored file readable without signing in.

    Instagram downloads the picture from its URL with no session of any kind, and so does every
    visitor to a link-in-bio page, a shared board or a client report. S3 solves this by handing
    out a presigned URL; on local disk this is the same idea. The signature covers this one file,
    so a picture being shareable never makes the rest of a workspace's uploads readable - which
    is what simply opening /media/ to everyone would have done.
    """
    return hmac.new(C.SECRET_KEY.encode(), path.encode(), hashlib.sha256).hexdigest()[:24]


def media_ok(path, sig):
    return bool(sig) and hmac.compare_digest(media_sig(path), sig)


def media_url(content):
    content = content or ""
    if content.startswith("s3:"):
        return s3().generate_presigned_url("get_object", Params={"Bucket": C.S3_BUCKET, "Key": content[3:]}, ExpiresIn=3600)
    if content.startswith("/media/"):
        return f"{content}?s={media_sig(content)}"
    return content


def delete_file(content):
    try:
        if (content or "").startswith("s3:"):
            s3().delete_object(Bucket=C.S3_BUCKET, Key=content[3:])
        elif (content or "").startswith("/media/"):
            _, _, wid, name = content.split("/", 3)
            os.remove(os.path.join(C.UPLOAD_DIR, wid, os.path.basename(name)))
    except Exception:
        pass


# ------------------------------------------------------------------ workspaces
def make_slug(name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "workspace"
    slug = base
    while q("SELECT 1 FROM workspaces WHERE slug=?", (slug,), one=True):
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


def to_int(v, default=None):
    """Parse a user-supplied id safely (fits a 32-bit DB integer); returns default for junk."""
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return default
    return n if 0 < n < 2**31 else default


def jbody():
    """JSON request body that must be an object; otherwise 400."""
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        abort(400)
    return d


def clean_text(v, n=5000):
    return str(v or "").replace("\x00", "").strip()[:n]


def can_assign(actor_role, new_role, target_role=None):
    """Role hierarchy check used by invites, role changes and removals."""
    r = C.RANK
    if new_role not in r or new_role == "owner" or actor_role not in r:
        return False
    if r[actor_role] <= r[new_role]:
        return False
    return target_role is None or r[actor_role] > r.get(target_role, 99)


def is_platform_admin(user):
    """Platform-owner access needs BOTH a listed email AND a verified mailbox (otherwise anyone could register the owner's address first)."""
    return bool(user) and bool(user["email_verified"]) and user["email"] in C.ADMIN_EMAILS and (bool(user["totp_on"]) or not C.REQUIRE_ADMIN_2FA)


def team_names(wid):
    return [m["name"] or m["email"] for m in q("SELECT u.name, u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.workspace_id=? AND m.role!='client' ORDER BY m.id", (wid,))]


def seats_used(wid):
    """Seats are staff and freelancers. Client-portal members have their own, separate allowance."""
    return q("SELECT COUNT(*) c FROM memberships WHERE workspace_id=? AND role!='client'", (wid,), one=True)["c"]


def clients_used(wid):
    return q("SELECT COUNT(*) c FROM memberships WHERE workspace_id=? AND role='client'", (wid,), one=True)["c"]


def client_members(wid, client_name):
    """Portal users belonging to one client (matched case-insensitively on the client name)."""
    n = (client_name or "").strip().lower()
    if not n:
        return []
    return [m for m in q("SELECT m.client_name, u.id AS uid, u.name, u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.workspace_id=? AND m.role='client'", (wid,))
            if (m["client_name"] or "").strip().lower() == n]


def apply_industry(wid, industry, personas=False, full=True):
    """Add an industry's checklist items and key dates (skipping ones already present). Optionally personas. Returns counts."""
    ind = IND.get(industry)
    n = dict(checklist=0, dates=0, personas=0)
    have = {r["item"] for r in q("SELECT item FROM launch_checklist WHERE workspace_id=?", (wid,))}
    for ph, items in ind["checklist"].items():
        for it in (items if full else items[:2]):      # new accounts get the two key steps per phase; the full list is one click away
            if it not in have:
                ins("launch_checklist", dict(workspace_id=wid, item=it, phase=ph, status="To do"))
                n["checklist"] += 1
    y = today().year
    have = [(date_name_key(r["name"]), r["date"]) for r in q("SELECT name, date FROM key_dates WHERE workspace_id=?", (wid,))]
    horizon = (today() + dt.timedelta(days=400)).isoformat()
    for name, md, kind in ind["key_dates"]:
        for yy in (y, y + 1):
            if f"{yy}-{md}" < today().isoformat() or f"{yy}-{md}" > horizon:
                continue      # only what is still ahead: a fresh account should not start with a year of past dates
            if not date_seen(have, name, f"{yy}-{md}"):      # "Christmas" and "Christmas Day" are one date
                ins("key_dates", dict(workspace_id=wid, name=name, date=f"{yy}-{md}", kind=kind))
                have.append((date_name_key(name), f"{yy}-{md}"))
                n["dates"] += 1
    # An industry kit gets the moving festivals too - see seed_workspace for why these cannot live
    # in a month-and-day list. date_seen keeps a kit that already names Diwali from doubling it.
    for name, ds, kind in FEST.between(today().isoformat(), horizon):
        if not date_seen(have, name, ds):
            ins("key_dates", dict(workspace_id=wid, name=name, date=ds, kind=kind, notes=FEST.note_for(name, ds)))
            have.append((date_name_key(name), ds))
            n["dates"] += 1
    if personas:
        have = {r["name"] for r in q("SELECT name FROM personas WHERE workspace_id=?", (wid,))}
        for p in ind["personas"]:
            if p["name"] not in have:
                ins("personas", dict(p, workspace_id=wid))
                n["personas"] += 1
    return n


def seed_watch(wid, industry):
    """Starter Market Pulse watchlist for the industry (skips terms already present)."""
    have = {r["term"].lower() for r in q("SELECT term FROM watchlist WHERE workspace_id=?", (wid,))}
    n = 0
    for term, typ, reg in IND.WATCH.get(industry, IND.WATCH["general"]):
        if term.lower() not in have:
            ins("watchlist", dict(workspace_id=wid, term=term, type=typ, region=reg))
            n += 1
    return n


def date_name_key(name):
    """'Christmas Day', "Christmas" and 'christmas' all become 'christmas', so one date is not listed twice."""
    n = re.sub(r"[^a-z0-9 ]", "", (name or "").lower().replace("'", ""))
    n = re.sub(r"\b(day|eve|festival|public holiday|india)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def date_seen(have, name, date):
    k = date_name_key(name)
    return any(d == date and (n == k or (n and k and (n.startswith(k) or k.startswith(n)))) for n, d in have)


def dedupe_key_dates(wid):
    """Drops repeats of the same date under near-identical names, keeping the first one added."""
    rows = q("SELECT id, name, date FROM key_dates WHERE workspace_id=? ORDER BY id", (wid,))
    kept, gone = [], 0
    for r in rows:
        if date_seen(kept, r["name"], r["date"]):
            ex("DELETE FROM key_dates WHERE id=? AND workspace_id=?", (r["id"], wid))
            gone += 1
        else:
            kept.append((date_name_key(r["name"]), r["date"]))
    return gone


def seed_workspace(wid, industry="general", kit=False):
    if not (kit and (IND.get(industry) or {}).get("checklist")):      # an industry kit brings its own checklist; do not stack two
        for ph, items in CHECKLIST.items():
            for it in items[:2]:
                ins("launch_checklist", dict(workspace_id=wid, item=it, phase=ph, status="To do"))
    y = today().year
    horizon = (today() + dt.timedelta(days=400)).isoformat()
    for name, md, kind in KEY_DATES:
        if "halloween" in name.lower() and industry not in ("d2c", "fashion"):
            continue      # a SaaS or a clinic has no Halloween campaign
        for yy in (y, y + 1):
            ds = f"{yy}-{md}"
            if today().isoformat() <= ds <= horizon:      # upcoming only: a new account should not open on a year of past dates
                ins("key_dates", dict(workspace_id=wid, name=name, date=ds, kind=kind))
    # The moving festivals, with their real dates. KEY_DATES above can only hold a month and a day,
    # which is why Diwali was never in it: it is 29 October in 2027 and 17 October in 2028. Without
    # these a calendar built for Indian businesses opened with the biggest selling season missing.
    # date_seen, not an exact name match: KEY_DATES calls it "Independence Day (India)" and the
    # festival list calls it "Independence Day", so an exact match seeded 15 August twice.
    seen = [(date_name_key(r["name"]), r["date"]) for r in q("SELECT name, date FROM key_dates WHERE workspace_id=?", (wid,))]
    for name, ds, kind in FEST.between(today().isoformat(), horizon):
        if not date_seen(seen, name, ds):
            ins("key_dates", dict(workspace_id=wid, name=name, date=ds, kind=kind, notes=FEST.note_for(name, ds)))
            seen.append((date_name_key(name), ds))
    for n, ch, au, su, bo in OUTREACH:
        ins("outreach_templates", dict(workspace_id=wid, name=n, channel=ch, audience=au, subject=su, body=bo))
    for sv, un in [("Blog article (SEO)", "per word"), ("Website copy", "per project"), ("Social media pack (12 posts)", "per month"), ("Video script", "per piece"),
                   ("Email newsletter", "per piece"), ("Case study", "per piece"), ("Press release", "per piece"), ("Product descriptions", "per piece"), ("Short video edit", "per video")]:
        ins("rate_card", dict(workspace_id=wid, service=sv, unit=un))
    seed_watch(wid, industry)
    if industry != "general":
        apply_industry(wid, industry, personas=kit, full=False)


def create_workspace(user_id, name, industry="general", kit=False):
    industry = industry if industry in IND.INDUSTRIES else "general"
    wid = ins("workspaces", dict(name=name[:80], slug=make_slug(name), plan="trial", plan_status="trialing", industry=industry, ics_key=secrets.token_hex(16), hook_key=secrets.token_hex(12),
                                 trial_ends=(today() + dt.timedelta(days=C.TRIAL_DAYS)).isoformat(), owner_id=user_id, founding=1 if C.FOUNDING_OPEN else 0))
    ins("memberships", dict(workspace_id=wid, user_id=user_id, role="owner"))
    seed_workspace(wid, industry, kit)
    return wid


def needs_verify(user):
    """Email verification only blocks features when this server can actually send the verification mail; otherwise nobody could ever pass it."""
    return bool(C.SMTP_HOST) and not user["email_verified"]


EVERGREEN = [   # (kind, title, channel, format): ideas that work for any business, so the calendar never runs out
    ("Trust", "Behind the scenes: how {brand} gets made", "Instagram", "Reel / Short"), ("Trust", "Meet the team behind {brand}", "Instagram", "Carousel"), ("Trust", "Customer story: why they chose {brand}", "LinkedIn", "Post"),
    ("Trust", "Three questions people always ask us", "Instagram", "Carousel"), ("Trust", "Myth vs fact about what we do", "Instagram", "Carousel"), ("Trust", "Our story in 60 seconds", "YouTube", "Video"),
    ("Engage", "Poll: which do you prefer?", "Instagram", "Story"), ("Engage", "Ask me anything: open the question box", "Instagram", "Story"), ("Engage", "This or that: quick fun poll", "WhatsApp", "Post"),
    ("Engage", "Caption this photo contest", "Facebook", "Post"), ("Engage", "Share your photo with us and win a shout-out", "Instagram", "Story"),
    ("Educate", "One tip our customers love", "Instagram", "Reel / Short"), ("Educate", "Do this, not that: 3 quick tips", "Instagram", "Carousel"), ("Educate", "A beginner's guide to choosing well", "LinkedIn", "Article"),
    ("Educate", "Ten-second how-to", "YouTube", "Video"), ("Educate", "Common mistakes and how to avoid them", "Email", "Newsletter"),
    ("Sell", "Offer reminder: this week only", "WhatsApp", "Post"), ("Sell", "Before and after with {brand}", "Instagram", "Carousel"), ("Sell", "Customer reviews roundup", "Facebook", "Post"),
    ("Sell", "Best seller spotlight", "Instagram", "Reel / Short"), ("Sell", "Bundle idea: buy together and save", "Email", "Newsletter"), ("Sell", "Last call: offer ends tonight", "Instagram", "Story"),
    ("Community", "Thank you note to our customers", "Instagram", "Story"), ("Community", "Monthly recap: what happened at {brand}", "Email", "Newsletter"),
]


def seed_suggested_posts(wid, industry, n=6, channels=None, avoid=(), begin=None, evergreen=False):
    """Fill the next two weeks with ideas from the industry bank so a new calendar is never empty. They are plain 'Idea' items the person can edit, move or delete.
    `channels` (from the welcome questions) re-homes each idea onto a channel the person actually uses."""
    ideas = (IND.get(industry) or {}).get("ideas") or []
    if not ideas:
        return 0
    start = begin or today()
    n = max(1, min(14, int(n)))
    offsets = [1] if n == 1 else sorted({round(1 + i * 13 / (n - 1)) for i in range(n)})
    brand = (q("SELECT name FROM workspaces WHERE id=?", (wid,), one=True) or {"name": "us"})["name"].replace(" (demo)", "")
    usable = [x for x in ideas if "[" not in x[1]] or ideas      # skip fill-in-the-blank templates
    if evergreen:
        usable = usable + [(k, t.replace("{brand}", brand), c, f) for k, t, c, f in EVERGREEN]
    seen, made = {a.lower() for a in avoid}, 0
    step = max(1, len(usable) // max(1, n))
    # What this account's own measured posts say to do more of. Empty until Instagram has reported
    # on enough of them, and then it only nudges: the format it knows reaches further, and the day
    # it knows does better. Every nudged item says in its note which number put it there, so the
    # person can disagree with the evidence rather than with Debut.
    steer = {}
    try:
        import insights as _ins
        steer = _ins.steer(wid) or {}
    except Exception:
        steer = {}
    WDAY = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if steer.get("weekday") in WDAY:
        want = WDAY.index(steer["weekday"])
        moved = []
        for off in offsets:
            d = start + dt.timedelta(days=off)
            shift = (want - d.weekday()) % 7
            moved.append(off + shift if 1 <= off + shift <= 14 else off)
        offsets = sorted(set(moved)) or offsets
    for i, off in enumerate(offsets):
        pick = usable[(i * step) % len(usable)]
        j = 0
        while pick[1].lower() in seen and j < len(usable):
            j += 1
            pick = usable[(i * step + j) % len(usable)]
        if pick[1].lower() in seen:
            continue
        seen.add(pick[1].lower())
        ch, fmt = pick[2], pick[3]
        if channels and ch not in channels:
            ch, fmt = channels[i % len(channels)], {"Email": "Newsletter", "LinkedIn": "Post", "YouTube": "Video", "WhatsApp": "Post", "Facebook": "Post"}.get(channels[i % len(channels)], fmt)
        why = ""
        if steer.get("format") and ch == "Instagram" and fmt != steer["format"]:
            fmt, why = steer["format"], " " + steer.get("format_why", "")
        if steer.get("weekday_why") and (start + dt.timedelta(days=off)).strftime("%A") == steer.get("weekday"):
            why += " " + steer["weekday_why"]
        ins("content_items", dict(workspace_id=wid, title=pick[1][:120], channel=ch, format=fmt, status="Idea", publish_date=(start + dt.timedelta(days=off)).isoformat(),
                                  notes=f"Suggested by Debut ({pick[0]}).{why} Edit it, move it, or delete it."))
        made += 1
    return made


def plan_more_posts(wid, industry):
    """The calendar is running low: add the next two weeks. Key dates coming up get their own post first, then fresh ideas on the channels this workspace already uses,
    at about the pace it has actually been posting."""
    t = today()
    recent = q("SELECT channel, title FROM content_items WHERE workspace_id=? AND publish_date>=?", (wid, (t - dt.timedelta(days=28)).isoformat()))
    titles = [r["title"] for r in q("SELECT title FROM content_items WHERE workspace_id=? AND publish_date>=?", (wid, (t - dt.timedelta(days=45)).isoformat()))]      # an idea can come back after six weeks
    chans = [c for c, _ in collections.Counter(r["channel"] for r in recent if r["channel"]).most_common(3)] or None
    pace = max(4, min(10, round(len(recent) / 2)))
    made = 0
    for kd in q("SELECT name, date FROM key_dates WHERE workspace_id=? AND date BETWEEN ? AND ? ORDER BY date LIMIT 3", (wid, t.isoformat(), (t + dt.timedelta(days=21)).isoformat())):
        base = re.sub(r"\s*\(.*?\)", "", kd["name"]).strip()
        ttl = f"Post for {base}"
        if any(ttl.lower() == x.lower() for x in titles):
            continue
        d = dt.date.fromisoformat(kd["date"]) - dt.timedelta(days=1)
        ins("content_items", dict(workspace_id=wid, title=ttl, channel=(chans or ["Instagram"])[0], format="Post", status="Idea", publish_date=max(d, t + dt.timedelta(days=1)).isoformat(),
                                  notes=f"Suggested by Debut ({kd['name']} is on {kd['date']}). Edit it, move it, or delete it."))
        made += 1
    return made + seed_suggested_posts(wid, industry, pace, chans, avoid=titles, begin=t, evergreen=True)


def delete_workspace_data(wid):
    for it in q("SELECT content FROM board_items WHERE workspace_id=? AND kind='image'", (wid,)):
        delete_file(it["content"])
    wipe_workspace_data(wid)
    ex("DELETE FROM workspaces WHERE id=?", (wid,))


def wipe_workspace_data(wid, keep_members=False):
    """Remove every record in a workspace (and its uploaded images), leaving the workspace row itself."""
    for it in q("SELECT content FROM board_items WHERE workspace_id=? AND kind='image'", (wid,)):
        delete_file(it["content"])
    tables = list(MODULES) + ["boards", "board_items", "invites", "ai_usage", "comments", "notifications", "api_keys", "feedback", "pulse_runs", "kudos", "presence", "reactions"]
    if not keep_members:
        tables.append("memberships")
    for t in tables:
        ex(f"DELETE FROM {t} WHERE workspace_id=?", (wid,))
    ex("DELETE FROM audit_log WHERE workspace_id=?", (wid,))


def delete_user(uid):
    """Delete a person completely: every workspace they own, their memberships, keys, push devices and the account itself."""
    for w in q("SELECT id FROM workspaces WHERE owner_id=?", (uid,)):
        delete_workspace_data(w["id"])
    for sql in ("DELETE FROM memberships WHERE user_id=?", "DELETE FROM push_subs WHERE user_id=?", "DELETE FROM api_keys WHERE user_id=?",
                "DELETE FROM notifications WHERE user_id=?", "DELETE FROM reactions WHERE user_id=?", "DELETE FROM presence WHERE user_id=?",
                "DELETE FROM kudos WHERE from_user=? OR to_user=?", "DELETE FROM users WHERE id=?"):
        ex(sql, (uid, uid) if "OR" in sql else (uid,))


# ------------------------------------------------------------------ access control


def roles(*allowed):
    def deco(f):
        @functools.wraps(f)
        def w(*a, **k):
            if g.get("role") not in allowed:
                abort(403)
            return f(*a, **k)
        return w
    return deco


# ------------------------------------------------------------------ collaboration: members, mentions, notifications, digests
def members(wid, clients=False):
    """Workspace members for assignment, @mentions and approvals. Portal clients are excluded unless asked for."""
    return q("SELECT m.role, u.id AS uid, u.name, u.email FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.workspace_id=?" + ("" if clients else " AND m.role!='client'") + " ORDER BY m.id", (wid,))


def find_member(wid, text):
    """Match free text typed in an assignee/owner field to a workspace member (full name or email, case-insensitive)."""
    t = (text or "").strip().lower()
    if not t:
        return None
    for m in members(wid):
        if t in ((m["name"] or "").strip().lower(), (m["email"] or "").lower()):
            return m
    return None


def mentioned_ids(wid, text):
    """User ids @mentioned in a comment: '@Full Name' or '@FirstName' (first names only when unique)."""
    low = (text or "").lower()
    ms = members(wid)
    firsts = [((m["name"] or "").split() or [""])[0].lower() for m in ms]
    out = set()
    for m, first in zip(ms, firsts):
        full = (m["name"] or "").strip().lower()
        if (full and "@" + full in low) or (first and firsts.count(first) == 1 and re.search(r"@" + re.escape(first) + r"\b", low)):
            out.add(m["uid"])
    return out


def notify(wid, uid, kind, message, link=""):
    if uid:
        try:
            ins("notifications", dict(workspace_id=wid, user_id=uid, kind=kind, message=message[:300], link=link[:300]))
        except Exception:
            log.exception("notify failed")
        send_push(uid, message, link)


_VAPID = {}


def vapid():
    """(public, private) web-push keys. Uses the VAPID_* env vars when set, otherwise makes a pair once and keeps it in the database, so push works with no setup."""
    if C.VAPID_PUBLIC and C.VAPID_PRIVATE:
        return C.VAPID_PUBLIC, C.VAPID_PRIVATE
    if _VAPID.get("k"):
        return _VAPID["k"]
    row = q("SELECT v FROM kv WHERE k='vapid'", one=True)
    if not row:
        import base64
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization as ser
        k = ec.generate_private_key(ec.SECP256R1())
        b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
        pub = b(k.public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint))
        priv = b(k.private_numbers().private_value.to_bytes(32, "big"))
        try:
            ins_kv = ex("INSERT INTO kv (k, v) VALUES ('vapid', ?)", (pub + "|" + priv,))
        except Exception:
            pass
        row = q("SELECT v FROM kv WHERE k='vapid'", one=True)
    pub, priv = row["v"].split("|", 1)
    _VAPID["k"] = (pub, priv)
    return _VAPID["k"]


def claim_job(name, stamp):
    """True for exactly one caller per stamp (e.g. one process per day), so several workers never send the same job twice."""
    if q("SELECT 1 FROM kv WHERE k=?", ("job:" + name,), one=True) is None:
        try:
            ex("INSERT INTO kv (k, v) VALUES (?, '')", ("job:" + name,))
        except Exception:
            pass
    return ex("UPDATE kv SET v=? WHERE k=? AND v<>?", (stamp, "job:" + name, stamp)) == 1


def run_due_jobs():
    """What the built-in scheduler runs every minute: due reminders always; the morning round from 9:00 IST and the evening streak saver from 20:00 IST, once a day each."""
    now = now_ist()
    out = {"reminders": fire_due_reminders()}
    try:
        import social as _social
        out["published"] = _social.publish_due()          # send anything whose scheduled time has come
    except Exception:
        log.exception("publish_due failed")
    day = now.strftime("%Y-%m-%d")
    if now.hour >= 9 and claim_job("morning", day):
        out["digests"], out["pushes"], out["nudges"] = send_digests(), morning_push(), client_approval_nudges()
        try:
            import social as _soc
            out["insights"] = _soc.refresh_all()          # yesterday's numbers, brought in once a day
        except Exception:
            log.exception("insights refresh failed")
    if now.hour >= 20 and claim_job("evening", day):
        out["evening"] = evening_push()
    # Monday morning: last week against the week before, written down for every workspace that
    # collects. The numbers were already arriving daily; this is what makes them add up to
    # something the owner can act on, and what the planner reads before proposing the next posts.
    if now.weekday() == 0 and now.hour >= 9 and claim_job("weekly", day):
        try:
            out["weekly"] = weekly_reviews()
        except Exception:
            log.exception("weekly review failed")
    return out


def weekly_reviews():
    """Write each collecting workspace's weekly review. Skipped where the owner switched it off."""
    import insights as _ins
    made = 0
    for r in q("""SELECT DISTINCT s.workspace_id, w.auto_insights FROM social_accounts s
                  JOIN workspaces w ON w.id = s.workspace_id WHERE s.platform='instagram'"""):
        if not (r["auto_insights"] if "auto_insights" in r.keys() else 1):
            continue
        if _ins.save_week_review(r["workspace_id"]):
            made += 1
    return made


_SCHED = {"on": False}


def start_scheduler(app):
    """Background thread so reminders and daily pushes work without an outside cron service. Safe with several workers (claim_job) and a no-op in tests."""
    import threading
    import time as _t
    if _SCHED["on"] or app.config.get("TESTING") or os.environ.get("SCHEDULER", "1") == "0":
        return False
    _SCHED["on"] = True

    def loop():
        _t.sleep(20)
        while True:
            try:
                with app.app_context():
                    run_due_jobs()
            except Exception:
                log.exception("scheduler tick failed")
            _t.sleep(60)
    threading.Thread(target=loop, daemon=True, name="debut-scheduler").start()
    return True


def send_push(uid, message, link=""):
    """Best-effort web push to every device the user turned push on for."""
    try:
        vpub, vpriv = vapid()
    except Exception:
        log.exception("vapid keys")
        return
    import json as _j
    import threading
    subs = [dict(r) for r in q("SELECT id, endpoint, p256dh, auth FROM push_subs WHERE user_id=?", (uid,))]
    if not subs:
        return
    payload = _j.dumps({"title": "Debut", "body": message[:140], "url": link or "/app"})

    def run():
        try:
            from pywebpush import webpush, WebPushException
        except Exception:
            return
        for sub in subs:
            try:
                webpush(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}, data=payload,
                        vapid_private_key=vpriv, vapid_claims={"sub": C.VAPID_SUBJECT}, ttl=3600)
            except WebPushException as e:
                if getattr(e, "response", None) is not None and e.response.status_code in (404, 410):
                    try:
                        ex("DELETE FROM push_subs WHERE id=?", (sub["id"],))
                    except Exception:
                        pass
            except Exception:
                log.exception("push failed")
    threading.Thread(target=run, daemon=True).start()


def unread_count(uid, wid):
    return q("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND workspace_id=? AND is_read=0", (uid, wid), one=True)["c"]


def digest_text(user):
    """Plain-text daily digest for one user across their workspaces; None when there is nothing to say."""
    t = today()
    t0, t3 = t.isoformat(), (t + dt.timedelta(days=3)).isoformat()
    keys = {(user["name"] or "").strip().lower(), (user["email"] or "").lower()} - {""}
    blocks = []
    for m in q("SELECT m.role, w.id AS wid, w.name FROM memberships m JOIN workspaces w ON w.id=m.workspace_id WHERE m.user_id=? AND m.role!='client'", (user["id"],)):
        w, lines = m["wid"], []
        mine = [x for x in q("SELECT * FROM tasks WHERE workspace_id=? AND status!='Done' AND due_date!='' AND due_date<=? ORDER BY due_date LIMIT 200", (w, t3)) if (x["assignee"] or "").strip().lower() in keys]
        lines += [f"  - {'OVERDUE ' if x['due_date'] < t0 else 'due ' + x['due_date'] + ': '}{x['title']}" for x in mine[:10]]
        pub = [x for x in q("SELECT * FROM content_items WHERE workspace_id=? AND status!='Published' AND publish_date BETWEEN ? AND ? ORDER BY publish_date LIMIT 200", (w, t0, t3)) if (x["owner"] or "").strip().lower() in keys]
        lines += [f"  - publishing {x['publish_date']}: {x['title']} [{x['status']}]" for x in pub[:10]]
        if m["role"] in C.TEAM_MANAGERS:
            n = q("SELECT COUNT(*) c FROM content_items WHERE workspace_id=? AND status='Review'", (w,), one=True)["c"] + q("SELECT COUNT(*) c FROM content_orders WHERE workspace_id=? AND status IN ('Editing / QA','Client review')", (w,), one=True)["c"]
            if n:
                lines.append(f"  - {n} item(s) waiting for your approval")
        if lines:
            blocks.append(f"{m['name']}\n" + "\n".join(lines))
    if not blocks:
        return None
    from itsdangerous import URLSafeSerializer
    unsub = app_url() + "/unsubscribe/" + URLSafeSerializer(C.SECRET_KEY, salt="unsub").dumps(user["id"])
    return f"Hi {user['name'] or ''},\n\nHere is what needs you:\n\n" + "\n\n".join(blocks) + f"\n\nOpen {C.APP_NAME}: {app_url()}/app\n\nStop these emails: {unsub}\n"


def send_digests():
    """Run daily from cron: `python manage.py send-digests`. Only verified users who haven't opted out; only when there is something to report."""
    sent = 0
    for u in q("SELECT * FROM users WHERE digest=1 AND email_verified=1"):
        body = digest_text(u)
        if body and send_email(u["email"], f"Your {C.APP_NAME} digest", body):
            sent += 1
    return sent


def _who(r):
    u = q("SELECT name FROM users WHERE id=?", (r["by_user"],), one=True)
    return ((u["name"] or "A teammate").split()[0]) if u else "A teammate"


def fire_due_reminders(uid=None):
    """Notify (in-app + push) for reminders whose time has come. Safe to call often: each reminder fires once."""
    now = now_ist().strftime("%Y-%m-%d %H:%M")
    rows = q("SELECT * FROM reminders WHERE fired=0 AND done=0 AND remind_at<=?" + (" AND user_id=?" if uid else ""), (now, uid) if uid else (now,))
    for r in rows:
        ex("UPDATE reminders SET fired=1 WHERE id=?", (r["id"],))
        notify(r["workspace_id"], r["user_id"], "reminder", "⏰ " + (_who(r) + ": " if r["by_user"] and r["by_user"] != r["user_id"] else "") + r["text"], r["link"] or "/reminders")
        rep = (r["repeat"] if "repeat" in r.keys() else "") or ""
        if rep in ("daily", "weekly"):
            nxt = dt.datetime.strptime(r["remind_at"], "%Y-%m-%d %H:%M") + dt.timedelta(days=1 if rep == "daily" else 7)
            while nxt.strftime("%Y-%m-%d %H:%M") <= now:
                nxt += dt.timedelta(days=1 if rep == "daily" else 7)
            ex("UPDATE reminders SET done=1 WHERE id=?", (r["id"],))
            ins("reminders", dict(workspace_id=r["workspace_id"], user_id=r["user_id"], text=r["text"], remind_at=nxt.strftime("%Y-%m-%d %H:%M"), link=r["link"], repeat=rep, by_user=r["by_user"] or 0))
    return len(rows)


def morning_push():
    """A short push to every person who turned push on and has posts to publish today or tasks that are overdue. Silent when there is nothing to say."""
    t = today().isoformat()
    sent = 0
    for u in q("SELECT DISTINCT u.id, u.name FROM users u JOIN push_subs p ON p.user_id=u.id"):
        posts = tasks = 0
        for m in q("SELECT workspace_id AS wid FROM memberships WHERE user_id=? AND role NOT IN ('client','viewer')", (u["id"],)):
            posts += q("SELECT COUNT(*) c FROM content_items WHERE workspace_id=? AND publish_date=? AND status NOT IN ('Published','On hold')", (m["wid"], t), one=True)["c"]
            tasks += q("SELECT COUNT(*) c FROM tasks WHERE workspace_id=? AND status!='Done' AND due_date!='' AND due_date<?", (m["wid"], t), one=True)["c"]
        if today().weekday() == 6:
            send_push(u["id"], "🎁 Your week, wrapped is ready. Tap to see it.", "/wrapped")
            sent += 1
            continue
        if posts or tasks:
            bits = ([f"{posts} post{'s' if posts != 1 else ''} to publish today"] if posts else []) + ([f"{tasks} overdue task{'s' if tasks != 1 else ''}"] if tasks else [])
            send_push(u["id"], "☀️ " + " and ".join(bits) + ". Tap to open.", "/app")
            sent += 1
    return sent


def client_approval_nudges():
    """Once a day: tell each client how many posts are waiting for their OK (in-app + push). Silent when none."""
    sent = 0
    day = day_start_utc()
    for m in q("SELECT workspace_id, user_id, client_name FROM memberships WHERE role='client'"):
        cn = (m["client_name"] or "").strip()
        if not cn:
            continue
        n = len(q("SELECT id FROM content_items WHERE workspace_id=? AND status='Review' AND LOWER(client)=LOWER(?)", (m["workspace_id"], cn)))
        if not n:
            continue
        msg = f"{n} post{'s' if n != 1 else ''} waiting for your OK"
        if q("SELECT id FROM notifications WHERE user_id=? AND kind='nudge' AND message=? AND created_at>=?", (m["user_id"], msg, day), one=True):
            continue
        notify(m["workspace_id"], m["user_id"], "nudge", msg, "/portal")
        sent += 1
    return sent


def evening_push():
    """Streak saver: push to people with push on, a streak of 3+ days and nothing done yet today. Silent otherwise."""
    import datetime as _dt
    t = today()
    sent = 0
    for u in q("SELECT DISTINCT u.id FROM users u JOIN push_subs p ON p.user_id=u.id"):
        days = {str(r["created_at"])[:10] for r in q("SELECT created_at FROM audit_log WHERE user_id=? ORDER BY id DESC LIMIT 800", (u["id"],))}
        if t.isoformat() in days:
            continue
        n, d = 0, t - _dt.timedelta(days=1)
        while d.isoformat() in days:
            n += 1
            d -= _dt.timedelta(days=1)
        if n >= 3:
            send_push(u["id"], f"🔥 Your {n}-day streak ends tonight. One quick post keeps it alive.", "/studio")
            sent += 1
    return sent


# ------------------------------------------------------------------ Market Pulse storage
import json


def pulse_watch(wid, cap):
    """What to track: the workspace's watchlist plus its Competitors (auto-added), trimmed to the plan's limit."""
    watch = [dict(term=(r["term"] or "").strip()[:80], type=r["type"] or "Keyword", region=r["region"] or "Both") for r in q("SELECT term, type, region FROM watchlist WHERE workspace_id=? ORDER BY id", (wid,))]
    seen = {w["term"].lower() for w in watch}
    for c in q("SELECT name FROM competitors WHERE workspace_id=? ORDER BY id LIMIT 30", (wid,)):
        n = (c["name"] or "").strip()[:80]
        if n and n.lower() not in seen:
            seen.add(n.lower())
            watch.append(dict(term=n, type="Competitor", region="Both"))
    watch = [w for w in watch if w["term"] and w["type"] in ("Keyword", "Competitor", "Brand", "Subreddit") and w["region"] in ("India", "Global", "Both")]
    return watch[:cap]


def latest_pulse(wid):
    r = q("SELECT payload FROM pulse_runs WHERE workspace_id=? ORDER BY id DESC LIMIT 1", (wid,), one=True)
    if not r:
        return None
    try:
        return json.loads(r["payload"])
    except ValueError:
        return None


def pulse_age_minutes(data):
    try:
        return (dt.datetime.now() - dt.datetime.fromisoformat(data["generated"])).total_seconds() / 60
    except Exception:
        return 10 ** 6


def run_pulse(wid, industry, plan):
    """Fetch live data for the workspace and store it. Marks terms that were not in the previous run as new."""
    import pulse
    prev = latest_pulse(wid)
    data = pulse.collect(pulse_watch(wid, plan["watch"]), industry)
    before = {row[0] for row in (prev or {}).get("terms", [])}
    data["terms"] = [(t, c, t not in before and bool(prev)) for t, c in data["terms"]]
    ins("pulse_runs", dict(workspace_id=wid, payload=json.dumps(data)))
    old = [r["id"] for r in q("SELECT id FROM pulse_runs WHERE workspace_id=? ORDER BY id DESC", (wid,))][8:]
    for i in old:
        ex("DELETE FROM pulse_runs WHERE id=?", (i,))
    return data


# ------------------------------------------------------------------ brand theming (business workspaces only; personal_brand always stays lavender)
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _mix(hexcolor, target, amt):
    """Blend hexcolor toward target (0,0,0)=black or (255,255,255)=white by amt (0-1)."""
    r, g, b = int(hexcolor[1:3], 16), int(hexcolor[3:5], 16), int(hexcolor[5:7], 16)
    tr, tg, tb = target
    mix = lambda c, t: round(c + (t - c) * amt)
    return "#%02x%02x%02x" % (mix(r, tr), mix(g, tg), mix(b, tb))


def _rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _lum(h):
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(c / 255) for c in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


DARK_INK = "#1b1433"


def _darken_until(hexcolor, bg="#ffffff", need=4.5):
    """Darken a colour step by step until it is readable as text on bg."""
    c = hexcolor
    for _ in range(12):
        if contrast(c, bg) >= need:
            break
        c = _mix(c, (0, 0, 0), 0.15)
    return c


DARK_CARD = "#1d1930"


def _lift(hexcolor, need=3.2):
    """Lighten a brand colour until it stands out against the dark theme's cards (dark brand colours like ink or navy would vanish)."""
    c = hexcolor
    for _ in range(10):
        if contrast(c, DARK_CARD) >= need:
            break
        c = _mix(c, (255, 255, 255), 0.14)
    return c


def _text_on(c1, c2, need=3.4):
    """White or dark text, whichever reads on BOTH ends of a gradient; None if neither does."""
    for ink in ("#ffffff", DARK_INK):
        if min(contrast(ink, c1), contrast(ink, c2)) >= need:
            return ink
    return None


def _crisp(pri, sec):
    """Try for comfortably readable text (4.5:1) by nudging the light end only a little toward the primary;
    returns (ink, gradient end) or None when that would change the look too much."""
    for t in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
        g = _mix(sec, _rgb(pri), t) if t else sec
        ink = _text_on(pri, g, 4.5)
        if ink:
            return ink, g
    return None


def app_url():
    """The site's public address. APP_URL when it is set; otherwise the address this request came in on, so emails and
    share links never point at the 127.0.0.1 development default on a live site."""
    base = C.APP_URL
    if "127.0.0.1" in base or "localhost" in base:
        try:
            from flask import request, has_request_context
            if has_request_context() and request.host and not request.host.startswith(("127.0.0.1", "localhost")):
                return request.url_root.rstrip("/")
        except Exception:
            pass
    return base


PALETTE_ROLES = ("Base", "Accent", "Highlight", "Soft tint", "Ink")


def photo_palette(raw, want=5):
    """The colours that are actually in a photograph, as hex codes with a role each.

    A mood board starts with a picture far more often than with a hex code: somebody shoots the
    product on their own table, or saves a reference, and then has to eyedrop it in another app and
    type the codes back in. This reads them straight off the picture.

    Pillow's own quantize answers the wrong question on its own. It returns the most *common*
    colours, so a photo shot against a beige wall comes back as five beiges - true, and useless as a
    palette. So the frequent colours are the candidates, and the pick is weighted: a colour has to
    earn its place by being both present and distinct from the ones already taken, and saturation
    counts for something, or the one colour the picture is actually about (the saffron on the
    sweets, half a percent of the pixels) loses to the tablecloth.

    Returns a list of (hex, role) worst case empty - never raises, because a palette is a nicety
    and the picture it came from is already on the board.
    """
    try:
        from PIL import Image
        import io as _io
        im = Image.open(_io.BytesIO(raw))
        if im.mode in ("RGBA", "LA", "P"):       # transparency reads as black and invents an ink
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im = im.convert("RGBA")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        im.thumbnail((180, 180))
        q = im.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette() or []
        counts = sorted(q.getcolors() or [], reverse=True)
        total = sum(n for n, _ in counts) or 1
        cand = []
        for n, idx in counts:
            r, g, b = pal[idx * 3:idx * 3 + 3]
            mx, mn = max(r, g, b), min(r, g, b)
            sat = (mx - mn) / 255.0
            cand.append((r, g, b, n / total, sat))
        picked = []
        for _ in range(min(want, len(cand))):
            best, best_score = None, -1
            for c in cand:
                r, g, b, share, sat = c
                if any(abs(r - p[0]) + abs(g - p[1]) + abs(b - p[2]) < 90 for p in picked):
                    continue                     # too close to one already taken to read as another colour
                score = share + sat * 0.35
                if score > best_score:
                    best, best_score = c, score
            if best is None:
                break
            picked.append(best)
        if not picked:
            return []
        # Roles, so the swatches land on the board the way the ready-made boards label theirs:
        # darkest is the ink, lightest the soft tint, the most colourful of the rest the accent.
        def lum(c):
            return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
        by_light = sorted(picked, key=lum)
        order, left = {}, list(picked)
        if len(left) >= 2:
            order[id(by_light[0])] = "Ink"
            order[id(by_light[-1])] = "Soft tint"
            left = [c for c in left if id(c) not in order]
        if left:
            punch = max(left, key=lambda c: c[4])
            order[id(punch)] = "Accent"
            left = [c for c in left if id(c) not in order]
        spare = ["Base", "Highlight"]
        for c in left:
            order[id(c)] = spare.pop(0) if spare else "Colour"
        return [("#%02X%02X%02X" % (c[0], c[1], c[2]), order.get(id(c), "Colour"))
                for c in sorted(picked, key=lambda c: -lum(c))]
    except Exception:
        log.exception("could not read colours from a picture")
        return []


def hex_shades(hexcolor, secondary=None):
    """A small palette derived from a primary brand colour (a darker shade for text/hover, light tints that drive
    the app's actual background) plus a secondary accent colour - either the one given, or, if none was set, a
    light tint of the primary, so the theme still looks coherent out of the box.
    bg/bg2 are what the page background actually uses (so the primary colour visibly sets the background, not
    just a sidebar gradient); accent is where the secondary colour actually gets used (input focus rings, tile
    accents, chip borders) - when no secondary is set it falls back to a primary tint so the look stays coherent.
    Whatever colours are chosen, text stays readable: pri_d / sec_d (used for text) are darkened until they read on
    white, `on` is the text colour for gradient buttons/banners (white or dark), and sec_g is the secondary colour
    nudged toward the primary only when the two are too far apart for one text colour to read across both."""
    if not hexcolor or not HEX_RE.match(hexcolor):
        return None
    hexcolor = hexcolor.lower()
    primary_tint_fallback = _mix(hexcolor, (255, 255, 255), 0.35)
    sec = secondary.lower() if secondary and HEX_RE.match(secondary) else primary_tint_fallback
    on = _text_on(hexcolor, sec)
    sec_g = sec
    cr = _crisp(hexcolor, sec)
    if cr:
        on, sec_g = cr
    t = 0.0
    while on is None and t < 1.0:
        t = round(t + 0.1, 1)
        sec_g = _mix(sec, _rgb(hexcolor), t)
        on = _text_on(hexcolor, sec_g)
    if on is None:
        on = "#ffffff" if contrast("#ffffff", hexcolor) >= contrast(DARK_INK, hexcolor) else DARK_INK
    pri_dm = _lift(hexcolor)
    sec_dm = _lift(sec, 3.0)
    sec_g_dm, on_dm = sec_dm, _text_on(pri_dm, sec_dm)
    cr = _crisp(pri_dm, sec_dm)
    if cr:
        on_dm, sec_g_dm = cr
    t = 0.0
    while on_dm is None and t < 1.0:
        t = round(t + 0.1, 1)
        sec_g_dm = _mix(sec_dm, _rgb(pri_dm), t)
        on_dm = _text_on(pri_dm, sec_g_dm)
    if on_dm is None:
        on_dm = "#ffffff" if contrast("#ffffff", pri_dm) >= contrast(DARK_INK, pri_dm) else DARK_INK
    return dict(pri_dm=pri_dm, sec_dm=sec_dm, sec_g_dm=sec_g_dm, on_dm=on_dm, pri=hexcolor, pri_d=_darken_until(_mix(hexcolor, (0, 0, 0), 0.22)), pri2=_mix(hexcolor, (255, 255, 255), 0.92),
                pri3=_mix(hexcolor, (255, 255, 255), 0.82), bg=_mix(hexcolor, (255, 255, 255), 0.95),
                bg2=_mix(hexcolor, (255, 255, 255), 0.88), accent=sec, sec=sec, sec_d=_darken_until(_mix(sec, (0, 0, 0), 0.22)),
                on=on, sec_g=sec_g)


def brand_shades(ws):
    """None when no primary colour is set (every workspace type can set one).
    A secondary colour only ever refines a workspace that already set a primary one."""
    if not ws or not ws["brand_color"]:
        return None
    return hex_shades(ws["brand_color"], ws["secondary_color"])
