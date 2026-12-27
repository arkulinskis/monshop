"""Ask the street: a shopper asks nearby shops one question ("Do you have a 28 inch inner tube?") and shopkeepers
answer with one tap: Yes, Yes and it's put aside until 18:00, or Not today.

    ask_shops(text, lat, lng, kind, place_id)   sends the question: to one shop (place_id) or to the nearest real shops
    my_asks()                                    the shopper's own questions with their answers (marks them as seen)
    close_ask(ask_id) / delete_ask(ask_id)       "found it, thanks" / remove the question and its answers
    answer_ask(reply_id, answer, note, until)    the shopkeeper's one tap: "yes", "hold" or "no"
    set_asks_off(place_id, off)                  a shopkeeper who doesn't want questions

Rules: demo shops are invented, so they are never asked. The shopper's position picks the shops and is not stored. A
shop never sees who asked, except the first name on something it put aside. Shops waiting for an answer drop the
question after 48 hours. One email per shop every 3 hours at most, one email per question to the shopper.
"""
import re
from datetime import timedelta

import anvil.email
import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables, TransactionConflict

from . import hours as hours_mod
from .common import public_name, current_user, owned_place, rid, by_id, clean, now, aware, col, set_col, places_near, word_list

ASK_RADIUS_KM = 3.0
MAX_SHOPS = 12
MAX_ASKS_PER_DAY = 6
WAIT_HOURS = 48
KEEP_DAYS = 14
MAIL_EVERY_HOURS = 3
ANSWERS = ("yes", "hold", "no")
LINK = re.compile(r"https?:|www\.|@\w+\.|\.\w{2,4}/", re.I)


def can_be_asked(p):
  return (p is not None and p["status"] == "approved" and not p["is_demo"] and p["owner"] is not None
          and not col(p, "asks_off", False))


def _targets(u, words, lat, lng, kind):
  """The shops to ask: those whose shelf mentions the words first, then the nearest."""
  out = []
  for d, p in places_near(lat, lng, ASK_RADIUS_KM):
    if not can_be_asked(p) or p["owner"] == u or (kind in ("shop", "restaurant") and p["kind"] != kind):
      continue
    shelf = " ".join(word_list("%s %s" % (p["search_text"] or "", p["category"] or "")))
    hits = sum(1 for w in words if len(w) > 3 and w in shelf)
    out.append((-hits, d, rid(p), p))
  out.sort(key=lambda t: t[:3])
  return [t[3] for t in out[:MAX_SHOPS]]


@anvil.server.callable(require_user=True)
def ask_shops(text, lat=None, lng=None, kind=None, place_id=None):
  u = current_user()
  text = clean(text, 140)
  if len(text) < 3:
    raise Exception("Write what you're looking for, for example: a 28 inch inner tube.")
  if LINK.search(text):
    raise Exception("Questions can't have links or email addresses in them.")
  if place_id:
    p = by_id(app_tables.places, place_id)
    if not can_be_asked(p):
      raise Exception("This shop doesn't take questions on MonShop right now. Try calling them.")
    if p["owner"] == u:
      raise Exception("That's your own shop.")
    shops = [p]
  else:
    shops = _targets(u, word_list(text), lat, lng, kind)
  if not shops:
    return {"sent": 0, "ask": None}
  ask = _save_ask(u, text, shops, bool(place_id))
  try:
    anvil.server.launch_background_task("mail_new_ask", rid(ask))
  except Exception as e:  # the question is saved and shows on every dashboard; only the heads-up email is missing
    print("mail_new_ask not started: %r" % (e,))
  return {"sent": len(shops), "ask": _ask_dict(ask)}


@tables.in_transaction
def _save_ask(u, text, shops, direct):
  t = now()
  today = list(app_tables.asks.search(user=u, created=q.greater_than(t - timedelta(days=1))))
  if len(today) >= MAX_ASKS_PER_DAY:
    raise Exception("That's %d questions in a day. Give the shops a little time to answer." % MAX_ASKS_PER_DAY)
  if any((a["text"] or "").lower() == text.lower() and a["closed"] is None and not direct for a in today):
    raise Exception("You already asked that today. The answers show up under your questions.")
  ask = app_tables.asks.add_row(user=u, text=text, direct=direct, created=t, mailed=False)
  for p in shops:
    app_tables.ask_replies.add_row(ask=ask, place=p, status="waiting", created=t, seen=False)
  return ask


