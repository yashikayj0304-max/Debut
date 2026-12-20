"""A mood board as one picture.

A board exists to be shown to somebody who is not going to log in: the photographer before a shoot,
the printer, the client approving a look, the cousin who is doing the decor. Until now the only
ways out were a share link (fine, but it is a web page) and a workbook (fine, but it is a
spreadsheet). What people actually send each other is an image.

So this redraws the board server-side with Pillow, which is already a dependency and already draws
the fallback post image in postcard.py - whose font loading, colour parsing, ink-for-background and
text wrapping are reused here rather than written a second time. Server-side rather than in the
browser on purpose: it works the same from a phone, it does not depend on every stylesheet being
reachable from a canvas, and the file that comes out is big enough to print.

It is a faithful redraw, not a screenshot: the pieces are where you left them, at the sizes you
left them, in their own colours. Fonts and corner radii will not be pixel-identical to the screen.
"""
import io
import json
import re

from postcard import _font, _ink_for, _rgb, _wrap

SCALE = 2                 # drawn at twice board size, so the file is usable in print
MAX_SIDE = 4200           # and never so big that a 300-piece board eats the server's memory
PAD = 40                  # breathing room around the pieces, in board pixels
HEAD = 96                 # the strip at the top carrying the board's name


def _rounded(im, radius):
    """A rounded-corner mask applied to an RGBA tile."""
    from PIL import Image, ImageDraw
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius, fill=255)
    im.putalpha(mask)
    return im


def _cover(raw, w, h):
    """The picture filling its card the way object-fit: cover does on the page - centre-cropped,
    never squashed, because a stretched face is the one thing nobody forgives."""
    from PIL import Image
    im = Image.open(io.BytesIO(raw))
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    sw, sh = im.size
    if not sw or not sh or w <= 0 or h <= 0:
        return None
    k = max(w / sw, h / sh)
    nw, nh = max(1, int(sw * k + .5)), max(1, int(sh * k + .5))
    im = im.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return im.crop((left, top, left + w, top + h))


