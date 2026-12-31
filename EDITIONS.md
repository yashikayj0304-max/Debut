# The two editions

One codebase. Which one you get is decided by environment variables on Render, and switching is
a restart — no rebuild, no redeploy, no data migration. A workspace keeps its plan row in both,
so you can go back and forth while you learn what you want.

---

## Pre-launch — the one to put in front of people now

Everything unlocked, nothing charged, nothing to buy. Built for finding out what these
businesses actually need before you decide what to build next.

```
APP_EDITION=prelaunch
LAUNCH_DECK_MODE=service
```

That is the whole configuration. Leave `ANTHROPIC_API_KEY` unset and the app never calls
Anthropic — your AI bill is zero, enforced by a test rather than by hoping.

**What people get:** every feature, no limits anyone will meet, 27 campaign templates, 18
ready-made launch plans, 3,009 post and reel designs, 67 mood boards, the calendar, tasks and
checklist.

**What they are told honestly:** a *What's coming* page lists the eight things that are not
ready — Instagram posting, AI captions, paid plans, WhatsApp sending, Instagram insights, the
API, more Indian languages, team approvals — with what each would do and why it is not on.

**How you hear from them**, in order of how much I would trust it:

1. **The "I want this" buttons** on that page. Unprompted, so the strongest signal. One vote per
   workspace, and it can be taken back. The counts are deliberately **not** shown to customers:
   "14 asked" next to one option turns an independent answer into a popularity contest.
2. **"What do you wish this did?"** — one line, on every page, dismissible for the session.
3. **The plan page**, which has nothing to sell and asks what Debut would be worth monthly, in
   bands, including "I would not pay for this".

All three land in **Admin → What people asked for**, ranked, with the zeros listed too. Something
nobody reaches for is something not to build, and that is the finding most people throw away.

---

## Launch — the real thing, when you are ready

```
APP_EDITION=launch          (or just leave it unset — this is the default)
LAUNCH_DECK_MODE=service    (or auto, see below)
DECK_SLA=within 60 minutes
DECK_PRICE=50
```

Plans, limits and the per-plan charge all apply.

### Taking the ₹50

```
BILLING_MODE=razorpay
RAZORPAY_KEY_ID=...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...
```

**The webhook is not optional.** Point a Razorpay webhook for `payment_link.paid` at
`/webhooks/razorpay`. Without it a customer pays and the request never reaches your queue —
money in, nothing happens, and you find out from an angry message. Account → setup says this on
the page, and warns you while it is missing.

Until those are set, a request is recorded as "₹50 owing", the customer is told plainly that
nothing was charged, and it sits in the unpaid list. Nothing is ever charged by accident on a
server that is not set up for it.

### `LAUNCH_DECK_MODE`

- `service` — the customer picks a ready-made campaign or asks you to build their plan. Requests
  land in Admin → Launch plan queue. Unpaid ones are kept out of the work list on purpose.
- `auto` — the customer builds their own deck on the spot. Needs an API key to be worth much.

To fulfil a request: open the queue, **Open their workspace**, then **Open the builder**. That is
the same deck builder, inside their account, and it is the only place in service mode that can
spend an API credit. A customer who guesses the URL still gets the customer view.

---

## Switching

Change the variables, restart. Nothing is converted. The requests already in your queue stay
there, the plans people made stay theirs, and the pre-launch feedback is still in
Admin → What people asked for after you have moved to the launch edition.
