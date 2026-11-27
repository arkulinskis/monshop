"""What the paid plan means in THIS app (Subscriptions.py is the same in every app; this file is the app's own).

    APP_NAME, PLAN_NAME   shown on the offer and on Stripe
    PRICE                 monthly price in USD (per seat when PER_SEAT)
    YEARLY                yearly price in USD, or None for monthly only
    TRIAL_DAYS            free trial before the first charge (your review window)
    PER_SEAT              True: the plan is bought per seat (employees, team members)
    FREE_SEATS            seats anyone may use without a plan (Subscriptions.seats_ok)
    MIN_SEATS             smallest seat count on a paid plan
    FREE / PAID           what everyone gets / what the plan adds (short lines for the offer)
    owner_of(user)        optional: who pays for this person (e.g. the workspace or studio owner); default themselves
Written by tools/payments_rollout.py from APP_MAKER/money/lifetime/plan.json; edit freely afterwards.
"""
APP_NAME = "MonShop"
PLAN_NAME = "Shop plan"
PRICE = 19
YEARLY = 190
TRIAL_DAYS = 14
PER_SEAT = False
FREE_SEATS = 0
MIN_SEATS = 1
FREE = [
    "Everything for shoppers, always free",
    "Shops and restaurants list, post shelf photos and specials for free",
]
PAID = [
    "Promoted specials at the top of the map and list",
]
# 2026-11-27: promoted specials are not built yet (places sort by distance; specials are free for every shop), so
# nothing is gated. When they exist: server `Subscriptions.active(owner)` where the map/list put promoted places first,
# page side `subscription.gate("Promoted specials")` on the shop's "Promote" button. Shoppers never pay.
