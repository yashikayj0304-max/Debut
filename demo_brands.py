"""The sample businesses behind each industry's demo workspace.

Three demos were written by hand - Chai & Co, Studio Neon, Riya Creates - and they read like real
accounts. Every other industry got a workspace called "Sample D2C" or "Sample Hospitality", filled
with the industry's generic idea list and the same stock caption on all nine posts: "Hook first,
then the story." A visitor who picks their own industry on the landing page is shown that one, so
the demo meant to win them over is the only one that looks unfinished.

Each entry here is an invented business - the workspace name always carries "(demo)" - with posts
that could only belong to that business. The industry idea lists in `industries.py` stay general,
because real customers see those; these are for the demo alone.

POSTS: (title, channel, format, caption). The seeder takes them in order and dates them around
today, so the first few read as already published.
"""

BRANDS = {
    "d2c": dict(
        name="Brightleaf Skincare", blurb="a D2C skincare brand",
        posts=[
            ("Every ingredient in our serum, named and explained", "Instagram", "Carousel",
             "Ten percent vitamin C, no fragrance, and nothing we cannot pronounce. Swipe for the full list."),
            ("Sneha's skin, 3 weeks apart - with her permission", "Instagram", "Reel / Short",
             "She sent us these herself. No filter, same bathroom light, three weeks between them."),
            ("Why we stopped using fragrance", "Instagram", "Post",
             "It made the serum smell nicer and made sensitive skin worse. The choice was not hard."),
            ("Serum or moisturiser first? The order that matters", "Instagram", "Reel / Short",
             "Thinnest to thickest. That is the whole rule, and most of us get it backwards."),
            ("What a batch looks like before it ships", "Instagram", "Story",
             "Four hundred bottles, labelled by hand, going out on Thursday."),
        ]),
    "hospitality": dict(
        name="The Copper Table", blurb="a neighbourhood café",
        posts=[
            ("Sunday brunch: what is on the counter this week", "Instagram", "Carousel",
             "Akki roti, three chutneys, and the baked eggs people keep asking us to bring back."),
            ("The quiet room, and when it is actually quiet", "Instagram", "Post",
             "Weekdays before noon. Plug points along the left wall. Nobody will rush you."),
            ("Our chef at the market, 6am", "Instagram", "Reel / Short",
             "He picks the vegetables himself. It is the least glamorous part of the job and the one that decides the menu."),
            ("Booking for the weekend opens Thursday", "WhatsApp", "Post",
             "Reply with a date and a headcount and we will hold the table."),
            ("Kids eat free under six, and here is why", "Instagram", "Post",
             "Because a family that can relax over lunch stays for dessert."),
        ]),
    "fmcg": dict(
        name="Masala Mill Foods", blurb="a packaged snacks maker",
        posts=[
            ("Roasted, not fried - what that changes", "Instagram", "Carousel",
             "Less oil, more crunch, and a pack that does not go soft by Wednesday."),
            ("We print the roast date, not just the expiry", "Instagram", "Post",
             "You should be allowed to know how old your snack is."),
            ("Find us near you: send your pin code", "WhatsApp", "Post",
             "Four thousand stores and counting. Tell us where you are and we will name the closest."),
            ("Eleven years, one recipe", "Instagram", "Reel / Short",
             "We have changed the pack four times and the masala never once."),
            ("The festive carton is back", "Instagram", "Post",
             "Twelve packs, one box, and it works out cheaper per gram than buying them one at a time."),
        ]),
    "saas": dict(
        name="ClinicDesk", blurb="billing software for clinics",
        posts=[
            ("What the paper register is costing you a month", "LinkedIn", "Post",
             "We added it up across 40 clinics: roughly 19 hours of front-desk time. Here is the working."),
            ("A clinic that stopped keeping two records", "LinkedIn", "Article",
             "Dr Kapoor's front desk ran the register and the software side by side for two weeks, then stopped."),
            ("Your old data comes with you", "LinkedIn", "Post",
             "Send the Tally or Excel export. We do the import ourselves, in the first week, at no cost."),
            ("GST invoices without the Thursday evening panic", "YouTube", "Video",
             "Four minutes on how the month-end filing actually works in ClinicDesk."),
            ("What we shipped this month", "Email", "Newsletter",
             "Offline mode, faster search, and the appointment reminder nine of you asked for."),
        ]),
    "realestate": dict(
        name="Palmgrove Properties", blurb="a residential developer",
        posts=[
            ("We show you the actual floor, not a model flat", "Instagram", "Reel / Short",
             "Unfinished walls and all. You should see what you are buying."),
            ("41 of 60 booked: what is still available", "Instagram", "Carousel",
             "Two 2BHKs facing the park, one 3BHK on the ninth."),
            ("The RERA page, not the brochure", "Instagram", "Post",
             "Here is the registration number. Look it up before you believe any of us."),
            ("What is actually included in the price", "YouTube", "Video",
             "Covered parking, club membership, and the three charges that are not included."),
            ("Visit on a weekday to see the traffic honestly", "Instagram", "Story",
             "Sunday morning tells you nothing about the school run."),
        ]),
    "education": dict(
        name="Sharp Minds Academy", blurb="a coaching institute",
        posts=[
            ("63 selections, and what the other students did next", "Instagram", "Carousel",
             "The number nobody posts is the one that tells you whether a place is honest."),
            ("A real test report, with the parent's permission", "Instagram", "Post",
             "This is what you get every week. Not a rank, a list of what went wrong."),
            ("Why we cap the batch at 25", "YouTube", "Video",
             "Because the doubt hour stops working somewhere around forty."),
            ("Free demo class this Saturday", "WhatsApp", "Post",
             "Come and sit through a real one. Bring your child."),
            ("Missed a class? It is still there", "Instagram", "Story",
             "Every session is recorded and stays open until the exam."),
        ]),
    "healthcare": dict(
        name="Arogya Labs", blurb="a diagnostics chain",
        posts=[
            ("Your report, explained by a doctor - not just a PDF", "Instagram", "Post",
             "The call is included. Nobody should have to google their own blood work."),
            ("Do I need to fast? The honest answer", "Instagram", "Carousel",
             "For this panel, 10 to 12 hours. Water is fine. That is why we collect at 6:30am."),
            ("Home collection, 7am to report by lunch", "Instagram", "Reel / Short",
             "Ramesh booked at nine the night before."),
            ("What NABL accreditation actually means", "YouTube", "Video",
             "Three minutes on why the lab matters more than the price."),
            ("Family package: four people, one visit", "WhatsApp", "Post",
             "One collection slot, four reports. Reply with the names and ages."),
        ]),
    "fashion": dict(
        name="Bagru & Thread", blurb="a hand-block clothing label",
        posts=[
            ("The women who print your kurta", "Instagram", "Reel / Short",
             "Fourteen of them, in Bagru. Paid per piece, not per day."),
            ("No two are identical, and that is the point", "Instagram", "Carousel",
             "Hand-block printing leaves small differences. We stopped apologising for them."),
            ("Will the colour run? Yes, a little, the first time", "Instagram", "Post",
             "Natural dye does that. Cold wash separately once and it settles."),
            ("Sizes XS to 5XL, measured properly", "Instagram", "Carousel",
             "Measure a kurta you already own, not yourself. The chart is in the last slide."),
            ("Festive drop goes live Friday", "Instagram", "Story",
             "Twelve pieces per print. When they are gone that print is done."),
        ]),
    "fintech": dict(
        name="Paisa Pilot", blurb="an investing app",
        posts=[
            ("What happens if you stop your SIP", "Instagram", "Carousel",
             "Nothing is charged and nothing is lost. We would rather you knew that before you start."),
            ("Direct plans only - here is what that saves you", "LinkedIn", "Post",
             "No commission comes out of your return. Over twenty years that is not a small number."),
            ("Start at ₹500 and leave it alone", "Instagram", "Reel / Short",
             "The second half of that sentence is the hard part."),
            ("The fee, before you invest, not after", "Instagram", "Post",
             "Every screen shows it. It should not be a thing we are proud of, but here we are."),
            ("Six months of expenses first, then this", "Instagram", "Post",
             "An emergency fund is boring and it is the only thing that makes investing safe."),
        ]),
    "agency": dict(
        name="Northlight Studio", blurb="a marketing agency",
        posts=[
            ("The month's plan lands on the 25th, every month", "LinkedIn", "Post",
             "Eleven clients, three years average stay, and not one of them has had to chase us for it."),
            ("We show the numbers even when they are bad", "LinkedIn", "Article",
             "A month where reach fell 18 percent, and what we changed because of it."),
            ("No lock-in. Thirty days' notice either way", "LinkedIn", "Post",
             "We would rather you stayed because it is working."),
            ("Ask us for a reference from a client who left", "LinkedIn", "Post",
             "That is the one worth calling."),
            ("What 20 pieces a month actually looks like", "Instagram", "Carousel",
             "Sixteen posts, four reels, and the two weeks of planning nobody sees."),
        ]),
    "personal_brand": dict(
        name="Aarav Writes", blurb="a solo creator",
        posts=[
            ("My 3-step method, on one real example", "LinkedIn", "Article",
             "A CV that was getting no replies, and the three changes that fixed it."),
            ("I reviewed a reader's portfolio page", "YouTube", "Video",
             "With their permission. What worked, what I would cut, and why."),
            ("I will say no if I cannot help you", "LinkedIn", "Post",
             "Two calls declined this month. Both were better off elsewhere."),
            ("Send the CV two days before the call", "Instagram", "Story",
             "So I can read it properly instead of skimming while we talk."),
            ("Four hundred calls in, here is what repeats", "LinkedIn", "Post",
             "Almost nobody has a problem with their experience. They have a problem describing it."),
        ]),
    "manufacturing": dict(
        name="Meghdoot Mills", blurb="a power-loom unit in Surat",
        posts=[("Forty thousand metres a month, and what that means for your order", "LinkedIn", "Post",
                "Capacity is the first thing a buyer asks and the last thing most mills publish."),
               ("Inside the unit: warp to folded piece", "Instagram", "Reel / Short",
                "Ninety seconds on the floor. No music, just the looms."),
               ("What we reject, and why", "Instagram", "Carousel",
                "Four faults we will not let out of the gate, photographed honestly."),
               ("Minimum order is 500 metres \u2014 here is why, and what we do for boutiques", "WhatsApp", "Post",
                "Setup cost on a loom is real. Say the number instead of making people ask."),
               ("Sampling in five days, dispatch in eighteen", "LinkedIn", "Post",
                "Dates we can keep, written down. A buyer plans their season around these."),
               ("This season's range, laid flat", "Instagram", "Carousel",
                "Eleven prints, photographed in daylight, with the code on each.")]),
    "b2b": dict(
        name="Precision Works", blurb="a machining supplier",
        posts=[
            ("Four years, not one rejected lot", "LinkedIn", "Post",
             "Our customer's purchase head said it better than we could."),
            ("Send a STEP file, get a quote in 48 hours", "LinkedIn", "Post",
             "A PDF drawing takes us a week. The file format really is the difference."),
            ("Inspection report with every lot", "LinkedIn", "Article",
             "What we measure, how often, and what we do when a piece is out."),
            ("We take the small runs other shops refuse", "LinkedIn", "Post",
             "A hundred pieces for a repeat part. The setup cost is the reason, and we will tell you what it is."),
            ("Tell us the tolerance that actually matters", "Email", "Newsletter",
             "Most drawings mark everything ±0.02. Marking the one surface that needs it costs you less."),
        ]),
    "retail": dict(
        name="Chaat Junction", blurb="a QSR chain",
        posts=[
            ("The family combo, and who it actually feeds", "Instagram", "Carousel",
             "Three to four people. Two mains, four breads. We have stopped rounding up."),
            ("Cooked after you order, not held under a lamp", "Instagram", "Reel / Short",
             "Twenty minutes. That is the trade and we think it is worth it."),
            ("Same price on the app as on the counter", "Instagram", "Post",
             "No app-only markup. We checked what everyone else was doing and decided against it."),
            ("Seven outlets, one recipe", "Instagram", "Post",
             "Same masala, same supplier, same person training every kitchen."),
            ("Order by 7pm on Friday to skip the wait", "WhatsApp", "Post",
             "After that it is a 40-minute kitchen, honestly."),
        ]),
    "startup": dict(
        name="Shiftly", blurb="an early-stage startup",
        posts=[
            ("What we shipped this Friday", "LinkedIn", "Post",
             "Recurring shifts, a faster week view, and the bug that logged everyone out on Sundays."),
            ("Founding users keep their price for life", "LinkedIn", "Post",
             "We will not quietly change that in a year. Putting it in writing is the point of this post."),
            ("1,200 on the waitlist. Here is the batch order", "Instagram", "Post",
             "Salons first, because that is who told us what to build."),
            ("It is not finished, and we would still like you to try it", "LinkedIn", "Article",
             "What works today, what does not, and what we are doing about the second list."),
            ("Your data exports any time, in one click", "Instagram", "Story",
             "Including the day you decide to leave."),
        ]),
}


def brand(key):
    """(name, blurb) for an industry's demo, or None if it has none."""
    b = BRANDS.get(key)
    return (b["name"], b["blurb"]) if b else None


def posts(key):
    """The demo's own posts, or [] to fall back to the industry's idea list."""
    b = BRANDS.get(key)
    return list(b["posts"]) if b else []
