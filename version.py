"""Which build is this?

On 28 December a round of fixes was reported as missing. They were present in the delivered files
and had been for eight days; the running copy was simply older. Working that out took reading the
source of three files and unzipping the delivery to compare. Nothing in the application said what
it was, so there was no way to look.

`BUILD` is rewritten by `mkparts.sh` every time the delivery zips are built, so a package always
carries the moment it was made and cannot be confused with another. When the app is deployed from
git instead, Render puts the commit in the environment and that is appended. The value shows on
the Account page and in `/health`, so "is the new build live?" is a glance rather than an
investigation.
"""
import os

BUILD = "2026-12-31.1428"


def label():
    """What to show a person. The commit is added when the host provides one."""
    sha = (os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "")[:7]
    if BUILD == "dev" and not sha:
        return "dev (not packaged)"
    return f"{BUILD} · {sha}" if sha else BUILD
