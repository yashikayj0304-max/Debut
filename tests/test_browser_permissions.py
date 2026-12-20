"""The app must not forbid the things its own pages ask for.

`Permissions-Policy` is a security header worth having, and the safe instinct when writing one is to
deny everything. That instinct shipped `microphone=()` while team chat was recording voice notes
with `getUserMedia({audio:true})`: the button was visible, the recording never started, and the
catch block told the person "Microphone is blocked in this browser" - blaming their browser for a
header this app sent about itself. No test noticed, because nothing on the server fails; the feature
just quietly does not work in every browser at once.

So the check is not "is the header strict" but "does the header allow what the code asks for".
"""
import os
import re

import pytest

from conftest import signup

# What the browser API is called in page code -> the Permissions-Policy feature it needs.
NEEDS = {
    r"getUserMedia\(\s*\{[^}]*audio\s*:\s*true": "microphone",
    r"getUserMedia\(\s*\{[^}]*video\s*:\s*true": "camera",
    r"navigator\.geolocation": "geolocation",
}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _page_code():
    out = {}
    for sub in ("templates/part1", "templates/part2", "static"):
        d = os.path.join(ROOT, sub)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith((".html", ".js")):
                out[f"{sub}/{f}"] = open(os.path.join(d, f), encoding="utf-8", errors="ignore").read()
    return out


def _policy(app):
    o = signup(app, "perm@x.com")
    r = o.get("/app")
    return r.headers.get("Permissions-Policy", "")


def _allowed(policy, feature):
    """Is this feature permitted for the app's own pages?"""
    m = re.search(rf"{feature}=\(([^)]*)\)", policy)
    if not m:
        return True                       # not mentioned at all: the browser default allows self
    inside = m.group(1).strip()
    return inside != ""                   # "feature=()" denies everyone, including this origin


def test_the_policy_allows_every_browser_feature_the_pages_use(app):
    policy = _policy(app)
    assert policy, "no Permissions-Policy header at all"
    wanted = {}
    for pattern, feature in NEEDS.items():
        for path, code in _page_code().items():
            if re.search(pattern, code):
                wanted.setdefault(feature, []).append(path)
    assert wanted, "no page asks for a gated browser feature - this test has stopped testing anything"
    denied = [f"{f} (used in {', '.join(w)})" for f, w in wanted.items() if not _allowed(policy, f)]
    assert not denied, f"the app forbids what its own pages ask for: {denied}; header is {policy!r}"


def test_the_policy_still_denies_what_nothing_asks_for(app):
    """The counterpart: opening the microphone must not turn into opening everything."""
    policy = _policy(app)
    code = "\n".join(_page_code().values())
    for feature, pattern in (("camera", r"getUserMedia\(\s*\{[^}]*video\s*:\s*true"),
                             ("geolocation", r"navigator\.geolocation")):
        if not re.search(pattern, code):
            assert not _allowed(policy, feature), \
                f"{feature} is permitted but nothing in the app uses it; header is {policy!r}"


def test_the_microphone_is_allowed_for_this_origin_only(app):
    """Same-origin, not '*': a third party in a frame has no business with the microphone."""
    policy = _policy(app)
    m = re.search(r"microphone=\(([^)]*)\)", policy)
    assert m, f"microphone is not named in the policy: {policy!r}"
    inside = m.group(1).strip()
    assert inside, "microphone=() blocks the voice notes in team chat"
    assert "*" not in inside, f"microphone is open to any origin: {policy!r}"
    assert "self" in inside, f"microphone should be allowed for self, got {inside!r}"


def test_the_voice_note_button_is_still_wired_up(app):
    """If the recorder is ever removed, the header should be tightened again rather than left open."""
    code = _page_code()
    hits = [p for p, c in code.items() if re.search(r"getUserMedia\(\s*\{[^}]*audio\s*:\s*true", c)]
    assert hits, "nothing records audio any more: close microphone in the Permissions-Policy header"
