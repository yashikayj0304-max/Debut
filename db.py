"""Thin DB layer over SQLAlchemy Core. Same SQL runs on SQLite (dev) and PostgreSQL (production)."""
import datetime as dt
from flask import g
from sqlalchemy import create_engine, inspect

engine = None
IS_PG = False


def init_engine(url):
    global engine, IS_PG
    kw = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    else:
        kw.update(pool_size=5, max_overflow=5, pool_recycle=1800)
    engine = create_engine(url, **kw)
    IS_PG = engine.dialect.name == "postgresql"
    return engine


def qi(name):
    return '"' + name.replace('"', "") + '"'


def _sql(s):
    # psycopg2 uses %s placeholders, so literal % characters in the SQL text must be doubled first
    return s.replace("%", "%%").replace("?", "%s") if IS_PG else s


def conn():
    if "conn" not in g:
        g.conn = engine.connect()
    return g.conn


def close_conn(_=None):
    c = g.pop("conn", None)
    if c is not None:
        c.close()


def q(sql, args=(), one=False):
    rows = conn().exec_driver_sql(_sql(sql), tuple(args)).mappings().all()
    return (rows[0] if rows else None) if one else rows


def ex(sql, args=()):
    c = conn()
    n = c.exec_driver_sql(_sql(sql), tuple(args)).rowcount
    c.commit()
    return n


_CREATED_AT_TABLES = None


def _created_at_tables():
    """Tables that have a created_at column, asked once per process."""
    global _CREATED_AT_TABLES
    if _CREATED_AT_TABLES is None:
        if IS_PG:
            _CREATED_AT_TABLES = {r["table_name"] for r in q(
                "SELECT table_name FROM information_schema.columns "
                "WHERE table_schema='public' AND column_name='created_at'")}
        else:
            names = [r["name"] for r in q("SELECT name FROM sqlite_master WHERE type='table'")]
            _CREATED_AT_TABLES = {n for n in names
                                  if any(c["name"] == "created_at" for c in q(f"PRAGMA table_info({n})"))}
    return _CREATED_AT_TABLES


def _now_utc():
    """The application's own clock, as UTC, matching what CURRENT_TIMESTAMP used to write.

    Thirty-one tables defaulted created_at to the database's CURRENT_TIMESTAMP, which is a second
    clock the application cannot see or move. Every "in the last 7 days" query therefore compared a
    date the app controls against a date it does not, and running the suite at a shifted clock -
    the only way to catch a hardcoded date before it rots - produced six failures that were not
    bugs. One clock, set here, makes the whole app's sense of time testable. The column default is
    left in place as a backstop for any insert that does not come through here.
    """
    import services as S                       # late: services imports db
    return S.now_ist().astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def ins(table, data):
    if "created_at" not in data and table in _created_at_tables():
        data = dict(data, created_at=_now_utc())
    cols = list(data)
    sql = f"INSERT INTO {table} ({','.join(qi(c) for c in cols)}) VALUES ({','.join(['?'] * len(cols))}) RETURNING id"
    c = conn()
    nid = c.exec_driver_sql(_sql(sql), tuple(data.values())).scalar()
    c.commit()
    return nid


# ---------------------------------------------------------------- schema
def _pk():
    return "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"


# modules whose records can be dragged into a custom order (a sort_order column is added to each)
MANUAL_ORDER = ("launch_checklist", "content_items", "campaigns", "influencers", "leads", "tasks", "creators", "content_orders", "promotions", "events", "accounts",
                "personas", "competitors", "key_dates", "brand_kit", "gtm_plans", "keywords", "kpis", "assets", "clients")
