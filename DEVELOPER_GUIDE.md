# Debut: Developer Deployment Guide

**Audience:** the developer / DevOps person deploying Debut to production.
**Goal:** a secure, monitored, paid-subscription SaaS running on a real domain, with backups.
**Time:** about 1 day for a test deployment; 2–4 more days if Razorpay KYC and DNS/email verification are still pending.

Everything below was checked against the code in this repo. Where something was **not** tested against a live third-party service, it is marked ⚠️.

---

## 1. What you are deploying

| Item | Detail |
|---|---|
| App | Python 3.12, Flask 3, server-rendered HTML (no separate frontend build, no Node needed) |
| Web server | gunicorn (3 workers × 2 threads by default), behind one HTTPS reverse proxy |
| Database | **PostgreSQL 14+** in production (tested on 16). SQLite only for local dev. |
| Services | ONE web service + ONE Postgres + one small daily cron job (digest emails). Optional: S3-compatible bucket, Redis, Sentry. |
| Auth | Own email + password auth, sessions in signed cookies (no session store needed) |
| Billing | Razorpay Subscriptions (INR). Free plan + 3 paid plans. |
| AI | Anthropic API (metered per plan) |
| Multi-tenant | Every row has `workspace_id`; tenant isolation is covered by tests |
| Product modes | 14 industry modes + general (personal brand, B2B, D2C, FMCG, startup, SaaS, hospitality, retail, real estate, education, healthcare, fashion, fintech, agency): tailored kits, AI tasks and modules |
| Collaboration | Comments with @mentions, in-app notifications, approvals, Team hub, daily email digest (cron) |
| Integrations | Lead-capture form + website webhook (all plans); REST API with keys (Team/Agency); calendar feed; shareable client report |
| Security | Roles incl. Team Lead, CSRF, rate limits, **two-factor login (TOTP)**, SSRF guard, upload sniffing, audit log |
| Branding | App name comes from `APP_NAME` (default **Debut**); logo is `static/icons/`; theme colours are CSS variables at the top of `static/style.css` |
| Icons | One line-icon set in `icons.py`. Emoji in page text are swapped for it on the way out, on every page, signed in or not. Expressive emoji (🔥 👋 🎉 ❤️) are deliberately left alone — see the EMO table. **After adding, renaming or removing an icon, run `python icons.py`**: the rules are served from `static/pop.css`, not built per request, and a test fails if the two drift. |
| Mobile | Installable PWA (Android/iOS home screen), mobile menu; no native app |