@anvil.server.background_task
def mail_new_ask(ask_id):
  from .shop_pages import origin
  ask = by_id(app_tables.asks, ask_id)
  if ask is None:
    return
  for r in app_tables.ask_replies.search(ask=ask):
    p = r["place"]
    if p is None or p["owner"] is None or not p["owner"]["email"]:
      continue
    last = aware(col(p, "ask_mailed"))
    if last is not None and last > now() - timedelta(hours=MAIL_EVERY_HOURS):
      continue
    set_col(p, "ask_mailed", now())
    _mail(p["owner"]["email"], "Someone nearby is asking: %s" % ask["text"],
          "A neighbour is asking %s:\n\n\"%s\"\n\nAnswer with one tap: %s/#sell/%s\n\nWe send this at most once every "
          "%d hours. You can switch questions off on your dashboard." % (
            p["name"], ask["text"], origin(), rid(p), MAIL_EVERY_HOURS))


def _mail(to, subject, text):
  try:
    anvil.email.send(to=to, subject=re.sub(r"[\r\n]+", " ", subject)[:150], text=text, from_name="MonShop")
  except Exception as e:
    print("email failed:", e)


# ---------------------------------------------------------------- the shopper's side

def _held(r):
  """Is this reply still holding something? A hold ends at its time on the day it was given (shop time)."""
  if r["status"] != "hold" or r["answered"] is None:
    return False
  p = r["place"]
  z = hours_mod.zone(hours_mod.place_tz(p)) if p is not None else None
  if z is None:
    return aware(r["answered"]) > now() - timedelta(hours=12)
  given, t = aware(r["answered"]).astimezone(z), now().astimezone(z)
  return given.date() == t.date() and t.strftime("%H:%M") <= (r["until"] or "23:59")


def _ask_dict(a):
  replies, waiting, said_no = [], 0, 0
  for r in app_tables.ask_replies.search(ask=a):
    p = r["place"]
    if p is None or p["status"] != "approved":
      continue
    if r["status"] == "waiting":
      waiting += 1
    elif r["status"] == "no":
      said_no += 1
    else:
      replies.append({"id": rid(r), "status": r["status"], "note": r["note"] or "", "until": r["until"] or "",
                      "held": _held(r), "answered": r["answered"], "new": not r["seen"],
                      "place": {"id": rid(p), "name": p["name"], "emoji": p["emoji"] or "🛍️", "phone": p["phone"] or "",
                                "address": p["address"] or "", "lat": p["lat"], "lng": p["lng"],
                                "open_state": hours_mod.open_state(p)}})
  replies.sort(key=lambda d: 0 if d["status"] == "hold" else 1)
  old = aware(a["created"]) < now() - timedelta(hours=WAIT_HOURS)
  return {"id": rid(a), "text": a["text"], "created": a["created"], "closed": a["closed"] is not None,
          "waiting": 0 if (old or a["closed"]) else waiting, "said_no": said_no, "asked": waiting + said_no + len(replies),
          "replies": replies}


@anvil.server.callable(require_user=True)
def my_asks():
  u = current_user()
  since = now() - timedelta(days=KEEP_DAYS)
  rows = list(app_tables.asks.search(tables.order_by("created", ascending=False), user=u, created=q.greater_than(since)))
  out = [_ask_dict(a) for a in rows[:20]]
  for a in rows[:20]:
    for r in app_tables.ask_replies.search(ask=a, seen=False):
      if r["status"] != "waiting":
        r["seen"] = True
  return out


def last_here(u, p):
  """This person's latest open question to this one shop, for the shop page: {id, text, status, note, until, held}."""
  if u is None or not can_be_asked(p):
    return None
  since = now() - timedelta(days=KEEP_DAYS)
  for a in app_tables.asks.search(tables.order_by("created", ascending=False), user=u, direct=True, closed=None,
                                  created=q.greater_than(since)):
    for r in app_tables.ask_replies.search(ask=a, place=p):
      return {"id": rid(a), "text": a["text"], "status": r["status"], "note": r["note"] or "", "until": r["until"] or "",
              "held": _held(r), "created": a["created"], "old": aware(a["created"]) < now() - timedelta(hours=WAIT_HOURS)}
  return None


@anvil.server.callable(require_user=True)
def ask_answer(place_id):
  """The shop page looks for the answer while it is open."""
  return last_here(current_user(), by_id(app_tables.places, place_id))


