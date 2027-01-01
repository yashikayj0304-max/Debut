# The two versions

**Pre-launch** and **Launch** are two different apps to the person using them. They are one
codebase here, and that is deliberate — see the note at the bottom.

**Which one you are running is decided by the file called `EDITION`.** It contains one word:
`prelaunch` or `launch`. Right now it says **prelaunch**, so what you download and deploy *is*
the pre-launch version — there is no Render setting to remember, mistype, or lose when a service
is recreated.

To switch: open `EDITION` on GitHub, click the pencil, change the word, commit. Render redeploys
by itself. (`EDITION-HOW-TO-SWITCH.txt` says the same thing next to the file.)

An `APP_EDITION` environment variable still wins over the file, if you prefer to set it in
Render — `deploy/env-prelaunch.txt` and `deploy/env-launch.txt` are ready to paste.

No data is converted either way, so you can go back and forth while you learn what you want.

---

## PRE-LAUNCH — put this in front of people now

Copy these into Render → Environment, then restart.

```
APP_EDITION=prelaunch
LAUNCH_DECK_MODE=service
DECK_SLA=within 60 minutes
DECK_PRICE=50
```

Leave `ANTHROPIC_API_KEY` unset. The app then never calls Anthropic — your AI bill is zero, and
a test enforces that rather than hoping.

**Everything is free and unlocked.** Every feature, no limits anyone will meet, no plans, nothing
to subscribe to. Not a trial that expires.

**Except the launch plan, which is ₹50.** The app being free is not the same as everything being
free, and this is the one question a free trial can never answer: everybody says yes to free.
With no Razorpay keys set, nothing is actually charged — the request is recorded as "₹50 owing",
the customer is told plainly that nothing was taken, and you see it in the unpaid list. So you
learn who is willing, without moving any money. Set `DECK_PRICE=0` if you would rather it be free.

**What is not ready says so, where it lives.** Publishing, Analytics and Integrations each open
with a "coming soon" strip: what it would do, why it is not on, and an **I want this** button.
Same on the **What's coming** page, which lists all eight.

**Three ways people tell you things**, weakest to strongest:

1. **👍 👎 on every page**, in the bar. One tap. It carries the page it was pressed on, so
   "three people pressed 👎 on the calendar" is somewhere to go and look.
2. **A pop-up after ten minutes** of actual use — three short questions, two optional. It counts
   visible time, not an open tab, never appears over a half-finished design in the Create studio,
   and "Later" snoozes it for two days. Answering it retires it for good.
3. **"I want this"** on the coming-soon items. Unprompted, so the strongest signal of the three.

All of it lands in **Admin → What people asked for**: features ranked by how many asked (with the
zeros listed, because something nobody reaches for is something not to build), pages sorted by
dislikes first, and every comment with the name of who said it.

---

## LAUNCH — the real thing, when you are ready

```
APP_EDITION=launch
LAUNCH_DECK_MODE=service
DECK_SLA=within 60 minutes
DECK_PRICE=50
BILLING_MODE=razorpay
RAZORPAY_KEY_ID=...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...
```

Plans, limits and real payment all apply. `APP_EDITION` can simply be deleted — launch is the
default.

**The webhook is not optional.** Point a Razorpay webhook for `payment_link.paid` at
`/webhooks/razorpay`. Without it a customer pays and the request never reaches your queue —
money in, nothing happens, and you find out from an angry message. Account → setup warns you
while it is missing.

### Fulfilling a request

Admin → Launch plan queue. Three lists: **paid and waiting on you**, **asked but not paid**
(do not build these), and **delivered**.

- **Look (read-only)** opens their workspace to see it.
- **✍️ Build it** opens their workspace *with writing allowed*, marks the request started, and
  puts a banner on every page so you cannot forget whose account you are in. Entering is written
  to their own activity log.

---

## Why one codebase and not two

Two copies would mean every fix made twice, and within a month they would disagree in ways
neither of us could predict — you would fix a bug in the version you are looking at and ship the
other one still broken. One codebase with a switch gives the customer two genuinely different
apps and gives you one thing to maintain.

If you want both live at once, run **two Render services from the same repo** with different
environment variables. Two URLs, two experiences, one place to fix anything.
