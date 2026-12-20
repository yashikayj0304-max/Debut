/* Mood board canvas: selecting, moving several pieces at once, snapping, undo.
 *
 * Loaded after the board page's own inline script. Almost all of that script is inside a function,
 * so the two things this file needs from it are handed over on purpose: window.mbDrawConns (the
 * arrows are redrawn from where the pieces now are, so they follow a drag) and window.mbStartEdit
 * (double-click to edit a piece's text). Everything else here is self-contained.
 *
 * The shape of it: one selection, one history, one floating bar. Every action is written as a pair
 * of "here is where the pieces were / here is where they are now", which is what lets undo, redo
 * and the batched save all be the same code path.
 */
(function () {
  if (typeof BOARD_ID === "undefined" || !window.CANW) return;
  var cv = document.getElementById("canvas"), wrap = document.getElementById("canvasWrap");
  if (!cv || !wrap) return;

  var SNAP = 6;          // how close an edge has to come, in canvas pixels, before it lines up
  var GRID = 10;         // the step a free drag has always moved in
  var GAP = 16;          // the gap to leave when pieces are spread out but have no room to spread
  var sel = new Set();   // ids, not elements: an element is replaced when a piece is restored
  var topz = parseInt(cv.dataset.topz || "1", 10);
  function drawConns() { if (window.mbDrawConns) window.mbDrawConns(); }

  function el(id) { return cv.querySelector('.citem[data-id="' + id + '"]'); }
  function all() { return [].slice.call(cv.querySelectorAll(".citem")); }
  function els() { var o = []; sel.forEach(function (id) { var e = el(id); if (e) o.push(e); }); return o; }
  function box(e) { return { x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight }; }
  function snapshot(list) {
    return list.map(function (e) {
      return { id: +e.dataset.id, x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight, z: +(e.style.zIndex || 1) };
    });
  }

  // ---------- talking to the server ----------
  function post(url, body) {
    return fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.CSRF || "" },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json().catch(function () { return {}; }); });
  }
  function savePlaces(rows) {
    if (!rows.length) return Promise.resolve({});
    if (rows.length === 1) {                       // the single-piece route already exists
      var r = rows[0];
      return post("/moodboards/item/" + r.id + "/place", r);
    }
    return post("/moodboards/" + BOARD_ID + "/place-many", { items: rows });
  }

  // ---------- history ----------
  // Each entry is a thing that can be put back and done again. Positions are the common case;
  // a delete and a duplicate carry the pieces themselves so they can be re-made.
  var past = [], future = [], MAXHIST = 60;
  function remember(entry) { past.push(entry); if (past.length > MAXHIST) past.shift(); future.length = 0; paintBar(); }

  function applyPlaces(rows) {
    rows.forEach(function (r) {
      var e = el(r.id); if (!e) return;
      e.style.left = r.x + "px"; e.style.top = r.y + "px";
      e.style.width = r.w + "px"; e.style.height = r.h + "px"; e.style.zIndex = r.z;
    });
    drawConns();
    return savePlaces(rows);
  }

  function undo() {
    var e = past.pop(); if (!e) return;
    future.push(e);
    if (e.kind === "place") { applyPlaces(e.before); select(e.before.map(function (r) { return r.id; })); }
    else if (e.kind === "add") { wipe(e.ids, true).then(function () { paintBar(); }); }
    // Pass the entry: the pieces come back with new row ids, and a redo of this has to delete
    // those, not the ids they had before they were deleted — which no longer exist.
    else if (e.kind === "remove") { restore(e.items, true, e); }
    paintBar();
  }
  function redo() {
    var e = future.pop(); if (!e) return;
    past.push(e);
    if (e.kind === "place") { applyPlaces(e.after); select(e.after.map(function (r) { return r.id; })); }
    else if (e.kind === "add") { restore(e.items, true, e); }
    else if (e.kind === "remove") { wipe(e.ids, true); }
    paintBar();
  }

  // ---------- making and unmaking pieces ----------
  function mount(html) {
    var d = document.createElement("div");
    d.innerHTML = html.trim();
    var node = d.firstElementChild;
    cv.appendChild(node);
    if (typeof wireItem === "function") wireItem(node);
    node.querySelectorAll(".citem-rich").forEach(function (r) { try { paintRich(r); } catch (err) {} });
    try { paintSwatches(); } catch (err) {}
    return node;
  }

  function wipe(ids, quiet) {
    return post("/moodboards/" + BOARD_ID + "/remove", { ids: ids }).then(function (j) {
      if (!j.ok) { if (j.error) toast(j.error); return j; }
      ids.forEach(function (id) { var e = el(id); if (e) e.remove(); sel.delete(id); });
      drawConns(); paintBar();
      if (!quiet) {
        var entry = { kind: "remove", ids: ids, items: j.removed };
        remember(entry);
        var pics = j.removed.filter(function (r) { return r.kind === "image"; }).map(function (r) { return r.content; });
        toast(j.removed.length + (j.removed.length === 1 ? " piece deleted" : " pieces deleted"), function () {
          // This Undo puts back these pieces, not "the last thing that happened". The message
          // stays up for seven seconds, and moving something else in that time would otherwise
          // make the button undo the move instead of the delete it is sitting under.
          var i = past.lastIndexOf(entry);
          if (i > -1) { past.splice(i, 1); future.push(entry); }
          restore(entry.items, true, entry);
        }, function () {
          // The undo offer is over, so the pictures behind those pieces can actually go.
          if (pics.length) post("/moodboards/" + BOARD_ID + "/forget", { paths: pics });
        });
      }
      return j;
    });
  }

  function restore(items, quiet, entry) {
    return post("/moodboards/" + BOARD_ID + "/restore", { items: items }).then(function (j) {
      if (!j.ok) { toast(j.error || "Could not put those back."); return j; }
      var ids = j.items.map(function (r) { mount(r.html); return r.id; });
      if (entry) entry.ids = ids;                 // a redo of this must delete the new rows, not the old ids
      select(ids);
      if (!quiet) remember({ kind: "add", ids: ids, items: items });
      return j;
    });
  }

  // ---------- selection ----------
  function paintSel() {
    all().forEach(function (e) { e.classList.toggle("picked", sel.has(+e.dataset.id)); });
    paintBar();
  }
  // dragging is cleared here as well as at the end of a drag: if a pointer is released outside
  // the window the up handler can be missed, and the bar would then stay hidden for good.
  function select(ids) { dragging = false; sel = new Set(ids.map(Number)); paintSel(); }
  function add(id) { sel.add(+id); paintSel(); }
  function drop(id) { sel.delete(+id); paintSel(); }
  function clear() { if (sel.size) { sel.clear(); paintSel(); } }

  // ---------- the bar that appears only when something is selected ----------
  var bar = document.createElement("div");
  bar.className = "mb-selbar";
  bar.setAttribute("role", "toolbar");
  bar.setAttribute("aria-label", "Selected pieces");
  // Drawn rather than typed. The arrow characters that were here first (⇤ ⇵ ⇥ ⇡ ⇔ ⇣) are a
  // different shape in every font, several of them point the wrong way for the job, and none of
  // them shows what lining things up actually does. These show it: the rail, and the pieces
  // against it.
  function g(d) {
    return '<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" ' +
           'stroke-width="1.6" stroke-linecap="round" aria-hidden="true">' + d + "</svg>";
  }
  var RAIL = 'stroke-dasharray="0" opacity=".55"';
  var ICON = {
    alignL: g('<path d="M3 3v14" ' + RAIL + '/><rect x="5" y="5" width="11" height="3.6" rx="1"/><rect x="5" y="11.4" width="7" height="3.6" rx="1"/>'),
    alignC: g('<path d="M10 3v14" ' + RAIL + '/><rect x="4.5" y="5" width="11" height="3.6" rx="1"/><rect x="6.5" y="11.4" width="7" height="3.6" rx="1"/>'),
    alignR: g('<path d="M17 3v14" ' + RAIL + '/><rect x="4" y="5" width="11" height="3.6" rx="1"/><rect x="8" y="11.4" width="7" height="3.6" rx="1"/>'),
    alignT: g('<path d="M3 3h14" ' + RAIL + '/><rect x="5" y="5" width="3.6" height="11" rx="1"/><rect x="11.4" y="5" width="3.6" height="7" rx="1"/>'),
    alignM: g('<path d="M3 10h14" ' + RAIL + '/><rect x="5" y="4.5" width="3.6" height="11" rx="1"/><rect x="11.4" y="6.5" width="3.6" height="7" rx="1"/>'),
    alignB: g('<path d="M3 17h14" ' + RAIL + '/><rect x="5" y="4" width="3.6" height="11" rx="1"/><rect x="11.4" y="8" width="3.6" height="7" rx="1"/>'),
    spreadH: g('<rect x="2.5" y="5" width="3.4" height="10" rx="1"/><rect x="8.3" y="5" width="3.4" height="10" rx="1"/><rect x="14.1" y="5" width="3.4" height="10" rx="1"/>'),
    spreadV: g('<rect x="5" y="2.5" width="10" height="3.4" rx="1"/><rect x="5" y="8.3" width="10" height="3.4" rx="1"/><rect x="5" y="14.1" width="10" height="3.4" rx="1"/>'),
    // A small square growing to match a bigger dashed one: the size being copied onto it.
    same: g('<rect x="2.5" y="2.5" width="15" height="15" rx="1.5" stroke-dasharray="2.4 2.2" opacity=".55"/><rect x="5.5" y="5.5" width="9" height="9" rx="1.2" fill="currentColor" fill-opacity=".22"/>'),
    // Front and back were two overlapping squares each way round, which at 18px are the same
    // picture. The arrow is what carries it.
    front: g('<path d="M10 2.5v6M7.4 5l2.6-2.5L12.6 5"/><rect x="4" y="10" width="12" height="7.5" rx="1.5" fill="currentColor" fill-opacity=".22"/>'),
    back: g('<path d="M10 17.5v-6M7.4 15l2.6 2.5L12.6 15"/><rect x="4" y="2.5" width="12" height="7.5" rx="1.5" fill="currentColor" fill-opacity=".22"/>'),
    tint: g('<circle cx="10" cy="10" r="7"/><path d="M10 3a7 7 0 0 1 0 14z" fill="currentColor" stroke="none"/>'),
    // A dropper over three dots: the colours being lifted off a picture.
    pick: g('<path d="M12.8 3.6a2 2 0 0 1 2.8 2.8l-6.1 6.1-3.3.5.5-3.3z"/><circle cx="5" cy="16.5" r="1.3" fill="currentColor" stroke="none"/><circle cx="9.2" cy="16.5" r="1.3" fill="currentColor" stroke="none"/><circle cx="13.4" cy="16.5" r="1.3" fill="currentColor" stroke="none"/>'),
    copy: g('<rect x="2.5" y="2.5" width="10" height="10" rx="1.5"/><path d="M6.5 15.5V16a1.5 1.5 0 0 0 1.5 1.5h7A1.5 1.5 0 0 0 16.5 16V9a1.5 1.5 0 0 0-1.5-1.5h-.5"/>'),
    del: g('<path d="M3.5 5.5h13M8 5.5V4a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.5M5.5 5.5l.8 10A1.5 1.5 0 0 0 7.8 17h4.4a1.5 1.5 0 0 0 1.5-1.5l.8-10"/>')
  };
  function btn(a, title, label, cls) {
    return '<button type="button" data-a="' + a + '"' + (cls ? ' class="' + cls + '"' : "") +
           ' title="' + title + '" aria-label="' + label + '">' + ICON[a] + "</button>";
  }
  bar.innerHTML =
    '<span class="sb-n" aria-live="polite"></span>' +
    '<div class="sb-grp">' + btn("alignL", "Line up their left edges", "Align left") +
      btn("alignC", "Line up their centres", "Align centre") +
      btn("alignR", "Line up their right edges", "Align right") +
      btn("alignT", "Line up their tops", "Align top") +
      btn("alignM", "Line up their middles", "Align middle") +
      btn("alignB", "Line up their bottoms", "Align bottom") + "</div>" +
    '<div class="sb-grp">' + btn("spreadH", "Equal gaps across", "Spread across") +
      btn("spreadV", "Equal gaps down", "Spread down") +
      btn("same", "Make them the same size", "Same size") + "</div>" +
    '<div class="sb-grp">' + btn("front", "Bring to the front", "Bring to front") +
      btn("back", "Send to the back", "Send to back") + "</div>" +
    '<div class="sb-grp sb-tint">' + btn("tint", "Sticky colour", "Sticky colour") + "</div>" +
    '<div class="sb-grp sb-pick">' + btn("pick", "Pull the colours out of this photo", "Colours from this photo") + "</div>" +
    '<div class="sb-grp">' + btn("copy", "Duplicate (Ctrl+D)", "Duplicate") +
      btn("del", "Delete (Del)", "Delete", "sb-del") + "</div>";
  document.body.appendChild(bar);

  // The same six as views.STICKY_TINTS, and no others: a sticky is drawn with dark ink, so a
  // dark colour here would swallow the writing on it. "" takes the colour off again.
  var tints = ["#ffd84d", "#ff9ec4", "#8ce99a", "#8fd2ff", "#d0bcff", "#ffb380", ""];
  var tintpop = document.createElement("div");
  tintpop.className = "mb-tintpop";
  tintpop.innerHTML = tints.map(function (c) {
    return '<button type="button" data-c="' + c + '" title="' + (c || "No colour") + '" aria-label="' + (c || "No colour") + '" style="' + (c ? "background:" + c : "") + '" class="' + (c ? "" : "tp-none") + '"></button>';
  }).join("");
  document.body.appendChild(tintpop);

  // While a drag is in flight the bar is hidden rather than chased around the screen. Keeping it
  // pinned to the selection meant reading a rectangle for every selected piece on every single
  // mouse move — fifty pieces, fifty reads, sixty times a second — and the bar sat under the
  // pointer anyway, over the thing being moved.
  var dragging = false;
  function paintBar() {
    var list = els();
    if (dragging || !list.length) { bar.classList.remove("on"); tintpop.classList.remove("on"); return; }
    bar.querySelector(".sb-n").textContent = list.length === 1 ? "1 selected" : list.length + " selected";
    // Lining things up needs at least two things; spreading them out needs at least three.
    bar.querySelectorAll('[data-a^="align"],[data-a="same"]').forEach(function (b) { b.disabled = list.length < 2; });
    bar.querySelectorAll('[data-a^="spread"]').forEach(function (b) { b.disabled = list.length < 3; });
    bar.querySelector(".sb-tint").style.display = list.every(function (e) { return e.dataset.kind === "note"; }) ? "" : "none";
    // One picture at a time: five swatches under each of six selected photos is a mess, not a palette.
    bar.querySelector(".sb-pick").style.display = (list.length === 1 && list[0].dataset.kind === "image") ? "" : "none";
    bar.classList.add("on");
    // Above the selection, or below it when the selection is near the top of the window.
    var r = list.reduce(function (a, e) {
      var b = e.getBoundingClientRect();
      return { l: Math.min(a.l, b.left), r: Math.max(a.r, b.right), t: Math.min(a.t, b.top), b: Math.max(a.b, b.bottom) };
    }, { l: 1e9, r: -1e9, t: 1e9, b: -1e9 });
    var bw = bar.offsetWidth || 420, x = (r.l + r.r) / 2 - bw / 2;
    bar.style.left = Math.max(8, Math.min(innerWidth - bw - 8, x)) + "px";
    // Clamped into the window at the end, not only when the selection is near the top. Scroll far
    // enough past a selected piece and the arithmetic put the bar below the fold, so the buttons
    // for the thing you still had selected were nowhere on screen.
    var bh = bar.offsetHeight || 42;
    var ty = r.t > 120 ? r.t - bh - 10 : r.b + 10;
    bar.style.top = Math.max(8, Math.min(innerHeight - bh - 8, ty)) + "px";
    if (tintpop.classList.contains("on")) {
      tintpop.style.left = bar.style.left; tintpop.style.top = (parseFloat(bar.style.top) + bar.offsetHeight + 6) + "px";
    }
  }
  addEventListener("scroll", paintBar, true);
  addEventListener("resize", paintBar);

  // ---------- the actions on that bar ----------
  function commit(list, before) {
    var after = snapshot(list);
    var moved = after.some(function (r, i) { var b = before[i]; return r.x !== b.x || r.y !== b.y || r.w !== b.w || r.h !== b.h || r.z !== b.z; });
    if (!moved) return;
    remember({ kind: "place", before: before, after: after });
    savePlaces(after);
    drawConns();
  }

  var ACT = {
    alignL: function (l) { var m = Math.min.apply(null, l.map(function (e) { return e.offsetLeft; })); l.forEach(function (e) { e.style.left = m + "px"; }); },
    alignR: function (l) { var m = Math.max.apply(null, l.map(function (e) { return e.offsetLeft + e.offsetWidth; })); l.forEach(function (e) { e.style.left = (m - e.offsetWidth) + "px"; }); },
    alignC: function (l) { var m = l.reduce(function (a, e) { return a + e.offsetLeft + e.offsetWidth / 2; }, 0) / l.length; l.forEach(function (e) { e.style.left = Math.round(m - e.offsetWidth / 2) + "px"; }); },
    alignT: function (l) { var m = Math.min.apply(null, l.map(function (e) { return e.offsetTop; })); l.forEach(function (e) { e.style.top = m + "px"; }); },
    alignB: function (l) { var m = Math.max.apply(null, l.map(function (e) { return e.offsetTop + e.offsetHeight; })); l.forEach(function (e) { e.style.top = (m - e.offsetHeight) + "px"; }); },
    alignM: function (l) { var m = l.reduce(function (a, e) { return a + e.offsetTop + e.offsetHeight / 2; }, 0) / l.length; l.forEach(function (e) { e.style.top = Math.round(m - e.offsetHeight / 2) + "px"; }); },
    // Equal gaps, not equal centres: the pieces are different widths, and even spacing is what the
    // eye reads as tidy.
    //
    // The gap is never allowed below GAP. Spread three pieces that are sitting on top of each other
    // — which is exactly what you have a moment after lining them all up on the left — and the
    // arithmetic gives a negative gap, so each piece is laid further back than the one before and
    // the three end up in a worse heap than they started in. Below that floor they are laid out
    // rightwards (or downwards) from the first one instead.
    spreadH: function (l) {
      l.sort(function (a, b) { return a.offsetLeft - b.offsetLeft; });
      var last = l[l.length - 1];
      var span = (last.offsetLeft + last.offsetWidth) - l[0].offsetLeft;
      var used = l.reduce(function (a, e) { return a + e.offsetWidth; }, 0);
      var gap = Math.max(GAP, (span - used) / (l.length - 1)), x = l[0].offsetLeft;
      l.forEach(function (e) { e.style.left = Math.round(x) + "px"; x += e.offsetWidth + gap; });
    },
    spreadV: function (l) {
      l.sort(function (a, b) { return a.offsetTop - b.offsetTop; });
      var last = l[l.length - 1];
      var span = (last.offsetTop + last.offsetHeight) - l[0].offsetTop;
      var used = l.reduce(function (a, e) { return a + e.offsetHeight; }, 0);
      var gap = Math.max(GAP, (span - used) / (l.length - 1)), y = l[0].offsetTop;
      l.forEach(function (e) { e.style.top = Math.round(y) + "px"; y += e.offsetHeight + gap; });
    },
    same: function (l) {
      var w = l[0].offsetWidth, h = l[0].offsetHeight;
      l.forEach(function (e) { e.style.width = w + "px"; e.style.height = h + "px"; });
    },
    front: function (l) { l.forEach(function (e) { topz += 1; e.style.zIndex = topz; }); },
    back: function (l) {
      var low = Math.min.apply(null, all().map(function (e) { return +(e.style.zIndex || 1); }));
      l.forEach(function (e, i) { e.style.zIndex = Math.max(0, low - l.length + i); });
    }
  };

  bar.addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-a]"); if (!b || b.disabled) return;
    var a = b.dataset.a, list = els(); if (!list.length) return;
    if (a === "del") { wipe(list.map(function (e) { return +e.dataset.id; })); return; }
    if (a === "copy") { duplicate(list.map(function (e) { return +e.dataset.id; })); return; }
    if (a === "tint") {
      tintpop.classList.toggle("on"); paintBar();
      return;
    }
    if (a === "pick") { colours(list[0]); return; }
    var before = snapshot(list);
    ACT[a](list.slice());
    commit(list, before);
    paintBar();
  });

  tintpop.addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-c]"); if (!b) return;
    var c = b.dataset.c;
    els().forEach(function (e) {
      if (e.dataset.kind !== "note") return;
      post("/moodboards/item/" + e.dataset.id + "/tint", { colour: c });
      var n = e.querySelector(".citem-note"); if (!n) return;
      n.classList.toggle("sticky", !!c);
      if (c) n.style.setProperty("--sticky", c); else n.style.removeProperty("--sticky");
    });
    tintpop.classList.remove("on");
  });

  // A piece written out as the few fields it takes to re-make it: what a restore endpoint wants.
  function asSeed(id) {
    var e = el(id); if (!e) return null;
    var b = e.querySelector(".citem-body");
    return { kind: e.dataset.kind, content: b.dataset.content || "", caption: b.dataset.caption || "",
             x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight, z: +(e.style.zIndex || 1) };
  }

  // Reading a picture takes a moment on a slow phone, and a button that does nothing for a second
  // reads as broken, so it goes busy and the swatches arrive selected — ready to be dragged
  // somewhere else, or undone in one keystroke if they are not the colours you wanted.
  var picking = false;
  function colours(item) {
    if (picking) return;
    picking = true;
    var b = bar.querySelector('[data-a="pick"]');
    if (b) { b.disabled = true; b.classList.add("busy"); }
    post("/moodboards/item/" + item.dataset.id + "/colours", {}).then(function (j) {
      if (!j || !j.ok) { toast((j && j.error) || "Those colours could not be read."); return; }
      var made = j.items.map(function (r) { mount(r.html); return r.id; });
      select(made);
      remember({ kind: "add", ids: made, items: made.map(asSeed).filter(Boolean) });
      toast(made.length + " colours from that photo. Tap one to copy its code.");
    }).catch(function () {
      toast("Those colours could not be read.");
    }).then(function () {
      picking = false;
      if (b) { b.disabled = false; b.classList.remove("busy"); }
    });
  }

  function duplicate(ids) {
    post("/moodboards/" + BOARD_ID + "/clone", { ids: ids }).then(function (j) {
      if (!j.ok) { toast(j.error || "Could not copy those."); return; }
      var made = j.items.map(function (r) { mount(r.html); return r.id; });
      select(made);
      // What a redo of this undo needs: enough to make the same pieces again.
      remember({ kind: "add", ids: made, items: made.map(asSeed).filter(Boolean) });
      if (j.full) toast("The board is full at 300 pieces, so not all of them were copied.");
    });
  }

  // ---------- a small message with an Undo on it ----------
  var tnode = null, ttimer = null, tdone = null;
  function toast(text, onundo, onexpire) {
    if (ttimer) { clearTimeout(ttimer); if (tdone) tdone(); }
    if (!tnode) { tnode = document.createElement("div"); tnode.className = "mb-toast"; tnode.setAttribute("role", "status"); document.body.appendChild(tnode); }
    tnode.innerHTML = '<span></span>' + (onundo ? ' <button type="button">Undo</button>' : "");
    tnode.querySelector("span").textContent = text;
    if (onundo) tnode.querySelector("button").onclick = function () { hide(); onundo(); };
    tnode.classList.add("on");
    tdone = onexpire || null;
    ttimer = setTimeout(function () { hide(); if (tdone) { tdone(); tdone = null; } }, 7000);
    // hide() deliberately leaves tdone alone. Pressing Undo hides the message, and the expiry
    // callback — the one that deletes the pictures behind the pieces — must then never run: the
    // pieces are back on the board and still pointing at those files.
    function hide() { tnode.classList.remove("on"); clearTimeout(ttimer); ttimer = null; }
  }
  window.mbToast = toast;

  // ---------- picking pieces up ----------
  // The page's own handler still drags one piece. This one runs first, in the capture phase, and
  // takes over whenever the piece is part of a selection of more than one — so a single piece
  // behaves exactly as it always has, and a group moves together.
  var guideH = document.createElement("div"), guideV = document.createElement("div");
  guideH.className = guideV.className = "mb-guide";
  guideH.classList.add("h"); guideV.classList.add("v");
  cv.appendChild(guideH); cv.appendChild(guideV);
  function showGuide(g, pos, on) { g.classList.toggle("on", !!on); if (on) g.style[g === guideH ? "top" : "left"] = pos + "px"; }

  function edgesOf(list) {
    var skip = new Set(list);
    var xs = [0], ys = [0];
    all().forEach(function (e) {
      if (skip.has(e)) return;
      var b = box(e);
      xs.push(b.x, b.x + b.w / 2, b.x + b.w);
      ys.push(b.y, b.y + b.h / 2, b.y + b.h);
    });
    return { xs: xs, ys: ys };
  }

  function startDrag(e) {
    var list = els(), before = snapshot(list), lifted = false;
    dragging = true; paintBar();
    var sx = e.clientX, sy = e.clientY;
    var starts = list.map(box), ed = edgesOf(list);
    var bb = starts.reduce(function (a, b) {
      return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), r: Math.max(a.r, b.x + b.w), bt: Math.max(a.bt, b.y + b.h) };
    }, { x: 1e9, y: 1e9, r: -1e9, bt: -1e9 });

    function move(ev) {
      var dx = (ev.clientX - sx) / zoom, dy = (ev.clientY - sy) / zoom;
      dx = Math.round(dx / GRID) * GRID; dy = Math.round(dy / GRID) * GRID;
      // Try the group's left, centre and right against every edge on the board, and take the
      // closest one inside the snapping distance. Same for the vertical.
      var w = bb.r - bb.x, h = bb.bt - bb.y;
      var best = null;
      [bb.x + dx, bb.x + dx + w / 2, bb.x + dx + w].forEach(function (v) {
        ed.xs.forEach(function (t) {
          var d = Math.abs(v - t);
          if (d <= SNAP && (!best || d < best.d)) best = { d: d, shift: t - v, line: t };
        });
      });
      if (best) { dx += best.shift; showGuide(guideV, best.line, true); } else showGuide(guideV, 0, false);
      var bestY = null;
      [bb.y + dy, bb.y + dy + h / 2, bb.y + dy + h].forEach(function (v) {
        ed.ys.forEach(function (t) {
          var d = Math.abs(v - t);
          if (d <= SNAP && (!bestY || d < bestY.d)) bestY = { d: d, shift: t - v, line: t };
        });
      });
      if (bestY) { dy += bestY.shift; showGuide(guideH, bestY.line, true); } else showGuide(guideH, 0, false);

      if (bb.x + dx < 0) dx = -bb.x;
      if (bb.y + dy < 0) dy = -bb.y;
      // Bring the pieces forward once the drag is really a drag, so a click that only selects
      // something does not quietly change what is in front of what — and so the history has
      // nothing to record for it.
      if (!lifted && (dx || dy)) { lifted = true; list.forEach(function (it) { topz += 1; it.style.zIndex = topz; }); }
      list.forEach(function (it, i) {
        it.style.left = (starts[i].x + dx) + "px";
        it.style.top = (starts[i].y + dy) + "px";
      });
      drawConns();
    }
    function up() {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      showGuide(guideV, 0, false); showGuide(guideH, 0, false);
      dragging = false;
      commit(list, before);
      paintBar();
    }
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  }

  function startResize(item, e) {
    var before = snapshot([item]);
    var sx = e.clientX, sy = e.clientY, ow = item.offsetWidth, oh = item.offsetHeight;
    dragging = true; paintBar();
    function move(ev) {
      var nw = Math.max(80, Math.round((ow + (ev.clientX - sx) / zoom) / GRID) * GRID);
      var nh = Math.max(60, Math.round((oh + (ev.clientY - sy) / zoom) / GRID) * GRID);
      item.style.width = nw + "px"; item.style.height = nh + "px";
      drawConns();
    }
    function up() {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      dragging = false;
      commit([item], before);
      paintBar();
    }
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  }

  // Every piece gets its handles here — the ones drawn with the page and the ones that appear
  // later, from a duplicate, a paste or an undo. One wiring function, called in both places.
  function wireItem(item) {
    var body = item.querySelector(".citem-body"), handle = item.querySelector(".citem-resize");
    body.addEventListener("pointerdown", function (e) {
      // Anything you are meant to click or type into keeps its own click. preventDefault() on the
      // way to a drag is what stops a cell taking focus, and keystrokes meant for it then reach the
      // page's own shortcuts instead — typing a word in a table opened a new post.
      if (e.target.closest("a,button,input,textarea,select,[contenteditable],label")) return;
      if (cv.classList.contains("connecting")) return;   // joining two pieces with an arrow
      e.preventDefault();
      var id = +item.dataset.id;
      if (e.shiftKey || e.metaKey || e.ctrlKey) {      // add to, or take out of, the selection
        if (sel.has(id)) drop(id); else add(id);
        return;
      }
      if (!sel.has(id)) select([id]);
      startDrag(e);
    });
    if (handle) handle.addEventListener("pointerdown", function (e) {
      e.preventDefault(); e.stopPropagation();
      select([+item.dataset.id]);
      startResize(item, e);
    });
    body.addEventListener("dblclick", function (e) {
      if (e.target.closest(".citem-replace")) return;
      e.preventDefault(); e.stopPropagation();
      if (window.mbStartEdit) window.mbStartEdit(item, body);
    });
  }
  window.wireItem = wireItem;
  all().forEach(wireItem);

  // ---------- dragging across empty canvas selects what it touches ----------
  var rub = document.createElement("div"); rub.className = "mb-rubber"; cv.appendChild(rub);
  cv.addEventListener("pointerdown", function (e) {
    if (e.target !== cv || e.button !== 0) return;
    if (cv.classList.contains("connecting")) return;   // picking two pieces to join with an arrow
    var r = cv.getBoundingClientRect();
    var sx = (e.clientX - r.left) / zoom, sy = (e.clientY - r.top) / zoom, moved = false;
    var keep = (e.shiftKey || e.metaKey || e.ctrlKey) ? new Set(sel) : new Set();
    dragging = true;      // rings follow the lasso live; the bar waits until it is let go
    function move(ev) {
      var x = (ev.clientX - r.left) / zoom, y = (ev.clientY - r.top) / zoom;
      if (!moved && Math.abs(x - sx) + Math.abs(y - sy) < 4) return;
      moved = true; rub.classList.add("on");
      var l = Math.min(sx, x), t = Math.min(sy, y), w = Math.abs(x - sx), h = Math.abs(y - sy);
      rub.style.left = l + "px"; rub.style.top = t + "px"; rub.style.width = w + "px"; rub.style.height = h + "px";
      var hit = new Set(keep);
      all().forEach(function (it) {
        var b = box(it);
        if (b.x < l + w && b.x + b.w > l && b.y < t + h && b.y + b.h > t) hit.add(+it.dataset.id);
      });
      sel = hit; paintSel();
    }
    function up() {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", up);
      rub.classList.remove("on");
      dragging = false;
      if (!moved) clear(); else paintBar();
    }
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", up);
  });

  // ---------- keyboard ----------
  function typing(t) {
    return t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
  }
  document.addEventListener("keydown", function (e) {
    if (typing(e.target) || document.querySelector("dialog[open]")) return;
    var meta = e.metaKey || e.ctrlKey;
    if (meta && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
    if (meta && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
    if (meta && e.key.toLowerCase() === "a") { e.preventDefault(); select(all().map(function (x) { return +x.dataset.id; })); return; }
    if (meta && e.key.toLowerCase() === "d") {
      if (!sel.size) return;
      e.preventDefault(); duplicate([].concat.apply([], [Array.from(sel)]));
      return;
    }
    if (!sel.size) return;
    if (e.key === "Escape") { clear(); return; }
    if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); wipe(Array.from(sel)); return; }
    var dx = (e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0);
    var dy = (e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0);
    if (!dx && !dy) return;
    e.preventDefault();
    var step = e.shiftKey ? 1 : GRID;        // Shift for one pixel at a time, when it has to be exact
    var list = els(), before = snapshot(list);
    list.forEach(function (it) {
      it.style.left = Math.max(0, it.offsetLeft + dx * step) + "px";
      it.style.top = Math.max(0, it.offsetTop + dy * step) + "px";
    });
    drawConns(); paintBar();
    nudgeSave(list, before);
  });

  // Holding an arrow key down fires every few milliseconds. One history entry and one save for the
  // whole press, written when the keys stop, rather than forty of each.
  var nudgeT = null, nudgeFrom = null;
  function nudgeSave(list, before) {
    if (!nudgeFrom) nudgeFrom = before;
    clearTimeout(nudgeT);
    nudgeT = setTimeout(function () { commit(list, nudgeFrom); nudgeFrom = null; }, 400);
  }

  // ---------- paste a picture straight onto the board ----------
  var lastPt = { x: 60, y: 60 };
  cv.addEventListener("pointermove", function (e) {
    var r = cv.getBoundingClientRect();
    lastPt = { x: Math.max(0, Math.round((e.clientX - r.left) / zoom)), y: Math.max(0, Math.round((e.clientY - r.top) / zoom)) };
  });
  document.addEventListener("paste", function (e) {
    if (typing(e.target) || !e.clipboardData) return;
    var f = [].slice.call(e.clipboardData.files).filter(function (x) { return /^image\//.test(x.type); })[0];
    if (!f) return;
    e.preventDefault();
    var fd = new FormData();
    fd.append("file", f); fd.append("x", lastPt.x); fd.append("y", lastPt.y); fd.append("csrf_token", window.CSRF || "");
    toast("Adding the picture…");
    fetch("/moodboards/" + BOARD_ID + "/paste-image", {
      method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": window.CSRF || "" }, body: fd
    }).then(function (r) { return r.json(); }).then(function (j) {
      if (!j.ok) { toast(j.error || "That picture could not be added."); return; }
      var ids = j.items.map(function (r) { mount(r.html); return r.id; });
      select(ids);
      toast("Picture added.");
    }).catch(function () { toast("That picture could not be added."); });
  });

  // Clicking outside the canvas puts the selection down, so the bar never hangs about over a form.
  document.addEventListener("pointerdown", function (e) {
    if (e.target.closest(".mcanvas,.mb-selbar,.mb-tintpop,.mb-toast")) return;
    tintpop.classList.remove("on");
    clear();
  });

  window.mbSelect = select;
  window.mbUndo = undo;
})();
