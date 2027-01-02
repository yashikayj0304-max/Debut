"""Central configuration. Everything secret comes from environment variables (or a local .env file)."""
import os
from collections import OrderedDict
from datetime import timedelta

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_env():
    p = os.path.join(BASE, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip()
                if v[:1] in ("'", '"') and v.count(v[0]) >= 2:
                    v = v[1:v.index(v[0], 1)]          # quoted value: keep everything inside the quotes
                else:
                    v = v.split(" #", 1)[0].strip()    # unquoted: drop trailing "  # comment"
                os.environ.setdefault(k.strip(), v)


_load_env()


def env(k, d=""):
    return os.environ.get(k, d)


def flag(k, d="0"):
    return env(k, d).lower() in ("1", "true", "yes", "on")


APP_ENV = env("APP_ENV", "development")
PROD = APP_ENV == "production"

APP_NAME = env("APP_NAME", "Debut")
# The default used to be "Your Company Pvt Ltd", which is a placeholder, and it was printed in the
# footer of every public page, on the Contact page and in the Privacy policy. A visitor reads that as
# an unfinished site. Falling back to the product name is at least a real name; setupcheck nags for
# the registered one, which Razorpay needs on the invoice anyway.
COMPANY_NAME = env("COMPANY_NAME", APP_NAME)
# Where everything people write reaches a person: feedback, check-ins, deck requests, and the
# Reply-To on every email the app sends. Set as the default so a deployment that sets no
# environment variables still reaches someone, rather than example.com.
SUPPORT_EMAIL = env("SUPPORT_EMAIL", "use.debut@gmail.com")
SUPPORT_PHONE = env("SUPPORT_PHONE")                       # shown on the Contact page (payment gateways ask for a contact number)
SUPPORT_HOURS = env("SUPPORT_HOURS", "Monday to Friday, 10:00 to 18:00 IST")
COMPANY_ADDRESS = env("COMPANY_ADDRESS")                   # registered/business address, shown on Contact and legal pages
COMPANY_GSTIN = env("COMPANY_GSTIN")
GRIEVANCE_OFFICER = env("GRIEVANCE_OFFICER")               # name of the person who handles privacy/grievance requests
GRIEVANCE_EMAIL = env("GRIEVANCE_EMAIL") or env("SUPPORT_EMAIL", "use.debut@gmail.com")
REFUND_WINDOW_DAYS = int(env("REFUND_WINDOW_DAYS") or 7)   # how many days after the first payment a refund is offered (edit your policy accordingly)
AI_DAILY_CAP = int(env("AI_DAILY_CAP") or 0)                # platform-wide AI credits per day across ALL workspaces (0 = no cap). Protects your API budget during launch.
MAINTENANCE = flag("MAINTENANCE")                          # 1 = show a maintenance page to everyone except the platform admin (use during risky deploys)
GA_MEASUREMENT_ID = env("GA_MEASUREMENT_ID")

# --- live market data (Market Pulse). Everything here is optional; sources that need a key stay off until you add one.
NEWS_PROVIDER = env("NEWS_PROVIDER", "google_rss")         # google_rss (free, fine for a pilot) | gnews | newsdata (licensed APIs: use one of these for commercial scale)
GNEWS_API_KEY, NEWSDATA_API_KEY = env("GNEWS_API_KEY"), env("NEWSDATA_API_KEY")
YOUTUBE_API_KEY = env("YOUTUBE_API_KEY")                   # official YouTube Data API: trending videos per keyword
PULSE_HN = flag("PULSE_HN", "1")                           # Hacker News search (tech-related industries only)
PULSE_TRENDS = flag("PULSE_TRENDS", "1")                   # Google's daily trending-searches feed (India + global)
PULSE_REDDIT = flag("PULSE_REDDIT", "0")                   # Reddit public feeds for Subreddit watch items (off by default: often blocked from cloud servers, check Reddit's terms)
PULSE_CACHE_MINUTES = int(env("PULSE_CACHE_MINUTES") or 60)
PULSE_MIN_REFRESH_MINUTES = int(env("PULSE_MIN_REFRESH_MINUTES") or 10)
AI_WEB_SEARCH = flag("AI_WEB_SEARCH", "1")                 # allow AI Studio "live web research" (needs web search enabled in your Anthropic console)
AI_RESEARCH_EXTRA = int(env("AI_RESEARCH_EXTRA") or 2)     # extra credits a research answer costs (web searches cost you more than plain text)               # optional Google Analytics 4 id, loaded on public marketing pages only
VAPID_PUBLIC = env("VAPID_PUBLIC")      # optional web-push keys; Debut makes its own if these are empty
VAPID_PRIVATE = env("VAPID_PRIVATE")
VAPID_SUBJECT = env("VAPID_SUBJECT", "mailto:hello@example.com")
APP_URL = env("APP_URL", "http://127.0.0.1:8001").rstrip("/")
CLARITY_ID = env("CLARITY_ID") or ""          # Microsoft Clarity project id (free heatmaps + recordings). Empty = off
POSTHOG_KEY = env("POSTHOG_KEY") or ""        # PostHog project key (free tier funnels). Empty = off
POSTHOG_HOST = env("POSTHOG_HOST") or "https://us.i.posthog.com"
FOUNDER_NAME = env("FOUNDER_NAME") or ""            # shows the "Who built this" block on the home page when set
FOUNDER_NOTE = env("FOUNDER_NOTE") or ""
TESTIMONIALS = [x.strip() for x in (env("TESTIMONIALS") or "").split("|") if x.strip()]   # real beta quotes, separated by |, e.g. "Saved me hours - Asha, founder|..."
BETA_USERS = int(env("BETA_USERS") or 0)      # real number of beta users; the proof line only shows when this is set
TRIAL_DAYS = int(env("TRIAL_DAYS") or 14)
PRICE_NOTE = env("PRICE_NOTE", "+ GST")  # shown next to prices; must match what your Razorpay plans actually charge
# Who can open /admin. Defaulted to the owner so the console is reachable on a fresh deploy -
# without this, nobody could open the page where all the prelaunch feedback lands. The address
# still has to be a VERIFIED account in the app (see is_platform_admin), so listing it here is
# not on its own a way in.
ADMIN_EMAILS = [e.strip().lower() for e in (env("ADMIN_EMAILS") or "use.debut@gmail.com").split(",") if e.strip()]


def _db_url():
    u = env("DATABASE_URL")
    if not u:
        return "sqlite:///" + os.path.join(BASE, "gtm.db")
    if u.startswith("postgres://"):
        return "postgresql+psycopg2://" + u[len("postgres://"):]
    if u.startswith("postgresql://"):
        return "postgresql+psycopg2://" + u[len("postgresql://"):]
    return u


DATABASE_URL = _db_url()
UPLOAD_DIR = env("UPLOAD_DIR", os.path.join(BASE, "uploads"))
PEXELS_KEY = env("PEXELS_KEY")      # optional free key from pexels.com/api for sharper mood-board photo search (works without it via Openverse)
UNSPLASH_KEY = env("UNSPLASH_KEY")  # optional alternative: unsplash.com/developers
CRON_KEY = env("CRON_KEY")        # set this, then point a free scheduler (cron-job.org) at /cron/morning?key=... once a day
SECRET_KEY = env("SECRET_KEY") or ("" if PROD else "dev-only-not-secret")

# --- email (SMTP: Amazon SES, Resend, Postmark, Gmail app password, etc.)
SMTP_HOST, SMTP_PORT = env("SMTP_HOST"), int(env("SMTP_PORT") or 587)
SMTP_USER, SMTP_PASSWORD = env("SMTP_USER"), env("SMTP_PASSWORD")
SMTP_FROM = env("SMTP_FROM", "Debut <use.debut@gmail.com>")

# --- AI (your key; usage is metered per plan)
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY")
GTM_MODEL = env("GTM_MODEL", "claude-haiku-5-5")
# Was claude-sonnet-5 at $2/$10 per million tokens. Haiku 5.5 is $0.10/$0.50 on prompts under
# 100K, which every prompt in this app is - about twenty times cheaper, and tied for the cheapest
# first-party model anywhere at the time of writing (Google's Gemini 2.5 Flash-Lite is $0.10/$0.40,
# OpenAI's cheapest is $0.10/$0.50). Neither is worth a second provider integration and a second
# bill to save a fraction of a paisa per call. Confirm the string is enabled on your key, and
# check the Launch Deck quality yourself before you rely on it: Haiku is a smaller model, and the
# deck is the one thing customers are paying for.

# Which AI features actually call the API and cost you money. Everything not listed here keeps its
# page and its buttons where they still make sense without AI, and simply does not make the call.
#
# Why this exists: most of what the AI Studio produced was the same answer for everybody in an
# industry - market research, trends, the news brief, a festival content calendar, buyer personas,
# KPI frameworks. Paying per customer for one answer is the wrong shape. Those are written once a
# week by hand and published, which costs nothing, reads better and is reviewed by a person.
#
# What stays live is what cannot be written in advance because it is about one customer's own
# brand. Today that is the Launch Deck.
#
# Keys: launch_deck, board (Build a mood board with Deb), tasks (the 24 AI Studio tasks),
#       ask (Ask Debut), pulse (Market Pulse brief), studio (Create draft), rewrite (Create rewrite),
#       caption (writing a caption for a scheduled post that has none - see autofill.py; this one
#       is reached by the publisher on a timer rather than by a click, so leaving it on spends
#       money while nobody is watching. Off unless you deliberately add it.)
# To turn the mood board builder back on, set AI_FEATURES=launch_deck,board - nothing else changes.
AI_FEATURES = {s.strip() for s in (env("AI_FEATURES") or "launch_deck,tasks").split(",") if s.strip()}

# How the Launch Deck is offered. One environment variable, so switching back is a restart rather
# than a release:
#   auto     - the customer types a brief and the deck is built on the spot. The original.
#   service  - the customer picks a ready-made template or asks us to build the deck for them.
#              The request lands in the admin console's queue; nothing calls the API on their
#              behalf. The deck builder itself is unchanged and still there for the person
#              fulfilling the request, who runs it inside the customer's own workspace.
#
# service mode covers the AI Studio's five on-demand generators too (launch plan, competitor
# analysis, performance report, event plan, problem assessment). They are the only other places a
# customer could spend money, so leaving them on the live API would have meant the app still
# billed per click while the headline feature did not. In service mode they ask for the same
# thing in the same queue. With no ANTHROPIC_API_KEY set, nothing in the app calls the API at all.
LAUNCH_DECK_MODE = (env("LAUNCH_DECK_MODE", "auto") or "auto").strip().lower()
if LAUNCH_DECK_MODE not in ("auto", "service"):
    LAUNCH_DECK_MODE = "auto"
DECK_SERVICE = LAUNCH_DECK_MODE == "service"

# The turnaround promised on the request form, in one place and nowhere else, because it is a
# promise a person has to keep and the honest answer changes with how many requests are waiting.
# Shortening or lengthening it is an environment variable, not a code change: DECK_SLA="by this
# time tomorrow". Keep it a phrase that finishes "Your plan will be with you ___".
DECK_SLA = env("DECK_SLA", "within 60 minutes")

# What one launch plan costs, on top of the subscription, in whole rupees. 0 turns the charge off
# and requests go straight into the queue. The money only actually moves when BILLING_MODE is
# "razorpay" AND the Razorpay keys below are set: until then the request is recorded as unpaid and
# the page says so, so nothing is ever charged by accident on a server that is not set up for it.
# 0 = the launch plan is free and requests go straight into the queue. It was 50, charged per
# plan through a Razorpay link; that is held back until there is a reason to charge, and the
# paid version is listed under "coming soon" instead. Set DECK_PRICE=50 in the environment to
# turn the charge back on - nothing else has to change.
DECK_PRICE = max(0, int(env("DECK_PRICE", "0") or 0))

# Whether a customer may ask for a plan to be built for them right now. Off while there is
# nobody sitting ready to build one: the page says "coming soon" and records who wanted it,
# which is the same information without a promise attached to it. DECK_REQUESTS=1 opens it.
DECK_REQUESTS = flag("DECK_REQUESTS", "0")

# ---- which edition of the app this is -------------------------------------------------------
# One codebase, two things to hand people:
#
#   prelaunch - everything unlocked, nothing charged, nothing to buy. For putting in front of real
#               businesses to find out what they actually need. What is not ready yet is shown as
#               "coming soon" with a button that records who wanted it, because what people reach
#               for unprompted is better evidence than what they say in a survey.
#   launch    - the real thing: plans, limits, the launch-plan charge. The default, so nothing
#               changes for an existing deployment that does not set this.
#
# Switching is one environment variable and a restart. No data is converted either way: a
# workspace keeps its plan row throughout, it is simply not enforced in the prelaunch edition.
def _edition_from_file():
    """The edition named by the EDITION file sitting next to this one, if there is one.

    This is what makes "the prelaunch version" a thing you can download and deploy, rather than
    a setting you have to remember to add in Render and could forget, mistype, or lose when a
    service is recreated. The file is one word. The environment variable still wins where it is
    set, so an existing deployment behaves exactly as it did before this existed.
    """
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "EDITION"),
                  encoding="utf-8") as fh:
            return fh.read().strip().lower()
    except Exception:
        return ""


