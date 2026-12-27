"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what the one-time price unlocks (shown on the offer); keep each line short
    PRICE      the one-time price in US dollars
    CAPS       fair-use limits for lifetime buyers per month, e.g. {"scans": 20} (check with Lifetime.within_cap)
    PRODUCTS   second packs with their own one-time price: {key: {name, price, free, paid}}
    FREE_CAPS  the same limits for free users, e.g. {"scans": 3}
Written by tools/lifetime_rollout.py from APP_MAKER/money/lifetime/plan.json; edit freely afterwards.
"""
APP_NAME = "MonShop"
FREE = [
    "Your place on the map, 20 posts, today's special and your own web page",
    "Answering neighbours' questions and putting things aside",
    "Counting visits at the counter, and the 5% pass",
    "Opening hours, days off, the window poster and your numbers",
]
PAID = [
    "A card for your regulars: a reward after as many visits as you choose",
    "A week of specials: write it once, the right line shows every day",
    "Both for every shop you run on MonShop",
]
PRICE = 49
CAPS = {}
FREE_CAPS = {}
PRODUCTS = {
    "street": {
        "name": "Association pack",
        "price": 149,
        "free": [
            "Your street's page, and every shop that joins, no limit",
            "Which shops are active and today's specials",
            "The totals and most opened specials of last week",
            "One street walk at a time",
        ],
        "paid": [
            "Up to 26 weeks of totals, and a one-page report to print for your board",
            "The street stamp card: a perk after visits to different shops",
            "As many walks at once as you like",
        ],
    },
}
