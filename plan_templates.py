"""Ready-made launch plans.

The Launch Plans page was thirteen empty boxes. "Positioning & value proposition" as a blank
textarea is a question most shop owners will not answer - not because they do not know their
business, but because nobody has ever asked them to write it down in those words, and a blank
box gives no clue what a good answer looks like.

So each template here is a whole plan, already written, for a situation a small Indian business
is actually in. It is meant to be argued with: the numbers are real-ish starting points, not
promises, and every one of them is easier to correct than to invent. A person who changes four
fields and deletes a fifth has written their plan.

Shape: dict with the gtm_plans columns, plus key/icon/tag/blurb for the gallery. Budgets are
whole rupees for the first three months. Nothing here is industry-locked: the gallery shows the
ones that fit the workspace's industry first, and all of them underneath.
"""

# Which industries each template leads with. A key that is not in any list still shows, under
# "Everything else" - adding a template never hides it.
FOR = {
    "d2c": ("d2c", "retail", "beauty", "food"),
    "cafe": ("food", "retail"),
    "cloudkitchen": ("food",),
    "boutique": ("fashion", "retail", "d2c"),
    "homebakery": ("food", "d2c"),
    "salon": ("beauty", "services", "health"),
    "clinic": ("health", "services"),
    "gym": ("fitness", "health", "services"),
    "coaching": ("education", "services"),
    "jewellery": ("jewellery", "fashion", "retail", "d2c"),
    "artisan": ("handicraft", "d2c", "retail"),
    "saas": ("saas", "b2b", "startup", "fintech"),
    "agency": ("agency", "services", "b2b"),
    "photo": ("services", "agency"),
    "subscription": ("d2c", "food", "retail"),
    "realestate": ("realestate", "services"),
    "events": ("events", "services"),
    "kids": ("kids", "education", "retail"),
}