EXTRA_COLUMNS = {
    "workspaces": [("ai_voice", "TEXT DEFAULT ''"), ("ai_lang", "TEXT DEFAULT 'English'"), ("founding", "INTEGER DEFAULT 0"), ("brand_facts", "TEXT DEFAULT ''"), ("auto_insights", "INTEGER DEFAULT 1"), ("industry", "TEXT DEFAULT 'general'"), ("ics_key", "TEXT DEFAULT ''"), ("hook_key", "TEXT DEFAULT ''"), ("brand_color", "TEXT DEFAULT ''"), ("secondary_color", "TEXT DEFAULT ''"), ("logo_url", "TEXT DEFAULT ''")],
    "memberships": [("client_name", "TEXT DEFAULT ''")],
    "invites": [("client_name", "TEXT DEFAULT ''")],
    "comments": [("client_visible", "INTEGER DEFAULT 0")],
    "users": [("totp_secret", "TEXT DEFAULT ''"), ("totp_on", "INTEGER DEFAULT 0"), ("totp_last", "INTEGER DEFAULT 0"), ("recovery", "TEXT DEFAULT ''"), ("digest", "INTEGER DEFAULT 1"), ("onboarded", "INTEGER DEFAULT 0"), ("pin_hash", "TEXT DEFAULT ''"), ("pal", "TEXT DEFAULT ''"), ("focus", "TEXT DEFAULT ''")],
    "boards": [("share_token", "TEXT DEFAULT ''")],
    "social_accounts": [("checked_at", "TEXT DEFAULT ''"), ("warned_at", "TEXT DEFAULT ''")],
    "board_items": [("x", "INTEGER DEFAULT -1"), ("y", "INTEGER DEFAULT -1"), ("w", "INTEGER DEFAULT 240"), ("h", "INTEGER DEFAULT 170"), ("z", "INTEGER DEFAULT 1")],
    # a manual within-column order for every kanban-enabled module, so cards can be dragged into a custom
    # order inside one column (not just dragged between columns) - see kanban() / m_reorder() in views.py
    **{k: [("sort_order", "INTEGER DEFAULT 0")] for k in MANUAL_ORDER},
    # AFTER the spread above, deliberately. gtm_plans is in MANUAL_ORDER, so that comprehension
    # defines the key too, and a dict literal keeps the last definition of a repeated key and
    # silently drops the earlier one. Written above the spread, these two columns looked applied,
    # printed no warning, and were simply not there. sort_order is repeated here because this entry
    # replaces the comprehension's, rather than adding to it.
    "gtm_plans": [("sort_order", "INTEGER DEFAULT 0"),
                  # a share token of the kind boards use: random, and withdrawn on its own by
                  # clearing the column. The plan's posts are not copied in here - they are read
                  # back from the calendar by campaign name, so the two cannot disagree.
                  ("share_token", "TEXT DEFAULT ''")],
    # "deck" or one of the AI Studio task keys (gtm_plan, competitor, report, event_plan,
    # problem_assessment). Added here as well as in the CREATE TABLE so a database that already
    # has the table picks the column up on the next boot.
    # kind: "deck" or an AI Studio task key. The rest is the per-plan charge: what it cost, whether
    # it has been paid, and the Razorpay payment link it was paid through. A request that has not
    # been paid for is deliberately NOT in the work queue - see admin.deck_queue.
    "deck_requests": [("kind", "TEXT DEFAULT 'deck'"), ("amount", "INTEGER DEFAULT 0"),
                      ("paid", "INTEGER DEFAULT 0"), ("pay_link", "TEXT DEFAULT ''"),
                      ("pay_ref", "TEXT DEFAULT ''"), ("paid_at", "TEXT DEFAULT ''")],
}
EXTRA_COLUMNS["chat_messages"] = [("channel_id", "INTEGER DEFAULT 0"), ("reply_to", "INTEGER DEFAULT 0"), ("ref", "TEXT DEFAULT ''"), ("file", "TEXT DEFAULT ''"), ("file_name", "TEXT DEFAULT ''"), ("pinned", "INTEGER DEFAULT 0")]
# pal: the workspace's colour scheme. It lives on the WORKSPACE, not the person, because a
# brand is one thing a team shares - with it per-user, a teammate who had once picked a
# vibe went on seeing their own colours and never saw the brand at all.
EXTRA_COLUMNS["workspaces"] = EXTRA_COLUMNS["workspaces"] + [("review_url", "TEXT DEFAULT ''"), ("lang", "TEXT DEFAULT 'en'"), ("pal", "TEXT DEFAULT ''")]
EXTRA_COLUMNS["users"] = EXTRA_COLUMNS["users"] + [("tone", "TEXT DEFAULT 'chill'")]      # tone of voice: chill / normal / corporate
EXTRA_COLUMNS["workspaces"] = EXTRA_COLUMNS["workspaces"] + [("bio", "TEXT DEFAULT ''")]      # link-in-bio page settings (JSON)
EXTRA_COLUMNS["reminders"] = [("repeat", "TEXT DEFAULT ''"), ("by_user", "INTEGER DEFAULT 0")]      # '', daily, weekly
EXTRA_COLUMNS["content_items"] = EXTRA_COLUMNS["content_items"] + [("studio", "TEXT DEFAULT ''"), ("thumb", "TEXT DEFAULT ''")]      # saved Create-studio design (slides, theme, size)