APP_EDITION = (env("APP_EDITION") or _edition_from_file() or "launch").strip().lower()
if APP_EDITION not in ("prelaunch", "launch"):
    APP_EDITION = "launch"
PRELAUNCH = APP_EDITION == "prelaunch"

# The launch deck must not be left pointing at an API that cannot answer.
#
# LAUNCH_DECK_MODE is read far above, before the edition is known, and it defaults to "auto".
# That was fine while the edition was an environment variable set from deploy/env-prelaunch.txt,
# which sets LAUNCH_DECK_MODE=service alongside it. It stopped being fine the moment the EDITION
# file became the switch: a deployment that changes one word in a file and sets no variables got
# the prelaunch edition with the deck still in auto, calling an API it has no key for. The
# headline feature would fail for the first person who pressed it.
#
# So: work the deck out again now that the edition and the key are both known. An explicit
# LAUNCH_DECK_MODE still wins in every case - this only decides what happens when nobody said.
if "LAUNCH_DECK_MODE" not in os.environ or not (os.environ.get("LAUNCH_DECK_MODE") or "").strip():
    if PRELAUNCH or not ANTHROPIC_API_KEY:
        # Nothing to generate with, either because this edition has no billing behind it or
        # because there is no key. A request queue a person fulfils works; a dead button does not.
        LAUNCH_DECK_MODE = "service"
        DECK_SERVICE = True

