"""The counter: member passes that are open right now at a shop, counted by the shopkeeper with one tap, and the
regulars card (a reward after so many counted visits).

    get_pass(place_id)                       the shopper opens the pass (a new code each time)
    pass_state(place_id, code)               the open pass checks in every few seconds: still live? counted yet?
    get_counter(place_id)                    the shopkeeper's screen: passes open right now
    count_visit(place_id, member_id, code)   one tap = one visit. One per person, shop and day, whatever happens
    give_reward(place_id, member_id, code)   hands over an earned reward, once
    set_reward(place_id, every, text)        the regulars card (part of the shopkeeper pack)

Why it's built this way: opening a pass at home is not a visit, and a screenshot is not a pass. A visit counts only when
the shop's owner taps a pass that is checking in with the server at that moment. Codes are random, replaced at every
opening, and useless without the owner's own sign-in.
"""
import random
from datetime import timedelta

import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import Lifetime, api_streets
from .common import (current_user, owned_place, rid, by_id, clean, now, aware, col, set_col, word_of_day, place_day, public_name,
                     MEMBER_DISCOUNT)

LIVE_SECONDS = 45      # a pass that checked in this recently is on the counter
TAP_SECONDS = 150      # the shopkeeper may be a little slow
_dice = random.SystemRandom()


def approved_place(place_id):
  p = by_id(app_tables.places, place_id)
  if p is None or p["status"] != "approved":
    raise anvil.server.PermissionDenied("That place isn't on MonShop right now.")
  return p


def _bookmark(u, p):
  rows = list(app_tables.bookmarks.search(tables.order_by("created"), user=u, place=p))
  if not rows:
    raise anvil.server.PermissionDenied("Bookmark this place first. Then the 5% pass is yours.")
  return rows[0]


def reward_of(p):
  r = col(p, "reward")
  if isinstance(r, dict) and r.get("text") and int(r.get("every") or 0) >= 2:
    return {"every": int(r["every"]), "text": str(r["text"])}
  return None


def card_of(p, b):
  """The regulars card as the shopper sees it, or None when this shop has none and nothing is owed."""
  r, due = reward_of(p), list(col(b, "reward_due") or [])
  if r is None and not due:
    return None
  return {"every": r["every"] if r else 0, "text": r["text"] if r else "", "stamps": int(col(b, "stamps", 0)),
          "due": due}


def _counted_today(u, p):
  v = app_tables.visits.search(user=u, place=p, day=place_day(p).isoformat())
  return any(col(x, "counted") is not None for x in v)


@anvil.server.callable(require_user=True)
def get_pass(place_id):
  u = current_user()
  p = approved_place(place_id)
  code = "%04d" % _dice.randrange(10000)
  b = _open_pass(u, p, code)
  since = aware(b["created"]) or now()
  return {"place": {"id": rid(p), "name": p["name"], "emoji": p["emoji"] or "🛍️", "is_demo": bool(p["is_demo"])},
          "member": u["display_name"] or "MonShop member", "since": since.strftime("%b %Y"),
          "word": word_of_day(p), "discount": MEMBER_DISCOUNT, "code": code, "counted": _counted_today(u, p),
          "card": card_of(p, b), "street": api_streets.on_pass(u, p)}


@tables.in_transaction
def _open_pass(u, p, code):
  p = approved_place(rid(p))  # read again in here, so two passes opened at once are both counted
  b = _bookmark(u, p)
  today = place_day(p).isoformat()
  if p["owner"] != u and not len(app_tables.visits.search(user=u, place=p, day=today)):
    app_tables.visits.add_row(user=u, place=p, day=today, created=now())
    p["passes_shown"] = (p["passes_shown"] or 0) + 1
    b["pass_count"] = (b["pass_count"] or 0) + 1
  b["last_pass"] = now()
  set_col(b, "pass_code", code)
  return b


@anvil.server.callable(require_user=True)
def pass_state(place_id, code):
  """{live, counted, card}. live False = this pass was opened again somewhere else, so this copy is no longer valid."""
  u = current_user()
  p = approved_place(place_id)
  b = _bookmark(u, p)
  live = bool(code) and col(b, "pass_code") == code
  if live:
    b["last_pass"] = now()
  return {"live": live, "counted": _counted_today(u, p), "card": card_of(p, b), "street": api_streets.on_pass(u, p)}


# ---------------------------------------------------------------- the shopkeeper's side

@anvil.server.callable(require_user=True)
def get_counter(place_id):
  p = owned_place(place_id, allow_admin=False)
  out = []
  fresh = q.greater_than(now() - timedelta(seconds=LIVE_SECONDS))
  for b in app_tables.bookmarks.search(tables.order_by("last_pass"), place=p, last_pass=fresh):
    u = b["user"]
    if u is None or u == p["owner"] or not col(b, "pass_code"):
      continue
    out.append({"id": rid(b), "name": first_name(u), "code": b["pass_code"],
                "counted": _counted_today(u, p), "card": card_of(p, b), "perks": api_streets.due_perks(u, p)})
  n = len(app_tables.visits.search(place=p, day=place_day(p).isoformat(), counted=q.not_(None)))
  return {"passes": out, "today": n, "word": word_of_day(p), "name": p["name"], "emoji": p["emoji"] or "🛍️",
          "status": p["status"]}