PLANS = [
    dict(
        key="d2c", icon="📦", tag="D2C", title="First D2C product, sold online",
        blurb="One product, one promise, sold from your own page and Instagram before any marketplace.",
        product="[Your product] — one size, one price, launched on your own site and Instagram",
        stage="Planning", budget=45000,
        goal="200 orders in the first 90 days, and 40 of them repeat or referred. Repeat is the "
             "number that says the product is good; total orders only says the ads worked.",
        target_market="Women and men 24–40 in metros and tier-2 cities who already buy this "
                      "category online and are choosing between three similar brands. They are not "
                      "price-led; they are risk-led — they want to know it will actually arrive, "
                      "and that it will be what the photo showed.",
        positioning="The honest version of [category]: one product, made properly, with the whole "
                    "ingredient list and the real delivery time on the page. We beat the big "
                    "brands on specificity, not on price, and we beat the cheap sellers on trust.",
        pricing="One SKU at ₹[price]. No launch discount — a first-order discount trains people to "
                "wait for the next one. Free shipping above ₹[threshold] instead, because it "
                "raises the basket rather than cutting the margin.",
        channels="Instagram (organic reels + 3 posts a week), WhatsApp for orders and questions, "
                 "own website for checkout. No marketplace for the first 90 days: it hides the "
                 "customer from you and starts a price war you cannot win yet.",
        risks="Shipping damage and delivery delays are the two things that generate refunds — test "
              "packaging by couriering one to yourself first. Running ads before the page converts "
              "organically just buys you faster proof that it does not.",
        notes="Decide now what makes you stop: if 90 days of honest effort gives under 50 orders, "
              "the problem is the product or the audience, not the posting.",
    ),
    dict(
        key="cafe", icon="☕", tag="Food", title="Cafe or restaurant opening",
        blurb="Fill the room in the first fortnight, then keep the regulars who decide whether you survive.",
        product="[Your cafe] — [cuisine], [number] seats, opening at [area]",
        stage="Pre-launch", budget=60000,
        goal="Break even on daily operating cost by week 8, and 30% of covers from people who have "
             "been before by week 12. A full opening week means nothing; a full fourth week means "
             "everything.",
        target_market="People who live or work within 3 km and decide where to eat in the last "
                      "twenty minutes. Two groups: the weekday 1pm office crowd who want speed and "
                      "consistency, and the weekend evening group who want somewhere to sit for an "
                      "hour.",
        positioning="The reliable one on this street. Not the cheapest and not the most "
                    "photographed — the one where the [signature dish] is the same every single "
                    "time, and the staff know your order by the fourth visit.",
        pricing="Average spend per head ₹[amount]. No opening discount; a free [small item] with "
                "every first visit instead, which costs less and brings people back to redeem it.",
        channels="Google Business Profile first (this is where 'cafe near me' lands, and it is "
                 "free), Instagram for the food and the room, WhatsApp broadcast for regulars, "
                 "and paper: a board outside and flyers to the offices within walking distance.",
        risks="Opening week crowds hide every operational problem; the real test is a normal "
              "Tuesday. Staff turnover in the first two months is the single most common reason "
              "the food changes. Reviews in weeks 1–3 set your rating for a year — ask every happy "
              "table, personally.",
        notes="Photograph the food on the day you finalise the menu, in daylight, before you are "
              "too busy. You will not get another quiet morning for months.",
    ),
    dict(
        key="cloudkitchen", icon="🛵", tag="Food", title="Cloud kitchen on the apps",
        blurb="Win the listing, not the street. Rank, ratings and packaging decide everything.",
        product="[Your kitchen] — [cuisine] delivered, on Swiggy and Zomato",
        stage="Planning", budget=50000,
        goal="40 orders a day by month three with a rating above 4.3. Below 4.0 the apps stop "
             "showing you and no amount of discounting fixes it.",
        target_market="People ordering in within a 5 km radius, deciding from a phone in under two "
                      "minutes, choosing almost entirely on photo, rating and delivery time.",
        positioning="One cuisine, done narrow and done well. A 40-item menu on day one guarantees "
                    "slow kitchen times and inconsistent food; 12 items you can cook in eight "
                    "minutes gets you the rating that gets you the rank.",
        pricing="Keep menu prices at dine-in level and absorb the app commission in the item price "
                "from day one — raising prices later tanks your rating. Combos, not discounts.",
        channels="Swiggy and Zomato listings (photos and item descriptions are the shopfront), "
                 "Instagram for the brand so people search for you by name, and a WhatsApp number "
                 "on the packaging for direct orders at full margin.",
        risks="Commission plus discount plus packaging can quietly make every order a loss — work "
              "out the per-order margin before you switch on a single offer. Packaging that leaks "
              "is a one-star review that costs more than the dish.",
        notes="Order from your own kitchen once a week, at peak time, to the furthest address you "
              "serve. That is what the customer actually receives.",
    ),
    dict(
        key="boutique", icon="👗", tag="Fashion", title="Boutique festive collection",
        blurb="A dated drop around the festive season, built on a waitlist rather than a sale.",
        product="[Collection name] — [number] pieces, [fabric/craft], festive drop",
        stage="Pre-launch", budget=55000,
        goal="Sell 60% of the collection within 21 days of the drop, at full price. Whatever is "
             "left after 21 days is what the end-of-season sale is for, and it tells you what not "
             "to make next year.",
        target_market="Women 25–45 buying for a specific occasion with a date attached — a wedding, "
                      "Diwali, a family function. They are shopping against a deadline, which is "
                      "why a dated drop works and 'new arrivals' does not.",
        positioning="[Craft or fabric] you cannot get in a mall, in sizes that actually fit, from "
                    "someone who will tell you honestly whether it suits you. The alteration is "
                    "included; that is the whole difference from buying online.",
        pricing="₹[low] to ₹[high] across the collection, with three pieces deliberately at the top "
                "end — they rarely sell but they make the middle look reasonable, and occasionally "
                "one does sell.",
        channels="Instagram (the drop announcement, then one piece a day), WhatsApp broadcast to "
                 "the waitlist 24 hours before public, and the shop itself for trials.",
        risks="Sizing complaints and alteration time are what turn a sale into a refund. Shooting "
              "the collection late means launching late, in a season that does not wait.",
        notes="Open the waitlist two weeks before the drop and give it first access for a day. It "
              "costs nothing, it tells you what will sell, and it makes the first day busy.",
    ),
    dict(
        key="homebakery", icon="🧁", tag="Food", title="Home bakery, orders on WhatsApp",
        blurb="A small kitchen with a real limit on how much it can make — so plan around capacity, not demand.",
        product="[Your bakery] — custom cakes and [speciality], made to order from home",
        stage="Planning", budget=15000,
        goal="25 orders a month by month three, with half of them repeat or referred, inside what "
             "one person can actually bake without working past midnight.",
        target_market="Families within delivery distance ordering for a birthday, an anniversary or "
                      "a small office celebration, usually with three to five days' notice, usually "
                      "found through someone they know.",
        positioning="Made at home, by one person, the day you collect it. No preservatives, no "
                    "cold-storage cabinet, and you can ask for exactly what you want — which a "
                    "bakery chain cannot do.",
        pricing="₹[amount] per [size/kg], 50% advance to confirm the date. The advance is not about "
                "the money; it is what stops cancellations the night before.",
        channels="WhatsApp for every order and every question, Instagram as the catalogue, and "
                 "local Facebook or RWA groups where people ask for recommendations.",
        risks="Taking more orders than one oven and one person can deliver is how home bakeries "
              "lose their reputation in a single weekend. Fix a weekly cap and say no past it.",
        notes="Write down the per-order cost of ingredients, box, board and delivery once, "
              "properly. Most home bakers find they are charging less than it costs.",
    ),
    dict(
        key="salon", icon="💇", tag="Beauty", title="Salon or spa, filling quiet hours",
        blurb="The chairs are already there. This plan is about the empty Tuesday afternoon, not more footfall.",
        product="[Your salon] — [services], at [area]",
        stage="Launch", budget=25000,
        goal="Lift chair utilisation from [current]% to 65% by filling weekday 12–4, and get 40% of "
             "clients onto a repeat booking before they leave.",
        target_market="Two different people: the weekend client who books an appointment, and the "
                      "weekday client — homemakers, people working from home, students — who could "
                      "come at 2pm on a Wednesday if there were a reason to.",
        positioning="The place that remembers what you had last time. Same stylist, written notes "
                    "on your colour and your preferences, no upselling you did not ask for.",
        pricing="Standard rates at peak. A named weekday-afternoon rate (not a 'discount') on two "
                "or three services with spare capacity. Never discount the weekend; you only lose "
                "margin on business you already had.",
        channels="Google Business Profile with real photos and current prices, WhatsApp for "
                 "booking and reminders, Instagram for before-and-afters with permission.",
        risks="Discounting into the weekend destroys the margin on your busiest day. A stylist "
              "leaving takes their clients with them unless the booking relationship is with the "
              "salon — which is what written client notes are for.",
        notes="Rebook at the till, not by message later. 'Same time in four weeks?' while they are "
              "standing there is worth more than every reminder you will send afterwards.",
    ),
    dict(
        key="clinic", icon="🩺", tag="Health", title="Clinic or practice, first 90 days",
        blurb="Built on referral and local search, which is how people actually choose a clinic. No claims.",
        product="[Your clinic] — [speciality], at [area]",
        stage="Pre-launch", budget=35000,
        goal="12 appointments a day by month three, with at least a third arriving by referral — "
             "from patients, from nearby doctors, or from the chemist on the corner.",
        target_market="People within a few kilometres with a problem now, searching on a phone, "
                      "choosing on proximity, timing and whether the place looks competent. Plus "
                      "the family member who actually makes the appointment.",
        positioning="Clear timings that are kept, honest waiting times, and a doctor who explains "
                    "what is happening in plain words. Not the cheapest consultation in the area.",
        pricing="Consultation at ₹[amount], follow-up within [n] days included. Publish it. Hidden "
                "pricing is the main reason people walk to the next clinic.",
        channels="Google Business Profile (hours, photos, directions — this is most of it), a "
                 "one-page site with timings and how to reach, WhatsApp for appointments and "
                 "reminders, and relationships with nearby pharmacies and GPs.",
        risks="Every health claim is a regulatory risk and a trust risk — say what you treat, never "
              "what you guarantee. Patient photos and details need written consent, every time. "
              "Wrong opening hours online is the most common and most expensive small mistake.",
        notes="Nothing in this plan should ever promise an outcome. Describe the service, the "
              "qualifications and the timings; let the results speak through referrals.",
    ),
    dict(
        key="gym", icon="🏋️", tag="Fitness", title="Gym or studio, members who stay",
        blurb="Signing people up is easy and worth little. This plan is about month four.",
        product="[Your studio] — [format], [number] slots a day",
        stage="Launch", budget=40000,
        goal="120 active members by month three, and — the number that matters — 70% of January's "
             "joiners still attending in April.",
        target_market="People within 15 minutes who have tried and stopped before. They do not need "
                      "convincing that exercise is good; they need the friction removed and someone "
                      "to notice when they stop coming.",
        positioning="Small groups where the trainer knows your name and your knee. Not a machine "
                    "hall you pay for and avoid.",
        pricing="Monthly ₹[amount], quarterly ₹[amount] (better value, and the commitment is what "
                "actually produces results). A paid trial week, not a free one — free trials bring "
                "people who were never going to join.",
        channels="Instagram for real members training, not stock bodies. WhatsApp group for the "
                 "community and attendance nudges. Google Business Profile for 'gym near me'. A "
                 "referral offer that rewards the existing member, who is the one doing the work.",
        risks="January floods and March empties; plan the cash for it. Injury and liability need "
              "proper waivers and trainers who are actually qualified. Before-and-after posts shade "
              "into body shaming very easily — be careful what you celebrate.",
        notes="Call anyone who misses two weeks. Not a message — a call. That one habit is worth "
              "more than the whole marketing budget.",
    ),
    dict(
        key="coaching", icon="📚", tag="Education", title="Coaching or tuition centre, new batch",
        blurb="One admission season, a hard deadline, and parents who decide on results and word of mouth.",
        product="[Subject] for Class [n] — [n]-month batch, [n] students maximum",
        stage="Pre-launch", budget=30000,
        goal="Fill one batch of [n] by the admission deadline, and get 8 parents to recommend you "
             "before the next cycle. Recommendations are the entire growth engine in this business.",
        target_market="Parents of Class [n] students within a few kilometres, deciding in a short "
                      "window before the term starts, on exactly three things: results, batch size, "
                      "and whether another parent they know says yes.",
        positioning="Small batches with a named teacher, where the parent gets told honestly how "
                    "the child is actually doing. Not a hall of 60 with a projector.",
        pricing="₹[amount] a month, or ₹[amount] for the full term paid up front. Publish the fee. "
                "Parents who have to ask what it costs usually do not ask.",
        channels="Word of mouth from current parents, a WhatsApp group per batch for homework and "
                 "updates, posters near the school gate at pick-up, and a Google listing.",
        risks="Promising marks or ranks is a promise you cannot keep and parents remember. One "
              "overfull batch undoes the small-batch promise that brought everyone in.",
        notes="A short monthly note to each parent on what their child did well and what to work on "
              "is the single highest-return thing in this plan. It is also the thing most centres "
              "skip.",
    ),
    dict(
        key="jewellery", icon="💎", tag="Retail", title="Jewellery, built on trust",
        blurb="High value, slow decision, bought in person after being found online.",
        product="[Your brand] — [silver/gold/imitation], [style]",
        stage="Planning", budget=70000,
        goal="₹[amount] in sales over 90 days from an average of [n] pieces a month, with every "
             "single buyer photographed wearing it (with permission) — that album is the next 90 "
             "days' marketing.",
        target_market="Buying for an occasion, usually a wedding or a festival, usually with family "
                      "involved in the decision. They research for weeks online and buy in person, "
                      "or buy online only from someone a person they know has bought from.",
        positioning="Hallmarked, weighed in front of you, with a written buy-back. Every doubt a "
                    "person has about buying jewellery from someone new, answered before they ask.",
        pricing="Making charges stated separately and plainly, every time. Opaque pricing is the "
                "number one reason a jewellery customer walks away and does not come back.",
        channels="Instagram with macro detail shots and on-skin video, WhatsApp catalogue for "
                 "serious enquiries, the shop for the actual sale, and referrals from the families "
                 "who have already bought.",
        risks="Gold rate movement between quote and sale. Photographs that flatter more than the "
              "piece does, which produces returns and bad reviews. Security and insurance.",
        notes="Video, not photos. Jewellery is sparkle in motion and a still picture loses the one "
              "thing that sells it.",
    ),
    dict(
        key="artisan", icon="🧵", tag="Craft", title="Handicraft brand with a maker's story",
        blurb="The craft is the product and the maker is the brand. Priced for the work, not the market.",
        product="[Craft] from [place] — [product range], made by [number] artisans",
        stage="Planning", budget=35000,
        goal="150 pieces sold in 90 days at a price that pays the artisan properly, and three "
             "repeat wholesale or corporate-gifting enquiries.",
        target_market="Buyers 28–50 in metros and abroad who want something with a story and will "
                      "pay for it — plus corporate gifting buyers, who order in volume and are the "
                      "real margin in this business.",
        positioning="Named makers, a real place, and the time it takes stated honestly. Not "
                    "'handmade' as a label on a factory product.",
        pricing="Work backwards from a fair artisan wage per hour, then add materials and margin. "
                "If the number that comes out is too high for the market, change the product, not "
                "the wage.",
        channels="Instagram for process video (the making is the content), exhibitions and craft "
                 "markets where people can touch it, WhatsApp for corporate enquiries, and your own "
                 "page for checkout.",
        risks="Small-batch supply cannot absorb a sudden viral order — say so before you take the "
              "money. Craft gets copied; your defence is the story and the relationship, not the "
              "design.",
        notes="Film the making now, in good light, in long takes. You will use those clips for two "
              "years and you will never have this much time again.",
    ),
    dict(
        key="saas", icon="💻", tag="B2B", title="Software or app launch",
        blurb="Ten people who use it every week beat a thousand sign-ups. The plan is built on that.",
        product="[Product] — [what it does] for [who]",
        stage="Planning", budget=50000,
        goal="40 paying accounts in 90 days with under 5% monthly churn. Sign-ups are a vanity "
             "number; weekly active accounts are the only honest one.",
        target_market="[Role] at [type of company], who currently solve this with a spreadsheet and "
                      "know it is costing them time. They can approve a small spend themselves.",
        positioning="Does one job completely, in a day's setup, without a sales call. The "
                    "alternative is a suite that does forty things badly and takes a month to roll "
                    "out.",
        pricing="₹[amount] per user per month, 14-day trial without a card. One plan to start — "
                "three pricing tiers before you have forty customers is guessing dressed up as "
                "strategy.",
        channels="Direct outreach to 100 named people (this is most of the first 40 customers), "
                 "LinkedIn for the founder's own posts, a documentation site that ranks for the "
                 "problem, and one community where these people already talk.",
        risks="Building features for the loudest prospect instead of the common case. Trials that "
              "never convert usually mean onboarding failed in the first ten minutes, not that the "
              "price is wrong.",
        notes="Talk to the first ten customers yourself, on a call, every month. Hand that over too "
              "early and you stop hearing the thing that would have told you what to build.",
    ),
    dict(
        key="agency", icon="🧑‍💼", tag="Services", title="Agency or freelance services",
        blurb="Productise one service, price it openly, and stop writing custom proposals.",
        product="[Service] — fixed scope, fixed price, [n]-day delivery",
        stage="Launch", budget=20000,
        goal="Six retainer clients at ₹[amount] a month by month three — enough to stop chasing "
             "one-off projects, which is the actual goal.",
        target_market="[Type of business] doing ₹[revenue] a year, with nobody in-house for this, "
                      "currently getting it done badly by someone's cousin or not at all.",
        positioning="One service, one price, a published scope and a delivery date. Not 'full "
                    "service digital marketing', which means nothing and invites comparison with "
                    "everyone.",
        pricing="Published on the site. A productised ₹[amount] package and a ₹[amount] monthly "
                "retainer. Publishing the price loses you the clients who were going to haggle, "
                "which is the point.",
        channels="Case studies on your own site, LinkedIn or Instagram showing the work rather than "
                 "talking about marketing, referrals from past clients (ask directly, by name), and "
                 "one partnership with someone who serves the same clients differently.",
        risks="Scope creep on a fixed price is how agencies lose money quietly. Taking one client "
              "worth more than 30% of revenue is how they lose the business suddenly.",
        notes="Write the scope down to what is *not* included. That paragraph prevents more "
              "arguments than everything else in the contract.",
    ),
    dict(
        key="photo", icon="📸", tag="Services", title="Photography or video studio",
        blurb="Seasonal, referral-led, and decided on the portfolio. Priced per package, never per hour.",
        product="[Studio] — [weddings/products/portraits], packages from ₹[amount]",
        stage="Launch", budget=25000,
        goal="[n] bookings for the coming season, with 30% from past clients' referrals, and the "
             "calendar filled before the season starts rather than during it.",
        target_market="Couples and families booking three to nine months ahead for a dated event, "
                      "comparing four or five portfolios, deciding on style first and price second.",
        positioning="One recognisable style, shown honestly — the whole shoot, not six lucky "
                    "frames. What you deliver is what they saw.",
        pricing="Three packages with the middle one designed to be chosen. Per-hour pricing invites "
                "haggling over hours; per-package keeps the conversation on the work.",
        channels="Instagram as the portfolio, referrals from venues and planners (these are worth "
                 "more than ads), WhatsApp for enquiries, and a simple site with full galleries.",
        risks="Equipment failure with no backup on a day that cannot be repeated. Delivery delays "
              "after the event are the most common complaint in this business — promise a date you "
              "can keep in your busiest week, not your quietest.",
        notes="Post the ordinary shoots too. A feed of only spectacular weddings tells a normal "
              "couple you are not for them.",
    ),
    dict(
        key="subscription", icon="🔁", tag="D2C", title="Subscription box or monthly plan",
        blurb="Retention is the whole business. This plan is built around month three, not month one.",
        product="[Box name] — [what is in it], monthly",
        stage="Planning", budget=40000,
        goal="150 active subscribers by month three with under 8% monthly cancellation. Anything "
             "above 10% means you are filling a bucket with a hole in it.",
        target_market="People who already buy this thing regularly and would rather not think about "
                      "it each time. Convenience first, discovery second — discovery-led boxes "
                      "churn hardest once the novelty goes.",
        positioning="The decision you make once. Same quality every month, skip or pause any time, "
                    "cancel in two taps — said plainly, because the fear of being trapped is the "
                    "main reason people do not subscribe.",
        pricing="₹[amount] a month, ₹[amount] for three months paid up front. Make pausing obvious; "
                "a pause you make easy is a cancellation you did not get.",
        channels="Instagram for the unboxing, WhatsApp for the monthly 'your box ships tomorrow' "
                 "message, referral credit for both sides, and email for anything that needs to be "
                 "kept.",
        risks="Month-three cancellation, which is when the novelty ends and the habit has not "
              "formed. Supply hiccups hurt far more here than in one-off sales: a box that arrives "
              "late once loses the customer for good.",
        notes="Ask every single person who cancels, in one question, why. That answer list is the "
              "most valuable document this business will produce.",
    ),
    dict(
        key="realestate", icon="🏠", tag="Services", title="Property or rental listings",
        blurb="Few, large, slow decisions. Speed of reply decides who gets the deal.",
        product="[Your agency] — [residential/commercial] in [area]",
        stage="Launch", budget=35000,
        goal="[n] closures in 90 days, and a reply time under 10 minutes on every enquiry during "
             "working hours. In this business the first person to answer usually wins.",
        target_market="Buyers and tenants moving within a known set of localities, with a date they "
                      "have to move by, enquiring on several listings at once.",
        positioning="Only properties I have personally seen, photographed honestly, with the "
                    "problems mentioned. The whole category is built on photos that lie; not lying "
                    "is a position.",
        pricing="[n]% or [n] month's rent, stated up front. Tell them who pays what before the "
                "first viewing, not at the end.",
        channels="Listing portals for reach, WhatsApp for everything after the first contact, "
                 "Instagram and YouTube for walkthrough video, and relationships with building "
                 "secretaries and local shopkeepers who hear first.",
        risks="Time wasted on enquiries that were never going to transact — qualify on budget and "
              "move-in date in the first message. Listings go stale fast and a stale listing makes "
              "every other one look doubtful.",
        notes="A 60-second walkthrough video, shot on a phone, horizontal, with the lights on, "
              "removes more wasted viewings than any amount of description.",
    ),
    dict(
        key="events", icon="🎪", tag="Services", title="Event or wedding planning",
        blurb="One sale, high value, long lead time, decided almost entirely on past work.",
        product="[Your company] — [weddings/corporate/parties], [number] events a season",
        stage="Planning", budget=45000,
        goal="[n] confirmed events for the season with 30% advance taken, and two vendor partners "
             "who bring you work rather than only taking it.",
        target_market="Families planning six to twelve months out, and corporate buyers planning "
                      "six to eight weeks out. Completely different sales conversations — do not "
                      "use the same pitch for both.",
        positioning="The one who has done this exact thing before, at this scale, in this city, and "
                    "can show you the whole event rather than the decor close-ups.",
        pricing="Planning fee plus a stated percentage on vendor spend, or a flat package. Say "
                "which, in writing, in the first meeting. Hidden vendor commission is the thing "
                "clients most distrust about this industry.",
        channels="Instagram as the portfolio, referrals from venues, caterers and photographers, "
                 "WhatsApp for live coordination, and wedding or corporate directories.",
        risks="Cash flow: you pay vendors before the client pays you. One cancelled event with "
              "non-refundable vendor advances can take the year's profit. Weather, for anything "
              "outdoors — have the indoor plan costed before you need it.",
        notes="Put the payment schedule and the cancellation terms on page one of the proposal, not "
              "page six. The clients who object were going to be the problem anyway.",
    ),
    dict(
        key="kids", icon="🧸", tag="Retail", title="Kids products or activity centre",
        blurb="The parent buys, the child decides, and safety is the whole brand.",
        product="[Your brand] — [product or class] for ages [n]–[n]",
        stage="Planning", budget=30000,
        goal="[n] customers in 90 days, with half from other parents' recommendations. In this "
             "category one trusted parent is worth more than any campaign.",
        target_market="Parents 28–42 choosing on safety and on what other parents in their group "
                      "say. They research in WhatsApp groups, not on search engines.",
        positioning="Safe, tested, age-honest. Say the actual age range and why, including who it "
                    "is *not* for — the restraint is what makes a parent trust the rest.",
        pricing="₹[amount]. A sibling or second-child rate, since the same parent buying twice is "
                "the cheapest growth you will get.",
        channels="Parent WhatsApp groups and RWA groups (with permission, not spam), Instagram for "
                 "children at play with signed consent, school-gate presence, and Google for the "
                 "centre.",
        risks="Child safety is the only risk that matters and it is not a marketing problem. "
              "Photographs of children need written parental consent every single time, and no "
              "identifying details. Marketing addressed to children rather than parents is a line "
              "not to cross.",
        notes="Never post a child's name, school or routine. Faces only with written consent, and "
              "remove on request without asking why.",
    ),
    dict(
        key="travel", icon="\u2708\ufe0f", tag="Travel", title="Travel agency or tour operator",
        blurb="Sell the one trip you know better than anyone else, then let those travellers sell the next one.",
        product="[Your company] \u2014 [type] trips to [destinations], [group size] per departure",
        stage="Planning", budget=50000,
        goal="Fill three departures in 120 days, and have eight of those travellers send you a "
             "photo you can post. Bookings prove the offer; the photos are what fills departure four.",
        target_market="Two groups who look alike on paper and behave nothing alike. Families of "
                      "four planning six to ten weeks out, who care about safety, food and whether "
                      "there is a doctor nearby. And couples or friends aged 25\u201335 who book "
                      "inside three weeks, compare you against four Instagram pages, and decide on "
                      "whether the itinerary looks like a real week rather than a brochure.",
        positioning="The operator who has actually been there this season. Not the cheapest "
                    "package and not a reseller \u2014 the one whose day-by-day says which "
                    "morning is long, which meal is disappointing and what to do instead.",
        pricing="Per head at \u20b9[amount], twin sharing, with what is NOT included written as "
                "plainly as what is. Hidden exclusions are the single biggest source of a bad "
                "review in this trade. Take \u20b9[deposit] to hold a seat, balance 21 days out.",
        channels="Instagram reels from the actual trip, a WhatsApp group per departure (it sells "
                 "the next one by itself), and Google Business Profile for 'tour operator in "
                 "[city]'. Listing sites take 20\u201325% and hide the traveller from you: use "
                 "them to fill the last two seats, never the first ten.",
        risks="Weather and permits cancel trips; say in writing what happens to the money before "
              "anyone asks. One bad group dynamic ruins a departure \u2014 screen on a phone call, "
              "not a form. And never post a photo of a traveller without asking them first.",
        notes="Run the first departure at cost with people you know. You are buying the photos, "
              "the day-by-day that actually works, and the eight reviews, not the margin."),
    dict(
        key="kirana", icon="\U0001f6d2", tag="Retail", title="Kirana or grocery store going online",
        blurb="Keep the customers you already have from drifting to the ten-minute apps, without trying to beat them at speed.",
        product="[Your store] \u2014 groceries and daily needs in [area], orders on WhatsApp, delivered same day",
        stage="Running", budget=15000,
        goal="120 households ordering on WhatsApp at least twice a month by day 90. That is not a "
             "big number and it is the right one: it is the households who would otherwise have "
             "stopped coming.",
        target_market="The families within a kilometre who already know you \u2014 specifically "
                      "the working households who stopped walking over because an app is open at "
                      "10pm. They are not choosing on price. They are choosing on not having to "
                      "leave the house, and they would rather it was you.",
        positioning="Your shop, on the phone. You know the brands this house buys, you will take "
                    "a return without an argument, and you will tell them honestly when the "
                    "tomatoes are bad today. No app can do any of that.",
        pricing="Shop prices, no surge, no delivery fee above \u20b9[threshold]. Do not try to "
                "undercut the apps \u2014 they are burning money and you cannot. Compete on the "
                "things that cost you nothing: the credit book, the substitution you get right, "
                "the order you remember.",
        channels="WhatsApp Business is the whole business: catalogue, broadcast list, order "
                 "thread. Google Business Profile so 'kirana near me' finds you. A printed QR on "
                 "the shutter and on every bag \u2014 most of your signups come from people "
                 "already standing in the shop.",
        risks="Taking orders faster than you can deliver them loses a customer permanently; cap "
              "the slots. Broadcast lists get you blocked if you send more than twice a week. And "
              "write the order down \u2014 a missed item in a \u20b9900 basket costs you the household.",
        notes="Start with the thirty customers whose names you already know. Ask them in person, "
              "not by message. The conversion on that is near total and on anything else it is not."),
    dict(
        key="pet", icon="\U0001f43e", tag="Services", title="Pet care, grooming or supplies",
        blurb="A trade where trust is everything and one bad handling story travels the whole neighbourhood.",
        product="[Your business] \u2014 [grooming / boarding / supplies] for dogs and cats in [area]",
        stage="Planning", budget=30000,
        goal="40 repeat clients on a regular cycle by day 90. Grooming is a subscription that "
             "nobody calls one: the number that matters is how many come back in six weeks.",
        target_market="Owners aged 25\u201345 within 5 km who treat the animal as family and will "
                      "pay for gentleness over price. They choose almost entirely on other "
                      "owners' word and on whether your photos show calm animals.",
        positioning="The one who is not in a hurry. No sedation, no force, owner welcome to stay "
                    "\u2014 and you say how long it takes before they ask.",
        pricing="By size and coat, \u20b9[amount] to \u20b9[amount], priced on the page rather "
                "than quoted on the phone. Hidden pricing in this trade reads as something to hide. "
                "Every sixth groom free, which is cheaper than winning the client back.",
        channels="Instagram is the portfolio \u2014 before and after, every single time, with the "
                 "owner's permission. Google Business Profile for 'dog grooming near me'. The "
                 "local society WhatsApp groups and the vet's noticeboard do more than any ad.",
        risks="One injury or one frightened animal ends the business locally; written handling "
              "rules and insurance are not optional. Never post an animal without the owner "
              "agreeing. And do not board more than you can walk.",
        notes="Photograph every animal at pickup, looking happy, in daylight. That library is the "
              "entire marketing plan for year one."),
    dict(
        key="homeservices", icon="\U0001f527", tag="Services",
        title="Electrician, plumber or home repairs",
        blurb="A trade won on turning up when you said you would, which is rarer than it should be.",
        product="[Your name / company] \u2014 [trade] work across [areas], [hours]",
        stage="Running", budget=12000,
        goal="Thirty jobs a month where half come from a previous customer or their neighbour by "
             "day 90. Paid leads are a tax you pay until word of mouth starts.",
        target_market="Households and small offices within a 6 km radius with a problem they want "
                      "gone today. They are not comparing five quotes \u2014 they are ringing the "
                      "first number that looks real and answers.",
        positioning="The one who answers the phone, gives a time and keeps it, and quotes before "
                    "starting. Nothing about this is clever; almost nobody does it.",
        pricing="A visit charge of \u20b9[amount], adjusted against the job, and a written quote "
                "before any work starts. Publish the visit charge. People ring the number that "
                "tells them, because the ones that do not are the ones that surprise you later.",
        channels="Google Business Profile is 80% of this trade \u2014 'electrician near me' is how "
                 "you are found, and reviews are how you are chosen. Ask for one at the door, on "
                 "the spot. WhatsApp for photos of the problem before you travel. Society groups "
                 "for the rest.",
        risks="Lead-generation apps take a cut and own the customer; use them to fill a quiet week "
              "only. Unclear quotes cause every dispute in this trade. And one no-show costs you "
              "the whole building, not one flat.",
        notes="Photograph every job, before and after. A plumber with fifty clean photographs "
              "outranks one with a logo and nothing else."),
    dict(
        key="interior", icon="\U0001f6cb\ufe0f", tag="Services",
        title="Interior design or home decor studio",
        blurb="A long, expensive decision made on photographs, so the portfolio is the entire business.",
        product="[Your studio] \u2014 [full homes / single rooms / consultation] in [city]",
        stage="Planning", budget=55000,
        goal="Four signed projects in 120 days, and two of them photographed properly. A designer "
             "with two finished, well-shot homes can charge twice what one with ten phone snaps can.",
        target_market="Homeowners 30\u201350 who have just bought or are renovating, deciding over "
                      "six to twelve weeks, usually as a couple who disagree. They are frightened "
                      "of being overspent and of ending up with somebody else's taste.",
        positioning="The studio that works to the budget that was actually said out loud. You "
                    "show the cost breakdown before the mood board, which nobody does, and it is "
                    "why you will win the cautious half of the couple.",
        pricing="Per square foot at \u20b9[amount], or a flat \u20b9[amount] for a single room, "
                "with the design fee separated from the execution cost in writing. The blurred "
                "line between those two is why this trade has the reputation it has.",
        channels="Instagram and Pinterest are the shop window \u2014 full rooms, in daylight, wide "
                 "shots not details. Google Business Profile for 'interior designer in [area]'. "
                 "Referrals from architects, builders and furniture shops bring the serious leads.",
        risks="Scope creep eats the whole margin; write what is included and what is a change "
              "request. Vendor delays become your fault whoever caused them. And never post a "
              "client's home without written permission \u2014 it is where they live.",
        notes="Hire a real photographer for your first two finished projects. It is the single "
              "highest-return \u20b9[amount] you will spend in year one."),
    dict(
        key="catering", icon="\U0001f372", tag="Food", title="Catering or tiffin service",
        blurb="Built entirely on the second order, which depends on things that happen in the kitchen, not the marketing.",
        product="[Your kitchen] \u2014 [daily tiffin / event catering] for [area], [cuisine]",
        stage="Planning", budget=25000,
        goal="Sixty daily subscribers, or six events a month, by day 90 \u2014 with under 10% "
             "cancelling in month two. The cancellation rate is the only number that tells you "
             "whether the food is actually good.",
        target_market="For tiffin: working people and students 22\u201335 living away from home, "
                      "who decide in week one and then stop thinking about it for a year. For "
                      "events: families planning three to eight weeks out who will taste before "
                      "they book and will ask three people about you.",
        positioning="Home food that does not get boring. The menu rotates and is published a week "
                    "ahead \u2014 the commonest reason people leave a tiffin service is not bad "
                    "food, it is the same food.",
        pricing="\u20b9[amount] a month for daily, \u20b9[amount] per head for events, with a "
                "one-week trial rather than a discount. People who take a trial and stay are worth "
                "four times the people a discount brings.",
        channels="WhatsApp for orders, the weekly menu and the payment reminder \u2014 this trade "
                 "runs on WhatsApp and little else. Instagram for the food and the kitchen. "
                 "Hostel, PG and office noticeboards reach the exact people who need you.",
        risks="FSSAI registration is required and you will be asked for it. One food-safety "
              "incident ends the business. Delivery timing slipping past the lunch hour loses "
              "subscribers faster than any complaint about taste.",
        notes="Publish next week's menu every Friday. It is the cheapest thing on this list and it "
              "is what stops the drift in month three."),
]

BY_KEY = {p["key"]: p for p in PLANS}

# The gtm_plans columns a template fills. Everything else on the record is left for the person.
FIELDS = ("product", "stage", "goal", "target_market", "positioning", "pricing", "channels",
          "budget", "risks", "notes")


def for_industry(industry):
    """(mine, rest) — the templates that lead with this industry, then everything else.

    A business is not only its industry: a cafe owner may well want the subscription-box plan.
    So nothing is ever hidden, only ordered.
    """
    ind = (industry or "").strip().lower()
    mine = [p for p in PLANS if ind in FOR.get(p["key"], ())]
    rest = [p for p in PLANS if p not in mine]
    return mine, rest


def record(key, ws_name=""):
    """The gtm_plans row for one template, ready to insert. Returns None for an unknown key."""
    p = BY_KEY.get(key)
    if not p:
        return None
    row = {f: p[f] for f in FIELDS if f in p}
    row["name"] = p["title"]
    return row