def init_schema(modules):
    pk = _pk()
    core = [
        f"CREATE TABLE IF NOT EXISTS users (id {pk}, email TEXT UNIQUE NOT NULL, name TEXT DEFAULT '', password_hash TEXT NOT NULL, email_verified INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, last_login TIMESTAMP, totp_secret TEXT DEFAULT '', totp_on INTEGER DEFAULT 0, totp_last INTEGER DEFAULT 0, recovery TEXT DEFAULT '', digest INTEGER DEFAULT 1, onboarded INTEGER DEFAULT 0)",
        f"CREATE TABLE IF NOT EXISTS workspaces (id {pk}, name TEXT NOT NULL, slug TEXT UNIQUE NOT NULL, plan TEXT DEFAULT 'trial', plan_status TEXT DEFAULT 'trialing', trial_ends TEXT DEFAULT '', period_end TEXT DEFAULT '', rzp_subscription_id TEXT DEFAULT '', pending_plan TEXT DEFAULT '', cancel_at_period_end INTEGER DEFAULT 0, owner_id INTEGER, industry TEXT DEFAULT 'general', ics_key TEXT DEFAULT '', hook_key TEXT DEFAULT '', brand_color TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS memberships (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER NOT NULL, role TEXT NOT NULL, client_name TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(workspace_id, user_id))",
        f"CREATE TABLE IF NOT EXISTS invites (id {pk}, workspace_id INTEGER NOT NULL, email TEXT NOT NULL, role TEXT NOT NULL, token_hash TEXT NOT NULL, client_name TEXT DEFAULT '', accepted INTEGER DEFAULT 0, expires TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        # Failed sign-in, sign-up and reset attempts per address. In the database rather than in
        # the limiter's memory so that three gunicorn workers share one count and a deploy does
        # not wipe it. See authguard.py.
        # One row per workspace per day that the calendar was auto-topped-up. It exists only for
        # its primary key: it is what makes "exactly one of six tabs wins" true. See the note in
        # views.py where the claim is taken.
        "CREATE TABLE IF NOT EXISTS topup_claims (workspace_id INTEGER NOT NULL, bucket VARCHAR(10) NOT NULL, "
        "created_at TIMESTAMP, PRIMARY KEY (workspace_id, bucket))",
        f"CREATE TABLE IF NOT EXISTS auth_attempts (id {pk}, action TEXT NOT NULL, ip TEXT NOT NULL, ts INTEGER NOT NULL)",
        "CREATE INDEX IF NOT EXISTS ix_auth_attempts ON auth_attempts (action, ip, ts)",
        f"CREATE TABLE IF NOT EXISTS ai_usage (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER, task TEXT, credits INTEGER DEFAULT 1, month TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS kudos (id {pk}, workspace_id INTEGER NOT NULL, from_user INTEGER NOT NULL, to_user INTEGER NOT NULL, emoji TEXT DEFAULT '', note TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS reminders (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER NOT NULL, text TEXT NOT NULL, remind_at TEXT NOT NULL, link TEXT DEFAULT '', done INTEGER DEFAULT 0, fired INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS kv (k VARCHAR(80) PRIMARY KEY, v TEXT DEFAULT '')",
        f"CREATE TABLE IF NOT EXISTS push_subs (id {pk}, user_id INTEGER NOT NULL, endpoint TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS presence (workspace_id INTEGER NOT NULL, module TEXT NOT NULL, record_id INTEGER NOT NULL, user_id INTEGER NOT NULL, seen_at BIGINT NOT NULL, PRIMARY KEY (workspace_id, module, record_id, user_id))",
        f"CREATE TABLE IF NOT EXISTS reactions (id {pk}, workspace_id INTEGER NOT NULL, module TEXT NOT NULL, record_id INTEGER NOT NULL, user_id INTEGER NOT NULL, emoji TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS audit_log (id {pk}, workspace_id INTEGER, user_id INTEGER, action TEXT, detail TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS webhook_events (id {pk}, event_id TEXT UNIQUE, type TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        # Templates a business wrote for itself. The steps live as JSON because a template is
        # edited and used whole - a separate steps table would add a join to every gallery view
        # and buy nothing.
        # One row per workspace per week: what the account did, against the week before. Kept so the
        # owner can open an old week rather than taking a number on trust.
        f"CREATE TABLE IF NOT EXISTS week_reviews (id {pk}, workspace_id INTEGER NOT NULL, week VARCHAR(12) DEFAULT '', body TEXT DEFAULT '{{}}', made_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS own_templates (id {pk}, workspace_id INTEGER NOT NULL, created_by INTEGER DEFAULT 0, name VARCHAR(80) DEFAULT '', icon VARCHAR(8) DEFAULT '', tag VARCHAR(24) DEFAULT '', anchor VARCHAR(60) DEFAULT '', notes VARCHAR(300) DEFAULT '', steps TEXT DEFAULT '[]', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        # One row per person per screen per day, counted not logged: this answers "does anyone
        # actually open this" without keeping a trail of who looked at what when.
        "CREATE TABLE IF NOT EXISTS feature_hits (workspace_id INTEGER NOT NULL, user_id INTEGER NOT NULL, endpoint VARCHAR(120) NOT NULL, day VARCHAR(10) NOT NULL, n INTEGER DEFAULT 0, PRIMARY KEY (workspace_id, user_id, endpoint, day))",
        f"CREATE TABLE IF NOT EXISTS comments (id {pk}, workspace_id INTEGER NOT NULL, module TEXT NOT NULL, record_id INTEGER NOT NULL, user_id INTEGER, body TEXT NOT NULL, client_visible INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS notifications (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER NOT NULL, kind TEXT DEFAULT '', message TEXT NOT NULL, link TEXT DEFAULT '', is_read INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS api_keys (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER, name TEXT DEFAULT '', prefix TEXT DEFAULT '', key_hash TEXT UNIQUE NOT NULL, scope TEXT DEFAULT 'read', last_used TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS survey_responses (id {pk}, data TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS feedback (id {pk}, workspace_id INTEGER, user_id INTEGER, kind TEXT DEFAULT 'idea', page TEXT DEFAULT '', message TEXT NOT NULL, resolved INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        # "Build my launch plan for me" requests, when LAUNCH_DECK_MODE=service. One row per
        # request; status runs new -> working -> done. plan_id points at the gtm_plans row once
        # the plan has been built in the customer's workspace, so the queue can link straight to
        # the thing that was delivered rather than claiming it was.
        f"CREATE TABLE IF NOT EXISTS deck_requests (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER, "
        f"name TEXT NOT NULL, one_line TEXT DEFAULT '', launch_date TEXT DEFAULT '', channel TEXT DEFAULT '', "
        f"notes TEXT DEFAULT '', contact TEXT DEFAULT '', status TEXT DEFAULT 'new', plan_id INTEGER DEFAULT 0, "
        f"kind TEXT DEFAULT 'deck', amount INTEGER DEFAULT 0, paid INTEGER DEFAULT 0, "
        f"pay_link TEXT DEFAULT '', pay_ref TEXT DEFAULT '', paid_at TEXT DEFAULT '', "
        f"created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, done_at TEXT DEFAULT '')",
        "CREATE INDEX IF NOT EXISTS ix_deck_requests ON deck_requests (workspace_id, status)",
        f"CREATE TABLE IF NOT EXISTS idea_requests (id {pk}, workspace_id INTEGER NOT NULL, user_id INTEGER, title TEXT NOT NULL, channel TEXT DEFAULT '', format TEXT DEFAULT '', proposed_date TEXT DEFAULT '', note TEXT DEFAULT '', status TEXT DEFAULT 'pending', decided_by INTEGER, reason TEXT DEFAULT '', content_id INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS chat_messages (id {pk}, workspace_id INTEGER NOT NULL, from_id INTEGER NOT NULL, to_id INTEGER NOT NULL, body TEXT DEFAULT '', image TEXT DEFAULT '', send_at TEXT DEFAULT '', notified INTEGER DEFAULT 1, is_read INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS channels (id {pk}, workspace_id INTEGER NOT NULL, name TEXT NOT NULL, topic TEXT DEFAULT '', private INTEGER DEFAULT 0, created_by INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS channel_members (id {pk}, channel_id INTEGER NOT NULL, user_id INTEGER NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS chat_reads (id {pk}, user_id INTEGER NOT NULL, channel_id INTEGER NOT NULL, last_id INTEGER DEFAULT 0)",
        f"CREATE TABLE IF NOT EXISTS chat_reacts (id {pk}, message_id INTEGER NOT NULL, user_id INTEGER NOT NULL, emoji TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS page_locks (id {pk}, workspace_id INTEGER NOT NULL, page_key TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS page_access (id {pk}, workspace_id INTEGER NOT NULL, page_key TEXT NOT NULL, user_id INTEGER NOT NULL, status TEXT DEFAULT 'pending', decided_by INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS pulse_runs (id {pk}, workspace_id INTEGER NOT NULL, payload TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS social_accounts (id {pk}, workspace_id INTEGER NOT NULL, platform TEXT DEFAULT 'instagram', account_id TEXT DEFAULT '', page_id TEXT DEFAULT '', name TEXT DEFAULT '', token TEXT DEFAULT '', status TEXT DEFAULT 'ok', last_error TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS post_feedback (id {pk}, workspace_id INTEGER NOT NULL, content_id INTEGER NOT NULL, user_id INTEGER DEFAULT 0, rating TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS post_stats (id {pk}, workspace_id INTEGER NOT NULL, content_id INTEGER DEFAULT 0, platform TEXT DEFAULT 'instagram', media_id TEXT DEFAULT '', reach INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, saves INTEGER DEFAULT 0, shares INTEGER DEFAULT 0, views INTEGER DEFAULT 0, permalink TEXT DEFAULT '', fetched_at TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS publish_jobs (id {pk}, workspace_id INTEGER NOT NULL, content_id INTEGER NOT NULL, platform TEXT DEFAULT 'instagram', publish_at TEXT DEFAULT '', status TEXT DEFAULT 'queued', media_id TEXT DEFAULT '', error TEXT DEFAULT '', created_by INTEGER DEFAULT 0, sent_at TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS boards (id {pk}, workspace_id INTEGER NOT NULL DEFAULT 0, name TEXT, description TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS board_conns (id {pk}, workspace_id INTEGER NOT NULL DEFAULT 0, board_id INTEGER, a_id INTEGER, b_id INTEGER, style TEXT DEFAULT 'arrow', label TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS board_items (id {pk}, workspace_id INTEGER NOT NULL DEFAULT 0, board_id INTEGER, kind TEXT, content TEXT, caption TEXT DEFAULT '', x INTEGER DEFAULT -1, y INTEGER DEFAULT -1, w INTEGER DEFAULT 240, h INTEGER DEFAULT 170, z INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
    ]
    with engine.begin() as c:
        if IS_PG:
            c.exec_driver_sql("SELECT pg_advisory_xact_lock(727272)")  # avoid races when several workers boot
        for ddl in core:
            c.exec_driver_sql(ddl)
        for key, m in modules.items():
            cols = ",".join(f"{qi(f[0])} TEXT DEFAULT ''" for f in m["fields"])
            c.exec_driver_sql(f"CREATE TABLE IF NOT EXISTS {key} (id {pk}, workspace_id INTEGER NOT NULL DEFAULT 0, {cols}, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    insp = inspect(engine)
    with engine.begin() as c:  # additive migrations: new fields in code become new columns
        for key, m in modules.items():
            have = {col["name"] for col in insp.get_columns(key)}
            for f in m["fields"]:
                if f[0] not in have:
                    c.exec_driver_sql(f"ALTER TABLE {key} ADD COLUMN {qi(f[0])} TEXT DEFAULT ''")
        for table, cols in EXTRA_COLUMNS.items():          # columns added to core tables after the first release
            have_cols = {col["name"] for col in insp.get_columns(table)}
            for col, ddl in cols:
                if col not in have_cols:
                    c.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        if "reference_links" in insp.get_table_names():     # Reference Links became part of the Library: copy every row across once, then remove the old table
            c.exec_driver_sql("INSERT INTO assets (workspace_id, title, type, url, tags, favorite, body, status, created_at) SELECT workspace_id, title, CASE WHEN COALESCE(category,'')='' THEN 'Link' ELSE category END, url, tags, favorite, notes, 'Approved', created_at FROM reference_links")
            c.exec_driver_sql("DROP TABLE reference_links")
        if "feeds" in insp.get_table_names():     # News Sources fed nothing (Live news uses the topics you track), so the table is removed
            c.exec_driver_sql("DROP TABLE feeds")
        for t in list(modules) + ["boards", "board_items", "board_conns", "memberships", "ai_usage", "audit_log", "comments", "notifications", "api_keys", "pulse_runs", "social_accounts", "publish_jobs", "post_stats", "post_feedback",
                                  "chat_messages", "channels", "reactions", "reminders", "kudos", "invites", "presence", "page_locks", "page_access", "feedback", "idea_requests", "own_templates", "week_reviews"]:
            col = "workspace_id"
            c.exec_driver_sql(f"CREATE INDEX IF NOT EXISTS ix_{t}_ws ON {t} ({col})")
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_members_user ON memberships (user_id)")
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_comments_rec ON comments (workspace_id, module, record_id)")
        # Chat reads one conversation at a time, newest first, and it is the table that grows
        # fastest in an active workspace - a workspace_id index alone still scans every channel.
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_chat_thread ON chat_messages (workspace_id, channel_id, id)")
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_chat_dm ON chat_messages (workspace_id, to_id, is_read)")
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_hits_ws_day ON feature_hits (workspace_id, day)")
        c.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_notif_user ON notifications (user_id, is_read)")