# DECK_PRICE is deliberately NOT forced to 0 in the prelaunch edition. The app being free is not
# the same as everything being free: the launch plan is a person's afternoon either way, and what
# somebody will actually pay ₹50 for is the one piece of evidence a free trial can never give
# you. Everybody says yes to free. Set DECK_PRICE=0 if you want it free as well.

# Of the AI Studio's tasks, these are NOT generated per customer. Each one gives the same answer to
# everybody in an industry — the market, the trends, the news, a festival calendar, who the buyer
# is, which numbers to watch — so paying for it once per customer is paying fifty times for one
# answer. They are written weekly by a person, checked, and published to every business in the
# industry. That is cheaper, more consistent, and somebody has read it before a customer does.
#
# Everything not listed here is about one customer's own brand and is generated on demand — and
# because the free plan carries no AI credits, generating anything at all is a paid action.
AI_TASKS_WEEKLY_DEFAULT = (
    "research_market,research_competitor,research_trends,"   # same market for everyone
    "pulse_brief,"                                           # the same news
    "calendar,"                                              # the same festivals
    "personas,kpi,experiments,objections,"                   # the same industry playbook
    "blog,creator_test,budget,moodboard"                     # the same briefs and benchmarks
)
# Overridable from the server settings, so moving one of these back onto the live API is a dashboard
# change and a restart, not a code change and a deploy. Drop a name from the list and paying
# customers can generate it again on demand; add a name and it becomes yours to publish weekly.
# AI_TASKS_WEEKLY="" puts every task back on the live API — only do that knowing it costs per call.
AI_TASKS_WEEKLY = {s.strip() for s in env("AI_TASKS_WEEKLY", AI_TASKS_WEEKLY_DEFAULT).split(",") if s.strip()}