**Architecture in one line:** Browser → HTTPS proxy (Render / Caddy / Cloudflare) → gunicorn (`wsgi:app`) → PostgreSQL.
Outbound calls: SMTP, Razorpay API, Anthropic API, RSS feeds (users' feed URLs), optional S3.

### Repo map

```
app.py         app factory, request guard (auth → role → seats → feature gating), security headers
config.py      ALL configuration and the PLANS table (prices, seats, AI credits, limits, features)
db.py          SQLAlchemy layer: same SQL on SQLite/PostgreSQL, auto schema creation + additive migrations
modules.py     marketing modules (tables/forms), AI prompts, seed data
industries.py  14 industry kits + which niche modules each industry sees (plain data)
services.py    plan checks, audit log, email, SSRF guard, file storage, workspace seeding
auth.py        signup / login (+ two-factor step) / reset / verify / invites
totp.py        TOTP two-factor codes (RFC 6238, no external library)
api.py         REST API v1 (bearer API keys, CSRF-exempt blueprint)
billing.py     Razorpay subscribe / verify / cancel / webhook (+ demo mode for non-production)
workspace.py   team & roles, activity, account, 2FA, integrations/API keys, export, delete workspace
admin.py       platform-owner console at /admin (+ read-only support view)
views.py       all product screens
insights.py    one home for post metrics, so every screen reports the same numbers
sheetio.py     spreadsheets in and out: an uploaded .xlsx/.csv as plain grids, grids as a workbook
boardpng.py    a whole mood board redrawn as one PNG (Pillow), for sending to people who never log in
boards_lib.py  ready-made mood boards (palette, mood, shot list) as plain data
icons.py       the line-icon set, and the swap that puts it in place of emoji on every page
templates/     ~45 HTML pages       static/  CSS, vendored Chart.js, PWA icons
static/board.js  the mood-board canvas: selection, snapping, align, undo, clipboard paste
tests/         pytest suite (623 tests)
docs/          customer guides (PDF) and this developer guide
Launch Debut.bat  Windows one-click local launcher
deploy/        Caddyfile, backup.sh
```

---

## 2. Before you start: what the owner must give you

| From the owner | Used for |
|---|---|
| Domain name + DNS access | e.g. `app.theirbrand.in` |
| The email address to make platform admin | `ADMIN_EMAILS` |
| Company legal name, support email | `COMPANY_NAME`, `SUPPORT_EMAIL` (shown in Terms, Privacy, footer) |
| Razorpay account (KYC complete for live) | payments |
| Final prices, and whether they include GST | `config.py` → `PLANS`, `PRICE_NOTE` |
| Anthropic API key | AI Studio |
| Transactional email account (SES / Resend / Postmark / Brevo) | verification, reset, invites |
| Lawyer-reviewed Terms & Privacy text | replace `templates/terms.html`, `templates/privacy.html` (currently marked TEMPLATE) |

You (developer) create: hosting account, Postgres, storage bucket (if used), Sentry (optional), uptime monitor.

---

## 3. Verify locally first (30 min)

```bash
python3.12 -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt pytest
python -m pytest -q tests                                # expect: 132 passed (SQLite)
python app.py                                            # http://127.0.0.1:8001 (dev mode, demo billing)
```

Note: `requirements.txt` deliberately does **not** include the PostgreSQL driver (`psycopg2-binary`), so a plain local/SQLite setup — including the Windows `Launch Debut.bat` path — never needs a C compiler or Postgres client libraries. It lives in its own `requirements-postgres.txt`, installed automatically by the Dockerfile and required any time you actually connect to Postgres (production, or the test run below).

Run the suite against Postgres too (recommended):

```bash
pip install -r requirements-postgres.txt
docker run -d --name pgtest -e POSTGRES_USER=gtm -e POSTGRES_PASSWORD=gtm -e POSTGRES_DB=gtm_test -p 5432:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg2://gtm:gtm@localhost:5432/gtm_test python -m pytest -q tests   # expect: 132 passed
```

> ⚠️ **NEVER set `TEST_DATABASE_URL` to a real database.** The test fixture runs `TRUNCATE ... CASCADE` on every table.

---

## 4. Configuration (environment variables)

The app reads env vars (and a local `.env` file, which is git-ignored). Full annotated template: `.env.example`.

### Required in production

| Variable | Value / notes |
|---|---|
| `APP_ENV` | `production` → secure cookies, HSTS, ProxyFix, demo billing disabled |
| `SECRET_KEY` | 64 hex chars: `python -c "import secrets;print(secrets.token_hex(32))"`. **The app refuses to start without it in production.** |
| `DATABASE_URL` | `postgresql+psycopg2://user:pass@host:5432/db` (`postgres://` and `postgresql://` are auto-converted). If the provider requires TLS, append `?sslmode=require`. |
| `APP_URL` | Public **https** URL, no trailing slash. Used in emails, calendar links, canonical and share-preview URLs. If left unset it falls back to `http://127.0.0.1:8001`, so verification/invite emails get broken links. On Render set it to your `https://....onrender.com` address. |
| `ADMIN_EMAILS` | Comma-separated. A user with one of these emails gets `/admin` **once their email is verified** (so nobody can take admin by registering the owner's address first). |
| `COMPANY_NAME`, `SUPPORT_EMAIL` | Legal pages and footer |

### Strongly recommended

| Variable | Notes |
|---|---|
| `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Uses STARTTLS on the given port. Without SMTP **no email is sent** in production (verification, password reset, invites all break). |
| `ANTHROPIC_API_KEY`, `GTM_MODEL` | Default model string is in `config.py` (**`claude-haiku-5-5`** — the cheapest first-party model, about twenty times cheaper than Sonnet on these prompts); confirm it is available on your key, else set `GTM_MODEL`. |
| `AI_FEATURES` | **The main cost switch.** Comma-separated list of the AI features allowed to call the API. Default `launch_deck,tasks`. The ones left out (`board`, `studio`, `rewrite`, `ask`, `pulse`) cost nothing and their pages explain the free alternative instead of showing a broken button. See §AI cost control. |
| `AI_TASKS_WEEKLY` | Comma-separated tasks that are **not** generated per customer because the answer is the same for a whole industry (market research, trends, the news brief, the festival calendar, personas, KPIs, blog briefs). You publish these weekly; `/api/ai` answers 404 and points at Live news. Remove a name to put it back on the live API. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | See §7 |
| `RAZORPAY_PLAN_STARTER`, `RAZORPAY_PLAN_TEAM`, `RAZORPAY_PLAN_AGENCY` | Razorpay plan IDs (`plan_XXXX`) |
| `REQUIRE_ADMIN_2FA` | Default **on in production**: the platform admin must have two-factor login enabled to reach `/admin` (§9d). Set `0` only temporarily. |
| `PRICE_NOTE` | `+ GST` or `incl. GST`. Text next to prices; **must match what your Razorpay plans actually charge.** |

### Optional

| Variable | Notes |
|---|---|
| `S3_BUCKET`, `S3_REGION` (ap-south-1), `S3_ENDPOINT` | Image storage. Credentials via the standard AWS env vars (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) or an instance role. Use `S3_ENDPOINT` for Cloudflare R2 / other S3-compatible. |
| `UPLOAD_DIR` | Local upload path when S3 is not used (Docker default `/data/uploads`). Must be a **persistent volume**. |
| `REDIS_URL` | Shared rate-limit counters. Needed when running more than one process/instance for accurate limits. |
| `SENTRY_DSN` | Error monitoring (`sentry-sdk` is in `requirements-extras.txt`, installed in the Docker image). |
| `SUPPORT_PHONE`, `SUPPORT_HOURS`, `COMPANY_ADDRESS`, `COMPANY_GSTIN`, `GRIEVANCE_OFFICER`, `GRIEVANCE_EMAIL` | Business identity shown on the **Contact**, **Refund** and **Privacy** pages and the footer. Payment gateways (Razorpay) review these pages, so fill them **before** applying for live payments. |
| `REFUND_WINDOW_DAYS` | Days (default 7) quoted in the Refund policy page. Must match your written policy. |
| `GA_MEASUREMENT_ID` | Optional Google Analytics 4 id, loaded on **public marketing pages only** (never inside the signed-in app). Mention it in the privacy policy (the page does this automatically when set). |
| `AI_DAILY_CAP` | **Launch budget guard.** Platform-wide AI credits per day across all customers (0 = off). When reached, AI Studio politely refuses until the next day. Set it during launch week. |
| `MAINTENANCE` | `1` shows a "being updated" page (HTTP 503) to everyone except the verified platform admin; `/health` and the Razorpay webhook keep working. Use for risky deploys/migrations. |
| `NEWS_PROVIDER`, `GNEWS_API_KEY`, `NEWSDATA_API_KEY` | Where Market Pulse gets news. Default `google_rss` (free; fine for the pilot). **Move to `gnews` or `newsdata` (licensed APIs) before you scale or charge customers.** |
| `YOUTUBE_API_KEY` | Optional. Google Cloud > enable *YouTube Data API v3* > create a key. Adds trending videos per keyword (official API, free daily quota). |
| `PULSE_HN`, `PULSE_TRENDS`, `PULSE_REDDIT` | Toggles for Hacker News (tech industries only), Google's daily trending-searches feed, and Reddit feeds (**off by default**). |
| `PULSE_CACHE_MINUTES`, `PULSE_MIN_REFRESH_MINUTES` | Freshness window (60) and the minimum gap between manual refreshes (10). |
| `AI_WEB_SEARCH`, `AI_RESEARCH_EXTRA` | Enables AI Studio live web research (needs **web search enabled in the Anthropic console**) and the extra credits a research answer costs (2). |
| `WEB_CONCURRENCY` | gunicorn workers (default 3). Read by `start.sh`. |
| `TRIAL_DAYS` | Default 14 |
| `APP_NAME` | Default "Debut" |
| `BILLING_MODE` | Leave unset. Auto: `razorpay` if a key is set; otherwise `demo`. `demo` and `PROD` (needed behind any reverse proxy, Render included) are deliberately independent — `demo` works the same in production as in dev, so a proxied deployment with no Razorpay keys yet still has a working Billing page. Set `BILLING_MODE=off` yourself if you want it hidden instead. |

> `SECRET_KEY` also signs password-reset, email-verification and calendar-feed links. **Changing it logs everyone out and invalidates those links.** It must be identical on every instance.

---

## 5. Choose a deployment path

All paths run the same command: `sh start.sh` = `python manage.py init-db` (create/upgrade schema) then gunicorn.

### Option A: Render (managed, least effort)

1. Push the repo to a private GitHub repository.
2. Render → **New → Blueprint** → select the repo. `render.yaml` defines the web service (Docker) and a Postgres database.
   ⚠️ **The `render.yaml` shipped in this repo defaults to Render's free plan on purpose**, so anyone can spin up a working test deployment with no card and no cost (see `Debut-Deploy-Online-Free.md`). Before real production use, change `plan: free` to a paid plan (e.g. `starter`) for **both** the web service and the `gtm-db` database in Render's dashboard: the free database expires after 30 days, the free web service sleeps after 15 minutes idle, and neither supports a persistent disk. For uploads to survive restarts in real production, either add a paid disk (`disk: {name: uploads, mountPath: /data/uploads, sizeGB: 1}` under the web service, plus `UPLOAD_DIR=/data/uploads` as an env var) or configure S3 (§4, `S3_BUCKET`) instead — Render's own plan names and prices change over time, so check current values before applying regardless.
3. Fill in the environment variables it prompts for (§4). `SECRET_KEY` is generated.
4. Health check path is `/health` (already set).
5. After deploy, add the custom domain in Render, set `APP_URL` to it, redeploy.
6. **Limitation:** a Render persistent disk attaches to one instance, so with the disk you cannot scale horizontally. For multiple instances, use S3 (`S3_BUCKET`) and Redis (`REDIS_URL`) and remove the disk.

### Option B: One VPS with Docker Compose

```bash
git clone <repo> && cd <repo>
cp .env.example .env         # set: APP_ENV=production, SECRET_KEY, DB_PASSWORD, APP_URL, DOMAIN, ADMIN_EMAILS, etc.
docker compose --profile https up -d --build
docker compose logs -f web
```

- Services: `db` (Postgres 16, volume `pgdata`), `web` (port bound to 127.0.0.1:8000), `caddy` (automatic HTTPS for `$DOMAIN`, needs DNS pointing at the server and ports 80/443 open).
- `docker-compose.yml` builds `DATABASE_URL` from `DB_PASSWORD`, so you do not set `DATABASE_URL` in `.env` for this path.
- Uploads live in the `uploads` volume: back it up too, or use S3.

### Option C: Railway / Heroku-style

`Procfile` = `web: sh start.sh`. Add a Postgres add-on (it provides `DATABASE_URL`), set the other variables. Same S3/Redis advice for multi-instance.

### Scheduled job: daily digest email (all paths)

`python manage.py send-digests` emails each verified user who has not opted out, **only if** something needs them (overdue/upcoming tasks assigned to them, content publishing in 3 days, approvals waiting). Schedule it once a day, e.g. **02:30 UTC = 08:00 IST**, with the *same environment variables* as the web service:

- **Render:** create a *Cron Job* from the same repo, command `python manage.py send-digests`, schedule `30 2 * * *`.
- **Docker Compose / VPS:** host crontab `30 2 * * *  cd /path/to/app && docker compose exec -T web python manage.py send-digests`.
- **Railway / Heroku-style:** a scheduler add-on running the same command.
Without SMTP (§8) it sends nothing. Every digest carries a one-click unsubscribe link; users can also toggle it under Account.

### Reverse proxy requirements (all paths)

- The app applies `ProxyFix(x_for=1, x_proto=1, x_host=1)` in production: it trusts **exactly one** proxy hop for the client IP, scheme and host. If you put Cloudflare **and** another proxy in front, change `x_for` in `app.py` to the real hop count, otherwise rate limits will key on the wrong IP.
- The proxy must forward `X-Forwarded-For`, `X-Forwarded-Proto` and `Host`, and pass the **raw request body** unchanged on `/webhooks/razorpay` (the signature covers the raw body).
- Terminate TLS at the proxy. Cookies are `Secure`, so plain HTTP will not keep users logged in.
- `start.sh` runs gunicorn with `--forwarded-allow-ips="*"`. This is safe **only** when the container port is not publicly exposed (Compose binds it to 127.0.0.1; on Render the platform proxy is in front).

---

## 6. First-boot verification (10 min)

Replace `$URL` with your site:

```bash
curl -s  $URL/health                       # {"status":"ok"}
curl -sI $URL/ | egrep -i "HTTP/|strict-transport|x-frame|x-content-type|content-security"
curl -s -o /dev/null -w "%{http_code}\n" $URL/app          # 302 (redirect to login)
curl -s $URL/manifest.webmanifest | head -c 200            # installable-app manifest (JSON)
curl -sI $URL/sw.js | egrep -i "HTTP/|content-type|service-worker"   # service worker, JavaScript, Service-Worker-Allowed: /
curl -s -o /dev/null -w "%{http_code}\n" $URL/api/v1/leads   # 401 (API needs a key)
curl -s -o /dev/null -w "%{http_code}\n" -X POST -d "email=a@b.c&password=x" $URL/login   # 400 (CSRF blocks tokenless POST)
```

Then in a browser (register the owner's admin email **first**, before announcing the URL):

1. Sign up with the email in `ADMIN_EMAILS`. Confirm the **verification email arrives** (§8) and click it. Admin access only works after the email is verified. If SMTP isn't ready yet, run `python manage.py verify-user owner@theirbrand.in` on the server to unlock admin.
2. Sidebar shows **Admin**. Open it: workspace list, MRR tiles.
3. **Turn on two-factor login** for this account (Account → Two-factor login) and save the recovery codes. In production `/admin` stays hidden until you do (§9d). The sidebar shows "Turn on 2FA to unlock Admin" until then.
4. Confirm the session cookie is `Secure; HttpOnly; SameSite=Lax` (DevTools → Application → Cookies).
5. Check logs for errors: there should be none at startup.

---

## 7. Razorpay subscriptions (do in Test Mode first)

### 7.1 Setup

1. Razorpay Dashboard → Test Mode. Copy **Key ID** and **Key Secret** → `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`.
2. Create **3 Plans** (Subscriptions → Plans): period *monthly*, interval *1*, one each for Starter, Team, Agency. Amount must equal the price in `config.py` `PLANS` (defaults ₹999 / ₹3,999 / ₹9,999 — **owner must confirm the final prices**). In the dashboard you enter rupees; via API it would be paise.
   - **GST:** Razorpay charges exactly the plan amount. Either prices are GST-inclusive (`PRICE_NOTE=incl. GST`) or plan amount = price × 1.18 (`PRICE_NOTE=+ GST`). Get the owner's accountant to decide.
3. Put plan IDs in `RAZORPAY_PLAN_STARTER|TEAM|AGENCY`.
4. Create a **Webhook**: URL `https://YOUR-DOMAIN/webhooks/razorpay`, a random secret → `RAZORPAY_WEBHOOK_SECRET`, events: `subscription.authenticated`, `.activated`, `.charged`, `.pending`, `.halted`, `.cancelled`, `.completed`, `.paused`, `.resumed`.
5. Redeploy so env vars load. On `/billing` the plan buttons should now open Razorpay Checkout.

### 7.2 How the code works (so you can debug it)

| Step | Endpoint | What happens |
|---|---|---|
| Choose plan | `POST /billing/subscribe/<plan>` (owner only) | Creates a Razorpay subscription (`total_count=120`, `customer_notify=1`, notes with workspace id), stores `rzp_subscription_id` + `pending_plan`, returns checkout params |
| After payment | `POST /billing/verify` | Verifies `HMAC_SHA256(key_secret, payment_id + "|" + subscription_id)` against `razorpay_signature`, then marks the plan active |
| Lifecycle | `POST /webhooks/razorpay` (CSRF-exempt) | Verifies `X-Razorpay-Signature` = `HMAC_SHA256(webhook_secret, raw_body)`; de-duplicates using `X-Razorpay-Event-Id` (table `webhook_events`); maps `subscription.*` events to `plan_status` and `period_end` |
| Cancel | `POST /billing/cancel` | Calls Razorpay cancel with `cancel_at_cycle_end=1`; plan stays active until `period_end` |

**Access rules** (`services.plan_key`): trial running → all features; paid and status `active`/`authenticated`/`pending` (or `cancelled`/`completed` but still inside the paid period) → that plan; anything else (trial over, `halted`, `paused`, subscription ended) → **Free plan**. Nothing is deleted on downgrade.

### 7.3 Test matrix (Test Mode)

| Test | Expected |
|---|---|
| Subscribe with a test card | Plan flips to the chosen plan; features unlock |
| Razorpay dashboard → Webhooks → recent deliveries | All `200` |
| Cancel in app | Banner shows "cancels at period end"; access continues |
| Simulate failed payment / `halted` | Workspace drops to Free next request |
| Replay same webhook | Second delivery answers `duplicate`, no double effect |
| Wrong webhook secret | `400 bad signature` |

### 7.4 Go live

Complete KYC → swap to **Live** key/secret, **live** plan IDs and a **live** webhook + secret → redeploy → make one real ₹ payment on a real card, then refund it.

⚠️ **The Razorpay integration was written from the API docs and verified with simulated signatures/webhooks; it has not been run against Razorpay's servers.** Expect to spend time here.

**Known limitation:** switching between paid plans while subscribed is not implemented (the app tells the user to cancel first, or the owner changes it in `/admin` and in Razorpay). Proration via the update-subscription API is not built.

---

## 8. Email (SMTP)

1. Choose a provider (SES, Resend, Postmark, Brevo). Verify the sending domain.
2. **DNS:** add SPF, DKIM (provider gives records) and a DMARC record, or mail lands in spam.
3. Set `SMTP_*`. `SMTP_FROM` should be an address on the verified domain, e.g. `Debut <no-reply@theirbrand.in>`.
4. Test all four flows: signup verification, password reset, team invite, and that invite links open the app.
5. Behaviour to know: emails are sent **inside the web request** (no queue). A slow SMTP server makes signup slow. If failures occur they are logged and the user just doesn't get the mail.
6. In non-production the app prints links on screen when SMTP is missing; **in production it does not**.

⚠️ The SMTP code path is not exercised by the automated tests (a mock is used); verify it on staging.

---

## 9. File storage (mood-board images)

- **Default:** files are written to `UPLOAD_DIR` and served through the app at `/media/<workspace>/<file>`, only to members of that workspace. On containers this directory **must be a persistent volume**, or images vanish on every deploy.
- **S3 mode** (set `S3_BUCKET`): objects are stored under `<workspace_id>/<uuid>.<ext>` and served through **1-hour presigned URLs**. Keep the bucket **private** (no public access). Minimal IAM policy: `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject` on `arn:aws:s3:::BUCKET/*`.
- Uploads accept PNG/JPG/GIF/WebP only (content is sniffed; SVG rejected), max 10 MB each; request limit 25 MB.

⚠️ The S3 path is not covered by the automated tests; test upload, display and delete on staging.

---

## 9b. Product modes (industries)

Each workspace has an **industry** (chosen at signup, changeable by owner/admin in Account). It drives the whole product:

| Effect | Where it lives |
|---|---|
| Extra launch-checklist items, key dates, Google-News feeds, persona templates | `industries.py` → applied by `services.apply_industry` (idempotent; "Save & load starter kit") |
| Idea Bank: content ideas, campaign ideas, KPI scorecard (one-click "+ Add") | `industries.py` → `/ideas` |
| Industry-specific AI tasks (e.g. personal-brand profile rewrite, B2B ABM plan, D2C ad concepts, FMCG trade scheme, hospitality review replies) and industry context in every AI prompt | `modules.py` (`AI_TASKS`, `AI_TASK_FOR`) + `industries.py` (`ai_context`) |
| Niche modules shown in the sidebar only for relevant industries: **Opportunities** (speaking/podcasts/media: personal brand, B2B, SaaS, agency, startup), **Target Accounts** (ABM: B2B, SaaS, agency, fintech, startup), **Retail Audits** (FMCG, retail) | `industries.MODULE_INDUSTRIES` (hidden from the menu only: URLs and data remain, so switching industry never loses anything) |
| "Get started" checklist adapts (opportunity / target account / retail audit) | `views.dashboard` |

Modes: general, personal brand, D2C, FMCG, B2B services & manufacturing, B2B SaaS, startup, hospitality, retail & QSR, real estate, education, healthcare, fashion, fintech, agency.

**To add or edit an industry:** edit `industries.py` only (plain data), then run `pytest -k industry_data`: it validates every checklist phase, date, feed category, channel, format, campaign objective and persona field against the app's real dropdown values, so a typo cannot ship. Dates marked "approx." are moving/regional: the owner should review them for their market.
**To add a module:** add an entry to `MODULES` in `modules.py` (tables/columns are created automatically on next start). Optionally add it to `MODULE_INDUSTRIES` and `MODULE_FEATURE` (plan gating).

---

## 9c. Integrations & REST API

All under **Integrations** in the app (owner/admin/lead/manager).

**Lead capture (all plans)**
- Hosted form `https://DOMAIN/lead/<workspace-slug>`: name, email/phone, company, message, **consent checkbox** (required), honeypot field, 10 posts/hour/IP. Creates a lead (`stage=New`, `source=Website form`) and records the consent line in the lead's notes.
- Webhook `POST https://DOMAIN/hooks/lead/<secret-key>` (JSON or form fields: `name`, `email`, `phone`, `company`, `message`, `source`; needs email or phone). It answers CORS (`Access-Control-Allow-Origin: *`, preflight `OPTIONS` supported) so any website form or Zapier/Make can post to it. **CSRF-exempt by design**; protected by the secret key in the URL (96 bits) and a 300/hour/IP rate limit. "Reset webhook URL" rotates the key. The customer is responsible for collecting consent on their own forms.

**REST API v1 (Team & Agency plans: feature `api`)**
- Owner/admin creates a key (Read or Read & write). The key is shown **once**; only its SHA-256 hash is stored. Max 10 keys per workspace; usage date shown.
- `Authorization: Bearer gtm_…`. Endpoints: `GET /api/v1/` (modules + fields), `GET|POST /api/v1/<module>`, `GET|PATCH|DELETE /api/v1/<module>/<id>`. List supports `limit` (max 200), `offset`, `q` (search) and exact filters like `?stage=Won`.
- Same validation as the UI (select values, URLs, lengths); unknown fields ignored; record limits and module plan-gating (e.g. Content Ops) enforced; every write is audit-logged (`api_create/update/delete`).
- Rate limit **300 requests/minute per key**. The blueprint is CSRF-exempt because it never uses cookies.
- Example: push a KPI from a script or Zapier: `curl -X POST https://DOMAIN/api/v1/kpis -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{"metric":"Sessions","period":"2026-09-01","value":"12840","target":"15000"}'`.
- API writes do **not** trigger notifications or the creator "cannot approve" rule (keys are trusted server-to-server credentials).

**Native connectors (Meta Ads, Google Analytics, Instagram publishing, email campaigns) are not built.** The API + Zapier/Make cover reporting inflow today; build first-party connectors on top of `api.py`/`services.py` as customers ask for them.

**Client report** (`/report`, print-to-PDF) and its **read-only share link** `/r/<token>` (Starter+; no login): shows KPIs, campaigns and budget/spend, content, leads, promotions/events and retail audits for a month. The token is signed and tied to the workspace's `ics_key`; **Calendar → Reset link** rotates it (and the calendar feed) instantly. Treat the link as confidential: anyone with it sees budgets.

---

## 9d. Two-factor login and admin security

- Any user can enable TOTP two-factor under **Account → Two-factor login** (works with Google/Microsoft Authenticator, Authy, 1Password): QR code + manual key, confirmation code, then **8 one-time recovery codes** (shown once; stored hashed).
- At login, after a correct password, the user is taken to `/login/2fa` (10-minute window, 10 attempts/15 min). A code cannot be **replayed** (last used time-step is stored). Recovery codes work once each.
- Turning 2FA off needs the password **and** a fresh code.
- **`REQUIRE_ADMIN_2FA`** (default on in production): `/admin` and the support view require the admin email to be verified **and** have 2FA on. First-time flow for the owner: sign up → verify email (or `python manage.py verify-user …`) → enable 2FA → Admin appears.
- **Lost device:** `python manage.py reset-2fa user@email.com` (server shell) clears their 2FA so they can log in with the password and set it up again.
- The TOTP code is implemented in `totp.py` and checked against the RFC 6238 test vector in development. QR codes use the pure-Python `segno` package.

---

## 9e. Installable mobile app (PWA) and mobile layout

- The app is an installable Progressive Web App: `/manifest.webmanifest`, icons in `static/icons/`, service worker at `/sw.js`. Users on Android/Chrome tap **Install app**; on iPhone Safari use **Share → Add to Home Screen**. **HTTPS is required** for install prompts and the service worker (localhost works for testing).
- The service worker caches **only** `/static/*` assets and an offline page; signed-in pages and data are never stored on the device. To force clients to refresh cached assets after a CSS change, bump `V='gtm-v1'` in `SW_JS` (`views.py`).
- On screens ≤800px the sidebar becomes a slide-in menu with a notification bell; tables scroll sideways inside their own container.
- To change the icon/colours: replace the PNGs in `static/icons/` (192, 512, maskable 512, apple-touch 180) and `theme_color`/`background_color` in the `manifest` view.

---

## 9f. Comments, notifications and the digest

- **Comments** appear on every record's edit page. Viewers (internal stakeholders) can comment; creators only within their modules; authors and leads/admins/owners can delete. `@Full Name` or a unique `@FirstName` notifies that teammate; the record's assignee/owner is notified too.
- **Notifications** (bell + `/notifications`) are created when: work is assigned to you (assignee/owner field matches your name/email), someone comments/@mentions you, something is **sent for approval** (owner/admin/lead/manager are told) and when it is **approved** (the item's owner is told). In-app only (no web-push).
- **Approvals rule:** creators can move content to *Review* but not to Approved/Scheduled/Published (or orders to Approved/Delivered/Invoiced): the app sends it to review instead and tells them. Leads/managers approve from the **Team hub**.
- **Daily digest:** see the scheduled job in §5 and `services.digest_text` / `send_digests`.
- Matching people to tasks is by **name/email typed in the assignee/owner field** (the forms suggest team names). It is text matching, not an ID relation.

## 9g. Roles, data visibility and agencies (read before promising anything to customers)

- **Creator (freelancer) role** sees only: content items, Content Library, tasks, references, **content orders**, mood boards, calendar, Idea Bank. On content orders the **client price and creator cost fields are hidden** everywhere for creators (list, form, board, search) and are ignored if forged in a form post (`HIDDEN_FOR_CREATOR` in `modules.py`, enforced in `views.py`; covered by `test_freelancers_never_see_agency_money`). Extend that dict if other fields become sensitive.
- **Creators and mood boards:** `CREATOR_OK` in `app.py` is an allow-list of endpoint names, and the mood board is made of about thirty of them. It originally listed only the handful a board needed when it was a simple grid, so as the canvas grew a creator could open a board and add a card but not paste a picture, pick several cards, undo a delete, type into a table, colour a sticky, start from a ready-made board or export anything — the canvas asks for all of those over `fetch`, so each failed as a silent 403. The list now covers the whole canvas and both exports. Deliberately still out: `board_generate` (spends the workspace's AI credits), `board_save_colours` (writes to the Brand Kit, which creators do not have) and `board_share` (publishing a link outside). If you add a board endpoint, add it here too, or it will fail only for freelancers and only in production. Covered by `test_a_creator_can_actually_use_the_board_they_are_allowed_to_open`.
- **Viewer role is read-only access to every module on the plan**, including the Clients list, invoices and payouts and creator costs. It is designed for **internal** stakeholders. For **external clients** tell customers to use the read-only **Client report share link** (Starter+) or a separate workspace per client. The in-app roles table and the customer guides say this explicitly.
- For **external clients** the app now has a dedicated **Client** role and a **client portal** (§9i). Do not give clients the Viewer role.
- **Ownership transfer** is built (Account > Transfer ownership, owner only, needs password + 2FA code + typing TRANSFER; the old owner becomes Admin; the new owner is emailed). The subscription stays with the workspace; the new owner should review billing details.
- **2FA is per user**; there is no workspace-wide enforcement. Platform-admin access does require 2FA (`REQUIRE_ADMIN_2FA`).

## 9h. Customer guides (hand these to customers)

Two designed PDFs live in `docs/` and are written for end users, not developers:
- `Debut-Guide-Personal-Branding.pdf`: how one person uses Debut to build a personal brand (setup, first week, AI Studio, opportunities, leads, KPIs, weekly rhythm).
- `Debut-Guide-Agencies-and-Teams.pdf`: how a leader runs a team: roles, Team hub, approvals, delegation, Content Ops, reporting, security, playbooks.
They are also served to signed-in users from the in-app **Help & guides** page (`/help`, files in `static/guides/`). A fourth PDF, `Debut-Visual-Tour.pdf`, is a screenshot walkthrough of every screen and role (owner, lead, creator, viewer, client) across three industries — useful for sales, onboarding, or showing a client what they're buying before they sign up. Replace the PDFs in **both** `docs/` and `static/guides/` when you update them. They describe the plan limits and features **as shipped** (Free/Starter/Team/Agency limits in `config.py`). **If you change plan limits, features, role permissions or screen names, update the guides.** They intentionally avoid quoting prices (they point to the Pricing page).

## 9i. Client portal (Client role)

Agencies invite their clients as **Client** members (Team & roles > Invite, role *client*, plus the **client name**). A client sees a single page, `/portal`, and nothing else.

- **Scoping rule:** Content Items and Campaigns have a **Client** field. A client only ever sees rows whose `client` equals (case-insensitive) the `client_name` stored on their membership. Every portal query filters by workspace **and** client name; item pages return 404 for anything else. Covered by `test_client_portal_shows_only_that_clients_work` (other client's items, budgets, internal notes, owners, money, every staff URL and every write endpoint).
- **What a client can do:** view their items (copy, CTA, hashtags, design link, friendly status), see their campaigns (goal, channel, dates, status, KPI target; **never** budget, spend, owner or learnings), **approve** or **request changes** on items in *Review* (the app moves the item to *Approved* or back to *In progress*), and message the team. Staff get notifications for each action.
- **Comments are private by default.** A staff comment is visible to the client only if the author ticks **Share with client** (managers and above, only on items that have a client). Client comments are always visible to staff.
- **Allow-list, default deny:** `CLIENT_OK` in `app.py` lists the only endpoints a client can reach (portal, notifications, feedback, help, their account). Everything else returns 403.
- **Seats:** clients do **not** use staff seats. Plans have a separate `clients` allowance in `config.py` (`free 0, starter 0, trial 5, team 5, agency 25`); pending invites count. On a plan with `clients=0` (e.g. after a downgrade) a client sees a "not included in the current plan" page and no data.
- **Staff preview:** owners, admins, leads and managers can open `/portal?client=<name>` (or use **Preview portal** on the Team page) to see exactly what a client sees; only the client can approve.
- Clients never appear in the Team hub workload, `@mention` matching, assignee suggestions, task assignment notifications or the daily digest. Client roles cannot be created or changed by editing a role: remove and re-invite.
- New columns (added automatically): `memberships.client_name`, `invites.client_name`, `comments.client_visible`, `content_items.client`, `campaigns.client`.
- **Not in the portal yet:** KPI/report views, invoices, file uploads by the client, e-signatures. Add them by extending `portal()` with equally strict client-name filters and tests.

## 9j. Launch controls, business pages and pilot tools

- **Business pages:** `/contact` and `/refunds` (plus Terms and Privacy) are driven by the business-identity env vars (§4) so payment-gateway reviewers see real details. The Terms, Privacy and Refund pages remain **templates** that a lawyer must approve. `/sitemap.xml` and `/robots.txt` are generated; signed-in pages are `noindex`. Public pages carry description, canonical and Open Graph tags.
- **Cost and abuse controls:** AI Studio requires a **verified email** (fake sign-ups cost you nothing), and `AI_DAILY_CAP` optionally caps platform-wide AI use per day. Per-workspace monthly credits, per-IP rate limits and signup limits already exist.
- **Maintenance mode:** `MAINTENANCE=1` (see §4).
- **Feedback:** every signed-in role (including creators and clients) has **Send feedback** in the menu. Messages are stored, emailed to `SUPPORT_EMAIL` with user, workspace, plan and page, and listed in **Admin > Feedback inbox** (`/admin/feedback`) with a Resolve button. Feedback is deleted with the workspace.
- **Launch metrics (Admin):** new users (7/30 days), new workspaces, workspaces active in 7 days, AI credits today/30 days, new subscriptions, open feedback, signups by day (14 days) and **trials ending in the next 3 days** with the owner's email (for personal outreach).
- **Help centre:** `/help` (signed-in) lists the customer guides and quick answers.

## 9k. Live data: Market Pulse and AI live research

**Market Pulse** (`/pulse`, menu > Intelligence) pulls live signals for each workspace's *watchlist* (starter terms per industry, plus anything the user adds, plus their Competitors automatically). Code: `pulse.py` (fetchers and analysis), `services.run_pulse` (storage), routes at the bottom of `views.py`.

| Source | How | Needs | Notes |
|---|---|---|---|
| News, India and Global | Google News RSS (default), or GNews / NewsData APIs | nothing / an API key | Last 7 days, per term and region. Publisher and date shown; click-through to the original. |
| Hacker News | Algolia public API | nothing | Only for tech-related industries (SaaS, startup, B2B, fintech, agency, personal brand) |
| YouTube | Official Data API v3 | `YOUTUBE_API_KEY` | Most-viewed videos of the last 30 days per keyword, with view counts |
| Trending searches | Google's public trending-now RSS (India and US) | nothing | Broad "what people search today" signal |
| Reddit | Public `.rss` for Subreddit watch items | `PULSE_REDDIT=1` | Off by default |
| Public holidays | Nager.Date public API | nothing | "Add public holidays" button; adds to Key Dates without duplicates |

- **Rising terms:** a transparent word/phrase frequency count across the fetched headlines (no AI), with a *new* badge for terms absent from the previous refresh. The last 8 snapshots per workspace are kept (`pulse_runs`).
- **AI brief:** one click sends the stored live items (numbered, with sources) to Claude and returns a brief that cites `[n]`. Costs 2 credits, requires a verified email, respects `AI_DAILY_CAP`. It does **not** perform extra web searches.
- **Limits:** watchlist size per plan (`watch` in `config.py`: Free 3, Starter 10, Team 25, Agency 50, trial 25). Refresh is limited to owner/admin/lead/manager, once per `PULSE_MIN_REFRESH_MINUTES`, 20/hour. Fetching runs in the request (8 parallel calls, 8 s timeout each): typically a few seconds.
- **Safety:** all outbound requests go through `services.safe_get` (public hosts only, size and time limits, redirects re-checked). User terms are URL-encoded; subreddit names are validated; links from feeds are kept only if they are `http(s)`; text is HTML-stripped and escaped on display. A failing source never breaks the page: errors are listed under *Notes on sources*.
- **Scheduled refresh (optional):** `python manage.py refresh-pulse` refreshes every workspace with a watchlist whose data is older than the cache window. Run it once or twice a day from the same scheduler as the digest so users open fresh data.

**AI live research:** in AI Studio, three tasks (*market & category scan*, *competitor intelligence*, *trends & content opportunities*) always use Anthropic's **web search tool** (`web_search_20250305`, up to 4 searches, India location hint), and any other task can opt in with a checkbox (+`AI_RESEARCH_EXTRA` credits). The answer lists the pages Claude used (from citations and search results, de-duplicated, http(s) only). Long searches that pause are continued up to twice. If web search is not enabled on your Anthropic account the user gets a plain message and **is not charged**.

**Compliance and cost notes (read these):**
1. **Data terms.** Google News RSS and Google's trending feed are public feeds without a commercial licence for a paid product; Reddit and YouTube have their own API terms. That is acceptable for a small pilot with links back to publishers, but **before you scale or charge, switch `NEWS_PROVIDER` to a licensed API (GNews or NewsData) and have your lawyer review the sources you keep**. We show headlines and links only, never full articles.
2. **Web search costs money.** Anthropic charges per web search on top of tokens; research answers cost you more, which is why they cost users extra credits. Watch your Anthropic usage page in launch week and use `AI_DAILY_CAP`.
3. **What was and was not tested.** Parsing, storage, throttling, limits, safety and every failure path are covered by automated tests using recorded sample responses for each source and for Claude's web-search reply shape. **None of it has run against the live services from our build environment** (no internet access to those hosts, no API key). Expect to verify on staging: run *Refresh now*, check *Notes on sources*, and run one live research task.
4. Trending words and searches are signals, not forecasts. The UI says so.

---

## 9l. Brand theming, the mood board canvas, and first-time onboarding

- **Brand theming:** business workspaces (any industry except `personal_brand`) can set a hex colour in Account > Brand colours (`ws.account_theme` / `ws.account_theme_reset`, owner/admin only). It's stored in `workspaces.brand_color` and expanded server-side into a small palette (`services.hex_shades`: a darker shade, two light tints) that overrides the CSS variables `--pri/--pri-d/--pri2/--pri3/--accent` via an inline `<style>` block in `base.html`. Applies everywhere that template is used, including the client portal and printed report. `personal_brand` workspaces always render the default lavender theme and the route 403s if they try to set one.
- **The Instagram grid shows Instagram's crop, not ours:** a profile grid displays every thumbnail at 3:4 (1012×1350) whatever shape the post was, which Instagram changed from 1:1 in 2025. Debut designs feed posts at 4:5 (1080×1350) — right for the feed, and 6.25% of the width wider than the grid keeps, so a logo near the edge survives everywhere except the profile. `/grid` renders tiles at 3:4 with a toggle that opens them back to 4:5 and shades the 3.125% strip each side; `static/studio.js` draws the same strip on the design canvas (`crop34`, shown only for a 4:5 post, never for a square or a story). The export path (`frame()`) passes no guides at all, so nothing of this reaches a file — covered by `test_an_exported_image_is_never_drawn_with_guides` and measured end to end by `sim/safezone.py`. If you change the designed size or the grid ratio, change `test_the_trimmed_strip_is_the_width_instagram_really_takes` with it: it recomputes the strip from first principles rather than hard-coding a number.
- **Colours out of a photograph:** `POST /moodboards/item/<id>/colours` reads an image card already on the board and pins five hex swatches under it, each labelled with the role the ready-made boards use (Base / Accent / Highlight / Soft tint / Ink). `services.photo_palette` does the reading with Pillow and nothing else — the frequent colours are candidates, and the pick is weighted by share *and* saturation so the one colour a photo is about does not lose to the tablecloth behind it; colours closer than 90 (sum of channel differences) to one already picked are skipped, so a beige wall cannot fill the palette. `services.read_media` is the only way it reaches a file, and that returns `(None, None)` for anything not stored by us, so this endpoint can never be used to make the server fetch an outside address. Tests: `tests/test_board_palette.py`.
- **A board as one picture:** `GET /moodboards/<id>/board.png` redraws the whole board server-side with Pillow (`boardpng.py`) at twice canvas size, capped at 4200px a side. It is a redraw, not a screenshot: every item kind is painted from its stored data, photographs are centre-cropped the way `object-fit: cover` crops them, and the ready-made boards' placeholder cards are drawn as dashed empty frames. Fonts come from `postcard.py`'s loader, which prefers the two DejaVu faces bundled in `static/fonts/`, so a server with no system fonts still produces a readable file. Tests: `tests/test_board_png.py`.
- **How a board is laid out:** `views._collage` is a skyline packer, shared by the ready-made boards and the AI builder. Each kind asks for the size that suits it — the first photograph is a hero at twice the grid cell, colours are narrow chips, a link is one line tall, a table is as wide as its columns need — and every piece is placed at the highest position it fits, ties going left. A run of consecutive colour items is placed as one row so a palette reads as a palette, and a heading starts a clear row. It only decides where things start; the canvas is free-form and everything can be dragged.
- **Mood board canvas:** `board_items` now has `x, y, w, h, z` columns. New items are placed automatically in a cascading grid (`views._next_slot`); dragging (pointer events, no library) and resizing save instantly via `POST /moodboards/item/<id>/place` (JSON, bounds-clamped, workspace-scoped). `POST /moodboards/<id>/arrange` snaps everything back to a tidy grid. Boards created before this existed get their items placed once, the first time the board is opened (`x=-1` sentinel). Creators can use boards fully; viewers remain read-only.
- **First-time tour:** a client-side spotlight tour (no new dependency) runs once per user on first dashboard load, driven by `data-tour` attributes in the sidebar; finishing or skipping it POSTs to `/account/onboarded` (`users.onboarded`). Replayable any time from Help & guides ("Take the tour again"). The Help page also has a static "Where is everything?" quick-reference table.

## 9m. What a saved Launch Deck fills in

Saving a deck used to write one table. `POST /launch-deck/create` put fifteen rows in `content_items`
and stopped there, which recorded *when* each piece goes out and nothing about getting it made. The
shoot, the approval, connecting the account it publishes from and the review afterwards live in Tasks,
the Launch Checklist and Key Dates, and the user had to retype them - which, for fifteen pieces, nobody
does. The save now fans out to all four, and the page offers a tick per destination (`send` in the JSON
body; anything not `false` counts as on, so an old client that sends no `send` key still gets the lot).

- **Tasks** (`studio._deck_tasks`): one `Make: <title>` per piece, `related` set to the campaign so the
  fifteen can be filtered as a group. The due date is the publish date *minus* `studio.LEAD_DAYS` -
  reel 5, carousel 3, post 2, story 1 - because a to-do that falls due the morning the post has to be
  live is already late. A lead time that has already run out clamps to today rather than filing
  something due last week. Priority is Urgent inside three days, High inside a week, Medium beyond.
- **Launch checklist** (`studio._deck_checklist`): four steps in the phases the Phase filter actually
  lists - approve (Content), connect accounts (Channels), go live (Launch), review (Post-launch).
- **Key dates** (`studio._deck_key_date`): launch day itself, so it shows in a month with no posts.

All three skip rows the workspace already has, so saving the same deck twice adds nothing and the
counts returned in `also` are the rows really written - the page shows those numbers, so they cannot be
the number of pieces. Tests: `tests/test_deck_routing.py`, including one that holds each checklist
phase and task priority against `modules.PHASES` / `modules.PRIORITY`, because a value those lists do
not contain files the row where the filter cannot show it.

## 9n. Why a generated deck used to read like a template

Six faults, all of the same kind: a person spots each in about five seconds and no test was looking
for any of them. They are grouped here because the fix for one is often the fix for another.

- **The festival calendar had a hole where the next six weeks were.** `festivals.py` opened at
  26 January 2027, so through the whole of December 2026 `between()` returned nothing, and a deck
  built for a 30 December launch put "Before you buy" on Christmas Day and "3 reasons" on New
  Year's Day. The tail of 2026 is now there, and so are the commercial dates the gazetted-holiday
  list does not carry: New Year's Day, Lohri, Makar Sankranti, Vasant Panchami, Valentine's Day,
  Women's Day, Baisakhi, Navratri, Karwa Chauth, Dhanteras, Govardhan Puja, Bhai Dooj, Chhath.
  Dhanteras is the one that matters commercially and it was missing from both years. Where
  panchangs disagree - Makar Sankranti 2027 is 14 or 15 January depending on whether the solar
  ingress falls before sunset - the note says so rather than the name claiming the moon is to
  blame, which is what the `verify` flag means and is wrong for a solar date.
- **`missing_years` counted a year as covered if the key existed.** Adding 2026 for Christmas alone
  made a year holding one December date report itself complete for the other ten months. It now
  counts rows: under six is treated as missing.
- **The deck never looked at the dates it was planning.** `studio.launch_deck` passes `cfg.fest`
  for the window a launch can be placed in; `static/launch_deck.js` keeps the slot and writes the
  piece for the day - a greeting line, the day's hashtags, the day's name on the card, and a count
  in the summary. "Merry Christmas" and "Happy New Year" are special-cased because "Happy
  Christmas" and "Happy New Year's Day" are not what anybody writes, and a SOLEMN list keeps
  "Happy" off Good Friday and Muharram.
- **One call to action closed fourteen of fifteen pieces.** `ctaFor` read the owner's ordering
  steps only through a table of patterns, and "Tell us how many;We confirm the date" matches none
  of them, so it fell through to the industry's "Shop now". It now uses the first ordering step
  itself, which is the ask. On top of that `TPL.build` takes an `opts.cta`, and the deck sets one
  per phase: a teaser seven days out asks for a reminder, not an order for something nobody can
  buy yet. Commonest closing line went from 14 of 15 to 3.
- **Every bulleted caption opened ✔ ✨ 👉** because the mark came from the line's position alone.
  The start point now moves with the piece, the closing mark is taken one step past the last bullet
  so the arrow cannot appear twice in one caption, and there is a sixth caption shape.
- **The one-liner arrived twice.** "New: Masala chai gift box…" then "Meet our masala chai gift
  box…" two lines later. `cap()` drops a body sentence built mostly from the hook's own words, and
  the two structures that restated the product by construction - `launch-ribbon` and `spotlight` -
  no longer do.

Two more of the same family, outside the deck:

- **Every demo workspace was "Sample D2C".** `demo_brands.py` gives each industry an invented
  business with five posts of its own; the generated demos used to carry the industry's generic
  idea list with the identical caption "Hook first, then the story." on all nine. Nine idea titles
  in `industries.py` still had the writer's placeholders in them, "Bundle builder: save more when
  you pair X with Y" among them, and those went to real customers, not just the demo.
- **"Your real details" showed the kulhad gift box to everybody.** `fact_examples.py` carries a set
  per industry; a blank entry falls back rather than rendering an empty placeholder, which is what
  an FMCG brand got for "offer code" the first time round.

Checks: `tests/test_deck_voice.py` for the calendar, the examples, the demo brands and the footer;
`sim/deckvoice.py` builds a real deck in a browser and counts the four repetitions, because the
caption engine is browser-side and no server test can see its output.

## 9o. Rate limiting, and knowing which build is running

**The limits were counted per worker.** `start.sh` runs gunicorn with three workers and
Flask-Limiter was on its in-memory default, which is per-process. Each worker kept its own
counters and could not see the others', so `@limiter.limit("15 per 15 minutes")` on sign-in
admitted up to three times that from one address, and every count went back to zero on each
deploy. Nothing in the suite noticed because `RATELIMIT_ENABLED` is false in tests - the limits
had never been exercised at all.

Two fixes, which are not alternatives:

- `C.RATELIMIT_STORAGE_URI` (from `RATELIMIT_STORAGE_URI` or `REDIS_URL`) is handed to the limiter.
  With a Redis, every limit in the app becomes shared and exact. The free hosting tiers have none.
- The routes where the count protects an account - sign-in, the PIN and authenticator second
  factors, sign-up, password reset - also go through `authguard.py`, which keeps the count in the
  `auth_attempts` table. Shared across workers because the database is, and it survives a deploy
  because the rows do.

Sign-in and the second factors count **failures**, and a success clears the address: six people
behind one office connection must not lock each other out by signing in normally. Sign-up and
reset count every attempt, because there the attempt is the abuse - account spam, and mailing a
reset to someone else's address. `clear()` and the pruner swallow their own errors on purpose:
housekeeping must never turn a correct password into a 500.

`setupcheck._ratelimit` reports which of the two situations the deployment is in.

**Nothing said which build was running.** On 28 December a round of fixes was reported as missing.
They were in the delivered files and had been for eight days; the running copy was older. Finding
that out meant reading three source files and unzipping the delivery to compare, because the
application had no version anywhere. `/health` returned `build`, but that was `_asset_v()` - a
stylesheet mtime, which survives unzipping and so cannot identify a build.

`version.py` now holds a `BUILD` string that `mkparts.sh` rewrites every time the delivery zips are
made, so a package cannot be anonymous and two deliveries cannot be confused. `version.label()`
appends the commit when the host supplies one (`RENDER_GIT_COMMIT`). It shows on the Account →
setup page and in `/health`, next to the stylesheet stamp, which is now called `assets`.

`/healthz` deliberately still returns exactly `ok`: it is the machine check and a test compares the
body exactly, which is the right instinct for anything a monitor may be matching on.

Checks: `tests/test_auth_guard.py`. The one that matters is
`test_a_second_worker_sees_the_same_count`, which starts a second application instance on the same
database - which is what a second gunicorn worker is - and fails if the attempts start again from
zero. Verified by putting the counter back in memory and watching five tests fail.

## 9p. Three weaknesses, closed

**The checks were rotting.** `tests/conftest.py` could already freeze and shift the clock, and
nothing ever used the shift. Running the suite at +90 days produced twelve failures: dates written
out as `"2026-11-10"` meaning "a few days ago", a weekday asserted as `"Monday"` because the seeded
dates happened to be Mondays in November 2026, and a printable-month link asked for `y=2026`. Those
are now `days_ago(n)` / `days_ahead(n)` from `conftest`, weekday tests use multiples of seven so the
dates stay on one weekday whatever day it is, and the repeat test checks the rule
(`base + REPEAT_WHEN["year"]`) instead of a date. CI runs the suite at 0, 90, 180 and 365 days.

Two things that were not rot turned up on the way:

- `test_a_share_key_is_not_guessable` had been failing about one run in twenty for months and been
  written off as flaky twice. Two causes, both in the test. `key[:-1] + "z"` equals the key when the
  key ends in z. And changing the LAST character of the token proves nothing: the signature is
  base64, its final character carries only a couple of significant bits, and several different last
  characters decode to the same digest and validate correctly. A character in the middle carries a
  full six bits, so that is what it changes now.
- The suite had two clocks. `created_at` defaulted to the database's `CURRENT_TIMESTAMP` on 31
  tables, which the freeze cannot reach, so any "in the last N days" query compared a date the app
  controls against one it does not. `db.ins()` now writes `created_at` from the app's clock, and
  `services.now_utc()` is what anything comparing against it reads. The column defaults stay as a
  backstop. This found a real one: the auto-top-up claim in `views.py` is raw SQL for atomicity, so
  it kept taking the database default while its own guard read the app clock - six tabs opening at
  once topped the calendar up three times.

**Postgres was never actually tested.** `.github/workflows/ci.yml` set `TEST_DATABASE_URL` to a
Postgres URL and installed only `requirements.txt`, which does not contain psycopg2 - it lives in
`requirements-postgres.txt`. That job died on `ModuleNotFoundError` before the first test, so the
"tested on SQLite and PostgreSQL" claim had never been true in CI. Production was always fine: the
Dockerfile installs all three requirements files.

Running it properly gave 39 failures. Most were one harness bug: the Postgres reset in `conftest`
was a hand-written list of tables and twenty had been added to the app since, so `post_stats`,
`week_reviews`, `chat_messages` and the rest leaked between tests. It now asks `pg_tables`. Two
tests read `sqlite_master` and one used `PRAGMA table_info`, so they could only ever run on SQLite -
one of them was the tenant-isolation audit, which is the one it matters most to run on the real
database; `conftest.all_tables()` and `conftest.columns_of()` work on either.

Two real findings underneath:

- `bio.py` built `SELECT SUBSTR(created_at,1,10) day, ...`. On Postgres `day` is a reserved word, so
  the unquoted alias is a syntax error, and `substr` has no overload for a timestamp. That page
  500s on Postgres. Both fixed by casting and renaming the alias.
- `row_or_404` interpolated the module key into the table name and `mod()` validated it afterwards,
  so an unlisted key reached SQL and was only harmless because no row matched. It validates first.

`sim/load.py` takes `TEST_DATABASE_URL` and has been run on both: 900 requests over 12 threads, no
exceptions, every write landed.

**The festival calendar was a chore waiting to be forgotten.** 2029 is in (checked across six
panchangs; the Diwali-cluster days are derived from the spacing the 2027 and 2028 lists both show
and say so in their notes), which takes coverage to 36 months. More to the point,
`festivals.months_covered()` measures the real distance to the last date - `missing_years()` only
turns true on 1 January and says nothing in November about a list running out in six weeks - and two
things now watch it: a line on the Account → setup page, and
`test_the_calendar_still_reaches_a_year_ahead`, which fails while there is most of a year left to
act in. That test is a deliberate alarm clock, and its message says so.

## 9q. The plan as a document, and Hinglish captions

**A deck you can show someone.** The launch deck fanned out into `content_items`, `tasks`,
`launch_checklist` and `key_dates` and then stopped existing, so the one thing people do with a
plan - show it to the designer, the partner, whoever is paying - was impossible.

`_deck_plan` already recorded the header in `gtm_plans`; what was missing was a way to read it.
`/plan/<id>` renders it, `/plan/<id>/print` is the same page without the app furniture so the
browser's own Save as PDF produces something sendable, and `/p/<token>` is a read-only link for
someone with no account. The token follows the pattern `boards` already uses - `secrets.token_urlsafe(18)`,
withdrawn by clearing the column - rather than a signed token, so one plan can be unshared without
touching any other.

The plan deliberately keeps **no copy of its posts**. `_plan_parts` reads them back out of
`content_items` by campaign name. A stored copy would be a second version of every caption, and
the first time anyone edited a post the printed plan and the calendar would disagree with nothing
to say which was right. `test_editing_a_post_changes_the_plan` is what holds that line.

Two things went wrong while building this and are worth recording:

- A second saver was written before noticing `_deck_plan` already existed, so every deck produced
  two plan rows. The older one was better - it had the dedupe guard and the richer header - so the
  new one went.
- `EXTRA_COLUMNS` has `**{k: [("sort_order", ...)] for k in MANUAL_ORDER}` near the end, and
  `gtm_plans` is in `MANUAL_ORDER`. A `"gtm_plans"` key written *above* that spread is silently
  discarded, because a dict literal keeps the last definition of a repeated key. The columns
  looked added, raised nothing, and were not there. Any new entry for a module in `MANUAL_ORDER`
  must go below the spread and restate `sort_order`.

**Hinglish captions.** `i18n.py` translated the interface and every caption stayed English, which
is the wrong way round for a product whose users post in Hinglish - Roman script, Hindi grammar,
English nouns left alone. `static/hinglish.js` is a hand-written phrase table plus a dozen capture
rules for the lines that contain the launch's own name, where Hindi puts it in a different place
("3 tips before Winter Sale" is "Winter Sale se pehle 3 baatein").

It is applied to the finished caption, one line at a time, with the leading bullet and any
trailing emoji split off first so a mark the shape added cannot stop a rule firing. The owner's own
words are never touched: their product, price, features and their customer's review pass straight
through, which is correct - an English product name inside a Hinglish sentence is how people write.

The phrase list came from generating real decks across four industries and reading what the engine
actually emits, not from the 250 string literals in `studio_tpl.js`, most of which are template
names that never reach a caption. **It must never become machine translation**: translated
marketing copy reads like translated marketing copy, which is worse than leaving it in English.

**WhatsApp, as a link.** `_wa_link` builds a plain `https://wa.me/?text=` link carrying the plan.
Not the Business API: that means a provider at ₹1,500-₹5,000 a month plus Meta's ₹0.8631 per
marketing message, and its own approval. The link costs nothing, needs no approval, and reaches
the place the work actually happens.

Checks: `tests/test_launch_plan.py` (16, including the anti-drift one and the share-token
lifecycle), the Hinglish tests in `tests/test_deck_voice.py`, and `sim/deckvoice.py`, which now
builds the deck twice and fails if a known English line survives the Hinglish pass - which is how
the table will rot, one new template string at a time.

## 10. Database operations

- **Schema:** created and upgraded by `python manage.py init-db` on every start (`start.sh`). It is **additive only** (new tables/columns are added; nothing is dropped or renamed). This makes rollbacks safe: old code ignores new columns. Renaming/removing columns needs a manual migration (consider Alembic if you start doing that).
- **Also new** (auto-created): table `feedback`; `memberships.client_name`, `invites.client_name`, `comments.client_visible`; fields `content_items.client`, `campaigns.client`.
- **New tables/columns in an earlier release** (created/added automatically by `init-db`; safe on existing databases): `comments`, `notifications`, `api_keys`, modules `pitches`, `accounts`, `retail_audits`; `users.totp_secret/totp_on/totp_last/recovery/digest`; `workspaces.industry/ics_key/hook_key`. Older databases upgrade in place (verified against a database created by the previous release).
- **Concurrent boot:** `init-db` takes a Postgres advisory lock so several instances can start together safely.
- **Connections:** each gunicorn worker holds a pool of up to 10 connections (5 + 5 overflow). With 3 workers that is up to 30. Make sure the database plan allows it, or reduce `WEB_CONCURRENCY`/add a pooler (PgBouncer).
- **Backups:** enable the provider's automated backups **and** schedule `deploy/backup.sh` (needs `pg_dump`; set `DATABASE_URL_PLAIN=postgresql://user:pass@host/db`, optional `S3_BACKUP_URI`; keeps 14 days locally). Example cron: `0 2 * * * /path/deploy/backup.sh`.
- **Restore test (mandatory before launch):** restore a backup into a scratch database, point a staging copy at it, log in, confirm data.
  ```bash
  gunzip -c debut-YYYYMMDD-HHMM.sql.gz | psql "$SCRATCH_DATABASE_URL"
  ```
- Also back up the uploads volume if not using S3.

---

## 11. Operations cheat sheet

```bash
python manage.py init-db                       # create/upgrade schema (runs automatically on start)
python manage.py list                          # list workspaces with plan/status
python manage.py verify-user <email>           # mark an email verified (e.g. to unlock /admin before SMTP works)
python manage.py reset-2fa <email>             # clear someone's two-factor setup (lost phone)
python manage.py send-digests                  # send the daily digest emails (run from cron, §5)
python manage.py set-plan <slug> <plan>        # comp a plan (starter|team|agency)
python manage.py extend-trial <slug> <days>    # extend a trial
docker compose logs -f web                     # Compose logs (Render/Railway: platform log viewer)
```

Platform owner tasks are in the web UI at `/admin`: revenue tiles, search workspaces/users, +14-day trial, set plan (including back to Free), mark email verified, and **Open (read-only)** support view of any workspace (recorded in that workspace's activity log; disclosed in the Privacy Policy).

**Deploy procedure:** merge → CI (GitHub Actions in `.github/workflows/ci.yml` runs tests on SQLite and Postgres) → deploy → check `/health` → smoke test (§13).
**Rollback:** redeploy the previous image/commit. Safe because schema changes are additive.

**Logs:** plain-text logs to stdout/stderr (gunicorn access log + app log). Ship them with your platform's log drain. Rate-limit hits are logged at INFO.

---

## 12. Security checklist

- [ ] `APP_ENV=production` and a unique 64-char `SECRET_KEY` (never reuse, never commit)
- [ ] HTTPS only; HSTS is sent by the app in production
- [ ] Database not publicly reachable (private network or IP allow-list)
- [ ] `ADMIN_EMAILS` contains only the owner's real, MFA-protected mailbox. Admin access requires the account's email to be **verified**; the owner should register that address immediately after deploy so nobody else can
- [ ] Razorpay webhook secret set (webhook returns 400 without a valid signature)
- [ ] S3 bucket private, least-privilege credentials
- [ ] Container runs as non-root (Dockerfile already does)
- [ ] `.env` never in git or Docker image (`.gitignore`/`.dockerignore` already exclude it)
- [ ] Owner has turned on 2FA and stored the recovery codes offline; `REQUIRE_ADMIN_2FA` left on
- [ ] The lead webhook is intentionally callable from any website (CORS `*`); confirm the owner is comfortable, and that their own forms collect consent
- [ ] Optional but recommended: Cloudflare/WAF in front; automated dependency updates (Dependabot); uptime monitor on `/health`; Sentry via `SENTRY_DSN`

Already implemented in code: CSRF protection on all forms and API calls, login/signup/reset/AI/apply rate limits, scrypt password hashing, SSRF guard on user-supplied feed URLs, upload content sniffing, security headers, workspace-scoped queries with isolation tests, audit log, input hardening (bad ids/JSON/null bytes return 4xx).

Rate limits in place: signup 10/h, login 15 per 15 min, forgot 5/h, reset 10/h, public creator-apply 6/h, AI 5/min and 60/h (per IP), global 600/h and 2000/day per IP. Users behind one corporate NAT share an IP; raise limits in `extensions.py`/decorators if that bites.

Additional controls in this release: **two-factor login** (§9d, required for platform admin in production), hashed API keys, secret-URL webhook with rate limit, calendar/report links that can be rotated, consent capture on the hosted lead form, comments/notifications scoped to workspace and user.

Not implemented (be aware): SSO/SAML, workspace-wide enforced 2FA for all members (2FA is per user), strict CSP (pages use inline scripts, so only `frame-ancestors/base-uri/object-src` are set), email verification is encouraged but not enforced, DNS-rebinding race in the feed SSRF guard is theoretically possible (keep the web service off internal admin networks).

---

## 13. Smoke test before go-live (with Razorpay in Test Mode)

Run on the real staging URL, in this order:

1. Sign up (owner) → verification email arrives → click link.
2. Create a content item, a mood board with an image upload; reload; confirm image still loads.
3. Calendar page → copy the subscribe link → open it in a private window (must return `.ics` text) → click **Reset link** → old link must 404.
4. Team → invite a **lead** (second email). Accept the invite. As lead: Team hub opens; Billing returns 403; can invite a manager but not an admin.
5. Invite a **creator**. As creator: set a content item to *Published* → it must be saved as *Review*. As lead: Approve it from Team hub.
6. Billing → subscribe to Team (test card) → features unlock → webhook shows 200 in Razorpay.
7. Cancel subscription → banner shows cancellation → (optionally set `period_end` in the past in DB) → workspace drops to Free, paid modules show the upgrade page, data remains.
8. Password reset flow end to end.
9. Account → Export data (ZIP of CSVs) → Delete workspace (type slug) → confirm data gone.
10. Sign in as admin → `/admin` → open another workspace in support view → confirm it is read-only and the exit button works.
11. AI Studio → generate once → credit counter increases. (If it errors, check `ANTHROPIC_API_KEY`/`GTM_MODEL`.)
12. Sign up two unrelated workspaces and confirm neither can see the other's data.
13. **Industry modes:** sign up with *Personal brand*, *B2B* and *FMCG* ("load starter kit" on): each sees its own checklist/Idea Bank; only the right niche module shows in the sidebar (Opportunities / Target Accounts / Retail Audits).
14. **Collaboration:** assign a task to a teammate's exact name, add a comment with `@TheirName`; they see the bell badge and the notification opens the record. Creator sets an item to *Review* → lead is notified → lead approves from Team hub → creator is notified.
15. **Digest:** with SMTP on and a task overdue for a verified user, run `python manage.py send-digests`; the email arrives with a working unsubscribe link.
16. **Lead capture:** open `/lead/<slug>` in a private window and submit (consent ticked) → lead appears. From another domain/`curl`, POST to the webhook URL → lead appears; reset the URL → old one returns 404.
17. **API:** create a *write* key (Team plan), `POST /api/v1/kpis` with curl → row appears in KPIs; a *read* key can't write; a Starter/Free workspace gets 403.
18. **Two-factor:** enable 2FA on the owner account, log out, log in → code prompt; wrong code refused; a recovery code works once. Confirm `/admin` is visible only after 2FA is on.
19. **Report:** `/report` → Print/save PDF looks clean; open the share link in a private window (no login); **Calendar → Reset link** kills it.
20. **Mobile/PWA:** open the site over HTTPS on a phone; slide-in menu works; "Install app"/Add to Home Screen; DevTools → Application shows the manifest and an active service worker.
21. **Client portal:** tag a content item with a client name and set it to *Review*; invite a *client* with that exact name; as the client confirm you see only that item and campaign (no budget, no other client, no internal notes, no menu beyond the portal); *Request changes* with a note, then *Approve*; confirm the team gets notifications; try a couple of staff URLs as the client (must be 403).
22. **Launch pages and pilot tools:** open `/contact`, `/refunds`, `/terms`, `/privacy` and confirm your real business details show; check `/sitemap.xml`; press **Send feedback** as a customer and confirm the message arrives in the admin **Feedback inbox** and in `SUPPORT_EMAIL`; check **Admin > Launch metrics**; set `AI_DAILY_CAP=1` briefly and confirm AI refuses, then reset; try `MAINTENANCE=1` and confirm `/health` still answers.
23. **Live data:** open **Market Pulse**, press *Refresh now* and confirm headlines, *Searching for today* and (if a YouTube key is set) videos appear; read *Notes on sources* for any failing source; click **AI brief** (needs a verified email and credits); add a competitor under Competitors and refresh to see it tracked; press **Add holidays**; then in **AI Studio** run *Live research: market & category scan* and confirm sources are listed (if it says web research isn't enabled, enable web search in the Anthropic console).

---

## 14. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| App won't start: `SECRET_KEY must be set` | Set `SECRET_KEY` (production requires it) |
| Every form returns 400 | CSRF cookie not sent: not on HTTPS, wrong domain, or cookies blocked. Also happens if workers/instances have **different** `SECRET_KEY`s |
| Users keep getting logged out | Different `SECRET_KEY` per instance, or `SECRET_KEY` changed on deploy |
| Login works locally but not in prod | Site served over HTTP (cookies are `Secure`) |
| "Too many requests" for everyone | Proxy chain wrong so all users share one IP: adjust `ProxyFix(x_for=…)` in `app.py`; set `REDIS_URL` when running several workers/instances |
| No verification / reset / invite emails | SMTP not configured or blocked; check logs (`email failed`); check SPF/DKIM; some hosts block port 587 |
| Payment succeeds but plan doesn't change | Webhook not reaching the app or wrong `RAZORPAY_WEBHOOK_SECRET` (400 in Razorpay delivery log); proxy altering the request body; `/billing/verify` failing (check key secret) |
| "Razorpay plan ID … not set" on subscribe | Missing `RAZORPAY_PLAN_*` env var |
| Prices differ between app and checkout | `PLANS` in `config.py` ≠ Razorpay plan amounts |
| Images disappear after redeploy | Container filesystem is ephemeral: mount a volume at `UPLOAD_DIR` or use S3 |
| `too many connections` / pool timeouts | Reduce `WEB_CONCURRENCY` or raise DB connection limit / add PgBouncer |
| Calendar (.ics) links stopped working | `SECRET_KEY` changed, or someone used **Reset link** |
| `postgres://` URL errors | Already auto-converted; if you still see driver errors, use `postgresql+psycopg2://…` and ensure `psycopg2-binary` installed |
| AI returns "not configured" / 402 / 403 / 404 | No `ANTHROPIC_API_KEY`; or the workspace used its monthly AI credits; or the plan has no AI credits at all (Free); or the task is published weekly instead (`AI_TASKS_WEEKLY`). All four are by design — see §AI cost control |
| Owner can't reach `/admin` in production | Admin needs a **verified email** and **2FA on** (`REQUIRE_ADMIN_2FA`). Enable 2FA under Account; if the phone is lost: `python manage.py reset-2fa <email>` |
| Digest emails never arrive | The cron job (§5) isn't scheduled, SMTP isn't configured, the user's email isn't verified, they opted out, or there was nothing due (it only sends when something needs them) |
| Website form can't post to the lead webhook | Wrong/reset key (404), missing email/phone (400), blocked by an ad-blocker, or a proxy stripping CORS headers; test with `curl -i -X OPTIONS <hook-url>` (expect 204 + `Access-Control-Allow-Origin: *`) |
| API returns 403 | Plan lacks the `api` feature (Team/Agency), a read-only key used for writes, or a module gated by plan (e.g. Content Ops) |
| "Install app" never appears | Site not on HTTPS, service worker failed to register (check `/sw.js` returns JavaScript), or the user already installed it |
| 2FA codes are always wrong | The server or phone clock is off by more than ~30 s; sync time (NTP) |
| Health check fails at boot | `init-db` couldn't reach the database: check `DATABASE_URL`, network, TLS (`?sslmode=require`) |

---

## 15. Things the owner may ask you to change

| Change | Where |
|---|---|
| Prices, seats, AI credits, record limits, Free-plan limits, which plan has which feature | `config.py` → `PLANS` (and update Razorpay plan amounts) |
| Role permissions | `config.py` (`RANK`, `TEAM_MANAGERS`), `app.py` (`CREATOR_OK`, `VIEWER_WRITE_OK`), `views.py` (`RESTRICTED` approvals) |
| Industries (add/edit kits) | `industries.py`; run `pytest tests -k industry` (validates against dropdown values) |
| Branding / colours | `static/style.css` (CSS variables at the top), `APP_NAME` |
| Industry kits, AI tasks per industry, which niche modules show for which industry | `industries.py`, `modules.py` (`AI_TASKS`, `AI_TASK_FOR`), `industries.MODULE_INDUSTRIES` |
| API rate limit / which plans get the API | `api.py` (`limiter.limit`), `config.py` (`api` in each plan's `features`) |
| Digest content / timing | `services.digest_text`, cron schedule (§5) |
| Legal pages | `templates/terms.html`, `templates/privacy.html` |
| New marketing modules/fields | `modules.py` (tables and columns are created automatically on next start) |

Third-party code bundled: Chart.js 4.5.1 (MIT) in `static/vendor/`, licence file included.

---

## 16. Go-live checklist

- [ ] All items in §2 received from the owner
- [ ] Staging fully passes the smoke test (§13) with Razorpay **Test Mode**
- [ ] Live Razorpay keys, live plan IDs, live webhook + secret installed; one real payment made and refunded
- [ ] SMTP verified (SPF/DKIM/DMARC pass; mail not in spam)
- [ ] Custom domain + HTTPS + `APP_URL` correct
- [ ] Prices and `PRICE_NOTE` final and consistent with Razorpay plans
- [ ] Lawyer-approved Terms and Privacy installed
- [ ] Daily digest cron job created (§5) and one digest received
- [ ] Owner's admin account has 2FA enabled (production requires it for `/admin`)
- [ ] Lead form + webhook, API key, report share link and PWA install each tried once on the live domain
- [ ] Backups enabled **and a restore tested**
- [ ] Uptime monitor on `/health`, Sentry (or equivalent) receiving a test error
- [ ] `ADMIN_EMAILS` correct and the owner can open `/admin`
- [ ] Support mailbox monitored
- [ ] Owner has the credentials/handover list (hosting, DNS, Razorpay, SMTP, Anthropic, database) stored securely

---

## 17. Known limitations (share with the owner)

- Razorpay, SMTP and S3 integrations are untested against live services (⚠️ §7, §8, §9). The new digest email, lead form CORS and PWA install were tested in automated tests and a headless browser, but not on real phones/mail providers.
- No plan-change proration; no 2FA/SSO; email verification not enforced.
- Team-hub workload and notifications match people to tasks by the name/email typed in the assignee/owner field (free text, not an ID link).
- Market Pulse data comes from public feeds and free APIs: coverage of Indian regional-language media and niche trade press is limited; no Instagram, LinkedIn or Meta/Google Ads account data (those need each customer's own authorised connection and platform approval).
- The client portal covers content and campaigns only (no reports, invoices or uploads for clients); a client is tied to one client name.
- No suspend/ban control for an abusive workspace in the admin yet (workaround: `python manage.py set-plan <slug> free` and remove members, or a manual DB change).
- No native connectors to Meta Ads, Google Analytics, Instagram/LinkedIn publishing or email-campaign sending. Data can be pushed in through the REST API / lead webhook (Zapier/Make) or CSV import; build first-party connectors as customers ask.
- Notifications are in-app and by daily email digest only (no push notifications); comments cannot be edited (only deleted).
- 2FA is per user (not enforceable for a whole workspace); no SSO/SAML.
- API writes bypass approvals/notifications. Report share links expose budgets to anyone holding the link until it is reset.
- The PWA is a web app, not a native store app; it works online, with only static assets and an offline notice cached.
- News feeds are fetched on demand with a 15-minute per-workspace cache (no background worker); emails are sent synchronously.
- Schema upgrades are additive only.
- Free-plan workspaces cost you **no AI** (Free carries zero AI credits by design) but they do cost storage and email: keep the Free limits modest and watch the "Free workspaces" tile in `/admin`.

*End of guide.*


---

## Keeping the manual current (added 7 Nov 2026)

- The user manual is one template, `templates/manual.html`, served publicly at `/manual`. Plan numbers come from `config.py` automatically; everything else is plain text, so edit it when a feature changes.
- The sign-up page, Help page, footer and product tour link to it. The Help page “Where is everything?” table and Quick answers are in `templates/help.html`; tour steps are `TOUR_STEPS` in `templates/base.html`.
- Regenerate the PDF after editing (app running locally on port 8001):
  `python -c "from playwright.sync_api import sync_playwright as p; b=p().start().chromium.launch(); pg=b.new_page(); pg.goto('http://127.0.0.1:8001/manual'); pg.pdf(path='static/guides/Debut-User-Manual.pdf', format='A4', print_background=True, margin={'top':'14mm','bottom':'14mm','left':'12mm','right':'12mm'})"`
  then copy it to `docs/Debut-User-Manual.pdf`.
- UI notes: the top-bar search is a plain form (Ctrl/⌘+K focuses it; ✕ and Esc clear it); the UTM Builder opens as a pop-up from `/utm/new`; the ＋ Create menu and bottom bar are in `templates/base.html`; the secondary colour feeds CSS variable `--sec` (see `services.brand_shades`).


## Look and feel
- `static/style.css` is the base theme; `static/polish.css` adds dark mode (`html[data-theme=dark]`, toggled by `toggleTheme()` in base.html, saved in localStorage as `theme`), the bolder landing hero, illustrated empty states (`.empty-state`), confetti (`confetti()`, fired by a flash containing 🎉 and by finishing set-up) and the pinned-pages sidebar (localStorage `pinnedPages`).
- New surfaces must use CSS variables (`--card`, `--ink`, `--line`, ...) not hard-coded `#fff`, or add a dark override in polish.css.

## Push notifications (phone pings)
1. Nothing to run: Debut makes its own push keys on first start (set `VAPID_PUBLIC` and `VAPID_PRIVATE` only to choose them yourself).
2. Add both as environment variables on Render (plus optional `VAPID_SUBJECT=mailto:you@yourdomain.com`) and redeploy.
3. Users open Notifications and tap **Turn on push**. Every in-app notification (assigned, @mention, kudos, approvals) is then also sent as a phone/desktop push.
Without the keys the button explains push isn't set up and nothing else changes. Dead subscriptions are removed automatically.

## Latest round (menu, bio, grid, chatbot, news)
- Menu: `users.focus` holds `h:<hub>` tokens plus `more`; customise it in Account → Menu. "More tools" shows only when enabled there.
- The browser hub editor and the News Sources (feeds) feature were removed; the `feeds` table is dropped.
- Link in bio logs `bio_view`/`bio_click` to `audit_log`; form leads from the page get source "Link in bio".
- Instagram grid lives under Create (`/grid`, reorder via `/grid/swap`). Activity log (`/activity`) records every create, edit, status change and reschedule.
- Deb chatbot (`templates/_chatbot.html`, `deb.py`): deadline cards, add to calendar (`/deb/ics`), WhatsApp share, calendar sync.
- Team chat sends via fetch (`X-Requested-With: fetch` returns 204); News has language links and view tabs.

## Instagram / Facebook publishing (`social.py`)
- `social_accounts` holds one row per connected Instagram account or Facebook Page (long-lived Page token).
- `publish_jobs` is the queue: one row per scheduled post (`queued` → `sent` / `helper` / `failed` / `cancelled`).
- `social.publish_due()` is called from `services.run_due_jobs()`; it never raises,
  and a workspace with no connected account gets a "post helper" notification instead of a failure.
- Publishing is Meta's two-step dance: `POST {ig}/media` (container, with a **public** image_url) then
  `POST {ig}/media_publish`. `_friendly()` turns Meta's error codes into something a shop owner can act on.
- Tests stub `social._call`, so nothing in the suite touches the network. See `tests/test_rounds.py`.

## Reels (`reels.py`)
A reel is shots and seconds, not slides. `shot_list(title, copy, seconds)` returns a shoot sheet whose
shots tile 0..N with no gaps (15/30/60s plans); `hooks()` gives alternative openings; `cover()` is the
3–5 words for the grid thumbnail; `checks()` are the pre-publish catches (caption hook under 120 chars,
≤5 hashtags, a clear ask, a file attached, 9:16); `repurpose_plan()` says what the piece could become next.
Everything is plain structure — no AI key and no network — so the studio's fallback draft is still
shoot-ready. The content form renders all of it through the `reel_info()` context helper in `app.py`.

## Numbers from Instagram (`social.fetch_insights`)
`post_stats` holds per-post reach/likes/comments/saves/shares/views plus the permalink; the headline
numbers (followers, reach) are also written into `kpis` so the Numbers page fills itself. Runs daily
from `services.run_due_jobs` via `social.refresh_all()`, and on demand from Publishing. One unreadable
post never stops the rest, and a workspace with no connected account gets a reason, not an exception.

## What works (`learn.py`)
`post_feedback` is three taps (flop / ok / good) a few days after a post publishes — deliberately
separate from Instagram's numbers, because most workspaces will not connect an API for weeks and the
owner already knows. `what_works()` reports best formats/channels/days from that workspace's own posts
and says "not enough yet" below five ratings rather than inventing a pattern. Deb asks via `/deb/quick?k=howdid`.

## Reviews (`bio.reviews`)
`workspaces.review_url` plus `/r/<slug>` (counted in `audit_log` as `review_click`) and `/r/<slug>/qr.svg`.
Same machinery as the link page, pointed at Google/Zomato/Practo instead.

## Language (`i18n.py`)
The English string is the key: `t("Calendar")` falls back to English when a translation is missing, so a
partial dictionary degrades gracefully. `workspaces.lang` picks it; the context processor in `app.py`
exposes `t`, `LANG` and `LANGUAGES`, and translates hub/tab labels into per-request copies — never the
shared `hubs.HUBS` dicts, or one workspace's language would leak into another's. Hindi covers the
navigation, bottom bar and main actions; deeper screens stay English by design.

## AI cost control

Every API call Debut can make is behind one switch, so the bill is a setting rather than a surprise.

**What is paid for, and by whom.** Generating anything with AI is a paid action on every plan, Free
included: Free carries `ai_credits: 0`, so `/ai` and `/api/ai` answer 403 and the unlock page names
the free alternatives.

One path used to escape all of this and is worth knowing about, because it is the shape of mistake
to watch for. The scheduled publisher writes a caption for a due post that has none, and that call
checked only whether an API key existed — not the feature switch, not the plan, not the credit
allowance — and recorded nothing. Any workspace on any plan, Free included, got Claude-written
captions charged to your account, on a timer, uncounted. It is now behind the `caption` feature
key, which is **off by default**, and is checked against the workspace's plan and credits by
`services.ai_allowed_for()` — the no-request-context equivalent of `ai_guard`.

The lesson generalises: the gate has to sit at the **callers of `claude_call`**, not at the routes.
`tests/test_ai_features.py::test_every_caller_of_the_api_is_gated` walks every function in
`views.py`, `studio.py` and `autofill.py` and fails if one reaches the API without passing
`ai_guard` or `ai_allowed_for` first.

**Checked is not the same as charged.** `ai_guard` only asks whether the allowance covers a call;
a separate `ins("ai_usage", ...)` (or `services.ai_record()`) writes the spend down. The mood board
generator and the studio rewrite passed the check and never recorded anything, so they reported an
unchanged credit count and could be run again without limit. Both now record on success — after the
call, so a refused or failed generation is free.

**Three layers, all in `config.py`:**

1. `AI_FEATURES` — which of the seven call sites may run at all. Default is `launch_deck,tasks`.
2. `AI_TASKS_WEEKLY` — which writing tasks are published by you weekly instead of generated per
   customer. Thirteen by default, because their answer is identical across an industry.
3. `PLANS[...]["ai_credits"]` — the per-workspace monthly ceiling, and `AI_DAILY_CAP` the
   platform-wide one.

Layer 1 and 2 are checked before any request leaves the server, so a switched-off feature costs
nothing even if someone hammers it. Both are read from the environment, so changing what you pay
for is a dashboard change and a restart — not a code change and a deploy.

**Roughly what a call costs** (at `claude-haiku-5-5`, $0.10 / $0.50 per million tokens, ₹95/$):

| Call | Credits | Your cost |
|---|---|---|
| Launch Deck | 4 | ₹0.24 – ₹0.36 |
| A per-brand task (ad copy, GTM plan, report) | 1 – 2 | ₹0.15 – ₹0.22 |
| A Free workspace, per month | — | ₹0 |

The payment gateway's fee is four to five times the AI cost on any paid plan, so the AI is not the
thing to optimise next — the gateway is. See §7.

**Turning a feature back on.** Add its name to `AI_FEATURES` and restart. Check the output quality
yourself before relying on it: Haiku is a smaller model, and the Launch Deck is the one thing
customers are paying for. `ai_guard()` in `views.py` is the single chokepoint all seven call sites
pass through, and `tests/test_ai_features.py` holds the switch to its promises.

## Why templates sit in two folders
`templates/part1` and `templates/part2` hold ~52 files each, because GitHub's web uploader accepts at
most 100 files per upload and there are more than 100 templates. `app.py` gives Jinja a `ChoiceLoader`
over both, so `render_template("x.html")`, `{% extends %}` and `{% include %}` are unaffected and a new
template can go in either folder. Don't merge them back into one folder — the upload will break.
Tests must not hardcode a path: use `read_template(name)` from `tests/conftest.py`.