def _loads(s):
    try:
        v = json.loads(s or "")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def _text_block(d, text, font, box, fill, lead=1.35, limit=None):
    """Wrapped text inside a box, clipped at the bottom rather than spilling over the next card."""
    x, y, w, h = box
    lines = []
    for para in (text or "").split("\n"):
        lines.extend(_wrap(d, para, font, w) or [""])
    step = int(font.size * lead)
    room = max(1, int(h // step))
    if limit:
        room = min(room, limit)
    for i, ln in enumerate(lines[:room]):
        if i == room - 1 and len(lines) > room:
            while ln and d.textlength(ln + "…", font=font) > w:
                ln = ln[:-1]
            ln += "…"
        d.text((x, y + i * step), ln, font=font, fill=fill)
    return min(len(lines), room) * step


def _shape(d, kind, box, colour, label, ink):
    x, y, w, h = box
    if kind == "ellipse":
        d.ellipse((x, y, x + w, y + h), fill=colour)
    elif kind == "diamond":
        d.polygon([(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)], fill=colour)
    elif kind == "star":
        import math
        cx, cy, R, r = x + w / 2, y + h / 2, min(w, h) / 2, min(w, h) / 4.6
        pts = []
        for i in range(10):
            ang = math.pi / 2 * -1 + i * math.pi / 5
            rad = R if i % 2 == 0 else r
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=colour)
    elif kind == "line":
        d.line((x, y + h / 2, x + w, y + h / 2), fill=colour, width=max(2, int(h / 18)))
        return
    elif kind == "arrow":
        mid, th = y + h / 2, max(2, int(h / 18))
        d.line((x, mid, x + w - h * .32, mid), fill=colour, width=th)
        d.polygon([(x + w, mid), (x + w - h * .36, mid - h * .22), (x + w - h * .36, mid + h * .22)], fill=colour)
        return
    else:
        d.rounded_rectangle((x, y, x + w, y + h), radius=int(min(w, h) * .12), fill=colour)
    if label:
        f = _font(max(13, int(h * .16)), bold=True)
        tw = d.textlength(label, font=f)
        d.text((x + (w - tw) / 2, y + h / 2 - f.size * .7), label, font=f, fill=ink)


def render(board, items, read_bytes, brand=""):
    """board: a row with name/description. items: rows with kind/content/caption/x/y/w/h/z.
    read_bytes(content) -> the stored bytes of one picture, or None. Returns PNG bytes."""
    from PIL import Image, ImageDraw

    items = [dict(i) for i in items]
    right = max([i["x"] + i["w"] for i in items] or [900])
    bottom = max([i["y"] + i["h"] for i in items] or [500])
    left = min([i["x"] for i in items] or [0])
    top = min([i["y"] for i in items] or [0])
    bw, bh = right - left + PAD * 2, bottom - top + PAD * 2 + HEAD
    k = min(SCALE, MAX_SIDE / max(1, bw), MAX_SIDE / max(1, bh))
    W, H = max(1, int(bw * k)), max(1, int(bh * k))

    paper = (247, 245, 242)
    ink = (26, 22, 38)
    muted = (122, 116, 140)
    im = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(im)

    def P(v):                                   # board pixels -> picture pixels
        return v * k

    # ---- the strip at the top: what this board is
    name = (board.get("name") or "Mood board").strip()
    f_title = _font(max(13, int(34 * k)), bold=True)
    d.text((P(PAD), P(22)), name, font=f_title, fill=ink)
    desc = (board.get("description") or "").strip()
    if desc:
        f_desc = _font(max(10, int(16 * k)), bold=False)
        _text_block(d, desc, f_desc, (P(PAD), P(22) + f_title.size * 1.25, W - P(PAD * 2), f_desc.size * 2), muted, limit=1)
    if brand:
        f_b = _font(max(10, int(15 * k)), bold=False)
        tw = d.textlength(brand, font=f_b)
        d.text((W - P(PAD) - tw, P(30)), brand, font=f_b, fill=muted)
    d.line((P(PAD), P(HEAD - 14), W - P(PAD), P(HEAD - 14)), fill=(226, 222, 232), width=max(1, int(k)))

    def box(i):
        return (P(i["x"] - left + PAD), P(i["y"] - top + PAD + HEAD), P(i["w"]), P(i["h"]))

    for it in sorted(items, key=lambda r: (r.get("z") or 0, r.get("id") or 0)):
        x, y, w, h = box(it)
        kind, content, cap = it.get("kind"), it.get("content") or "", (it.get("caption") or "").strip()
        rad = int(min(w, h) * .09)
        if kind == "image":
            raw = read_bytes(content)
            tile = _cover(raw, int(w), int(h)) if raw else None
            if tile is not None:
                tile = _rounded(tile.convert("RGBA"), rad)     # its own alpha is the paste mask
                im.paste(tile, (int(x), int(y)), tile)
                if cap:
                    f = _font(max(11, int(13 * k)), bold=True)
                    bar = f.size * 2.1
                    strip = Image.new("RGBA", (int(w), int(bar)), (0, 0, 0, 150))
                    im.paste(strip, (int(x), int(y + h - bar)), strip)
                    _text_block(d, cap, f, (x + 10 * k, y + h - bar + f.size * .45, w - 20 * k, bar), (255, 255, 255), limit=1)
            else:
                # A ready-made board ships picture cards that are only a prompt until somebody puts
                # their own photo in, and those are drawn as the empty frames they are: a dashed
                # outline says "your photo goes here" where a flat grey block says nothing.
                d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=(240, 238, 244))
                dash, step = 9 * k, max(2, int(18 * k))
                for px in range(int(x), int(x + w), step):
                    d.line((px, y, min(px + dash, x + w), y), fill=(206, 200, 218), width=max(2, int(k * 1.5)))
                    d.line((px, y + h, min(px + dash, x + w), y + h), fill=(206, 200, 218), width=max(2, int(k * 1.5)))
                for py in range(int(y), int(y + h), step):
                    d.line((x, py, x, min(py + dash, y + h)), fill=(206, 200, 218), width=max(2, int(k * 1.5)))
                    d.line((x + w, py, x + w, min(py + dash, y + h)), fill=(206, 200, 218), width=max(2, int(k * 1.5)))
                f = _font(max(11, int(13 * k)), bold=False)
                _text_block(d, cap or "Your photo here", f, (x + 14 * k, y + 14 * k, w - 28 * k, h - 28 * k), muted)
        elif kind == "color":
            c = _rgb(content, (200, 200, 200))
            d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=c)
            fi = _ink_for(c)
            f = _font(max(12, int(15 * k)), bold=True)
            fs = _font(max(11, int(13 * k)), bold=False)
            # Stacked up from the bottom edge. Measured from the top, the two lines landed on each
            # other on any swatch short enough to matter.
            pad = 14 * k
            base = y + h - pad
            if cap:
                d.text((x + pad, base - fs.size * 1.2), cap, font=fs, fill=fi)
                base -= fs.size * 1.55
            d.text((x + pad, base - f.size * 1.2), content.upper(), font=f, fill=fi)
        elif kind in ("note", "link"):
            # A note's sticky colour is kept in its caption (see views.board_note_tint), so a note
            # with no colour chosen is a plain white card - which is what it looks like on screen.
            sticky = re.match(r"^#[0-9a-fA-F]{6}$", cap) if kind == "note" else None
            bgc = _rgb(cap, (255, 255, 255)) if sticky else (255, 255, 255)
            d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=bgc, outline=(228, 224, 234), width=max(1, int(k)))
            f = _font(max(11, int(14 * k)), bold=False)
            txt = content if kind == "note" else (cap or content)
            _text_block(d, txt, f, (x + 14 * k, y + 14 * k, w - 28 * k, h - 28 * k), _ink_for(bgc))
        elif kind == "heading":
            t = _loads(content).get("t") or cap
            f = _font(max(15, int(24 * k)), bold=True)
            _text_block(d, t, f, (x, y + h / 2 - f.size * .8, w, h), ink, limit=1)
        elif kind == "shape":
            v = _loads(content)
            c = _rgb(v.get("c") or "#7c5cd6")
            _shape(d, (v.get("s") or "rect"), (x, y, w, h), c, v.get("t") or "", _ink_for(c))
        elif kind == "table":
            rows = _loads(content).get("rows") or []
            d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=(255, 255, 255), outline=(228, 224, 234), width=max(1, int(k)))
            if rows:
                cols = max(1, max(len(r) for r in rows))
                cw = (w - 24 * k) / cols
                fh = _font(max(10, int(12.5 * k)), bold=True)
                fr = _font(max(10, int(12.5 * k)), bold=False)
                rh = fr.size * 2.0
                for ri, row in enumerate(rows):
                    ry = y + 12 * k + ri * rh
                    if ry + rh > y + h - 6 * k:
                        break
                    if ri == 0:
                        d.rectangle((x + 8 * k, ry - 3 * k, x + w - 8 * k, ry + rh - 3 * k), fill=(243, 241, 247))
                    for ci in range(cols):
                        cell = (row[ci] if ci < len(row) else "") or ""
                        fnt = fh if ri == 0 else fr
                        while cell and d.textlength(cell, font=fnt) > cw - 10 * k:
                            cell = cell[:-1]
                        d.text((x + 14 * k + ci * cw, ry), cell, font=fnt, fill=ink if ri == 0 else (62, 56, 78))
        elif kind == "todo":
            v = _loads(content).get("items") or []
            d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=(255, 255, 255), outline=(228, 224, 234), width=max(1, int(k)))
            f = _font(max(10, int(13 * k)), bold=False)
            bx, by = x + 14 * k, y + 14 * k
            for row in v:
                if by + f.size * 1.9 > y + h - 6 * k:
                    break
                s = f.size
                d.rounded_rectangle((bx, by + 1, bx + s, by + s + 1), radius=int(s * .25),
                                    fill=(108, 92, 214) if row.get("d") else (255, 255, 255),
                                    outline=(176, 168, 200), width=max(1, int(k)))
                if row.get("d"):
                    d.line((bx + s * .22, by + s * .55, bx + s * .44, by + s * .78), fill=(255, 255, 255), width=max(2, int(1.6 * k)))
                    d.line((bx + s * .44, by + s * .78, bx + s * .80, by + s * .26), fill=(255, 255, 255), width=max(2, int(1.6 * k)))
                t = row.get("t") or ""
                while t and d.textlength(t, font=f) > w - 28 * k - s - 8 * k:
                    t = t[:-1]
                d.text((bx + s + 8 * k, by), t, font=f, fill=(96, 92, 112) if row.get("d") else ink)
                by += f.size * 1.9
        else:
            d.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=(255, 255, 255), outline=(228, 224, 234), width=max(1, int(k)))

    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def filename(name):
    """A file name a person can find again, from a board name that may be anything at all."""
    s = re.sub(r"[^A-Za-z0-9]+", "-", (name or "mood-board")).strip("-").lower()
    return (s or "mood-board")[:60] + ".png"