def first_name(u):
  name = public_name(u, "")
  return name.split(" ")[0] if name else "A member"


def _member_pass(p, member_id, code):
  b = by_id(app_tables.bookmarks, member_id)
  if b is None or b["place"] != p or b["user"] is None:
    raise Exception("That pass isn't for this shop.")
  if b["user"] == p["owner"]:
    raise Exception("Your own pass doesn't count as a visit.")
  if not code or col(b, "pass_code") != str(code) or aware(b["last_pass"]) < now() - timedelta(seconds=TAP_SECONDS):
    raise Exception("That pass has closed. Ask them to open it again.")
  return b


@anvil.server.callable(require_user=True)
def count_visit(place_id, member_id, code):
  p = owned_place(place_id, allow_admin=False)
  if p["status"] != "approved":
    raise Exception("Your shop has to be live before visits count.")
  done = _count(rid(p), member_id, code)
  return dict(get_counter(place_id), result=done)


@tables.in_transaction
def _count(place_id, member_id, code):
  p = by_id(app_tables.places, place_id)
  b = _member_pass(p, member_id, code)
  u, today = b["user"], place_day(p).isoformat()
  rows = list(app_tables.visits.search(tables.order_by("created"), user=u, place=p, day=today))
  if any(v["counted"] is not None for v in rows):
    return {"counted": False, "already": True, "earned": "", "street": []}
  v = rows[0] if rows else app_tables.visits.add_row(user=u, place=p, day=today, created=now())
  v["counted"] = now()
  r, earned = reward_of(p), ""
  if r is not None:
    n = int(b["stamps"] or 0) + 1
    if n >= r["every"]:
      n, earned = 0, r["text"]
      b["reward_due"] = list(b["reward_due"] or []) + [earned]
    b["stamps"] = n
  return {"counted": True, "already": False, "earned": earned, "street": api_streets.stamp_visit(p, u)}


@anvil.server.callable(require_user=True)
def give_street_perk(place_id, member_id, code, card_id):
  """Hands over what a full street card earned (api_streets), once, at a shop that may hand it over."""
  p = owned_place(place_id, allow_admin=False)
  given = _give_perk(rid(p), member_id, code, card_id)
  return dict(get_counter(place_id), given=given)


@tables.in_transaction
def _give_perk(place_id, member_id, code, card_id):
  p = by_id(app_tables.places, place_id)
  return api_streets.hand_over(p, _member_pass(p, member_id, code)["user"], card_id)


@anvil.server.callable(require_user=True)
def give_reward(place_id, member_id, code):
  p = owned_place(place_id, allow_admin=False)
  given = _give(rid(p), member_id, code)
  return dict(get_counter(place_id), given=given)


@tables.in_transaction
def _give(place_id, member_id, code):
  p = by_id(app_tables.places, place_id)
  b = _member_pass(p, member_id, code)
  due = list(b["reward_due"] or [])
  if not due:
    raise Exception("That reward was already given.")
  first = due.pop(0)
  b["reward_due"] = due or None
  return first


@anvil.server.callable(require_user=True)
def set_reward(place_id, every=None, text=None):
  """every visits earn text. text empty = no card any more. Rewards people have already earned stay theirs."""
  p = owned_place(place_id)
  text = clean(text, 60)
  old = col(p, "reward")   # kept (without its text) while the card is off, so off and on again can't stretch it
  if not text:
    value = {"every": old["every"], "text": ""} if old else None
  else:
    if not Lifetime.unlocked(current_user()):
      raise anvil.server.PermissionDenied("The regulars card is part of the shopkeeper pack.")
    try:
      n = int(every or 0)
    except (TypeError, ValueError):
      n = 0
    if not 2 <= n <= 50:
      raise Exception("Pick between 2 and 50 visits.")
    collecting = app_tables.bookmarks.search(place=p, stamps=q.greater_than_or_equal_to(1))
    if old and n > old["every"] and any(True for _ in collecting):
      raise Exception("People are already collecting towards %d visits. You can make it shorter, not longer." % old["every"])
    value = {"every": n, "text": text}
  if not set_col(p, "reward", value):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  if text:
    _settle(rid(p), value)
  return reward_of(p)


@tables.in_transaction
def _settle(place_id, reward):
  """A shorter card: anyone who already has enough visits has earned the reward now."""
  p = by_id(app_tables.places, place_id)
  for b in app_tables.bookmarks.search(place=p, stamps=q.greater_than_or_equal_to(reward["every"])):
    b["reward_due"] = list(b["reward_due"] or []) + [reward["text"]]
    b["stamps"] = 0
