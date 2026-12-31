/* Hinglish for the captions.
 *
 * Indian small businesses do not post in the English this app writes, and they do not post in
 * Devanagari either. They post in Hinglish: Roman script, Hindi grammar, English nouns left alone.
 * "Bata dijiye kitne chahiye" - not "हमें बताइए" and not "Tell us how many".
 *
 * This is NOT machine translation and must never become it. Every line below was written out by
 * hand for the exact phrase the caption engine produces, because translated marketing copy reads
 * like translated marketing copy, which is worse than leaving it in English. The owner's own words
 * - their product name, their price, their features, their review - are never touched: those are
 * whatever they typed, and an English product name inside a Hinglish sentence is correct.
 *
 * The phrase list came from generating real decks across three industries and reading what the
 * engine actually emits, rather than from the 250 string literals in studio_tpl.js, most of which
 * are template names that never reach a caption.
 *
 * Longest first at substitution time, so "Tell us what you would love to see next." is matched
 * before "Tell us what you think.".
 */
window.HINGLISH = {
  /* ---- asks and closers, the lines that end a caption ---- */
  "Tell us what you would love to see next.": "Batayiye aage kya dekhna chahenge.",
  "Tell us what you think before it ends.": "Khatam hone se pehle batayiye kaisa laga.",
  "Ask us anything before it opens.": "Shuru hone se pehle kuch bhi poochh lijiye.",
  "Questions? We answer every message.": "Sawaal hain? Har message ka jawab dete hain.",
  "Send this to whoever is planning.": "Jo plan kar raha hai, use ye bhej dijiye.",
  "Tell us who you are buying for.": "Batayiye kiske liye le rahe hain.",
  "What would you want us to make next?": "Aage hum kya banayein?",
  "Ask us anything in the comments.": "Comments mein kuch bhi poochhiye.",
  "Tell us your favourite moment.": "Apna favourite moment batayiye.",
  "Vote in the poll sticker.": "Poll sticker mein vote kijiye.",
  "Save this one for later.": "Ise save kar lijiye.",
  "We will share the winner.": "Winner hum share karenge.",
  "What should we show next?": "Aage kya dikhayein?",
  "Tell us what you think.": "Aapko kaisa laga, batayiye.",
  "Tap the link in bio.": "Bio ka link tap kijiye.",
  "Tell us how many.": "Bata dijiye kitne chahiye.",
  "Set a reminder.": "Reminder laga lijiye.",
  "Turn on notifications.": "Notification on kar lijiye.",
  "Ask us and we will help.": "Poochhiye, hum madad karenge.",
  "Be our next happy customer.": "Agle khush customer aap baniye.",

  /* ---- the phase asks the deck sets ---- */
  "Turn on notifications so you do not miss it": "Notification on kar lijiye, miss mat kijiye",
  "Ask us anything before it opens": "Shuru hone se pehle kuch bhi poochh lijiye",
  "Tell us what you want to see": "Batayiye aap kya dekhna chahenge",
  "Save this for launch day": "Launch day ke liye save kar lijiye",
  "Tell us what you think": "Aapko kaisa laga, batayiye",
  "Set a reminder": "Reminder laga lijiye",
  "Follow along": "Saath bane rahiye",

  /* ---- calls to action ---- */
  "Message us to order": "Order ke liye message kijiye",
  "Book an appointment": "Appointment book kijiye",
  "Book a free audit": "Free audit book kijiye",
  "Book a site visit": "Site visit book kijiye",
  "Book a free call": "Free call book kijiye",
  "Find it near you": "Apne paas dhoondhiye",
  "Book a table": "Table book kijiye",
  "Link in bio": "Link bio mein hai",
  "Shop now": "Abhi order kijiye",
  "Order now": "Abhi order kijiye",
  "Learn more": "Aur jaaniye",

  /* ---- hooks and headings ---- */
  "A small hint, a big reveal soon.": "Chhota sa hint, bada reveal jaldi.",
  "A peek behind the scenes": "Parde ke peeche ki ek jhalak",
  "3 reasons to choose us": "Humein chunne ki 3 wajah",
  "What our customers say": "Hamare customers kya kehte hain",
  "Something is coming": "Kuch aa raha hai",
  "Behind the scenes": "Parde ke peeche",
  "Before you buy": "Lene se pehle",
  "You are invited": "Aap invited hain",
  "Stop scrolling": "Scroll rokiye",
  "3 days to go": "Sirf 3 din baaki",
  "Last chance": "Aakhri mauka",
  "Big news for": "Badi khabar",
  "You decide": "Aap batayiye",
  "Thank you": "Shukriya",
  "is almost here": "bas aane hi wala hai",
  "How we get ready for": "Kaise taiyari karte hain",
  "Use code": "Code use kijiye",
  "New:": "Naya:",

  /* ---- greetings the festival layer adds ---- */
  "from all of us at": "ki taraf se, poori team",
  "Merry Christmas": "Merry Christmas",
  "Happy New Year": "Happy New Year"
};