def _own_ask(ask_id):
  u = current_user()
  a = by_id(app_tables.asks, ask_id)
  if a is None or a["user"] != u:
    raise anvil.server.PermissionDenied("That question isn't yours, or it's already gone.")
  return a


@anvil.server.callable(require_user=True)
def close_ask(ask_id):
  a = _own_ask(ask_id)
  if a["closed"] is None:
    a["closed"] = now()
  return _ask_dict(a)


@anvil.server.callable(require_user=True)
def delete_ask(ask_id):
  a = _own_ask(ask_id)
  for r in app_tables.ask_replies.search(ask=a):
    r.delete()
  a.delete()
  return True


# ---------------------------------------------------------------- the shopkeeper's side

def inbox(p):
  """{waiting: questions to answer, held: things put aside today} for the dashboard."""
  waiting, held = [], []
  since = now() - timedelta(hours=WAIT_HOURS)
  for r in app_tables.ask_replies.search(tables.order_by("created", ascending=False), place=p,
                                         created=q.greater_than(since)):
    a = r["ask"]
    if a is None or a["closed"] is not None:
      continue
    d = {"id": rid(r), "text": a["text"], "created": r["created"], "direct": bool(a["direct"]), "until": r["until"] or "",
         "note": r["note"] or ""}
    if r["status"] == "waiting":
      waiting.append(d)
    elif _held(r):
      d["who"] = public_name(a["user"], "").split(" ")[0] or "a neighbour"
      held.append(d)
  return {"waiting": waiting[:20], "held": held}


@anvil.server.callable(require_user=True)
def answer_ask(reply_id, answer, note="", until=None):
  if answer not in ANSWERS:
    raise Exception("Pick Yes, Put it aside, or Not today.")
  r = by_id(app_tables.ask_replies, reply_id)
  if r is None:
    raise Exception("The shopper took this question back.")
  p = owned_place(rid(r["place"]), allow_admin=False)
  until = str(until or "").strip()
  if answer == "hold":
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", until):
      raise Exception("Until what time will you keep it?")
    until = until.zfill(5)
    z = hours_mod.zone(hours_mod.place_tz(p))
    if z is not None and until <= now().astimezone(z).strftime("%H:%M"):
      raise Exception("That time has already passed today. Pick a later one.")
  first = _save_answer(rid(r), answer, clean(note, 140), until if answer == "hold" else None)
  if first is not None:
    a, email = first
    from .shop_pages import origin
    kept = " They're keeping it for you until %s today." % until if answer == "hold" else ""
    _mail(email, "%s has it: %s" % (p["name"], a["text"]),
          "Good news. %s said yes to \"%s\".%s\n\n%s\n\nSee every answer: %s/#ask\n\nThis is the only email about this "
          "question." % (p["name"], a["text"], kept, p["address"] or "", origin()))
  return inbox(p)


@tables.in_transaction
def _save_answer(reply_id, answer, note, until):
  """Saves the answer. Returns (ask, the shopper's email) when it is the first good news on that question, else None."""
  r = by_id(app_tables.ask_replies, reply_id)
  if r is None or r["ask"] is None:
    raise Exception("The shopper took this question back.")
  a = r["ask"]
  if a["closed"] is not None:
    raise Exception("They found it already. Nothing left to do here.")
  r.update(status=answer, note=note or None, until=until, answered=now(), seen=False)
  if answer == "no" or a["mailed"] or a["user"] is None or not a["user"]["email"]:
    return None
  a["mailed"] = True
  return a, a["user"]["email"]


@anvil.server.callable(require_user=True)
def set_asks_off(place_id, off):
  p = owned_place(place_id)
  if not set_col(p, "asks_off", bool(off)):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  return bool(off)


def badges(u, places):
  """(questions waiting at my shops, new answers to my own questions) for the menu."""
  try:
    waiting = sum(len(inbox(p)["waiting"]) for p in places)
    since = now() - timedelta(days=KEEP_DAYS)
    news = 0
    for a in app_tables.asks.search(user=u, created=q.greater_than(since)):
      news += sum(1 for r in app_tables.ask_replies.search(ask=a, seen=False) if r["status"] in ("yes", "hold"))
    return waiting, news
  except TransactionConflict:
    raise
  except Exception as e:  # the asks tables wait for the Schema Mismatch accept
    print("ask badges:", e)
    return 0, 0
