"""Hand-picked headlines, shown on Live news above the live feeds.

Why this exists: the Pulse page pulls RSS, and a feed can be slow, rate-limited or blocked by a
host's network. When that happens the page should still be worth opening, so these are kept by hand
and rendered first, every time, with the date they were checked.

Keeping it current is a weekly job and the date below is the honest record of when it was last done.
`stale_days()` says how old it is and the Live news page says so on the page itself, because a
six-week-old "latest" list is worse than an empty one: it looks current and is not.

Checked 16 December 2026. Sources are named on every item and each carries its own date, because
several of these are mid-flight — a Google update that is announced but has not started is a
different thing from one that has finished, and a shopkeeper planning a January campaign needs to
know which.
"""
import datetime as dt

AS_OF = "16 Dec 2026"
AS_OF_DATE = dt.date(2026, 12, 16)


def stale_days(today=None):
    """How many days since this list was last checked by a person."""
    return ((today or dt.date.today()) - AS_OF_DATE).days


SNAPSHOT = [
    # ---------------------------------------------------------------- India first: these decide budgets
    dict(title="ASCI's labelling rules for AI-generated content in ads take effect this month",
         url="https://indiantelevision.com/mam/from-agency-consolidation-to-ai-how-indian-advertising-evolved-in-2026/",
         source="Indian Television", category="Industry", date="effective mid-Dec 2026",
         summary="ASCI's Guidelines for Responsible Labelling of Synthetically Generated Content cover synthetic influencers, digitally replicated voices or likenesses, and fabricated events and settings. Published 17 September and effective three months later. Sources differ on the exact day — one reports 17 December, another notes ASCI printed no calendar date and reads it as the second half of December — so if you run AI-made creative or an AI voiceover, label it now rather than wait for a date."),
    dict(title="Digital ad costs in India rose up to 11.4%, faster than TV",
         url="https://bestmediainfo.com/mediainfo/advertising/top-advertising-marketing-and-media-news-headlines-of-today-december-4-2026-12864633",
         source="BestMediaInfo / WARC", category="Industry", date="4 Dec 2026",
         summary="Social CPMs in India rose 10.2% against 7.1% for linear TV. The same budget buys fewer impressions than last year, so plan January spend on a higher cost per reach rather than last year's numbers."),
    dict(title="India's ad market to grow 13.4% in 2027, reaching about $26 billion",
         url="https://theexecutionissue.substack.com/p/the-ad-week-14-december-2026",
         source="WPP Media, This Year Next Year", category="Industry", date="14 Dec 2026",
         summary="2026 growth of 11.1% takes India to roughly ₹2 lakh crore. Retail media is forecast to grow 30% in both years and digital out-of-home grew 74% in 2026 — the growth is not spread evenly, and the fast parts are where a small budget still buys attention."),
    dict(title="ASCI asks the government to extend the TV Advertising Code to digital and connected TV",
         url="https://theexecutionissue.substack.com/p/the-ad-week-14-december-2026",
         source="The Ad Week", category="Industry", date="14 Dec 2026",
         summary="A request to bring the Cable Television Networks Rules, 1994 advertising code to digital platforms including CTV. Nothing has changed yet, but it points at where disclosure rules are heading."),

    # ---------------------------------------------------------------- Google: what actually changed
    dict(title="Google's December spam update has finished; the core update still has not started",
         url="https://businessdaduk.com/2026/12/14/seo-ppc-digital-marketing-news-4-december-to-13-december-2026/",
         source="Business Dad UK", category="SEO / Search", date="8–14 Dec 2026",
         summary="The spam update ran 8–9 December, global and broad, in about 28 hours, with no target named. The core update Google preannounced on 24 November had still not begun as of 14 December. If rankings moved last week it was the spam update, not the core one — and the core one is still ahead of you."),
    dict(title="Performance Max now pulls images from your landing pages by default",
         url="https://www.pagetrafficbuzz.com/weekly-digital-marketing-news-round-up-4th-december-2026/29244/",
         source="PageTraffic Buzz", category="Ads", date="from 4 Dec 2026",
         summary="New Performance Max campaigns automatically enable landing page image extraction, even where Dynamic Images is switched off at account level. Worth checking what it picked: the image it chooses is the one customers will see."),
    dict(title="Exact and phrase keywords can now show in AI Overviews and AI Mode",
         url="https://www.jxtgroup.com/this-week-google-meta-ads-dec-7-2026/",
         source="JXT Group, from Google Ads Help", category="Ads", date="week of 1–7 Dec 2026",
         summary="Google's help page now says exact and phrase match keywords are eligible in AI-powered experiences where the query shows direct commercial intent. Your tightly matched keywords can appear somewhere you were not planning for."),
    dict(title="A Google Ads bug hid call conversions for months — now fixed",
         url="https://www.jxtgroup.com/this-week-google-meta-ads-dec-14-2026/",
         source="JXT Group, from Search Engine Roundtable", category="Ads", date="10–14 Dec 2026",
         summary="Calls through Google forwarding numbers did not appear in call reporting and were not counted as conversions. If you bid on calls, your past months understate what the ads actually did — read old call numbers with that in mind before cutting a campaign."),
    dict(title="Google Ads adds 'featured actions' for lead generation, in beta",
         url="https://www.pagetrafficbuzz.com/weekly-digital-marketing-news-round-up-4th-december-2026/29244/",
         source="PageTraffic Buzz", category="Ads", date="Dec 2026",
         summary="Google picks which action to show each visitor. Standard Shopping campaigns also became eligible for promotion mode."),
    dict(title="Search Console now reports AI Overviews and AI Mode separately",
         url="https://remolddigital.com/blog/google-december-2026-core-update-ai-overviews-marketing-guide",
         source="Remold Digital", category="SEO / Search", date="Dec 2026",
         summary="Clicks, impressions and citation position for AI answers are now visible rather than mixed into ordinary search. The first place to look if traffic fell while rankings held."),

    # ---------------------------------------------------------------- Platforms and the wider picture
    dict(title="Google is piloting ads on exploratory questions, not just buying ones",
         url="https://brandperformance.substack.com/p/monday-knight-briefing-14th-dec-2026",
         source="Monday Knight Briefing", category="Ads", date="14 Dec 2026",
         summary="Nick Fox, who runs Search and ads at Google, says ads are being piloted against 'help me understand this space' queries — a stage Google says it has never had an ad product for. No format, market or timeline yet."),
    dict(title="YouTube is rolling out checkout inside ads in the US",
         url="https://brandperformance.substack.com/p/monday-knight-briefing-14th-dec-2026",
         source="Monday Knight Briefing", category="Social", date="14 Dec 2026",
         summary="Buying without leaving the video, on mobile and connected TV. US first, but it signals where shoppable video is going."),
    dict(title="Google Ads' Asset Studio will now make AI video from photos with people in them",
         url="https://brandperformance.substack.com/p/monday-knight-briefing-14th-dec-2026",
         source="Monday Knight Briefing", category="Tech / AI", date="14 Dec 2026",
         summary="A restriction that rejected any image containing a person appears to have been lifted quietly. If you use a photo of staff or a customer this way, you need their permission first — and under ASCI's new rules, a label."),
    dict(title="Google will pull Shopping ads in Italy from 16 December under an injunction",
         url="https://businessdaduk.com/2026/12/04/seo-ppc-digital-marketing-news-30-november-to-4-december-2026/",
         source="Business Dad UK", category="Industry", date="3 Dec 2026",
         summary="Across Search, Images and Lens. The EU also preliminarily found Meta in breach of the Digital Services Act over scam ads, with a possible fine of up to 6% of global turnover. Only relevant if you sell into Europe, but it shows regulators moving on ad products directly."),
]
