"""Campaign templates that actually build something.

The Templates page used to be six cards that linked to the sign-up form and nothing else: it promised
"it opens ready to edit" and then opened nothing. A template here is a real plan - a campaign, a set of
dated posts and the tasks around them - that lands on the calendar in one tap, counted in days from the
date the person picks (Diwali, the sale weekend, launch day).

Each item is (day_offset, kind, title, channel, format). A negative offset is before the big day, 0 is
the day itself, positive is after. Kinds: "post" becomes a content item, "task" becomes a to-do.
"""

PLAYBOOKS = [
    dict(
        key="diwali", icon="🪔", title="Diwali campaign", tag="Festive",
        desc="Three weeks of gifting, offers and a countdown, ending on the day itself.",
        anchor="The date of Diwali",
        items=[
            (-21, "task", "Decide the Diwali offer and the last order date", "", ""),
            (-18, "post", "Diwali is coming: here is what we are making", "Instagram", "Reel / Short"),
            (-14, "post", "The gift box, unwrapped", "Instagram", "Carousel"),
            (-12, "task", "Shoot the gifting photos", "", ""),
            (-10, "post", "Gifting guide: what to pick for whom", "Instagram", "Carousel"),
            (-7, "post", "Early-bird price ends this week", "WhatsApp", "Post"),
            (-5, "post", "Behind the scenes: packing the orders", "Instagram", "Story"),
            (-3, "post", "Last day to order for Diwali delivery", "Instagram", "Post"),
            (-1, "post", "Final reminder: orders close tonight", "WhatsApp", "Post"),
            (0, "post", "Happy Diwali from all of us", "Instagram", "Post"),
            (3, "task", "Count what sold, and what people asked for", "", ""),
        ],
    ),
    dict(
        key="launch", icon="🚀", title="Product launch in 30 days", tag="Launch",
        desc="Teasers, launch day, the follow-up push and an honest results check.",
        anchor="Launch day",
        items=[
            (-30, "task", "Write the one sentence that says what this is", "", ""),
            (-21, "post", "Something is coming: the problem we kept hearing", "Instagram", "Reel / Short"),
            (-14, "post", "A first look, without the full reveal", "Instagram", "Carousel"),
            (-10, "task", "Line up three people to try it early", "", ""),
            (-7, "post", "How we made it, and what we changed twice", "Instagram", "Reel / Short"),
            (-3, "post", "Launching on Friday. Here is what to expect", "Instagram", "Story"),
            (0, "post", "It's live", "Instagram", "Post"),
            (0, "post", "It's live: the longer story", "LinkedIn", "Post"),
            (2, "post", "The first people to try it, in their words", "Instagram", "Carousel"),
            (7, "post", "The three questions everyone asked in week one", "Instagram", "Carousel"),
            (14, "task", "Check the numbers: what worked, what to fix", "", ""),
        ],
    ),
    dict(
        key="sale", icon="🛍️", title="Sale weekend", tag="Sales",
        desc="A short, sharp push: tease, open, remind, last call.",
        anchor="The first day of the sale",
        items=[
            (-10, "task", "Set the discount, the rules and the end time", "", ""),
            (-7, "post", "Save the date: the sale starts Friday", "Instagram", "Story"),
            (-3, "post", "What's going on sale, and what isn't", "Instagram", "Carousel"),
            (-1, "post", "Tomorrow. Set an alarm", "WhatsApp", "Post"),
            (0, "post", "The sale is open", "Instagram", "Post"),
            (1, "post", "What people are picking up most", "Instagram", "Story"),
            (2, "post", "Last few hours", "Instagram", "Reel / Short"),
            (2, "post", "Last call: ends at midnight", "WhatsApp", "Post"),
            (4, "task", "Log the sales numbers and the best seller", "", ""),
        ],
    ),
    dict(
        key="reels", icon="🎬", title="Reels batch week", tag="Content",
        desc="Plan, shoot and schedule ten reels in one go, then post two a week.",
        anchor="The day you shoot",
        items=[
            (-3, "task", "Pick ten hooks and write them on one page", "", ""),
            (-1, "task", "Set up the light and charge everything", "", ""),
            (0, "task", "Shoot all ten in one sitting", "", ""),
            (2, "post", "Reel 1: the mistake everyone makes", "Instagram", "Reel / Short"),
            (5, "post", "Reel 2: how it's actually made", "Instagram", "Reel / Short"),
            (9, "post", "Reel 3: answering your most-asked question", "Instagram", "Reel / Short"),
            (12, "post", "Reel 4: a day here, start to finish", "Instagram", "Reel / Short"),
            (16, "post", "Reel 5: before and after", "Instagram", "Reel / Short"),
            (19, "post", "Reel 6: three things worth knowing", "Instagram", "Reel / Short"),
            (23, "post", "Reel 7: a customer tells it", "Instagram", "Reel / Short"),
            (26, "post", "Reel 8: what we refuse to compromise on", "Instagram", "Reel / Short"),
        ],
    ),
    dict(
        key="collab", icon="🤝", title="Creator collaboration", tag="Creators",
        desc="Brief, agree, post and measure, with the chasing built in.",
        anchor="The day their post goes up",
        items=[
            (-21, "task", "Shortlist five creators and check their real engagement", "", ""),
            (-18, "task", "Send the brief: deliverables, dates, usage rights, fee", "", ""),
            (-12, "task", "Ship the product or book the shoot", "", ""),
            (-7, "task", "Approve their draft", "", ""),
            (-2, "post", "Tease the collab without naming them", "Instagram", "Story"),
            (0, "post", "Our collab with them is live", "Instagram", "Post"),
            (1, "post", "Reshare their reel to our story", "Instagram", "Story"),
            (7, "task", "Pay the invoice", "", ""),
            (10, "task", "Log reach, saves and sales, and decide about next time", "", ""),
        ],
    ),
    dict(
        key="newsletter", icon="📬", title="Newsletter launch", tag="Email",
        desc="Name it, line up the first four issues, and get people to sign up.",
        anchor="The day the first issue goes out",
        items=[
            (-14, "task", "Name it and write what each issue will promise", "", ""),
            (-10, "task", "Put the sign-up form on your link page", "", ""),
            (-7, "post", "Starting a newsletter: here is what will be in it", "Instagram", "Post"),
            (-3, "post", "Last chance to be on the first issue's list", "Instagram", "Story"),
            (0, "post", "Issue 1", "Email", "Newsletter"),
            (7, "post", "Issue 2", "Email", "Newsletter"),
            (14, "post", "Issue 3", "Email", "Newsletter"),
            (21, "post", "Issue 4", "Email", "Newsletter"),
            (24, "task", "Check open rates and cut whatever nobody reads", "", ""),
        ],
    ),
    dict(
        key="openweek", icon="🎉", title="New shop or branch opening", tag="Launch",
        desc="Build the queue before the doors open, then keep them coming back.",
        anchor="Opening day",
        items=[
            (-21, "task", "Confirm the date, the hours and the opening offer", "", ""),
            (-14, "post", "We are opening here. The address and the date", "Instagram", "Post"),
            (-10, "post", "Watch the place come together", "Instagram", "Reel / Short"),
            (-7, "task", "Tell the neighbours and nearby businesses", "", ""),
            (-3, "post", "Opening on Saturday. First fifty get something", "WhatsApp", "Post"),
            (0, "post", "We're open", "Instagram", "Post"),
            (1, "post", "Day one, in pictures", "Instagram", "Carousel"),
            (7, "post", "A reason to come back this week", "WhatsApp", "Post"),
            (10, "task", "Ask the first customers for a review", "", ""),
        ],
    ),
    dict(
        key="winback", icon="💌", title="Win back quiet customers", tag="Sales",
        desc="A short, polite sequence for people who bought once and went quiet.",
        anchor="The day you send the first message",
        items=[
            (-5, "task", "Pull the list: bought once, nothing in 90 days", "", ""),
            (0, "post", "We missed you. Here is what's new since you were last here", "Email", "Newsletter"),
            (0, "task", "Message the top twenty personally, not as a blast", "", ""),
            (5, "post", "A small thank-you, just for you", "WhatsApp", "Post"),
            (12, "post", "Last nudge, then we'll leave you alone", "Email", "Newsletter"),
            (15, "task", "Count who came back, and ask two of them why", "", ""),
        ],
    ),

    # ---- The calendar a shop actually runs on -------------------------------------------------
    # Every one of these is anchored to a date the person picks, so none of them carries a year in
    # it and none of them goes stale. The festival calendar in festivals.py tells them which date
    # to pick; this file only says what to do around it. They are deliberately different shapes -
    # a courier deadline drives Raksha Bandhan, nine consecutive days drive Navratri, a markdown
    # ladder drives the clearance sale - because eighteen copies of the Diwali run would be worse
    # than having eight templates.

    dict(
        key="christmas", icon="🎄", title="Christmas gifting", tag="Festive",
        desc="Hampers, Secret Santa and a hard last-delivery date, counted back from the 25th.",
        anchor="25 December",
        items=[
            (-30, "task", "Decide the hampers, the price points and the last delivery date", "", ""),
            (-26, "task", "Confirm with your courier what date they stop guaranteeing delivery", "", ""),
            (-24, "post", "Christmas orders are open. Here is what we are making this year", "Instagram", "Post"),
            (-21, "post", "Inside the hamper, piece by piece", "Instagram", "Carousel"),
            (-18, "post", "Under ₹500, under ₹1,000, under ₹2,000: pick a budget", "Instagram", "Carousel"),
            (-15, "post", "Office Secret Santa sorted, in bulk", "LinkedIn", "Post"),
            (-14, "task", "Message last year's December customers before the rush", "", ""),
            (-12, "post", "Wrapping it the way we'd want ours wrapped", "Instagram", "Reel / Short"),
            (-9, "post", "Corporate orders: ten boxes or a hundred", "WhatsApp", "Post"),
            (-7, "post", "Last date for delivery anywhere in India is [date]", "Instagram", "Story"),
            (-5, "post", "Local delivery only from here on", "WhatsApp", "Post"),
            (-3, "post", "Walk in and pick one up today", "Instagram", "Story"),
            (-1, "post", "Open tomorrow till [time] for anyone who forgot", "Instagram", "Story"),
            (0, "post", "Merry Christmas from all of us here", "Instagram", "Post"),
            (2, "task", "Count the hampers sold and note which price point went first", "", ""),
        ],
    ),
    dict(
        key="newyear", icon="🎆", title="New Year: close one, open the next", tag="Festive",
        desc="A week looking back at the year, then a fresh-start offer that runs into January.",
        anchor="1 January",
        items=[
            (-12, "task", "Pull the year's numbers: best seller, busiest month, total orders", "", ""),
            (-10, "post", "Our year in nine pictures", "Instagram", "Carousel"),
            (-8, "post", "The thing we got wrong this year, and what we changed", "Instagram", "Post"),
            (-6, "post", "Thank you to the [number] of you who bought from us this year", "Instagram", "Story"),
            (-4, "post", "Open or closed? Our hours between the 31st and the 2nd", "WhatsApp", "Post"),
            (-1, "post", "See you next year", "Instagram", "Story"),
            (0, "post", "Happy New Year", "Instagram", "Post"),
            (2, "post", "What we are making in [year], and what we are stopping", "Instagram", "Carousel"),
            (5, "post", "New year, new [offer]: starts today, ends on the 31st", "Instagram", "Post"),
            (9, "post", "The resolution nobody keeps, and the one we can help with", "Instagram", "Reel / Short"),
            (16, "post", "Halfway through January. Offer ends in two weeks", "WhatsApp", "Post"),
            (28, "post", "Last three days of the January offer", "Instagram", "Story"),
            (32, "task", "Compare January with last January and write down one reason why", "", ""),
        ],
    ),
    dict(
        key="independence", icon="🇮🇳", title="Independence Day", tag="National",
        desc="Ten days on what you make here and who makes it, ending on the 15th.",
        anchor="15 August",
        items=[
            (-10, "task", "Decide the offer, and check nothing in it misuses the flag", "", ""),
            (-8, "post", "Made here, by these hands", "Instagram", "Reel / Short"),
            (-6, "post", "Where everything we sell actually comes from", "Instagram", "Carousel"),
            (-4, "post", "Meet the people who make it", "Instagram", "Post"),
            (-2, "post", "Independence Day offer: [what] from the 13th to the 15th", "WhatsApp", "Post"),
            (-1, "post", "Open all three days", "Instagram", "Story"),
            (0, "post", "Happy Independence Day", "Instagram", "Post"),
            (1, "post", "Thank you to everyone who came in over the weekend", "Instagram", "Story"),
            (3, "task", "Log the three-day sales and whether the offer was worth it", "", ""),
        ],
    ),
    dict(
        key="republic", icon="🎖️", title="Republic Day sale", tag="National",
        desc="A short, sale-led push over the long weekend, the way retail actually runs it.",
        anchor="26 January",
        items=[
            (-12, "task", "Set the discount, the stock to clear and the end time", "", ""),
            (-9, "post", "Republic Day sale: [discount] off from the 24th", "Instagram", "Post"),
            (-6, "post", "What's in the sale, and what we never discount", "Instagram", "Carousel"),
            (-3, "post", "Starts Friday. Here is the list to screenshot", "WhatsApp", "Post"),
            (-2, "post", "The sale is open", "Instagram", "Post"),
            (0, "post", "Happy Republic Day. Open today", "Instagram", "Story"),
            (1, "post", "Final day. Ends at midnight", "Instagram", "Reel / Short"),
            (3, "task", "Count the sale's numbers and the leftover stock", "", ""),
        ],
    ),
    dict(
        key="holi", icon="🎨", title="Holi", tag="Festive",
        desc="Two weeks of colour, with the before-and-after care people actually search for.",
        anchor="The day of Holi",
        items=[
            (-14, "task", "Decide the Holi range and the last order date for delivery", "", ""),
            (-12, "post", "Holi is on [date]. Here is what we have for it", "Instagram", "Post"),
            (-9, "post", "Before you play: how to protect your skin and hair", "Instagram", "Carousel"),
            (-7, "post", "Natural colours, and why we stock only these", "Instagram", "Reel / Short"),
            (-5, "post", "Orders close [date] for Holi delivery", "WhatsApp", "Post"),
            (-2, "post", "Picking up today or tomorrow? We are open till [time]", "Instagram", "Story"),
            (0, "post", "Happy Holi", "Instagram", "Post"),
            (1, "post", "After Holi: getting the colour out without wrecking your skin", "Instagram", "Carousel"),
            (4, "task", "Note what sold out and order more of it for next year", "", ""),
        ],
    ),
    dict(
        key="rakhi", icon="🪢", title="Raksha Bandhan", tag="Festive",
        desc="Gifting for a brother or sister, built backwards from the courier's cut-off.",
        anchor="The day of Raksha Bandhan",
        items=[
            (-21, "task", "Confirm the courier's last date for delivery across India", "", ""),
            (-18, "post", "Rakhi gifting is open. Shipping anywhere in India", "Instagram", "Post"),
            (-15, "post", "For a sister who [trait], for a brother who [trait]", "Instagram", "Carousel"),
            (-12, "post", "Add a handwritten note, free", "Instagram", "Story"),
            (-10, "post", "Shipping outside India? Order by [date]", "WhatsApp", "Post"),
            (-8, "post", "What we are packing today", "Instagram", "Reel / Short"),
            (-6, "post", "Last date for delivery anywhere in India is [date]", "Instagram", "Post"),
            (-3, "post", "Local pickup and same-day delivery only from now", "WhatsApp", "Post"),
            (-1, "post", "Open tomorrow for anyone who left it late", "Instagram", "Story"),
            (0, "post", "Happy Raksha Bandhan", "Instagram", "Post"),
            (3, "task", "Count how many shipped outside the city, and from where", "", ""),
        ],
    ),
    dict(
        key="eid", icon="🌙", title="Ramadan and Eid", tag="Festive",
        desc="A quiet month of iftar and preparation, then the gifting peak on Eid.",
        anchor="The day of Eid",
        items=[
            (-30, "task", "Decide the Ramadan range, the hours and the Eid gifting", "", ""),
            (-28, "post", "Ramadan Mubarak. Our hours through the month", "Instagram", "Post"),
            (-24, "post", "For iftar: what people order from us most", "Instagram", "Carousel"),
            (-18, "post", "Pre-order for the weekend, collect after Maghrib", "WhatsApp", "Post"),
            (-12, "post", "Eid gifting is open. Order by [date]", "Instagram", "Post"),
            (-8, "post", "Inside the Eid box", "Instagram", "Reel / Short"),
            (-5, "post", "Last orders for Eid delivery close [date]", "WhatsApp", "Post"),
            (-2, "post", "Open late tonight and tomorrow", "Instagram", "Story"),
            (0, "post", "Eid Mubarak from all of us", "Instagram", "Post"),
            (2, "post", "Thank you for a busy month", "Instagram", "Story"),
            (4, "task", "Note which Ramadan days were busiest and plan next year's hours", "", ""),
        ],
    ),
    dict(
        key="navratri", icon="💃", title="Navratri and Durga Puja", tag="Festive",
        desc="Nine consecutive days of content, one for each night, plus the run-up.",
        anchor="The first day of Navratri",
        items=[
            (-14, "task", "Decide the nine days: one colour, one look or one dish each", "", ""),
            (-10, "post", "Navratri starts [date]. Here is what we have planned", "Instagram", "Post"),
            (-7, "post", "The nine colours, and what we have in each", "Instagram", "Carousel"),
            (-4, "post", "Order before the 1st or queue with everyone else", "WhatsApp", "Post"),
            (-1, "post", "Starts tomorrow", "Instagram", "Story"),
            (0, "post", "Day 1", "Instagram", "Post"),
            (1, "post", "Day 2", "Instagram", "Story"),
            (2, "post", "Day 3", "Instagram", "Story"),
            (3, "post", "Day 4", "Instagram", "Reel / Short"),
            (4, "post", "Day 5", "Instagram", "Story"),
            (5, "post", "Day 6", "Instagram", "Story"),
            (6, "post", "Day 7", "Instagram", "Reel / Short"),
            (7, "post", "Day 8: Ashtami", "Instagram", "Post"),
            (8, "post", "Day 9", "Instagram", "Story"),
            (9, "post", "Happy Dussehra", "Instagram", "Post"),
            (12, "task", "Which of the nine days actually sold? Keep those for next year", "", ""),
        ],
    ),
    dict(
        key="ganesh", icon="🐘", title="Ganesh Chaturthi", tag="Festive",
        desc="Eleven days from the first day to visarjan, with the eco-idol question answered.",
        anchor="The first day of Ganesh Chaturthi",
        items=[
            (-12, "task", "Decide the range, and whether you are stocking clay idols", "", ""),
            (-9, "post", "Ganesh Chaturthi starts [date]. What we have ready", "Instagram", "Post"),
            (-6, "post", "Clay or plaster: what actually dissolves, and what doesn't", "Instagram", "Carousel"),
            (-3, "post", "Pre-order for the first day", "WhatsApp", "Post"),
            (0, "post", "Ganpati Bappa Morya", "Instagram", "Post"),
            (1, "post", "Modaks, made this morning", "Instagram", "Reel / Short"),
            (4, "post", "The decorations people are putting up", "Instagram", "Story"),
            (7, "post", "Still open through the week", "WhatsApp", "Post"),
            (10, "post", "Visarjan today. Thank you for a lovely eleven days", "Instagram", "Post"),
            (13, "task", "Count the eleven days and note the two that mattered", "", ""),
        ],
    ),
    dict(
        key="sankranti", icon="🪁", title="Pongal, Makar Sankranti and Lohri", tag="Festive",
        desc="The harvest week, named the way your own customers name it.",
        anchor="The main day where your customers are",
        items=[
            (-10, "task", "Check what your customers call it, and use that name, not all three", "", ""),
            (-8, "post", "The harvest week is here. What we have made for it", "Instagram", "Post"),
            (-6, "post", "Til, gur, rice, sugarcane: what goes into each", "Instagram", "Carousel"),
            (-4, "post", "Order by [date] so it reaches you in time", "WhatsApp", "Post"),
            (-2, "post", "Packing them this morning", "Instagram", "Reel / Short"),
            (0, "post", "Happy [festival name]", "Instagram", "Post"),
            (1, "post", "Still open today and tomorrow", "Instagram", "Story"),
            (4, "task", "Note which region ordered most and plan next year around it", "", ""),
        ],
    ),
    dict(
        key="onam", icon="🌼", title="Onam", tag="Festive",
        desc="Ten days to Thiruvonam, built around the sadya and the pookalam.",
        anchor="Thiruvonam",
        items=[
            (-14, "task", "Decide the Onam range and whether you are taking sadya orders", "", ""),
            (-11, "post", "Onam starts with Atham on [date]. Here is our plan", "Instagram", "Post"),
            (-9, "post", "The pookalam, day by day", "Instagram", "Carousel"),
            (-6, "post", "Sadya orders open. [Number] of us, [number] dishes", "WhatsApp", "Post"),
            (-4, "post", "What goes on the leaf, and in what order", "Instagram", "Carousel"),
            (-2, "post", "Last orders for Thiruvonam close tonight", "Instagram", "Story"),
            (0, "post", "Happy Onam", "Instagram", "Post"),
            (1, "post", "Yesterday, in pictures", "Instagram", "Story"),
            (4, "task", "Count the sadya orders and what you ran short of", "", ""),
        ],
    ),
    dict(
        key="valentine", icon="💐", title="Valentine's week", tag="Festive",
        desc="The seven named days, one post each, ending on the 14th.",
        anchor="14 February",
        items=[
            (-21, "task", "Decide the range, the price points and the delivery window", "", ""),
            (-14, "post", "Valentine's week starts [date]. Order early, it gets busy", "Instagram", "Post"),
            (-10, "post", "Under ₹500, under ₹1,500, and the one worth saving for", "Instagram", "Carousel"),
            (-7, "post", "Rose Day", "Instagram", "Story"),
            (-6, "post", "Propose Day", "Instagram", "Story"),
            (-5, "post", "Chocolate Day", "Instagram", "Post"),
            (-4, "post", "Teddy Day", "Instagram", "Story"),
            (-3, "post", "Promise Day", "Instagram", "Story"),
            (-2, "post", "Hug Day", "Instagram", "Story"),
            (-1, "post", "Kiss Day. Last date for delivery tomorrow", "Instagram", "Post"),
            (0, "post", "Happy Valentine's Day", "Instagram", "Post"),
            (1, "post", "For everyone who forgot: we are open today too", "WhatsApp", "Post"),
            (3, "task", "Count which of the seven days actually sold anything", "", ""),
        ],
    ),
    dict(
        key="mothersday", icon="💗", title="Mother's Day", tag="Festive",
        desc="Gifting led by your customers' own stories, not by stock photos.",
        anchor="Mother's Day",
        items=[
            (-21, "task", "Decide the gifting range and the last delivery date", "", ""),
            (-18, "post", "Tell us one thing your mother taught you. We'll share the best ones", "Instagram", "Story"),
            (-14, "post", "What people are picking for their mothers this year", "Instagram", "Carousel"),
            (-11, "post", "Your stories, in her words and yours", "Instagram", "Carousel"),
            (-8, "post", "Gift wrapped, with your note inside, free", "Instagram", "Post"),
            (-5, "post", "Order by [date] for Sunday delivery", "WhatsApp", "Post"),
            (-2, "post", "Last pickup day is tomorrow", "Instagram", "Story"),
            (0, "post", "Happy Mother's Day", "Instagram", "Post"),
            (3, "task", "Save the best customer stories for next year", "", ""),
        ],
    ),
    dict(
        key="womensday", icon="✊", title="International Women's Day", tag="National",
        desc="Credit the women who run the business, without turning the day into a discount.",
        anchor="8 March",
        items=[
            (-12, "task", "Decide what you will actually say, and whether a discount belongs here at all", "", ""),
            (-9, "post", "The women who make this place work, by name", "Instagram", "Carousel"),
            (-6, "post", "One of them, in her own words", "Instagram", "Reel / Short"),
            (-4, "post", "Where our money goes: the women-run suppliers we buy from", "LinkedIn", "Post"),
            (-1, "post", "What we are doing tomorrow, and why", "Instagram", "Story"),
            (0, "post", "Happy International Women's Day", "Instagram", "Post"),
            (4, "task", "Ask the team whether that felt honest, and fix it for next year", "", ""),
        ],
    ),
    dict(
        key="wedding", icon="💍", title="Wedding season", tag="Sales",
        desc="Ten weeks of enquiries, not discounts: the long sell for anything wedding-sized.",
        anchor="The start of your wedding season",
        items=[
            (-21, "task", "Set the packages, the booking amount and how many slots you can take", "", ""),
            (-14, "post", "Wedding season bookings are open. [Number] slots this season", "Instagram", "Post"),
            (-7, "post", "Last season's work, start to finish", "Instagram", "Carousel"),
            (0, "post", "What a booking with us actually includes", "Instagram", "Carousel"),
            (4, "task", "Reply to every enquiry within a day, with a price", "", ""),
            (7, "post", "A real one, from the first call to the last day", "Instagram", "Reel / Short"),
            (14, "post", "What couples ask us most, answered", "Instagram", "Carousel"),
            (21, "post", "Behind the scenes on a [day of the week] wedding", "Instagram", "Story"),
            (28, "post", "Half our slots are gone. Here is what's left", "WhatsApp", "Post"),
            (35, "task", "Chase every enquiry that went quiet, once", "", ""),
            (42, "post", "Two couples, two very different budgets", "Instagram", "Carousel"),
            (56, "post", "Booking for next season opens [month]", "Instagram", "Post"),
            (63, "task", "Count enquiries, bookings and where each one came from", "", ""),
        ],
    ),
    dict(
        key="eoss", icon="🏷️", title="End of season clearance", tag="Sales",
        desc="A markdown ladder over three weeks: 30, then 50, then everything must go.",
        anchor="The first day of the clearance",
        items=[
            (-10, "task", "List what is actually old stock, and the floor price for each", "", ""),
            (-7, "post", "Clearance starts [date]. Everything old has to go", "Instagram", "Post"),
            (-3, "post", "What's going in, and what is staying full price", "Instagram", "Carousel"),
            (-1, "post", "Tomorrow, 11am", "WhatsApp", "Post"),
            (0, "post", "30% off everything in the clearance", "Instagram", "Post"),
            (3, "post", "What's already gone, and what's left in your size", "Instagram", "Story"),
            (7, "post", "Now 50% off. Same stock, lower price", "Instagram", "Post"),
            (10, "post", "The last of the [category]", "Instagram", "Story"),
            (14, "post", "Final week. Everything must go", "WhatsApp", "Post"),
            (18, "post", "Last two days", "Instagram", "Reel / Short"),
            (20, "post", "Closes tonight. Back to full price tomorrow", "Instagram", "Story"),
            (23, "task", "Count what cleared, what didn't, and stop buying that", "", ""),
        ],
    ),
    dict(
        key="monsoon", icon="🌧️", title="Monsoon", tag="Seasonal",
        desc="Six weeks of rain: what it does to your product, and what people need because of it.",
        anchor="The week the rain usually starts",
        items=[
            (-7, "task", "Decide the monsoon range and what you will say about delivery delays", "", ""),
            (-3, "post", "The rain is coming. What we have ready for it", "Instagram", "Post"),
            (0, "post", "Looking after your [product] through the monsoon", "Instagram", "Carousel"),
            (5, "post", "Deliveries may run a day late this month. Here is why", "WhatsApp", "Post"),
            (9, "post", "What people buy from us when it rains", "Instagram", "Reel / Short"),
            (16, "post", "A rainy day in the shop", "Instagram", "Story"),
            (23, "post", "Monsoon offer: [what], while it lasts", "Instagram", "Post"),
            (30, "post", "Still raining. Still open", "Instagram", "Story"),
            (38, "task", "Count the wet weeks against the dry ones and plan next year's stock", "", ""),
        ],
    ),
    dict(
        key="summer", icon="☀️", title="Summer", tag="Seasonal",
        desc="Six weeks of heat and holidays: what people want when nobody wants to go outside.",
        anchor="The week the heat usually sets in",
        items=[
            (-10, "task", "Decide the summer range and whether your hours should change", "", ""),
            (-5, "post", "What we have for the hot months", "Instagram", "Post"),
            (0, "post", "Our hours through the summer", "WhatsApp", "Post"),
            (6, "post", "Keeping your [product] from suffering in this heat", "Instagram", "Carousel"),
            (13, "post", "School holidays: what to do with them all day", "Instagram", "Reel / Short"),
            (20, "post", "Going away? Order before you leave", "Instagram", "Story"),
            (27, "post", "Summer offer, until it cools down", "Instagram", "Post"),
            (34, "post", "The one thing everyone has bought this summer", "Instagram", "Carousel"),
            (42, "task", "Note the hottest fortnight's sales and stock for it next year", "", ""),
        ],
    ),
    dict(
        key="backtoschool", icon="🎒", title="Back to school", tag="Seasonal",
        desc="The fortnight parents buy everything in, built around the first day back.",
        anchor="The first day of the school year",
        items=[
            (-21, "task", "Check stock on everything a parent buys in one trip", "", ""),
            (-18, "post", "School reopens [date]. Here is the list", "Instagram", "Carousel"),
            (-14, "post", "Everything for [class] in one go", "WhatsApp", "Post"),
            (-10, "post", "Order now and skip the queue next week", "Instagram", "Post"),
            (-7, "post", "Open late all this week", "Instagram", "Story"),
            (-3, "post", "Last weekend before school. We are open both days", "WhatsApp", "Post"),
            (0, "post", "First day back. Good luck to everyone", "Instagram", "Post"),
            (5, "post", "Forgot something? Still here", "Instagram", "Story"),
            (9, "task", "Note what ran out and order more of it a fortnight earlier next year", "", ""),
        ],
    ),
]

BY_KEY = {p["key"]: p for p in PLAYBOOKS}

# The order the groups are shown in, and what each group is for. With twenty-five templates a flat
# list is a long scroll on a phone, so the gallery groups them and the chips filter. A tag that is
# not named here still shows, in a group of its own at the end - adding a template never hides it.
TAG_ORDER = ["Festive", "National", "Seasonal", "Launch", "Sales", "Content", "Creators", "Email"]


def grouped(books=None):
    """[(tag, [templates]), ...] in TAG_ORDER, unknown tags last, empty groups dropped."""
    books = PLAYBOOKS if books is None else books
    seen = []
    for p in books:
        if p["tag"] not in seen:
            seen.append(p["tag"])
    order = [t for t in TAG_ORDER if t in seen] + [t for t in seen if t not in TAG_ORDER]
    return [(t, [p for p in books if p["tag"] == t]) for t in order]


def summary(p):
    """How many posts and tasks a template will create, and how long it runs."""
    items = p.get("items") or []
    posts = sum(1 for i in items if i[1] == "post")
    tasks = sum(1 for i in items if i[1] == "task")
    span = (max(i[0] for i in items) - min(i[0] for i in items)) if items else 0
    return posts, tasks, span