def ai_live(feature):
    """Is this AI feature switched on, and is there a key to run it with?"""
    return bool(ANTHROPIC_API_KEY) and feature in AI_FEATURES

# --- billing (Razorpay Subscriptions). BILLING_MODE is an explicit, independent choice from APP_ENV/PROD:
# PROD only controls proxy/security hardening (see app.py) and must be "production" behind a proxy like Render,
# regardless of whether real Razorpay keys are configured. Set BILLING_MODE=off yourself to hide billing entirely.
RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET = env("RAZORPAY_KEY_ID"), env("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = env("RAZORPAY_WEBHOOK_SECRET")
BILLING_MODE = env("BILLING_MODE", "razorpay" if env("RAZORPAY_KEY_ID") else "demo")

# --- optional infrastructure
S3_BUCKET, S3_REGION, S3_ENDPOINT = env("S3_BUCKET"), env("S3_REGION", "ap-south-1"), env("S3_ENDPOINT")
REDIS_URL = env("REDIS_URL")  # rate-limit storage; falls back to per-process memory
SENTRY_DSN = env("SENTRY_DSN")
# Platform-admin access additionally requires two-factor login when this is on (default on in production)
REQUIRE_ADMIN_2FA = flag("REQUIRE_ADMIN_2FA", "1" if PROD else "0")

FLASK = dict(
    SECRET_KEY=SECRET_KEY, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PROD,
    PERMANENT_SESSION_LIFETIME=timedelta(days=14), MAX_CONTENT_LENGTH=25 * 1024 * 1024, WTF_CSRF_TIME_LIMIT=8 * 3600,
    RATELIMIT_STORAGE_URI=REDIS_URL or "memory://", RATELIMIT_HEADERS_ENABLED=True,
)

ALL_FEATURES = {"launch_deck", "content_ops", "promo_events", "influencers", "analytics", "ai", "import", "group", "api"}  # "group" = team hub, approvals, Lead role; "api" = REST API keys
# Prices are placeholders: set your own. price is INR per month, excl. GST. Create matching plans in Razorpay
# and put their IDs in RAZORPAY_PLAN_STARTER / _TEAM / _AGENCY.
PLANS = OrderedDict([
    # Free forever: the core planning tools with small limits. New workspaces first get a trial of everything.
    #
    # No AI on the free plan, and no credits pretending otherwise. Free used to carry 5 credits and
    # the "ai" feature while having no access to the Launch Deck - the only thing AI still writes
    # here - so the number on the pricing page was unspendable. Free gets the templates, the
    # ready-made boards, the Idea Bank and the weekly briefings, all of which cost nothing to serve.
    ("free", dict(name="Free", price=0, seats=1, clients=0, watch=3, ai_credits=0, records=250, boards=3, features=set(),
                  blurb="Plan and organise your marketing, free to start")),
    ("trial", dict(name="Free trial", price=0, seats=5, clients=5, watch=25, ai_credits=40, records=2000, boards=999, features=ALL_FEATURES,
                   blurb=f"{TRIAL_DAYS} days of the Team plan")),
    # Spark is paid, so it gets the Launch Deck: it carried 20 credits and the "ai" feature while
    # being locked out of the only feature that spends them. 20 credits is 5 decks a month, which
    # costs about two rupees of API at Haiku prices. To make AI start at Starter instead, take
    # "launch_deck" out here and set ai_credits to 0 - both numbers then tell the truth either way.
    ("creator", dict(name="Spark", price=399, seats=1, clients=0, watch=5, ai_credits=20, records=800, boards=10, features={"launch_deck", "ai", "import"},
                     blurb="Creators, students & first-time marketers", rzp_env="RAZORPAY_PLAN_CREATOR")),
    ("starter", dict(name="Starter", price=999, seats=1, clients=0, watch=10, ai_credits=40, records=1500, boards=20, features={"launch_deck", "influencers", "analytics", "ai", "import"},
                     blurb="Solo marketers & freelancers", rzp_env="RAZORPAY_PLAN_STARTER")),
    ("team", dict(name="Team", price=3999, seats=5, clients=5, watch=25, ai_credits=250, records=10000, boards=999, features=ALL_FEATURES,
                  blurb="Growing brands & small agencies", rzp_env="RAZORPAY_PLAN_TEAM")),
    ("agency", dict(name="Agency", price=9999, seats=15, clients=25, watch=50, ai_credits=1000, records=50000, boards=999, features=ALL_FEATURES,
                    blurb="Agencies & content businesses", rzp_env="RAZORPAY_PLAN_AGENCY")),
])
PAID_PLANS = [k for k in PLANS if k not in ("free", "trial")]

# What the prelaunch edition asks instead of charging. Bands rather than a free-text box: a
# number someone types is a wish, a band they pick from is a choice, and the two bottom options
# are real answers worth hearing rather than ways of being polite.
PRICE_BANDS = [
    "I would not pay for this",
    "Up to ₹199 a month",
    "₹200–499 a month",
    "₹500–999 a month",
    "More than ₹1,000 a month",
    "I would rather pay per launch plan than monthly",
]

# The plan everyone is on in the prelaunch edition. Every feature, limits high enough that nobody
# testing the app will meet one, and a name that says what it is rather than pretending to be a
# tier they might later be billed for.
#
# Deliberately NOT a member of PLANS. PAID_PLANS is "everything in PLANS that is not free or
# trial", and the pricing page renders a card per plan, so putting it in there would have made
# Early access a purchasable tier with a Subscribe button on it.
PRELAUNCH_PLAN = dict(name="Early access", price=0, seats=10, clients=10, watch=50,
                      # Generous, not zero. Whether AI runs at all is already decided by
                      # ANTHROPIC_API_KEY and AI_FEATURES, so a credit limit of 0 here was a
                      # second gate on the same door: with no key it changed nothing, and with a
                      # key it would have refused every request while the page said the feature
                      # was available. It also silently turned off every test of the invention
                      # guard, which is the part of the AI worth testing most.
                      ai_credits=1000, records=20000, boards=200, features=ALL_FEATURES,
                      blurb="Free while we are building this", rzp_env="")


# ---- pricing cards: each plan shows what it ADDS over the one below, so the next step up is easy to see
def feature_labels():
    """The plan-card feature list, with the launch-deck line matching the mode in force NOW.

    This used to be a module-level list, so the deck's label was frozen at import while
    DECK_SERVICE could still be changed afterwards - the label and the actual behaviour could
    disagree, and a pricing card promising "build it yourself" next to a page that asks the
    customer to wait is the quickest way to a refund.
    """
    return [("ai", "AI Studio drafts"),
            ("launch_deck",
             f"Your launch plan built for you, {DECK_SLA}: 15 dated posts, carousels, reels "
             "and stories with captions" if DECK_SERVICE else
             "Complete Launch Deck: 15 dated posts, carousels, reels and stories with captions"),
            ("influencers", "Influencer discovery & outreach"),
            ("analytics", "Results & Insights: numbers, reports and trackable links"),
            ("import", "CSV import"),
            ("group", "Team hub, Lead role & approvals"),
            ("content_ops", "Content Ops: creator network, orders, invoices"),
            ("promo_events", "Promotions & events, online + offline"),
            ("api", "REST API & integrations")]
PLAN_PITCH = {"free": ("Try it, no card needed", "Need more AI, analytics or influencer tools? Starter adds them."),
              "creator": ("For creators and students", "Need analytics and influencer discovery? Starter switches them on."),
              "starter": ("For one marketer going solo", "Working with a team or clients? Team adds seats, approvals and a client portal."),
              "team": ("For brands and small agencies", "Running many clients? Agency triples the seats and gives 25 client logins."),
              "agency": ("For agencies and content businesses", "")}
PLAN_ORDER = ["free", "creator", "starter", "team", "agency"]
HIDDEN_PRICE = {"agency"}            # Agency is quoted per team: no public price, buyers fill in an enquiry form instead
YEARLY_MONTHS_PAID = 10              # "2 months free" on a yearly plan
BILLING_TEST = BILLING_MODE == "demo" or (RAZORPAY_KEY_ID or "").startswith("rzp_test_")   # show the yellow "no real money" strip
FOUNDING_OPEN = env("FOUNDING_OPEN", "1") == "1"                # workspaces created while this is on are flagged Founding members
FOUNDING_PCT = int(env("FOUNDING_PCT", "40") or 40)             # discount for life, applied by you at launch


def _fmt(n, key=""):
    return "Unlimited" if (key == "boards" and n >= 999) else f"{n:,}"


def plan_cards(cur=""):
    """Cards for the pricing grid. `cur` (a plan key) turns on billing mode: plans above it list what you'd gain over it."""
    cards = []
    for i, k in enumerate(PLAN_ORDER):
        p = PLANS[k]
        base_k = PLAN_ORDER[i - 1] if i else None
        if cur in PLAN_ORDER and PLAN_ORDER.index(cur) < i:
            base_k = cur                                      # billing: compare against what the customer has now
        b = PLANS[base_k] if base_k else None
        adds = []
        for f, label in feature_labels():
            if f in p["features"] and (b is None or f not in b["features"]):
                adds.append(label)
        if p["clients"] and (b is None or not b["clients"]):
            adds.append(f"Client portal ({p['clients']} client logins)")
        elif b and p["clients"] > b["clients"]:
            adds.append(f"More client logins: {p['clients']}")
        if b is None:
            adds.append(f"Live news & trends for {p['watch']} topics")
        elif p["watch"] > b["watch"]:
            adds.append(f"More live-news topics: {p['watch']}")
        nums = []
        for key, label in (("seats", "team seat" if p["seats"] == 1 else "team seats"), ("ai_credits", "AI credits / mo"), ("records", "items"), ("boards", "mood boards")):
            nums.append((_fmt(p[key], key), label, False))      # every card shows the same four numbers, so the cards line up
        cards.append(dict(key=k, name=p["name"], blurb=p["blurb"], price=p["price"], base=PLANS[base_k]["name"] if base_k else "",
                          adds=adds, nums=nums, who=PLAN_PITCH[k][0], nudge=PLAN_PITCH[k][1], popular=(k == "team"), rank=i,
                          hidden=(k in HIDDEN_PRICE), yearly=int(p["price"] * YEARLY_MONTHS_PAID)))
    return cards


def plan_matrix():
    """Rows for the full side-by-side comparison."""
    rows = [(label, [_fmt(PLANS[k][key], key) for k in PLAN_ORDER]) for key, label in (("seats", "Team seats"), ("clients", "Client logins"), ("ai_credits", "AI credits / month"),
            ("records", "Items"), ("boards", "Mood boards"), ("watch", "Market Pulse topics"))]
    rows = [(l, [("—" if v == "0" else v) for v in vals]) for l, vals in rows]
    rows.insert(0, ("Price per month", ["Free" if PLANS[k]["price"] == 0 else ("Ask us" if k in HIDDEN_PRICE else f"₹{PLANS[k]['price']:,}") for k in PLAN_ORDER]))
    rows += [(label, ["✓" if f in PLANS[k]["features"] else "—" for k in PLAN_ORDER]) for f, label in feature_labels()]
    return rows
AI_COST = {"calendar": 3, "gtm_plan": 2, "report": 2, "event_plan": 2, "blog": 2, "competitor": 2, "pulse_brief": 2, "research_market": 2, "research_competitor": 2, "research_trends": 2,
           "problem_assessment": 2, "ask_debut": 1, "studio": 2, "deck": 4, "board": 4, "caption": 1}
ROLES = ["owner", "admin", "lead", "manager", "creator", "viewer", "client"]
# Who may assign / change / remove whom: an actor can only touch roles ranked strictly below their own (owner is never assignable).
RANK = {"owner": 5, "admin": 4, "lead": 3, "manager": 2, "creator": 1, "viewer": 0, "client": -1}
TEAM_MANAGERS = ("owner", "admin", "lead")


# ---- what each locked feature does, shown on the "unlock this" page
FEATURE_PITCH = {
    # Says what paying adds AND what the free plan already has, because the free plan has a lot:
    # the ready-made campaign templates, the weekly industry briefings, the Idea Bank and the
    # mood boards. What costs money is Debut writing a new one for your own brand.
    "ai": ("AI Studio", "Have Debut write a launch plan, ad copy, a landing page or a press release for "
                        "your own brand. The ready-made templates, the weekly industry briefings and "
                        "the Idea Bank stay free on every plan."),
    "influencers": ("Influencer discovery & outreach", "Find creators, track every outreach and reply, and never lose a lead to a buried DM."),
    # The sidebar calls this section "Results & Insights". The unlock page used to call it
    # "KPI tracking & analytics", so the thing you were told you could not open had a
    # different name from the thing you had just tapped.
    "analytics": ("Results & Insights", "See what is working: your numbers, the results log, client reports, Wrapped and trackable links, in one place."),
    "import": ("CSV import", "Bring your spreadsheets in with one upload instead of retyping."),
    "content_ops": ("Content Ops", "Run a creator network: orders, deadlines, invoices and payouts."),
    "promo_events": ("Promotions & events", "Plan online promos and offline events with budgets and checklists."),
    "group": ("Team hub & approvals", "Add a Team Lead, see everyone's workload and approve work before it goes out."),
    "api": ("REST API & integrations", "Push data in and out of Debut from your other tools."),
}


def next_plan(plan_key):
    """The next paid plan up from plan_key, or None."""
    order = PLAN_ORDER
    i = order.index(plan_key) if plan_key in order else 0
    return next((k for k in order[i + 1:]), None)


def upsell(plan_key, what, key, label):
    """One friendly sentence naming the next step up, for limit messages."""
    nk = next_plan(plan_key)
    if not nk:
        return ""
    n = PLANS[nk]
    if nk in HIDDEN_PRICE:
        return f" {n['name']} raises it to {_fmt(n[key], key)} {label}. Ask us for a quote."
    return f" {n['name']} (₹{n['price']:,}/mo) raises it to {_fmt(n[key], key)} {label}."


# --- posting straight to Instagram / Facebook Pages (Meta Graph API: free to use).
# Create a Meta app at developers.facebook.com, then put its ID and secret here. Without them the
# Publishing page explains what is missing and every scheduled post falls back to the post helper.
META_APP_ID = env("META_APP_ID", "")
META_APP_SECRET = env("META_APP_SECRET", "")
META_API_VER = env("META_API_VER", "v21.0")
