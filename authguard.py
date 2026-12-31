"""Brute-force protection that survives more than one worker.

`start.sh` runs gunicorn with three workers, and Flask-Limiter was left on its default in-memory
storage. In-memory means per-process: each worker keeps its own counters and no worker can see the
others', so a limit written as "15 login attempts per 15 minutes" admitted up to three times that
from one address, and every counter went back to zero on each deploy. For an ordinary page limit
that is untidy. For the limit standing between a guessed password and someone's account it is the
whole protection.

There are two fixes here, and they are not alternatives:

- Flask-Limiter now takes a `storage_uri` when one is configured (`REDIS_URL` or
  `RATELIMIT_STORAGE_URI`), which makes every limit in the app shared and correct. This is the
  right answer in production and needs a Redis the free hosting tiers do not include.
- The handful of routes where the count actually protects something - signing in, signing up,
  password reset, the second factor - also go through the counter below, which lives in the
  database. It is slower than Redis and it does not need one, it is shared across workers because
  the database is, and it survives a deploy because the rows do.

Counting failures rather than attempts matters for sign-in: a shop with six people on one office
connection would otherwise lock itself out on an ordinary morning. A success clears the count for
that address, so the only thing that accumulates is wrong answers.
"""
import time

from flask import flash, redirect, render_template, request, url_for

from db import ex, ins, q

WINDOW_KEEP = 24 * 3600      # rows older than this are no use to anyone
_pruned_at = 0.0


def client_ip():
    """The caller's address. ProxyFix is installed in production, so remote_addr is the real one."""
    return (request.remote_addr or "?")[:45]


def _prune():
    """Drop old rows now and then. Cheap, and it keeps the table from growing without limit."""
    global _pruned_at
    now = time.time()
    if now - _pruned_at < 600:
        return
    _pruned_at = now
    try:
        ex("DELETE FROM auth_attempts WHERE ts < ?", (int(now) - WINDOW_KEEP,))
    except Exception:                      # pruning is housekeeping; never let it break a sign-in
        pass


def count(action, minutes, ip=None):
    row = q("SELECT COUNT(*) AS c FROM auth_attempts WHERE action=? AND ip=? AND ts >= ?",
            (action, ip or client_ip(), int(time.time()) - minutes * 60), one=True)
    return int(row["c"] if row else 0)


def record(action, ip=None):
    """One more failed attempt from this address."""
    _prune()
    ins("auth_attempts", dict(action=action, ip=ip or client_ip(), ts=int(time.time())))


def clear(action, ip=None):
    """They got it right, so the slate is clean for this address.

    Tolerant on purpose. Clearing the count is housekeeping, and housekeeping must never be able to
    turn a correct password into a 500. If the delete fails the worst case is that the address
    keeps its earlier failures and may be asked to wait - annoying, and far better than refusing
    someone who signed in correctly.
    """
    try:
        ex("DELETE FROM auth_attempts WHERE action=? AND ip=?", (action, ip or client_ip()))
    except Exception:
        pass


def blocked(action, limit, minutes, ip=None):
    return count(action, minutes, ip=ip) >= limit


def too_many_response(minutes, template=None, **ctx):
    """What the caller sees. 429 so it is honest to anything reading the status code."""
    msg = (f"Too many attempts from this connection. Wait {minutes} minutes and try again. "
           "If this was not you, nothing has been changed.")
    if template:
        flash(msg)
        return render_template(template, **ctx), 429
    flash(msg)
    return redirect(url_for("auth.login")), 429
