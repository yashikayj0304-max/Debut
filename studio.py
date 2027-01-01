"""Create studio (posts, carousels, reels) and Promo Ideas.

The designing and the video recording happen in the user's browser (static/studio.js), so this module stays
small: it writes the storyboard (AI when it is switched on, a built-in template when it is not, so the demo
and free users always get something), saves the result to the calendar, and suggests promotions from the
workspace's own key dates, industry and live-news terms."""
import json, re, datetime as dt
import secrets
from urllib.parse import quote
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, g, abort
import config as C
import services as S
import industries as IND
import festivals as FEST
import fact_examples as FEG
from db import q, ex, ins

bp = Blueprint("studio", __name__)
W = lambda: g.ws["id"]
KINDS = ("post", "carousel", "reel", "story")
FORMAT_OF = {"post": "Post", "carousel": "Carousel", "reel": "Reel / Short", "story": "Story"}
LAYOUTS = ("cover", "step", "tip", "quote", "list", "stat", "compare", "offer", "cta")
SYSTEM = ("You are a senior Indian social-media creative director. Return ONLY valid JSON, no prose, no code fences. "
          "Write for the brand's real audience in plain, specific words; never invent prices, discounts, reviews or statistics the person did not give you.")


def _is_demo():
    return (g.user["email"] or "").endswith("@demo.debut.invalid")


