"""What is not ready yet, said plainly, with a way to register that you wanted it.

In the prelaunch edition the point of the app is not the app: it is finding out what these
businesses actually need. A survey answers the question you thought to ask. What somebody reaches
for and cannot have answers the question you did not.

So nothing half-built is hidden. It is shown, labelled honestly with why it is not there, and the
button records who wanted it. The ranking of those clicks in the admin console is the most useful
thing this edition produces.

Each item: key, icon, label, what it would do, and why it is not on yet. The "why" is written to
be shown to a customer, so it is true and it is not an excuse.
"""

ITEMS = [
    dict(key="autopost", icon="📲", label="Posting to Instagram for you",
         what="Debut schedules the post and publishes it to your Instagram or Facebook page at "
              "the time you picked, without you opening the app.",
         why="Instagram has to approve the app before it can post on anyone's behalf, and they "
             "only review a finished product. Everything up to the posting works now: the design, "
             "the caption, the date, the reminder."),
    dict(key="ai", icon="✨", label="Captions written in your brand's voice",
         what="You describe the launch, and the captions come back written for your business "
              "rather than filled in from a template.",
         why="This one costs money per use, so it is switched off until we know people want it "
             "enough to pay for it. The built-in templates are not placeholders — they are the "
             "same structures, written by hand."),
    dict(key="custom_deck", icon="🎯", label="A launch plan built for you, by hand",
         what="You tell us what you are launching, we write the whole plan around your brand "
              "\u2014 your colours, your products, your dates \u2014 and it lands in your calendar "
              "ready to post.",
         why="This is a person's time, not a button, so it will cost something when it opens. "
             "Right now you can request one and we will do it free while we work out what it "
             "is worth. The ready-made plans in the app stay free either way."),
    dict(key="plans", icon="💳", label="Paid plans",
         what="Bigger limits, more team members, and the things above.",
         why="Nothing is for sale yet. While we are testing, everything is free and unlimited, "
             "and we would rather hear what you would pay than guess."),
    dict(key="whatsapp", icon="💬", label="Sending on WhatsApp from Debut",
         what="Broadcast your offer to your customer list from inside Debut.",
         why="WhatsApp charges per message and needs a business account approved by Meta. For now "
             "Debut writes the message and hands it to WhatsApp on your phone, which is free."),
    dict(key="insights", icon="📊", label="Your real Instagram numbers, pulled in",
         what="Reach, saves and follows for each post, next to the post, without copying numbers "
              "across by hand.",
         why="Same Instagram approval as posting. You can type the numbers in today and the charts "
             "work the same way."),
    dict(key="api", icon="🔌", label="Connecting Debut to your other tools",
         what="An API key so your website, your billing or your POS can push data into Debut.",
         why="Built, but not documented or supported well enough to hand out yet."),
    dict(key="languages", icon="🗣️", label="More Indian languages",
         what="Captions in Tamil, Telugu, Marathi, Bengali, Gujarati, Kannada or Malayalam, not "
              "only English, Hindi and Hinglish.",
         why="Doing a language badly is worse than not offering it. Tell us which one you need and "
             "it goes first."),
    dict(key="team", icon="👥", label="Your team, with approvals",
         what="Invite the person who shoots and the person who writes, and approve posts before "
              "they go out.",
         why="It works today. It is here so you can tell us whether you need it — most single-shop "
             "owners say they do not, and we would rather not clutter the app for them."),
]

BY_KEY = {i["key"]: i for i in ITEMS}


def label(key):
    i = BY_KEY.get(key)
    return i["label"] if i else key
