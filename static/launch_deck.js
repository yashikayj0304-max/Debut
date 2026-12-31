/* Complete Launch Deck: builds a dated run of designed posts, carousels, reels and stories with captions, then saves it all to the calendar. */
(function () {
  var C = window.STUDIO, $ = function (id) { return document.getElementById(id); }, TP = window.TPL, SD = window.StudioDeck, DECK = [], FREE_SHOWN = 3;
  var PLAN = [  // [day offset from launch, phase, structure, label]
    [-7, "Tease", "teaser", "Something is coming"], [-6, "Tease", "vote-story", "You decide"], [-5, "Build-up", "pro-tips", "Before you buy"],
    [-3, "Build-up", "countdown", "3 days to go"], [-3, "Build-up", "bts", "Behind the scenes"], [-2, "Build-up", "countdown-reel", "Countdown"],
    [-1, "Build-up", "event-story", "Tomorrow"], [0, "Launch day", "stop-scroll", "It is live"], [0, "Launch day", "launch-ribbon", "Meet it"],
    [0, "Launch day", "coupon-story", "Launch gift"], [1, "Keep going", "review-card", "First reviews"], [2, "Keep going", "three-reasons", "3 reasons"],
    [3, "Keep going", "proof-reel", "Why people trust us"], [5, "Keep going", "price-drop", "Launch price"], [7, "Keep going", "thank-you", "Thank you"]];
  // Hashtags that match the phase. Every piece used to carry "#comingsoon", including the
  // launch-day post and the thank-you a week later, which reads as nobody having looked.
  var PHASE_TAGS = {
    "Tease": "#comingsoon #sneakpeek",
    "Build-up": "#comingsoon #countdown",
    "Launch day": "#newlaunch #outnow #justlaunched",
    "Keep going": "#newlaunch #nowavailable"
  };
  // Words a customer would actually type into the search box, picked from what the person wrote
  // about what they are launching. "#fmcg" is a category a marketer uses and a shopper never does.
  var AUDIENCE = [
    [/\bwedding|shaadi|marriage|bridal\b/i, "#weddinggifts #shaadiseason #indianwedding"],
    [/\bgift|hamper|return gift\b/i, "#giftideasindia #giftingideas"],
    [/\bchai|tea|coffee|kulhad\b/i, "#chailovers #teatime"],
    [/\bdiwali|rakhi|holi|festive|festival\b/i, "#festivegifting #festiveseason"],
    [/\bskin|serum|cream|beauty|hair\b/i, "#skincareindia #beautyroutine"],
    [/\bsnack|food|bakery|cake|sweet|mithai\b/i, "#foodiesofindia #homemade"],
    [/\bclothes|kurta|saree|dress|wear|fashion\b/i, "#indianwear #ootdindia"],
    [/\bhandmade|artisan|clay|pottery|craft\b/i, "#handmadeinindia #supportlocal"],
    [/\bfitness|gym|yoga|workout\b/i, "#fitnessindia #healthylifestyle"],
    [/\bbaby|kids|child|toy\b/i, "#kidsofinstagram #parentingindia"]
  ];
  function audienceTags(text) {
    var out = [];
    AUDIENCE.forEach(function (a) { if (a[0].test(text)) out = out.concat(a[1].split(" ")); });
    return out.slice(0, 4);
  }
  // The Create studio warns above 5 hashtags on Instagram and 3 on LinkedIn, and the deck was
  // handing out 6 and 7 — the app going over its own advice. Same limits here, and the set is
  // rotated piece by piece so a week of posts does not carry one identical block of tags.
  var TAG_LIMIT = { LinkedIn: 3, Instagram: 5, "X / Twitter": 3, "X": 3 };
  function limitFor(chan) { return TAG_LIMIT[chan] || 5; }
  function tagsFor(phase, text, base, n, chan) {
    n = n || 0;
    var lim = limitFor(chan), seen = {}, pool = [], ph = (PHASE_TAGS[phase] || "").split(" ").filter(Boolean);
    function add(list, into) {
      list.forEach(function (t) {
        t = (t || "").trim();
        if (t && t.charAt(0) === "#" && !seen[t.toLowerCase()]) { seen[t.toLowerCase()] = 1; into.push(t); }
      });
    }
    var out = [];
    add(ph.length ? [ph[n % ph.length]] : [], out);       // one phase tag, a different one each time
    add(audienceTags(text).concat(base || []), pool);
    for (var i = 0; i < pool.length && out.length < lim; i++) out.push(pool[(n * 2 + i) % pool.length]);
    return out.slice(0, lim);
  }
  var ICON = { post: "🖼️", carousel: "🎠", reel: "🎬", story: "📱" }, DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function addDays(iso, d) { var t = new Date(iso + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() + d); return t.toISOString().slice(0, 10); }
  function nice(iso) { var t = new Date(iso + "T00:00:00Z"); return DOW[t.getUTCDay()] + " " + t.getUTCDate() + " " + MON[t.getUTCMonth()]; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  var EMOJI = [[/\bwedding|shaadi|bridal\b/i, "💍"], [/\bgift|hamper\b/i, "🎁"], [/\bchai|tea\b/i, "🍵"],
    [/\bcoffee\b/i, "☕"], [/\bcake|bakery|sweet|mithai|dessert\b/i, "🧁"], [/\bfood|snack|meal\b/i, "🍽️"],
    [/\bskin|serum|beauty|cream\b/i, "✨"], [/\bclothes|kurta|saree|wear|fashion\b/i, "🧵"],
    [/\bclay|pottery|handmade|craft\b/i, "🪔"], [/\bfitness|gym|yoga\b/i, "💪"], [/\bbaby|kids|toy\b/i, "🧸"],
    [/\bbook|course|class\b/i, "📚"], [/\bapp|software|tool|platform\b/i, "🚀"]];
  function emojiFor(text) {
    for (var i = 0; i < EMOJI.length; i++) if (EMOJI[i][0].test(text)) return EMOJI[i][1];
    return "✨";
  }
  // ---- the days the deck used to walk straight over -------------------------------------------
  // A launch set for 30 December put "Before you buy" on Christmas Day and "3 reasons" on New Year's
  // Day, because the plan is fifteen fixed offsets from the launch and nothing ever looked at what
  // those dates were. C.fest is the workspace's own festival calendar for the window a launch can be
  // placed in. A piece that lands on one of these days keeps its slot and is written for the day.
  var FEST = {};
  (C.fest || []).forEach(function (f) { FEST[f.d] = (FEST[f.d] ? FEST[f.d] + " & " : "") + shortFest(f.n); });
  // "Diwali (Deepavali)" and "Id-ul-Fitr (Ramzan Eid) (confirm nearer the time - depends on the moon)"
  // are how the calendar stores them. Neither belongs in a caption.
  function shortFest(n) { return String(n || "").split("(")[0].split(" / ")[0].trim(); }
  // Days where "Happy ___" would be the wrong note to strike.
  var SOLEMN = /good friday|muharram|shivaratri|jayanti|purnima|chhath|ashtami/i;
  // "Happy Christmas" is not what anyone in India writes on a card, and "Happy New Year's Day" is
  // not a thing at all. The greeting is the one piece of this a reader judges instantly.
  var GREETING = { "Christmas": "Merry Christmas", "New Year's Day": "Happy New Year" };
  function festLine(name, brand) {
    if (SOLEMN.test(name)) return name + " today.";
    return (GREETING[name] || "Happy " + name) + " from all of us at " + brand + "! \uD83C\uDF89";
  }
  var FEST_TAGS = {
    "Diwali": "#diwali #diwaligifts #festiveseason", "Dhanteras": "#dhanteras #shubhmuhurat",
    "Christmas": "#christmas #christmasgifts", "New Year's Day": "#newyear #newbeginnings",
    "Holi": "#holi #holihai", "Raksha Bandhan": "#rakhi #rakshabandhan",
    "Makar Sankranti": "#makarsankranti #pongal", "Lohri": "#lohri",
    "Valentine's Day": "#valentinesday #giftsforher", "Karwa Chauth": "#karwachauth",
    "Dussehra": "#dussehra", "Ganesh Chaturthi": "#ganeshchaturthi", "Navratri begins": "#navratri",
    "Independence Day": "#independenceday", "Republic Day": "#republicday", "Baisakhi": "#baisakhi"
  };
  function festTags(name) {
    var keys = Object.keys(FEST_TAGS);
    for (var i = 0; i < keys.length; i++) if (name.indexOf(keys[i]) > -1) return FEST_TAGS[keys[i]].split(" ");
    return ["#" + name.toLowerCase().replace(/[^a-z0-9]+/g, "")];
  }

  // What each phase is actually asking for. The deck used to close all fifteen pieces on the same
  // line - whatever ctaFor worked out from the brand's ordering steps - so a teaser a week before
  // launch ended "Tell us how many", for a thing that did not exist yet. Only the last two phases
  // ask for the order; the first two ask for the thing a person can give you before launch, which
  // is their attention. An empty string means "use the brand's own call to action".
  var PHASE_CTA = {
    "Tease": ["Turn on notifications so you do not miss it", "Tell us what you want to see", "Follow along"],
    "Build-up": ["Set a reminder", "Save this for launch day", "Ask us anything before it opens"],
    "Launch day": ["", "", ""],
    "Keep going": ["", "Tell us what you think", ""]
  };
  function askFor(phase, i) { var a = PHASE_CTA[phase]; return a ? a[i % a.length] : ""; }

  function tomorrow() { return addDays(C.today, 1); }
  $("ld-date").value = addDays(C.today, 10); $("ld-date").min = tomorrow();

  function build() {
    var name = $("ld-name").value.trim(), prod = $("ld-prod").value.trim() || name, day = $("ld-date").value, pl = $("ld-plat").value, look = $("ld-look").value;
    if (!name) { $("ld-msg").textContent = "Type what you are launching first."; $("ld-name").focus(); return; }
    if (!day || day < tomorrow()) { $("ld-msg").textContent = "Pick a launch day from tomorrow onwards."; return; }
    $("ld-msg").textContent = ""; var brief = name + " " + prod, clamped = 0, festive = 0;
    var _l = document.querySelector('input[name="ld-lang"]:checked'), lang = _l ? _l.value : "en";
    var topic = [name, "Brand", emojiFor(brief), "", prod, "excitement"];
    DECK = PLAN.map(function (p, i) {
      var si = TP.siOf(p[2]), b = TP.build(pl, topic, si, C.brand, "", C.ind, C.facts, { cta: askFor(p[1], i) }), date = addDays(day, p[0]);
      // Hinglish is applied to the finished caption rather than threaded through the templates:
      // the owner's own words - product, price, features, their review - pass through untouched,
      // which is right, because an English product name inside a Hinglish sentence is how people
      // actually write. See hinglish.js; it is a hand-written phrase table, never a translator.
      if (lang === "hi" && window.toHinglish) { b.caption = window.toHinglish(b.caption); }
      if (date < tomorrow()) { date = tomorrow(); clamped++; }
      b.slides.forEach(function (sl) { sl.look = look === "brand" ? sl.look : look; });
      var tags = tagsFor(p[1], brief, b.tags, i, pl);
      var cap = b.caption.replace(/\n+#[^\n]*$/, "").trim();
      var title = p[3] + ": " + name, fest = FEST[date];
      if (fest) {
        // The day leads, then the piece it was already going to be. The greeting goes first because
        // that is the order a person reads it in on the day itself.
        var _greet = festLine(fest, C.brand);
        cap = (lang === "hi" && window.toHinglish ? window.toHinglish(_greet) : _greet) + "\n\n" + cap;
        title = title + " \u00b7 " + fest;
        tags = festTags(fest).concat(tags).slice(0, limitFor(pl));
        festive++;
      }
      return { n: i, off: p[0], phase: p[1], date: date, kind: b.kind, channel: pl, title: title, fest: fest || "", caption: cap, hashtags: tags, slides: b.slides, theme: look === "brand" ? "brand" : "auto", size: "", trans: i % 3 ? "push" : "zoom" };
    });
    // The slide text is drawn on a canvas, so nothing can read it back off the page. This hands
    // it to the checks that make sure no price, review or claim appears that the owner never typed.
    window.__deck = DECK;
    LAST = { clamped: clamped, name: name, day: day, festive: festive };
    show(clamped, name, day);
    writeItProperly(brief, pl);
  }
  var LAST = { clamped: 0, name: "", day: "", festive: 0 };
  // The templates give everyone a deck in half a second. This asks Deb to write the same fifteen
  // pieces in the brand's own words, and swaps in whatever comes back clean. It runs after the
  // deck is already on screen, so a slow or missing answer costs the person nothing.
  function writeItProperly(brief, pl) {
    if (!C.ai || !DECK.length) return;
    // On a free plan only the first few pieces are readable, so only those are worth credits.
    var want = DECK.slice(0, C.paid ? DECK.length : FREE_SHOWN);
    var st = $("ld-ai"); if (st) { st.hidden = false; st.textContent = "✨ Deb is rewriting these in your own words…"; }
    fetch("/launch-deck/write", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.CSRF || "" },
      body: JSON.stringify({ brief: brief, plat: pl, pieces: want.map(function (d) {
        return { phase: d.phase, label: d.title, kind: d.kind, date: d.date, caption: d.caption }; }) })
    }).then(function (r) { return r.json(); }).then(function (j) {
      if (!st) return;
      if (!j.pieces) { st.textContent = j.error || "Deb could not rewrite these, so these are the built-in ones."; return; }
      var n = 0;
      DECK.forEach(function (d, i) {
        var got = j.pieces[String(i)];
        if (!got) return;
        d.caption = got.caption; if (got.title) d.title = got.title; n++;
      });
      st.textContent = n + " of " + want.length + " written for you by Deb"
        + (j.refused ? ", and " + j.refused + " kept as the template because the draft slipped in details that are not yours" : "") + ".";
      show(LAST.clamped, LAST.name, LAST.day);
    }).catch(function () { if (st) st.textContent = "Deb could not rewrite these, so these are the built-in ones."; });
  }
  function counts() { var c = { reel: 0, carousel: 0, post: 0, story: 0 }; DECK.forEach(function (d) { c[d.kind]++; }); return c; }
  // Anything still in square brackets is something Debut had to leave for the person to fill in.
  // It has to be impossible to miss, because the one thing worse than a blank is a made-up price
  // going out as though it were real.
  function placeholders(d) {
    var hits = [], seen = {};
    function scan(v) { String(v || "").replace(/\[[^\]]{2,60}\]/g, function (m) { if (!seen[m]) { seen[m] = 1; hits.push(m); } return m; }); }
    scan(d.caption); (d.slides || []).forEach(function (sl) { scan(sl.headline); scan(sl.body); scan(sl.sub); });
    return hits;
  }
  function deckGaps() {
    var all = {}, n = 0;
    DECK.forEach(function (d) { var h = placeholders(d); if (h.length) n++; h.forEach(function (x) { all[x] = 1; }); });
    return { pieces: n, what: Object.keys(all) };
  }

  function show(clamped, name, day) {
    var c = counts(), paid = C.paid, gaps = deckGaps();
    $("ld-sum").innerHTML = "<b>" + DECK.length + " pieces, " + nice(DECK[0].date) + " to " + nice(DECK[DECK.length - 1].date) + "</b><br><span class='muted'>" + [c.reel && c.reel + " reels", c.carousel && c.carousel + " carousels", c.post && c.post + " posts", c.story && c.story + " stories"].filter(Boolean).join(" · ") + " · " + DECK.length + " captions with hashtags · launch day " + nice(day) + "</span>" + (clamped ? "<br><span class='muted'>Some pre-launch pieces are set for tomorrow because the launch is close. Pick a later launch day for the full run.</span>" : "")
      + (LAST.festive ? "<br><span class='muted'>\u2728 " + LAST.festive + " piece" + (LAST.festive === 1 ? "" : "s") + " fall on a festival, and " + (LAST.festive === 1 ? "has" : "have") + " been written for the day.</span>" : "");
    var warn = $("ld-gaps");
    if (warn) {
      warn.hidden = !gaps.pieces;
      if (gaps.pieces) warn.innerHTML = "<b>" + gaps.pieces + " of " + DECK.length +
        " pieces need your real details first.</b><p>Debut does not invent a price, a review, a number or a discount code, so these are left as placeholders: " +
        gaps.what.map(esc).join(", ") + ". Fill them in above, or edit each caption and design before you post.</p>";
    }
    var html = "", last = "";
    DECK.forEach(function (d, i) {
      if (d.phase !== last) { html += "<h2 class='ld-ph'>" + d.phase + "</h2>"; last = d.phase; }
      var locked = !paid && i >= FREE_SHOWN, gap = placeholders(d);
      html += "<article class='card ld-card" + (locked ? " ld-locked" : "") + "' data-i='" + i + "'><div class='ld-vis'><canvas class='ld-main' aria-label='Design preview'></canvas><div class='ld-strip'></div>" + (d.kind === "reel" || d.kind === "story" ? "<button type='button' class='btn ghost sm ld-play'>▶ Play</button>" : "") + "</div>" +
        "<div class='ld-txt'><div class='ld-meta'><b>" + nice(d.date) + "</b> <span class='tag'>" + ICON[d.kind] + " " + d.kind + "</span> <span class='tag'>" + d.channel + "</span>" + (d.fest ? " <span class='tag tag-fest'>\u2728 " + esc(d.fest) + "</span>" : "") + (gap.length ? " <span class='tag tag-gap' title='" + esc(gap.join(', ')) + "'>needs your details</span>" : "") + "</div><label class='ld-t'>Title<input class='ld-ti' value='" + esc(d.title) + "' maxlength='140'></label>" +
        "<label>Caption<textarea class='ld-cap' rows='7'>" + esc(d.caption) + "</textarea></label><label>Hashtags<input class='ld-tags' value='" + esc(d.hashtags.join(" ")) + "'></label>" + (locked ? "<div class='ld-lockbar'>🔒 <a href='/billing'>Unlock the full deck</a></div>" : "") + "</div></article>";
    });
    $("ld-list").innerHTML = html; $("ld-out").hidden = false; $("ld-done").hidden = true;
    var add = $("ld-add"); if (!paid) { add.textContent = "🔒 Unlock to save the deck"; }
    Array.prototype.forEach.call(document.querySelectorAll(".ld-card"), function (el) {
      var d = DECK[+el.dataset.i], cv = el.querySelector(".ld-main"), strip = el.querySelector(".ld-strip");
      SD.draw(cv, d, 0, 300); d.slides.forEach(function (s, k) { if (k > 7) return; var b = document.createElement("canvas"); b.className = "ld-mini"; strip.appendChild(b); SD.draw(b, d, k, 70); b.onclick = function () { SD.draw(cv, d, k, 300); }; });
      var pb = el.querySelector(".ld-play"); if (pb) pb.onclick = function () { pb.disabled = true; SD.play(cv, d, 300, function () { pb.disabled = false; SD.draw(cv, d, 0, 300); }); };
      el.querySelector(".ld-ti").oninput = function () { d.title = this.value; }; el.querySelector(".ld-cap").oninput = function () { d.caption = this.value; }; el.querySelector(".ld-tags").oninput = function () { d.hashtags = this.value.match(/#\w+/g) || []; };
    });
    $("ld-out").scrollIntoView({ behavior: "smooth" });
  }
  function addAll() {
    if (!C.paid) { location.href = "/billing"; return; }
    var on = function (id) { var el = $(id); return !el || el.checked; };
    var body = { send: { tasks: on("ld-s-tasks"), checklist: on("ld-s-check"), dates: on("ld-s-dates") }, campaign: ($("ld-name").value.trim() || "Launch") + " launch", items: DECK.map(function (d) { return { title: d.title, kind: d.kind, channel: d.channel, date: d.date, caption: d.caption, hashtags: d.hashtags, cta: "", thumb: SD.thumb(null, d), board: { slides: d.slides, theme: d.theme, size: d.size, trans: d.trans } }; }) };
    $("ld-add").disabled = true; $("ld-add").textContent = "Adding…";
    fetch("/launch-deck/create", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": window.CSRF }, body: JSON.stringify(body) }).then(function (r) { return r.json(); }).then(function (j) {
      $("ld-add").disabled = false; $("ld-add").textContent = "📅 Save the deck & send it everywhere";
      if (!j.ok) { $("ld-msg").textContent = j.error || "Could not save. Try again."; return; }
      $("ld-done").hidden = false;
      // What actually got written, named place by place, with a way straight into each one. Counts come
      // from the server because it skips anything this campaign already had, so saving twice adds nothing.
      var a = j.also || {}, L = j.links || {}, went = [];
      went.push("<a class='btn sm' href='" + j.calendar + "'>📅 Calendar · " + j.items.length + "</a>");
      if (a.tasks) went.push("<a class='btn sm ghost' href='" + (L.tasks || "/m/tasks") + "'>✅ Tasks · " + a.tasks + "</a>");
      if (a.checklist) went.push("<a class='btn sm ghost' href='" + (L.checklist || "/m/launch_checklist") + "'>🧭 Checklist · " + a.checklist + "</a>");
      if (a.dates) went.push("<a class='btn sm ghost' href='" + (L.dates || "/m/key_dates") + "'>🗓️ Key dates · " + a.dates + "</a>");
      $("ld-done").innerHTML = "<b>🎉 " + j.items.length + " pieces saved, and sent on.</b><div class='ld-went'>" + went.join("") + "</div><div class='ld-links'>" + j.items.map(function (x) { return "<a href='" + x.url + "'>" + esc(nice(x.date)) + " · " + ICON[x.kind] + " Edit design</a>"; }).join("") + "</div>"; $("ld-done").scrollIntoView({ behavior: "smooth" });
    }).catch(function () { $("ld-add").disabled = false; $("ld-add").textContent = "📅 Save the deck & send it everywhere"; $("ld-msg").textContent = "Could not save. Try again."; });
  }
  function dl() {
    var t = DECK.map(function (d) { return nice(d.date) + "  |  " + d.kind.toUpperCase() + "  |  " + d.channel + "\n" + d.title + "\n\n" + d.caption + "\n" + d.hashtags.join(" ") + "\n"; }).join("\n----------------------------------------\n\n");
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([t], { type: "text/plain" })); a.download = "launch-deck-captions.txt"; document.body.appendChild(a); a.click(); a.remove();
  }
  $("ld-build").onclick = build; $("ld-add").onclick = addAll; $("ld-txt").onclick = function () { if (!C.paid) { location.href = "/billing"; return; } dl(); };
})();