def _trim(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


# ---------------------------------------------------------------- the storyboard
def fallback_board(goal, kind, offer, ind, brand_name):
    """A sensible structure with no AI: the hook, three points to fill in, the offer and a call to action.
    The points are prompts, not invented claims, so nothing untrue ends up on a post by accident."""
    goal = _trim(goal, 120) or f"Why {brand_name} is worth a look"
    offer = _trim(offer, 80)
    slides = [dict(layout="cover", headline=goal, sub=offer)]
    if kind in ("carousel", "reel", "story"):
        for n, (h, sub) in enumerate([("Why now", "Say why this matters this week"), ("What you get", "Name the one thing people will love most"), ("How it works", "Tell them the simple steps")], 1):
            slides.append(dict(layout="step", num=n, headline=h, sub=sub))
    if offer:
        slides.append(dict(layout="offer", headline=offer, sub="For a limited time"))
    slides.append(dict(layout="cta", headline="Ready when you are", sub=f"Message {brand_name} to order or book"))
    if kind == "post":
        slides = [slides[0], slides[-1]]
    caption = f"{goal}.\n\n" + (f"{offer}. " if offer else "") + "Save this so you can come back to it, and tell us what you think in the comments."
    out = dict(slides=slides[:8], caption=caption[:900], hashtags=_default_tags(ind), cta="Message us", source="template")
    if kind == "reel":                      # a reel is shots and seconds, not slides
        import reels as R
        out["shots"] = R.shot_list(goal, caption, 30)
        out["hooks"] = R.hooks(goal)
    return out


def _default_tags(ind):
    base = re.sub(r"[^a-z0-9]+", "", (ind.get("label") or "").split("/")[0].split("(")[0].lower())
    base = "business" if base in ("", "general", "other") else base
    return [f"#{base}", "#india", "#smallbusiness", "#madeinindia", "#newlaunch"]


def _clean_board(raw, kind):
    slides = []
    for s in (raw.get("slides") or [])[:10]:
        if not isinstance(s, dict):
            continue
        lay = s.get("layout") if s.get("layout") in LAYOUTS else "step"
        item = dict(layout=lay, headline=_trim(s.get("headline"), 90), sub=_trim(s.get("sub"), 180))
        if s.get("num") is not None:
            try:
                item["num"] = int(s["num"])
            except (TypeError, ValueError):
                pass
        if isinstance(s.get("items"), list):
            item["items"] = [_trim(x, 70) for x in s["items"][:5] if x]
        if item["headline"]:
            slides.append(item)
    if not slides:
        return None
    tags = [("#" + re.sub(r"[^A-Za-z0-9_]", "", str(t))) for t in (raw.get("hashtags") or [])[:8] if str(t).strip("# ")]
    return dict(slides=slides, caption=_trim(raw.get("caption"), 1800).replace("\\n", "\n") or slides[0]["headline"], hashtags=tags[:8], cta=_trim(raw.get("cta"), 60), source="ai")


@bp.route("/studio")
def studio():
    ind = IND.get(g.ws["industry"])
    brand = S.brand_shades(g.ws)
    item = None
    rid = request.args.get("item", type=int)
    if rid:
        item = q("SELECT * FROM content_items WHERE id=? AND workspace_id=?", (rid, W()), one=True)
    kd = [dict(name=r["name"], date=r["date"]) for r in q("SELECT name, date FROM key_dates WHERE workspace_id=? AND date>=? ORDER BY date LIMIT 40", (W(), (S.today() - dt.timedelta(days=3)).isoformat()))]
    saved = {}
    if item and item["studio"]:
        try:
            saved = json.loads(item["studio"])
        except ValueError:
            saved = {}
    cfg = dict(ind=g.ws["industry"] or "general", brand=g.ws["name"].replace(" (demo)", ""), pri=(brand or {}).get("pri") or g.ws["brand_color"] or "#6a3df0", sec=g.ws["secondary_color"] or "#ff4f9a",
               logo=g.ws["logo_url"] or "", today=S.today().isoformat(), kd=kd, rizz=__import__("voice").tn("rizz"), saved=saved, facts=brand_facts(g.ws), rid=item["id"] if item else 0, title=item["title"] if item else "",
               channel=item["channel"] if item else "", date=item["publish_date"] if item else "", caption=item["copy"] if item else "", demo=_is_demo(),
               goal=_trim(request.args.get("goal"), 140), offer=_trim(request.args.get("offer"), 80), kind=request.args.get("kind") if request.args.get("kind") in KINDS else "carousel",
               post=bool(request.args.get("post")) and bool(item), status=item["status"] if item else "", hashtags=item["hashtags"] if item else "", ideas=[c["title"] for c in suggestions(W(), g.ws["industry"], S.today())[:3]], canwrite=g.role not in ("viewer", "client"), ai=C.ai_live("studio") and not _is_demo())
    import modules as MOD
    import insights as _ins
    return render_template("studio.html", cfg=cfg, ind=ind, kinds=KINDS, chans=MOD.CHANNELS,
                           ig_tips=_ins.suggestions(g.ws["id"]), ig_live=_ins.summary(g.ws["id"])["live"])


@bp.route("/studio/draft", methods=["POST"])
def draft():
    d = S.jbody()
    kind = d.get("kind") if d.get("kind") in KINDS else "carousel"
    goal, offer = _trim(d.get("goal"), 200), _trim(d.get("offer"), 120)
    if not goal:
        return jsonify(error="Say what this is for first, for example: Diwali gift box, 20% off till Sunday."), 400
    ind = IND.get(g.ws["industry"])
    brand = g.ws["name"].replace(" (demo)", "")
    out = None
    note = ""
    if C.ai_live("studio") and not _is_demo() and d.get("ai", True):
        import views
        cost = C.AI_COST.get("studio", 2)
        err, used, limit = views.ai_guard(cost, "studio")
        if err:
            note = "AI credits or limits stopped the smart draft, so this is the built-in template."
        else:
            voice, lang = (g.ws["ai_voice"] or ""), (g.ws["ai_lang"] or "English")
            n = {"post": "1-2", "carousel": "5-7", "reel": "5-6", "story": "3-4"}[kind]
            prompt = (f"Brand: {brand}. Industry: {ind['label']}. Today (IST): {S.today().isoformat()}. Channel: {_trim(d.get('channel'), 40) or 'Instagram'}. Format: {kind}.\n"
                      f"Brand voice: {voice or 'friendly and clear'}. Write in: {lang}.\nGoal: {goal}\nOffer (use exactly, do not invent numbers): {offer or 'none'}\n"
                      f"Return JSON: {{\"slides\":[{{\"layout\":\"cover|step|tip|quote|list|offer|cta\",\"headline\":\"max 8 words\",\"sub\":\"max 20 words\",\"num\":1}}],"
                      f"\"caption\":\"hook in the first 120 characters, then value, then a clear ask\",\"hashtags\":[\"max 5\"],\"cta\":\"short\"}}. Give {n} slides, first is a cover, last is a cta.")
            try:
                import views as V
                text, _ = V.claude_call(SYSTEM, prompt, 2500)
                m = re.search(r"\{.*\}", text, re.S)
                out = _clean_board(json.loads(m.group(0)), kind) if m else None
                if out:
                    ins("ai_usage", dict(workspace_id=W(), user_id=g.user["id"], task="studio", credits=cost, month=S.month_key()))
            except Exception:
                out = None
            if not out:
                note = "The smart draft did not come back clean, so this is the built-in template. No credits were used."
    if not out:
        out = fallback_board(goal, kind, offer, ind, brand)
    if kind == "reel" and "shots" not in out:          # the AI writes the words; the timings are ours
        import reels as R
        out["shots"] = R.shot_list(goal, out.get("caption") or "", 30)
        out["hooks"] = R.hooks(goal)
    out["note"] = note
    return jsonify(out)


@bp.route("/studio/save", methods=["POST"])
def save():
    d = S.jbody()
    if g.role in ("viewer", "client"):
        abort(403)
    title = _trim(d.get("title"), 140)
    if not title:
        return jsonify(error="Give it a title first."), 400
    chan = d.get("channel") if d.get("channel") in __import__("modules").CHANNELS else "Instagram"
    kind = d.get("kind") if d.get("kind") in KINDS else "post"
    date = d.get("date") or ""
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        date = (S.today() + dt.timedelta(days=2)).isoformat()
    board = d.get("board") if isinstance(d.get("board"), dict) else {}
    board = dict(slides=(board.get("slides") or [])[:12], theme=_trim(board.get("theme"), 20), size=_trim(board.get("size"), 12), kind=kind)
    blob = json.dumps(board)
    if len(blob) > 700000:
        return jsonify(error="That is a lot of photos. Remove one or two and save again."), 400
    thumb = str(d.get("thumb") or "")
    thumb = thumb if thumb.startswith("data:image/jpeg;base64,") and len(thumb) < 30000 else ""
    tags = " ".join(_trim(t, 30) for t in (d.get("hashtags") or [])[:8])
    rec = dict(title=title, channel=chan, format=FORMAT_OF[kind], publish_date=date, copy=str(d.get("caption") or "")[:2200],
               cta=_trim(d.get("cta"), 80), hashtags=tags, studio=blob, thumb=thumb, campaign=_trim(d.get("campaign"), 100))
    rid = int(d.get("rid") or 0)
    if rid and q("SELECT id FROM content_items WHERE id=? AND workspace_id=?", (rid, W()), one=True):
        ex("UPDATE content_items SET title=?, channel=?, format=?, publish_date=?, copy=?, cta=?, hashtags=?, studio=?, thumb=? WHERE id=? AND workspace_id=?",
           (rec["title"], rec["channel"], rec["format"], rec["publish_date"], rec["copy"], rec["cta"], rec["hashtags"], rec["studio"], rec["thumb"], rid, W()))
    else:
        rid = ins("content_items", dict(workspace_id=W(), status="Planned", **rec))
        try:
            reps = max(0, min(int(d.get("repeat") or 0), 7))
        except (TypeError, ValueError):
            reps = 0
        d0 = dt.date.fromisoformat(date)
        for n in range(1, reps + 1):     # repeat weekly: same design, later dates, so a series is one save
            ins("content_items", dict(workspace_id=W(), status="Planned", **dict(rec, publish_date=(d0 + dt.timedelta(days=7 * n)).isoformat())))
    S.audit("studio_save", f"content_items#{rid} “{title}” ({kind}, {chan}, {date})")
    # A straight link to this piece's publishing controls. Saving used to end at "open calendar",
    # from where posting it meant finding the item, opening it and scrolling: four steps to reach a
    # button that already existed.
    return jsonify(ok=True, id=rid, url=url_for("calendar_view"),
                   pub_url=url_for("m_edit", key="content_items", rid=rid) + "#publish")


# ---------------------------------------------------------------- promotions
GROUP = {"hospitality": "food", "retail": "food", "d2c": "product", "fmcg": "product", "fashion": "product", "b2b": "b2b", "saas": "b2b", "startup": "b2b", "fintech": "b2b",
         "agency": "b2b", "realestate": "service", "education": "service", "healthcare": "service", "personal_brand": "creator"}
# promo type: (name, offer line, [(channel, what to do)], effort, expected result)
PROMOS = {
    "food": [("Festival combo", "Festival combo meal or thali at a bundle price", [("Instagram", "Reel of the combo being plated"), ("WhatsApp", "Broadcast to past customers with the combo and a reply-to-order number"), ("Other", "Update Zomato/Swiggy menu, banner and festival hours"), ("Other", "Google Business offer post and holiday hours")], "Medium", "Orders on the festival week"),
             ("Pre-book table", "Early-bird pre-booking with a free dessert or drink", [("Instagram", "Story countdown with a booking link"), ("WhatsApp", "Broadcast with a booking number"), ("Other", "Google Business event post")], "Low", "Pre-bookings")],
    "product": [("Festival gift box", "Gift box or bundle with an early-bird price and a last-order date", [("Instagram", "Reel unboxing the gift box"), ("Email", "Early access to past buyers"), ("WhatsApp", "Restock and last-day-to-order alerts"), ("Paid Social", "Retarget visitors with the bundle")], "Medium", "Bundle orders and average order value"),
                ("Sale countdown", "Time-boxed sale with a visible countdown", [("Instagram", "3-day countdown stories"), ("Email", "Sale-live email with the best three items"), ("Other", "Marketplace listing banner and coupon")], "Medium", "Sales in the sale window")],
    "b2b": [("Year-end offer", "Audit, trial extension or onboarding help before the date", [("LinkedIn", "Founder post with one real lesson and the offer"), ("Email", "Three-email sequence to warm leads"), ("Events / Webinar", "30-minute live walkthrough")], "Medium", "Demo requests"),
            ("Case study push", "Share one customer result and invite similar companies", [("LinkedIn", "Document carousel of the case study"), ("Email", "Send to leads in the same industry")], "Low", "Qualified replies")],
    "service": [("Open day / site visit", "Open day, site visit or free consult on a set date", [("Instagram", "Walkthrough reel"), ("WhatsApp", "Invite to enquiries and past leads"), ("Facebook", "Event page with a lead form")], "Medium", "Booked visits or consults"),
                ("Limited-seat offer", "Early-bird price or free first session for the first few sign-ups", [("Instagram", "Carousel of what is included"), ("WhatsApp", "Reminder to people who enquired"), ("Email", "Deadline email")], "Low", "Sign-ups before the date")],
    "creator": [("Themed series", "A 5-day series tied to the date, ending with your offer or newsletter", [("Instagram", "Daily reel or carousel"), ("LinkedIn", "Founder-style story post"), ("Email", "Newsletter recap with one link")], "Medium", "Followers and email sign-ups"),
                ("Giveaway", "Giveaway where people save and share to enter", [("Instagram", "Giveaway post and story reminders"), ("WhatsApp", "Broadcast to your community")], "Low", "Reach and new followers")],
    "general": [("Seasonal offer", "A simple offer with a clear last date", [("Instagram", "Post and story countdown"), ("WhatsApp", "Broadcast to past customers"), ("Email", "Offer email")], "Low", "Orders in the window")],
}
EVERGREEN = [("Customer stories", "Share three real customer stories (with permission)", [("Instagram", "Carousel of customer quotes"), ("WhatsApp", "Ask happy customers for a line")], "Low", "Trust and replies"),
             ("Refer a friend", "Both sides get a small reward when a friend buys", [("WhatsApp", "Broadcast with a referral message"), ("Instagram", "Story explaining how it works"), ("Email", "Ask your best customers")], "Medium", "New customers from referrals")]


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def suggestions(wid, ind_key, today):
    ind = IND.get(ind_key)
    lib = PROMOS.get(GROUP.get(ind_key, "general"), PROMOS["general"])
    out = []
    kds = q("SELECT name, date, kind FROM key_dates WHERE workspace_id=? AND date BETWEEN ? AND ? ORDER BY date LIMIT 12", (wid, today.isoformat(), (today + dt.timedelta(days=75)).isoformat()))
    for n, r in enumerate(kds[:6]):
        try:
            when = dt.date.fromisoformat(r["date"])
        except ValueError:
            continue
        days = (when - today).days
        base = re.sub(r"\s*\(.*?\)", "", r["name"]).strip()
        p = lib[n % len(lib)]
        lead = 14 if p[3] == "Medium" else 7
        if days < 3:
            continue
        out.append(dict(id=_slug(f"{base}-{r['date']}-{p[0]}"), title=f"{base}: {p[0].lower()}", event=base, date=r["date"], days=days, why=f"{base} is in {days} day{'s' if days != 1 else ''}" + ("; start now to be ready" if days <= lead else ""),
                        offer=p[1], channels=[dict(channel=c, do=w) for c, w in p[2]], effort=p[3], expect=p[4], lead=min(lead, days), kind=r["kind"] or "", trend=False))
    pulse = S.latest_pulse(wid)
    terms = [t[0] for t in (pulse or {}).get("terms", [])[:3]] if pulse else []
    for t in terms[:2]:
        out.append(dict(id=_slug(f"trend-{t}"), title=f"Join the conversation: {t}", event=t, date=(today + dt.timedelta(days=3)).isoformat(), days=3, why=f"“{t}” is showing up in your live news and trends",
                        offer=f"A quick take, tip or reaction on {t} that links back to what you sell", channels=[dict(channel="Instagram", do=f"Reel or carousel with your take on {t}"), dict(channel="LinkedIn", do="A short opinion post")],
                        effort="Low", expect="Reach from a topic people are already searching", lead=3, kind="Trend", trend=True))
    for p in EVERGREEN:
        out.append(dict(id=_slug(f"always-{p[0]}"), title=p[0], event=p[0], date=(today + dt.timedelta(days=10)).isoformat(), days=10, why="Works any week, no date needed", offer=p[1],
                        channels=[dict(channel=c, do=w) for c, w in p[2]], effort=p[3], expect=p[4], lead=7, kind="Evergreen", trend=False))
    return out


@bp.route("/ideas/plan", methods=["POST"])
def promo_plan():
    if g.role in ("viewer", "client"):
        abort(403)
    pid = request.form.get("id", "")
    today = S.today()
    card = next((c for c in suggestions(W(), g.ws["industry"], today) if c["id"] == pid), None)
    if not card:
        flash("That idea is out of date. Here is the latest list.")
        return redirect(url_for("ideas"))
    name = f"{card['title']} ({card['date'][5:]})"[:120]
    if q("SELECT id FROM campaigns WHERE workspace_id=? AND name=?", (W(), name), one=True):
        flash("This plan already exists. Find it under Campaigns.")
        return redirect(url_for("ideas"))
    end = dt.date.fromisoformat(card["date"])
    start = max(today, end - dt.timedelta(days=card["lead"]))
    ins("campaigns", dict(workspace_id=W(), name=name, objective="Sales" if not card["trend"] else "Awareness", channel=card["channels"][0]["channel"] if card["channels"][0]["channel"] in __import__("modules").CHANNELS else "Instagram",
                          start_date=start.isoformat(), end_date=end.isoformat(), status="Planning", kpi_target=card["expect"], brief=f"{card['why']}.\nOffer: {card['offer']}.\nSuggested by Debut. Edit anything."))
    span = max((end - start).days, 1)
    posts = 0
    for i, ch in enumerate(card["channels"]):
        chan = ch["channel"] if ch["channel"] in __import__("modules").CHANNELS else "Other"
        for stage, frac in (("Teaser", 0.0), ("Launch", 0.5), ("Last call", 0.9)):
            if chan in ("Email", "LinkedIn") and stage == "Teaser" and i % 2:
                continue
            day = start + dt.timedelta(days=min(span, round(span * frac) + (i % 2)))
            ins("content_items", dict(workspace_id=W(), title=f"{card['event']} {stage.lower()}: {ch['do']}"[:140], channel=chan, format="Reel / Short" if "eel" in ch["do"] else "Post", status="Idea",
                                      publish_date=day.isoformat(), campaign=name, notes=f"From the plan “{name}”. Open the Create studio to design it."))
            posts += 1
    tasks = [("Fix the offer and the last date", 0), ("Prepare photos or screenshots", 2), ("Brief anyone helping (designer, staff, partners)", 3), ("Check stock, staff and delivery for the rush", max(1, card["lead"] - 3)), ("Review results after the date", card["lead"] + 2)]
    for t, off in tasks:
        ins("tasks", dict(workspace_id=W(), title=t, description=f"For {name}", due_date=min(start + dt.timedelta(days=off), end + dt.timedelta(days=3)).isoformat() if off else start.isoformat(),
                          priority="Medium", status="To do", related=name))
    S.audit("promo_plan", card["id"])
    flash(f"Plan ready: a campaign, {posts} dated posts and 5 tasks. Open any post to design it in the Create studio.")
    return redirect(url_for("calendar_view"))


@bp.route("/studio/done", methods=["POST"])
def done():
    """'I posted it': mark the post Published and (optionally) log the first numbers, so results start flowing without a separate trip to Results."""
    if g.role in ("viewer", "client"):
        abort(403)
    d = S.jbody()
    rid = int(d.get("rid") or 0)
    row = q("SELECT id, title, channel FROM content_items WHERE id=? AND workspace_id=?", (rid, W()), one=True)
    if not row:
        abort(404)
    ex("UPDATE content_items SET status='Published' WHERE id=? AND workspace_id=?", (rid, W()))
    # These are how one post did, so they belong with every other post's figures rather than in the
    # Results Log beside followers and orders. Logged here they used to be invisible to the weekly
    # review, to what-works, and to everything the planner learns from.
    import insights as _ins
    logged = 1 if _ins.record_post(W(), rid, {k: d.get(k) for k in _ins.POST_METRICS},
                                   row["channel"] or "") else 0
    S.audit("studio_done", f"{rid} logged {logged}")
    return jsonify(ok=True, logged=logged, streak=_streak_now())


def _streak_now():
    try:
        import views
        return views._streak()
    except Exception:
        return 0


@bp.route("/studio/sets", methods=["GET", "POST"])
def sets():
    """Saved hashtag sets live in the Content Library (type 'Hashtag set'), so there is one place for saved text."""
    if request.method == "GET":
        rows = q("SELECT title, body FROM assets WHERE workspace_id=? AND type='Hashtag set' ORDER BY id DESC LIMIT 30", (W(),))
        return jsonify(sets=[dict(title=r["title"], body=r["body"]) for r in rows])
    if g.role in ("viewer", "client"):
        abort(403)
    d = S.jbody()
    title, body = _trim(d.get("title"), 60), " ".join(re.findall(r"#\w+", str(d.get("body") or "")))[:300]
    if not title or not body:
        return jsonify(error="Give the set a name and at least one hashtag."), 400
    ins("assets", dict(workspace_id=W(), title=title, type="Hashtag set", channel="Instagram", status="Approved", body=body))
    return jsonify(ok=True)


@bp.route("/grid")
def grid():
    """Instagram profile preview: what the grid will look like, planned posts on top, then what is already posted. Drag a planned tile onto another to swap their dates."""
    rows = q("SELECT id, title, publish_date, status, thumb, channel, format FROM content_items WHERE workspace_id=? AND channel='Instagram' AND status!='On hold' AND format NOT IN ('Story') ORDER BY publish_date DESC, id DESC LIMIT 36", (W(),))
    posted = sum(1 for r in rows if r["status"] == "Published")
    return render_template("grid.html", rows=rows, today=S.today().isoformat(), posted=posted, planned=len(rows) - posted, canwrite=g.role not in ("viewer", "client"))


@bp.route("/grid/swap", methods=["POST"])
def grid_swap():
    """Swap the publish dates of two planned Instagram posts, so the grid can be re-ordered by dragging."""
    if g.role in ("viewer", "client"):
        abort(403)
    d = S.jbody()
    a, b = S.to_int(d.get("a"), 0), S.to_int(d.get("b"), 0)
    ra = q("SELECT id, publish_date, status FROM content_items WHERE id=? AND workspace_id=?", (a, W()), one=True)
    rb = q("SELECT id, publish_date, status FROM content_items WHERE id=? AND workspace_id=?", (b, W()), one=True)
    if not ra or not rb or a == b:
        return jsonify(error="Pick two posts from your grid."), 400
    if "Published" in (ra["status"], rb["status"]):
        return jsonify(error="Posts that are already published cannot move."), 400
    ex("UPDATE content_items SET publish_date=? WHERE id=? AND workspace_id=?", (rb["publish_date"], a, W()))
    ex("UPDATE content_items SET publish_date=? WHERE id=? AND workspace_id=?", (ra["publish_date"], b, W()))
    S.audit("move", f"content_items#{a} {ra['publish_date']} -> {rb['publish_date']}; #{b} {rb['publish_date']} -> {ra['publish_date']} (grid swap)")
    return jsonify(ok=True)


@bp.route("/studio/pack.json")
def pack():
    """The next 7 days of designed posts, in posting order, so the browser can render them into one zip."""
    t = S.today()
    rows = q("SELECT id, title, channel, publish_date, copy, hashtags, studio FROM content_items WHERE workspace_id=? AND studio<>'' AND publish_date BETWEEN ? AND ? AND status!='On hold' ORDER BY publish_date, id LIMIT 20",
             (W(), t.isoformat(), (t + dt.timedelta(days=6)).isoformat()))
    items = []
    for r in rows:
        try:
            board = json.loads(r["studio"])
        except ValueError:
            continue
        items.append(dict(id=r["id"], title=r["title"], channel=r["channel"], date=r["publish_date"], caption=r["copy"], hashtags=r["hashtags"], board=board))
    return jsonify(items=items)


# ------------------------------------------------------- the business's own real details
# The studio used to fill price cards, review cards and coupons with plausible samples taken
# from a per-industry table. On a real post those read as a real price, a real review and a
# real discount, which is an advertising problem before it is a trust one. Now Debut uses only
# what the business has typed here, and shows an obvious placeholder for everything else.
# label text is shown as-is next to each box, so it stays short: the hint about semicolons
# lives once above the form rather than six times inside it.
FACT_FIELDS = (
    ("prod", 80, "What you are selling", "Kulhad Gift Box"),
    ("price", 120, "Price now; was, if on offer; what it includes", "₹899;;2 kulhads + 250g masala chai"),
    ("off", 60, "Your offer, if you have one", "Wedding-season offer"),
    ("code", 24, "Offer code", "SHAADI10"),
    ("proof", 60, "A real number you can stand behind", "300+ wedding orders"),
    ("rev", 240, "A real review, in the customer's words", "We gave these as return gifts and guests asked where we got them."),
    ("revwho", 60, "Who said it", "Ritu, Jaipur"),
    ("rating", 12, "Your star rating, if you have one", "4.8"),
    ("feats", 200, "What is true about it", "Hand-thrown clay kulhads;Loose-leaf masala chai;Packed to gift"),
    ("why", 240, "Reasons to choose you", "Thrown by one potter in Khurja;Chai blended for us, not bought in;We name-tag every box"),
    ("ask", 140, "A question customers keep asking", "Do you deliver outside Delhi?"),
    ("answer", 300, "Your answer to it", "Yes \u2014 anywhere in India, 3 to 5 days by courier."),
    ("nums", 200, "Three real numbers", "300+ wedding orders;4.8★ on Google;Ships in 3 days"),
    ("menu", 240, "Your price list", "Gift box - ₹899;Twin box - ₹1,599;Bulk 25+ - on request"),
    ("steps", 240, "How ordering works", "Tell us how many;We confirm the date;We pack and ship;It reaches you"),
    ("tips", 240, "Tips you would actually give", "Order 2 weeks before the wedding;Pick the twin box for close family;Tell us the names for the tags"),
)


def brand_facts(ws):
    try:
        got = json.loads((ws["brand_facts"] if "brand_facts" in ws.keys() else "") or "{}")
    except (ValueError, TypeError):
        return {}
    return {k: str(got.get(k) or "")[:n] for k, n, _l, _e in FACT_FIELDS if got.get(k)}


def facts_missing(ws):
    """Which of these Debut still has to put a placeholder in for."""
    have = brand_facts(ws)
    return [label for key, _n, label, _e in FACT_FIELDS if not have.get(key)]


@bp.route("/studio/facts", methods=["POST"])
def save_facts():
    if g.role in ("viewer", "client"):
        abort(403)
    got = {k: S.clean_text(request.form.get(k), n) for k, n, _l, _e in FACT_FIELDS}
    ex("UPDATE workspaces SET brand_facts=? WHERE id=?",
       (json.dumps({k: v for k, v in got.items() if v}), g.ws["id"]))
    S.audit("brand_facts_saved", f"{sum(1 for v in got.values() if v)} of {len(FACT_FIELDS)} filled in")
    flash("Saved. Debut will use these instead of placeholders from now on.")
    return redirect(request.form.get("next") or url_for("studio.launch_deck"))


# ---------------------------------------------------------------- the deck, written rather than assembled
# Claude writes the fifteen pieces from the brief, so a chai gift box for weddings sounds like one
# instead of like a template with a name dropped into it. The templates stay as the floor: no key,
# no credits, a malformed answer or an answer that fails the checks below, and the person still
# gets a usable deck.
#
# Nothing here trusts the model with facts. Anything that looks like a price, a percentage, a
# count, a rating or a discount code has to appear in what the owner actually typed, and every
# placeholder the template left must come back untouched. A piece that breaks either rule is
# thrown away and its template version kept. A model that writes well is still a model that will
# cheerfully invent "₹499" to finish a sentence, and that one goes out on a real brand's feed.
RISKY = re.compile(
    r"(?:₹|Rs\.?\s?)\s?[\d,]+(?:\.\d+)?"                                   # ₹899, Rs 1,599
    r"|\b\d[\d,.]*\s*(?:%|per\s?cent)"                                      # 20%
    r"|\b\d[\d,.]*\s*\+?\s*(?:lakh|crore|million|k\b)"                      # 1 lakh+, 10k
    # A few filler words are allowed between the figure and its noun. "9,000 families" was caught
    # but "4.9 by our customers" was not, so the commonest invented number of all - a rating with
    # "by our" or "from happy" in the middle of it - went up on the wall as though it were true.
    r"|\b\d[\d,.]*\s*\+?\s*(?:\w+\s+){0,3}(?:customers?|orders?|sold|users?|reviews?|ratings?|clients?|families|weddings|boxes|pieces)"
    r"|\b\d(?:\.\d)?\s*(?:★|stars?\b)"                                      # 4.8★
    r"|\b\d(?:\.\d)?\s*(?:out\s*of|/)\s*5\b"                                # 4.9 out of 5, 4.9/5
    r"|\b(?:rated|rating|average|avg\.?)\s+(?:at\s+)?\d[\d,.]*"             # rated 4.9
    r"|★"
    r"|\b[A-Z]{3,}\d{1,4}\b",                                               # SHAADI10
    re.I)
PLACEHOLDER = re.compile(r"\[[^\]]{2,60}\]")


def _norm(s):
    return re.sub(r"[\s,]+", "", str(s or "")).lower()


def _invented(text, allowed):
    """Figures in `text` that are nowhere in what the owner gave us."""
    return [m for m in RISKY.findall(text or "") if _norm(m) not in allowed]


def _deck_allowed(facts, brief, brand):
    """Every figure the owner has actually stated, flattened for comparison."""
    blob = " ".join([brief or "", brand or ""] + [str(v) for v in (facts or {}).values()])
    out = {_norm(m) for m in RISKY.findall(blob)}
    out.update(_norm(x) for x in re.findall(r"[^\s;]+", blob))
    return out


@bp.route("/launch-deck/write", methods=["POST"])
def launch_deck_write():
    """Rewrites the deck's captions in the brand's own words. Falls back silently to the templates."""
    if g.role == "client":
        abort(403)
    if _is_demo():
        return jsonify(error="Deb writes the deck for your own workspace — the demo uses the built-in templates.", demo=True), 403
    d = S.jbody()
    brief = _trim(d.get("brief"), 300)
    pieces = d.get("pieces") if isinstance(d.get("pieces"), list) else []
    if not brief or not pieces:
        return jsonify(error="Type what you are launching first."), 400
    pieces = [p for p in pieces[:20] if isinstance(p, dict)]
    import views as V
    # A free plan can only read the first few pieces, so it is only charged for those.
    cost = C.AI_COST.get("deck", 4) if len(pieces) > 5 else 1
    err, used, limit = V.ai_guard(cost, "launch_deck")
    if err:
        return err
    facts = brand_facts(g.ws)
    brand = g.ws["name"].replace(" (demo)", "")
    ind = IND.get(g.ws["industry"])
    voice, lang = (g.ws["ai_voice"] or ""), (g.ws["ai_lang"] or "English")
    known = "\n".join(f"- {label}: {facts[key]}" for key, _n, label, _e in FACT_FIELDS if facts.get(key)) or "- nothing yet"
    plan = "\n".join(
        f'{i}. {_trim(p.get("phase"), 30)} | {_trim(p.get("label"), 40)} | {_trim(p.get("kind"), 12)} | {_trim(p.get("date"), 12)}'
        f' | placeholders that must survive: {" ".join(PLACEHOLDER.findall(p.get("caption") or "")) or "none"}'
        for i, p in enumerate(pieces))
    prompt = (
        f"Write the captions for a {len(pieces)}-piece Instagram launch run for an Indian small business.\n\n"
        f"BRAND: {brand}\nINDUSTRY: {ind['label']}\nCHANNEL: {_trim(d.get('plat'), 30) or 'Instagram'}\n"
        f"BRAND VOICE: {voice or 'warm, plain-spoken, a little playful; no corporate words'}\nWRITE IN: {lang}\n\n"
        f"WHAT THEY ARE LAUNCHING, in their words: {brief}\n\n"
        f"WHAT IS TRUE ABOUT THIS BUSINESS (the ONLY facts you may state):\n{known}\n\n"
        f"THE RUN — one caption per line number, in this order:\n{plan}\n\n"
        "RULES, in order of importance:\n"
        "1. Never state a price, discount, percentage, sales figure, order count, rating, star or "
        "discount code that is not in the list above, word for word. If a piece needs one that is "
        "missing, copy the square-bracket placeholder shown for that line EXACTLY, brackets and all.\n"
        "2. Use the real words of the thing being launched — the material, the occasion, the "
        "ingredient, what it is for. A caption that would fit any product is a failed caption.\n"
        "3. Each caption is different in shape as well as words: some open on a question, some on a "
        "scene, some on one short line. Do not end every one the same way.\n"
        "4. Hook in the first 120 characters. Then the substance. Then one clear ask.\n"
        "5. No hashtags inside the caption; they are added separately.\n"
        "6. Respect the phase: a tease must not announce, launch day must not say coming soon.\n\n"
        'Return ONLY JSON: {"pieces":[{"i":0,"title":"max 8 words","caption":"the caption"}]} '
        f"with one entry per line 0 to {len(pieces) - 1}.")
    try:
        text, _ = V.claude_call(SYSTEM, prompt, 7000)
        m = re.search(r"\{.*\}", text, re.S)
        got = json.loads(m.group(0)) if m else {}
        rows = got.get("pieces") if isinstance(got.get("pieces"), list) else []
    except Exception:
        return jsonify(error="The smart draft did not come back. The deck below is the built-in one; no credits were used.", soft=True), 200
    allowed = _deck_allowed(facts, brief, brand)
    out, refused = {}, 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        try:
            i = int(r.get("i"))
        except (TypeError, ValueError):
            continue
        if not 0 <= i < len(pieces):
            continue
        cap, ti = _trim(r.get("caption"), 2200), _trim(r.get("title"), 90)
        if not cap:
            continue
        must = set(PLACEHOLDER.findall(pieces[i].get("caption") or ""))
        if _invented(cap + " " + ti, allowed) or (must - set(PLACEHOLDER.findall(cap))):
            refused += 1
            continue
        out[str(i)] = dict(title=ti or _trim(pieces[i].get("label"), 90), caption=cap)
    if not out:
        return jsonify(error="The draft came back with details that are not yours, so Debut kept the "
                             "built-in deck. No credits were used.", soft=True), 200
    ins("ai_usage", dict(workspace_id=W(), user_id=g.user["id"], task="deck", credits=cost, month=S.month_key()))
    return jsonify(pieces=out, refused=refused, used=used + cost, limit=limit)


# ---------------------------------------------------------------- launch deck (paid)
DECK_REQ_STATUS = ("new", "working", "done")


def _my_requests(kind="deck"):
    return q("SELECT * FROM deck_requests WHERE workspace_id=? AND kind=? ORDER BY id DESC LIMIT 20",
             (W(), kind))


@bp.route("/launch-deck/request", methods=["POST"])
def deck_request():
    """"Build my launch plan for me." Writes a row; it does not call the API or promise that
    anything was generated. The person fulfilling it does that, by hand, in this workspace."""
    if g.role in ("client", "viewer"):
        abort(403)
    if not C.DECK_SERVICE:
        abort(404)
    # The demo workspace has a made-up business, a made-up industry and nobody behind it. A request
    # from there is a real job in a real person's queue for a shop that does not exist.
    #
    # Unreachable over HTTP today: app.py's before_request blocks every write from a demo account
    # before it gets here, with its own 403. Kept deliberately, as the guard that does not depend
    # on this route being classified as a write somewhere else. The thing a demo visitor actually
    # sees is the template's own branch, which hides the form rather than 403-ing them.
    if _is_demo():
        flash("This is the read-only demo. Make your own workspace and we will build yours properly.")
        return redirect(url_for("studio.launch_deck"))
    # The templates on this page are free. Having a plan built by hand is the paid thing, because
    # on the other end of it is a person's afternoon.
    if not S.feature_ok(g.ws, "launch_deck"):
        flash("Having your plan built for you is on paid plans. The templates on this page are "
              "yours either way.")
        return redirect(url_for("billing.billing"))
    name = S.clean_text(request.form.get("name"), 80)
    if not name:
        flash("Tell us what you are launching first, then send it.")
        return redirect(url_for("studio.launch_deck"))
    # One open request at a time per workspace. Without this a double tap on a phone sends two,
    # and the queue shows two of the same thing to work through.
    open_now = q("SELECT id FROM deck_requests WHERE workspace_id=? AND kind='deck' AND status!='done' "
                 "ORDER BY id DESC", (W(),), one=True)
    if open_now:
        flash("You already have a request with us. We will come back on that one first — "
              "reply to it if you want to change anything.")
        return redirect(url_for("studio.launch_deck"))
    # An unpaid request still counts as open above, so without this a customer who closed the
    # payment page would be locked out of asking for anything, for ever, with no way back.
    day = S.clean_text(request.form.get("launch_date"), 10)
    try:
        dt.date.fromisoformat(day)
    except ValueError:
        day = ""
    contact = S.clean_text(request.form.get("contact"), 60)
    # Priced work starts as 'unpaid' and is deliberately kept out of the work queue until the
    # money arrives. Free (DECK_PRICE=0) goes straight in, as it did before there was a price.
    price = C.DECK_PRICE
    rid = ins("deck_requests", dict(
        workspace_id=W(), user_id=g.user["id"], kind="deck", name=name,
        one_line=S.clean_text(request.form.get("one_line"), 120),
        launch_date=day,
        channel=S.clean_text(request.form.get("channel"), 30),
        notes=S.clean_text(request.form.get("notes"), 600),
        contact=contact, amount=price, paid=0 if price else 1,
        status="unpaid" if price else "new"))
    link = ref = ""
    if price:
        import billing as BILL
        link, ref = BILL.deck_payment_link(rid, price, f"Launch plan: {name}",
                                           email=g.user["email"] or "", phone=contact)
        if link:
            ex("UPDATE deck_requests SET pay_link=?, pay_ref=? WHERE id=?", (link, ref, rid))

    # The email goes out whatever happened to the payment, because an unpaid request is still
    # something to know about and chase. An earlier draft sent it only on the free path, which
    # would have meant the priced requests - the ones with money attached - were the silent ones.
    money = ("no charge" if not price
             else f"₹{price}, payment link sent" if link
             else f"₹{price} OWING — payments are not switched on on this server")
    S.audit("deck_request", f"Asked for a launch plan: {name} ({money})")
    S.send_email(C.SUPPORT_EMAIL, f"[{C.APP_NAME}] Launch plan request — {g.ws['name']}",
                 f"{g.ws['name']} ({S.plan_of(g.ws)['name']}) asked for a launch plan.\n\n"
                 f"Launching: {name}\nOne line: {S.clean_text(request.form.get('one_line'), 120)}\n"
                 f"Launch day: {day or 'not given'}\nChannel: {S.clean_text(request.form.get('channel'), 30)}\n"
                 f"Contact: {contact or g.user['email']}\nPayment: {money}\n\n"
                 f"{S.clean_text(request.form.get('notes'), 600)}\n\n"
                 f"Queue: {S.app_url()}{url_for('admin.deck_queue')}")
    if link:
        return redirect(link)
    if price:
        flash(f"Sent. Payments are not switched on yet, so nothing was charged — this one is "
              f"recorded as ₹{price} owing. We will be in touch {C.DECK_SLA}.")
    else:
        flash(f"Sent. Your plan will be with you {C.DECK_SLA}. It lands right here, on this page.")
    return redirect(url_for("studio.launch_deck"))


@bp.route("/launch-deck/request/<int:rid>/cancel", methods=["POST"])
def deck_request_cancel(rid):
    """Drop a request that was never paid for, so the customer can ask again.

    Only an unpaid one, and only their own. Anything already paid for or being worked on is not
    the customer's to delete - that is a conversation, not a button.
    """
    if g.role in ("client", "viewer"):
        abort(403)
    row = q("SELECT * FROM deck_requests WHERE id=? AND workspace_id=?", (rid, W()), one=True) or abort(404)
    if row["paid"] or row["status"] != "unpaid":
        flash("That one is already with us. Reply to your email and we will sort it out.")
        return redirect(url_for("studio.launch_deck"))
    ex("DELETE FROM deck_requests WHERE id=? AND workspace_id=? AND paid=0 AND status='unpaid'",
       (rid, W()))
    S.audit("deck_request_cancel", f"#{rid} {row['name']}")
    flash("Cancelled. You can ask for a different one whenever you like.")
    return redirect(url_for("studio.launch_deck"))


SERVICE_TASKS = ("gtm_plan", "competitor", "report", "event_plan", "problem_assessment")


@bp.route("/ai/request", methods=["POST"])
def ai_request():
    """The AI Studio's five on-demand generators, asked for rather than generated.

    Same table, same queue and same promise as the launch plan - one list to work through, not
    two. The fields are the ones the generator's own form already asked for, so nothing extra is
    demanded of the customer to switch the mode.
    """
    if g.role in ("client", "viewer"):
        abort(403)
    if not C.DECK_SERVICE:
        abort(404)
    if _is_demo():                                   # see the note on deck_request: app.py gets here first
        flash("This is the read-only demo.")
        return redirect(url_for("ai_studio"))
    import modules as MOD
    kind = (request.form.get("kind") or "").strip()
    if kind not in SERVICE_TASKS:
        abort(400)
    if not S.feature_ok(g.ws, "launch_deck"):
        flash("Having these written for you is on paid plans.")
        return redirect(url_for("billing.billing"))
    what = S.clean_text(request.form.get("name"), 80)
    if not what:
        flash("Say what it is about first, then send it.")
        return redirect(url_for("ai_studio"))
    open_now = q("SELECT id FROM deck_requests WHERE workspace_id=? AND kind=? AND status!='done'",
                 (W(), kind), one=True)
    if open_now:
        flash("You already have one of these with us. We will come back on that one first.")
        return redirect(url_for("ai_studio"))
    label = MOD.AI_TASKS.get(kind, (kind,))[0]
    ins("deck_requests", dict(
        workspace_id=W(), user_id=g.user["id"], kind=kind, name=what,
        one_line=S.clean_text(request.form.get("audience"), 120),
        notes=S.clean_text(request.form.get("extra"), 600),
        contact=S.clean_text(request.form.get("contact"), 60), status="new"))
    S.audit("ai_request", f"Asked for {label}: {what}")
    S.send_email(C.SUPPORT_EMAIL, f"[{C.APP_NAME}] {label} — {g.ws['name']}",
                 f"{g.ws['name']} ({S.plan_of(g.ws)['name']}, {g.ws['industry']}) asked for: {label}\n\n"
                 f"About: {what}\nAudience: {S.clean_text(request.form.get('audience'), 120)}\n"
                 f"Contact: {S.clean_text(request.form.get('contact'), 60) or g.user['email']}\n\n"
                 f"{S.clean_text(request.form.get('extra'), 600)}\n\n"
                 f"Queue: {S.app_url()}{url_for('admin.deck_queue')}")
    flash(f"Sent. Your {label.lower()} will be with you {C.DECK_SLA}.")
    return redirect(url_for("ai_studio"))


@bp.route("/launch-deck")
def launch_deck():
    if g.role == "client":
        abort(403)
    # Service mode hides the builder from customers, not from the person doing the work. Whoever
    # fulfils a request opens the customer's workspace from the queue and adds ?build=1 to get
    # the real builder; only a platform admin can, and only they can spend the API credit.
    if C.DECK_SERVICE and not (request.args.get("build") and S.is_platform_admin(g.get("user"))):
        return _deck_service_page()
    brand = S.brand_shades(g.ws)
    cfg = dict(ind=g.ws["industry"] or "general", brand=g.ws["name"].replace(" (demo)", ""), pri=(brand or {}).get("pri") or g.ws["brand_color"] or "#6a3df0", sec=g.ws["secondary_color"] or "#ff4f9a",
               logo=g.ws["logo_url"] or "", today=S.today().isoformat(), paid=S.feature_ok(g.ws, "launch_deck"), canwrite=g.role not in ("viewer",) and not _is_demo(),
               prefill=_trim(request.args.get("name"), 80), facts=brand_facts(g.ws),
               # The deck plans fifteen dated pieces and had no idea what any of those days were, so a
               # launch set for 30 December put "Before you buy" on Christmas Day and "3 reasons" on New
               # Year's Day. It now gets the calendar for the window a launch can be placed in, and a
               # piece that lands on one of these days is written for the day instead of through it.
               fest=[dict(d=d, n=n) for n, d, _k in FEST.between(S.today().isoformat(),
                                                                 (S.today() + dt.timedelta(days=550)).isoformat())],
               ai=C.ai_live("launch_deck") and not _is_demo() and g.role != "client")
    import modules as MOD
    return render_template("launch_deck.html", cfg=cfg, chans=MOD.CHANNELS, plan_name=S.plan_of(g.ws)["name"],
                           # The examples in these boxes were all the kulhad gift box, whatever the
                           # business was. A skincare brand being shown someone else's masala chai as
                           # the model answer is how a form starts feeling like a demo.
                           fact_fields=FEG.for_industry(FACT_FIELDS, g.ws["industry"]),
                           facts=brand_facts(g.ws), missing=facts_missing(g.ws))


def _deck_service_page():
    """The Launch Deck when LAUNCH_DECK_MODE=service.

    Two things, in this order: the ready-made templates, which cost nothing and work right now,
    and a form that asks a person to build the plan. The templates come first deliberately - a
    shop owner who can solve it themselves in one tap should not be made to wait for us.

    Their own plans and any request they have already sent are listed underneath, so the page
    answers "where is mine?" without anyone having to ask.
    """
    import playbooks as P
    plans = q("SELECT id, name, launch_date, created_at FROM gtm_plans WHERE workspace_id=? "
              "ORDER BY id DESC LIMIT 6", (W(),))
    return render_template(
        "launch_deck_service.html",
        groups=P.grouped(), books=P.PLAYBOOKS, summary=P.summary, today=S.today().isoformat(),
        reqs=_my_requests(), plans=plans, chans=["Instagram", "LinkedIn", "Facebook", "YouTube", "WhatsApp"],
        sla=C.DECK_SLA, price=C.DECK_PRICE,
        paid=S.feature_ok(g.ws, "launch_deck"), plan_name=S.plan_of(g.ws)["name"],
        canwrite=g.role not in ("viewer", "client"), demo=_is_demo(),
        # What they can be asked about is what the deck would have asked them anyway.
        prefill=_trim(request.args.get("name"), 80))


def _deck_plan(camp, out):
    """One Launch Plans row standing for this deck.

    The deck was never stored. It fanned out into content_items, tasks, launch_checklist and
    key_dates and then stopped existing, so there was nothing to open later, nothing to print and
    nothing to send anyone - and the one thing a person wants to do with a plan is show it to the
    designer who has to make it.

    The pieces are already tagged with the campaign name, so this does not duplicate them: it
    records the header, and the shared view reads the rest back by that name. One source of truth,
    so editing a post updates the plan rather than leaving two copies to drift.
    """
    have = q("SELECT id FROM gtm_plans WHERE workspace_id=? AND name=?", (W(), camp), one=True)
    if have:
        return have["id"]
    dates = sorted(it["date"] for it in out)
    chans = sorted({it.get("channel") or "Instagram" for it in out})
    facts = brand_facts(g.ws)
    return ins("gtm_plans", dict(
        workspace_id=W(), name=camp, product=_trim(facts.get("prod"), 200), stage="Pre-launch",
        launch_date=dates[0] if dates else S.today().isoformat(),
        channels=", ".join(chans),
        goal=f"Launch {camp} with {len(out)} pieces between {dates[0]} and {dates[-1]}." if dates else "",
        notes=f"Made by the Launch Deck on {S.today().isoformat()}. The posts, tasks and checklist "
              f"steps for this plan all carry the campaign name \u201c{camp}\u201d."))


# ------------------------------------------------------- sending a saved deck on to the rest of the app
# A deck is fifteen dated pieces, and saving it to the calendar only says when each one goes out. The work
# of making them, the steps around the launch and the date itself live in three other places, and until now
# the user had to copy them across by hand. These build the rows instead, from the deck that was just saved.
#
# LEAD_DAYS: how long before publish day the making of a piece has to start. A reel is shot, cut and
# captioned; a story is a phone photo on the day. The task is due on that earlier date, not on publish day,
# because a to-do that falls due the morning it has to go out is already late.
LEAD_DAYS = {"reel": 5, "carousel": 3, "post": 2, "story": 1}


def _deck_tasks(camp, out):
    """One making-it task per piece, due by its lead time. Skips titles this campaign already has."""
    have = {(r["title"] or "").strip().lower()
            for r in q("SELECT title FROM tasks WHERE workspace_id=? AND related=?", (W(), camp))}
    made, today = 0, S.today()
    for it in out:
        d = dt.date.fromisoformat(it["date"])
        due = d - dt.timedelta(days=LEAD_DAYS.get(it["kind"], 2))
        if due < today:                       # a lead time that has already run out is due now, not in the past
            due = today
        title = f"Make: {it['title']}"
        if title.strip().lower() in have:
            continue
        # Urgent inside three days, High inside a week, Medium after that - the publish date is fixed, so
        # the only thing that can give is when someone starts.
        gap = (d - today).days
        pri = "Urgent" if gap <= 3 else ("High" if gap <= 7 else "Medium")
        ins("tasks", dict(workspace_id=W(), title=title, description=f"{FORMAT_OF.get(it['kind'], 'Post')} for {camp}. Goes out {it['date']}.",
                          assignee="", due_date=due.isoformat(), priority=pri, status="To do", related=camp))
        have.add(title.strip().lower())
        made += 1
    return made


def _deck_checklist(camp, out):
    """The steps around a launch that are not posts: approval, accounts, the day itself, the review."""
    have = {(r["item"] or "").strip().lower()
            for r in q("SELECT item FROM launch_checklist WHERE workspace_id=?", (W(),))}
    first = dt.date.fromisoformat(min(it["date"] for it in out))
    last = dt.date.fromisoformat(max(it["date"] for it in out))
    rows = [("Content", f"Approve the captions and designs for {camp}", first - dt.timedelta(days=3)),
            ("Channels", f"Connect the accounts you will publish {camp} from", first - dt.timedelta(days=2)),
            ("Launch", f"{camp} goes live", first),
            ("Post-launch", f"Review what {camp} actually did", last + dt.timedelta(days=7))]
    made = 0
    for phase, item, due in rows:
        if item.strip().lower() in have:
            continue
        ins("launch_checklist", dict(workspace_id=W(), item=item, phase=phase, owner="",
                                     due_date=max(due, S.today()).isoformat(), status="To do",
                                     notes=f"Added with the {camp} deck."))
        made += 1
    return made


def _deck_key_date(camp, out):
    """The launch day itself, so it shows on the calendar even in a month with no posts in it."""
    first = min(it["date"] for it in out)
    name = f"{camp} goes live"
    if q("SELECT id FROM key_dates WHERE workspace_id=? AND name=? AND date=?", (W(), name, first)):
        return 0
    ins("key_dates", dict(workspace_id=W(), name=name, date=first, kind="Internal",
                          notes=f"First piece of the {camp} deck."))
    return 1


def _plan_or_404(pid):
    return q("SELECT * FROM gtm_plans WHERE id=? AND workspace_id=?", (pid, W()), one=True) or abort(404)


def _plan_parts(plan):
    """Everything carrying this plan's campaign name: its posts, its checklist steps, its jobs.

    The pieces are read back from content_items rather than kept as a copy inside the plan. A
    stored copy would be a second version of every caption, and the moment somebody edited a post
    the printed plan and the calendar would disagree - with no way to tell which was right. This
    costs three queries and cannot drift.
    """
    name = plan["name"] or ""
    items = [dict(title=r["title"], date=r["publish_date"], channel=r["channel"], format=r["format"],
                  caption=r["copy"], hashtags=r["hashtags"], cta=r["cta"])
             for r in q("SELECT title, publish_date, channel, format, copy, hashtags, cta FROM content_items "
                        "WHERE workspace_id=? AND campaign=? ORDER BY publish_date, id",
                        (plan["workspace_id"], name))]
    steps = q("SELECT item, phase, due_date FROM launch_checklist WHERE workspace_id=? AND notes LIKE ? ORDER BY due_date",
              (plan["workspace_id"], f"%{name}%"))
    jobs = q("SELECT title, due_date, assignee FROM tasks WHERE workspace_id=? AND related=? ORDER BY due_date",
             (plan["workspace_id"], name))
    return items, steps, jobs


def _wa_link(plan, items):
    """A plain wa.me link. No Business API, no provider, no approval, no per-message charge - the
    plan as text, handed to whichever chat the owner already lives in."""
    lines = [plan["name"] or "Launch plan"]
    for i in items[:12]:
        lines.append(f"{i.get('date', '')} - {i.get('title', '')}")
    if len(items) > 12:
        lines.append(f"...and {len(items) - 12} more")
    return "https://wa.me/?text=" + quote("\n".join(lines)[:1500])


def _plan_by_token(token):
    """A plan by its share token, or None.

    The `share_token!=''` half is the part that matters: every unshared plan carries an empty
    token, so without it one empty string would be a key to all of them. The URL space cannot
    currently produce an empty token, which is exactly why this is worth keeping and worth
    testing directly - the protection must not depend on a routing detail staying as it is.
    """
    if not token or not token.strip():
        return None
    return q("SELECT * FROM gtm_plans WHERE share_token=? AND share_token!=''", (token,), one=True)


@bp.route("/plan/<int:pid>")
def plan_view(pid):
    plan = _plan_or_404(pid)
    items, steps, jobs = _plan_parts(plan)
    share = url_for("studio.plan_public", token=plan["share_token"], _external=True) if plan["share_token"] else ""
    return render_template("launch_plan.html", plan=plan, items=items, steps=steps, jobs=jobs,
                           share_url=share, wa_url=_wa_link(plan, items), public=False)


@bp.route("/plan/<int:pid>/print")
def plan_print(pid):
    plan = _plan_or_404(pid)
    items, steps, jobs = _plan_parts(plan)
    return render_template("launch_plan.html", plan=plan, items=items, steps=steps, jobs=jobs,
                           share_url="", wa_url="", public=False, printing=True, bare=True)


@bp.route("/plan/<int:pid>/share", methods=["POST"])
def plan_share(pid):
    if g.role in ("viewer", "client"):
        abort(403)
    plan = _plan_or_404(pid)
    if request.form.get("off"):
        ex("UPDATE gtm_plans SET share_token='' WHERE id=? AND workspace_id=?", (pid, W()))
        S.audit("plan_share", f"Stopped sharing the plan “{plan['name']}”")
    else:
        ex("UPDATE gtm_plans SET share_token=? WHERE id=? AND workspace_id=?",
           (secrets.token_urlsafe(18), pid, W()))
        S.audit("plan_share", f"Made a share link for the plan “{plan['name']}”")
    return redirect(url_for("studio.plan_view", pid=pid))


@bp.route("/p/<token>")
def plan_public(token):
    """Read-only, no sign-in. Same shape as a shared board: the token is the whole credential, so
    it is long, random, and withdrawn by clearing the column."""
    plan = _plan_by_token(token) or abort(404)
    ws = q("SELECT * FROM workspaces WHERE id=?", (plan["workspace_id"],), one=True) or abort(404)
    items, steps, jobs = _plan_parts(plan)
    return render_template("launch_plan.html", plan=plan, items=items, steps=steps, jobs=jobs,
                           ws=ws, share_url="", wa_url="", public=True, bare=True, hide_chrome=True)


@bp.route("/launch-deck/create", methods=["POST"])
def launch_deck_create():
    """Paid: saves the whole dated deck (designs + captions) to the calendar in one go, so each piece opens in the studio."""
    if g.role in ("viewer", "client"):
        abort(403)
    if not S.feature_ok(g.ws, "launch_deck"):
        return jsonify(error="The complete Launch Deck is on paid plans. Upgrade to add it to your calendar.", upgrade="/billing"), 402
    if _is_demo():
        return jsonify(error="This is a read-only demo. Make your own workspace to save the deck."), 403
    d = S.jbody()
    items = d.get("items") if isinstance(d.get("items"), list) else []
    camp = _trim(d.get("campaign"), 100) or "Launch deck"
    out = []
    for it in items[:24]:
        if not isinstance(it, dict):
            continue
        title = _trim(it.get("title"), 140)
        kind = it.get("kind") if it.get("kind") in KINDS else "post"
        chan = it.get("channel") if it.get("channel") in __import__("modules").CHANNELS else "Instagram"
        date = str(it.get("date") or "")
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            continue
        if not title:
            continue
        b = it.get("board") if isinstance(it.get("board"), dict) else {}
        board = dict(slides=(b.get("slides") or [])[:12], theme=_trim(b.get("theme"), 20) or "auto", size=_trim(b.get("size"), 12), kind=kind, trans=_trim(b.get("trans"), 12))
        blob = json.dumps(board)
        if len(blob) > 200000:
            continue
        tags = " ".join(_trim(t, 30) for t in (it.get("hashtags") or [])[:8])
        thumb = str(it.get("thumb") or "")
        thumb = thumb if thumb.startswith("data:image/jpeg;base64,") and len(thumb) < 30000 else ""
        rid = ins("content_items", dict(workspace_id=W(), status="Planned", title=title, channel=chan, format=FORMAT_OF[kind], publish_date=date, copy=str(it.get("caption") or "")[:2200],
                                        cta=_trim(it.get("cta"), 80), hashtags=tags, studio=blob, thumb=thumb, campaign=camp))
        out.append(dict(id=rid, title=title, date=date, kind=kind, url=url_for("studio.studio", item=rid)))
    # Where else this deck goes. The toggles come from the page and default on, so the ordinary save does
    # the whole job; anyone who only wants dates in the calendar can turn the rest off before saving.
    send = d.get("send") if isinstance(d.get("send"), dict) else {}
    want = lambda k: send.get(k, True) is not False
    also = dict(tasks=0, checklist=0, dates=0, plan=0)
    if out:
        also["plan"] = _deck_plan(camp, out)        # always: this is the record of the deck itself
        if want("tasks"):
            also["tasks"] = _deck_tasks(camp, out)
        if want("checklist"):
            also["checklist"] = _deck_checklist(camp, out)
        if want("dates"):
            also["dates"] = _deck_key_date(camp, out)
    S.audit("launch_deck", f"Launch deck “{camp}”: {len(out)} posts on the calendar, "
                           f"{also['tasks']} tasks, {also['checklist']} checklist steps, {also['dates']} key dates")
    return jsonify(ok=True, items=out, calendar=url_for("calendar_view"), also=also,
                   plan=url_for("studio.plan_view", pid=also["plan"]) if also.get("plan") else "",
                   links=dict(tasks=url_for("m_list", key="tasks"), checklist=url_for("m_list", key="launch_checklist"),
                              dates=url_for("m_list", key="key_dates")))


# ------------------------------------------------------------- rewriting a template in the brand's own words
@bp.route("/studio/rewrite", methods=["POST"])
def studio_rewrite():
    """Rewrite a template's words for this business, keeping the design exactly as it is.

    The Launch Deck already writes in the brand's voice; the Create studio's templates did not, so
    the thousand designs in the gallery all arrived filled in with the same stock phrasing and the
    same shape of sentence. This sends the slides out as they stand and puts the returned words back
    into the same slots, so nothing about the layout changes - only what it says.

    The same guard as the deck applies: a figure the owner never gave us - a price, a discount, a
    count of customers, a rating - means the whole slide is refused and the template's own words are
    kept. A placeholder in square brackets must come back as a placeholder; it is not a hint.
    """
    if g.role in ("viewer", "client"):
        abort(403)
    if _is_demo():
        return jsonify(error="Deb writes for your own workspace — the demo uses the built-in words.", demo=True), 403
    # No key check here: ai_guard below does it. Checking first meant a switched-off feature
    # answered 400 with no key and 404 with one, which told anyone poking at the endpoint whether
    # the server had an API key configured. The same duplicate was removed from /api/ai and /api/ask.
    d = S.jbody()
    slides = d.get("slides") if isinstance(d.get("slides"), list) else []
    slides = [s for s in slides[:12] if isinstance(s, dict)]
    if not slides:
        return jsonify(error="Pick a template first."), 400
    import views as V
    err, used, limit = V.ai_guard(C.AI_COST.get("studio", 2), "rewrite")
    if err:
        return err
    facts = brand_facts(g.ws)
    brand = g.ws["name"].replace(" (demo)", "")
    ind = IND.get(g.ws["industry"])
    voice, lang = (g.ws["ai_voice"] or ""), (g.ws["ai_lang"] or "English")
    brief = _trim(d.get("goal"), 300)
    known = "\n".join(f"- {label}: {facts[key]}" for key, _n, label, _e in FACT_FIELDS if facts.get(key)) or "- nothing yet"
    body = "\n".join(
        f'{i}. [{_trim(s.get("layout"), 20)}] headline: {_trim(s.get("headline"), 160)}'
        f' | second line: {_trim(s.get("sub"), 200)}'
        f' | placeholders that must survive: '
        f'{" ".join(PLACEHOLDER.findall((s.get("headline") or "") + " " + (s.get("sub") or ""))) or "none"}'
        for i, s in enumerate(slides))
    prompt = (
        f"Rewrite the words on these {len(slides)} design{'s' if len(slides) != 1 else ''} so they sound "
        f"like this business wrote them, for an Indian small business posting on social media.\n\n"
        f"BRAND: {brand}\nINDUSTRY: {ind['label']}\nCHANNEL: {_trim(d.get('channel'), 30) or 'Instagram'}\n"
        f"BRAND VOICE: {voice or 'warm, plain-spoken, a little playful; no corporate words'}\nWRITE IN: {lang}\n\n"
        f"WHAT THIS POST IS FOR, in their words: {brief or 'not stated'}\n\n"
        f"WHAT IS TRUE ABOUT THIS BUSINESS (the ONLY facts you may state):\n{known}\n\n"
        f"THE SLIDES, as they stand:\n{body}\n\n"
        "RULES, in order of importance:\n"
        "1. Never state a price, discount, percentage, sales figure, order count, rating, star or "
        "code that is not in the list above, word for word. Where a slide needs one that is missing, "
        "copy the square-bracket placeholder EXACTLY, brackets and all. A placeholder is a blank for "
        "the owner to fill in, never a hint to invent around.\n"
        "2. Keep each line roughly the length it is now. These sit in a fixed design: a headline that "
        "doubles in length is set smaller and the design stops working.\n"
        "3. Use the real words of this business — the material, the occasion, what it is for, who buys "
        "it. Wording that would fit any shop in the country is a failure.\n"
        "4. Keep the job of each slide. A step stays a step, a price tag stays a price tag, a question "
        "stays a question.\n"
        "5. No hashtags and no emoji; they are handled separately.\n\n"
        'Return ONLY JSON: {"slides":[{"i":0,"headline":"...","sub":"..."}],"caption":"the post caption"} '
        f"with one entry per slide 0 to {len(slides) - 1}.")
    try:
        text, _ = V.claude_call(SYSTEM, prompt, 4000)
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("no json in reply")
        got = json.loads(m.group(0))
        rows = got.get("slides") if isinstance(got.get("slides"), list) else []
    except Exception:
        # A reply that never parsed is not the same as a reply full of invented figures. Saying
        # "details that are not yours" about a draft nobody could read sends the owner off to check
        # facts that were never the problem.
        return jsonify(error="The rewrite did not come back. The words below are the template's; no credits were used.",
                       soft=True), 200
    allowed = _deck_allowed(facts, brief, brand)
    out, refused = {}, 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        try:
            i = int(r.get("i"))
        except (TypeError, ValueError):
            continue
        if not 0 <= i < len(slides):
            continue
        head, sub = _trim(r.get("headline"), 160), _trim(r.get("sub"), 220)
        if not (head or sub):
            continue
        src = (slides[i].get("headline") or "") + " " + (slides[i].get("sub") or "")
        must = set(PLACEHOLDER.findall(src))
        if _invented(head + " " + sub, allowed) or (must - set(PLACEHOLDER.findall(head + " " + sub))):
            refused += 1
            continue
        out[str(i)] = dict(headline=head or _trim(slides[i].get("headline"), 160),
                           sub=sub or _trim(slides[i].get("sub"), 220))
    cap = _trim(got.get("caption"), 2200) if isinstance(got, dict) else ""
    if cap and _invented(cap, allowed):
        cap, refused = "", refused + 1
    if not out and not cap:
        return jsonify(error="The rewrite came back with details that are not yours, so Debut kept the "
                             "template's words. Fill in your facts under “What is true about it” and try again.",
                       soft=True), 200
    # ai_guard only checks the allowance; something has to write the spend down. This did not, so
    # the rewrite cost real tokens, reported "used" unchanged, and could be run again without
    # limit. Recorded here rather than before the call so a refused or failed rewrite is free.
    _cost = C.AI_COST.get("studio", 2)
    S.ai_record(W(), "rewrite", _cost, g.user["id"])
    used += _cost
    S.audit("studio_rewrite", f"{len(out)} of {len(slides)} slides, {refused} refused")
    return jsonify(ok=True, slides=out, caption=cap, refused=refused, used=used, limit=limit)