/* Phrases with the launch's own name inside them. Hindi puts it in a different place, so these
 * cannot be a straight swap: "3 tips before Winter Sale" is "Winter Sale se pehle 3 baatein", with
 * the name moved to the front. Applied before the exact table, so a fragment of one of these can
 * never be half-converted first. */
window.HINGLISH_RE = [
  [/^Something is coming for (.+)$/, "$1 aane wala hai"],
  [/^(\d+) tips before (.+)$/, "$2 se pehle $1 baatein"],
  [/^Counting down to (.+)$/, "$1 ka countdown shuru"],
  [/^Turn on notifications so you do not miss our (.+)\.$/, "Notification on kar lijiye, $1 miss mat kijiye."],
  [/^Join us for (.+?)\.?$/, "$1 mein shaamil hoiye."],
  [/^(.+?) is here\./, "$1 aa gaya."],          // not anchored: the sentence is often followed by another
  [/^(.+) is almost here$/, "$1 bas aane hi wala hai"],
  [/^A gift for (.+)$/, "$1 ke liye ek tohfa"],
  [/^You made (.+) special for us\.$/, "Aapne $1 ko khaas bana diya."],
  [/^Meet our (.+)\.$/, "Miliye $1 se."],
  [/^How we get ready for (.+)\.$/, "$1 ki taiyari kaise karte hain."],
  [/^What our customers say about (.+)$/, "$1 ke baare mein customers kya kehte hain"]
];

/* Applied to a finished caption, one line at a time.
 *
 * Each line is split into its leading marks (the bullet, an emoji), its words, and anything
 * trailing. Only the words are converted, so "✔ Tell us how many." and "Tell us how many. ✨" both
 * match the same entry - without this the bullet the shape added would stop every rule firing.
 *
 * Whole known phrases only, longest first, so a short phrase can never eat half of a longer one.
 * Anything not in the tables is left exactly as the owner wrote it: their product name, their
 * price, their features, their customer's review. An English product name inside a Hinglish
 * sentence is correct - that is how people write.
 */
window.toHinglish = function (text) {
  if (!text) return text;
  var keys = Object.keys(window.HINGLISH).sort(function (a, b) { return b.length - a.length; });
  return String(text).split("\n").map(function (line) {
    var m = line.match(/^([^\p{L}\p{N}]*)(.*?)([^\p{L}\p{N}.!?]*)$/u);
    if (!m) return line;
    var lead = m[1], core = m[2], tail = m[3];
    if (!core) return line;
    for (var r = 0; r < window.HINGLISH_RE.length; r++) {
      var rule = window.HINGLISH_RE[r];
      if (rule[0].test(core)) { core = core.replace(rule[0], rule[1]); break; }
    }
    for (var i = 0; i < keys.length; i++) {
      if (core.indexOf(keys[i]) > -1) core = core.split(keys[i]).join(window.HINGLISH[keys[i]]);
    }
    return lead + core + tail;
  }).join("\n");
};
