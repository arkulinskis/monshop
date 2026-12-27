"""Follow a shop: a note when a bookmarked shop posts something new.

    set_follow(place_id, on)     on a bookmark; following makes the bookmark when there is none yet
    set_follow_mail(on)          the daily email: off until the person switches it on, one switch for all shops
    follow_preview()             the email as it would look today
    news(u) / count_new(u)       the notes inside MonShop (Saved page, dot in the menu)
    tell(p)                      a shop posted: starts the email task (no timer exists: nothing is sent on a day nobody posts)
    /stop/<key>                  the link in every email: one click, no sign-in, the emails stop

At most one email a day per person, however many shops they follow: the first post of the day sends it, later posts are in
the app and in the next day's email. Addresses are never shown to shops; a shop only sees how many people follow it.
"""
import re
import secrets
from datetime import timedelta

import anvil.email
import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import hours as hours_mod
from .api_counter import approved_place
from .common import current_user, rid, by_id, now, aware, col, set_col, place_day, active_items

LOOK_BACK_DAYS = 3
MAIL_GAP_HOURS = 12
SENDER = "MonShop, made by Arkvital, Montreal, Canada. https://arkvital.com"
WAIT = "This can't be saved until MonShop's database is updated. Try again later."


def _followed(u):
  try:
    return [b for b in app_tables.bookmarks.search(user=u, follow=True)
            if b["place"] is not None and b["place"]["status"] == "approved"]
  except tables.TransactionConflict:
    raise
  except Exception as e:  # the follow column waits for the Schema Mismatch accept
    print("follow:", e)
    return []


def _posts(u, since):
  """[(place, posts newer than `since` and than the day they started following, newest first)]."""
  out = []
  for b in _followed(u):
    start = max(since, aware(col(b, "follow_since")) or since)
    items = [it for it in active_items(b["place"]) if aware(it["created"]) is not None and aware(it["created"]) > start]
    if items:
      items.sort(key=lambda it: aware(it["created"]), reverse=True)
      out.append((b["place"], items))
  out.sort(key=lambda t: aware(t[1][0]["created"]), reverse=True)
  return out


def _seen(u):
  return aware(col(u, "follow_seen")) or now() - timedelta(days=LOOK_BACK_DAYS)


def count_new(u):
  """How many followed shops posted since this person last opened Saved."""
  return len(_posts(u, max(_seen(u), now() - timedelta(days=LOOK_BACK_DAYS))))


def news(u):
  """The notes for the Saved page (the last three days), and marks them as seen."""
  seen, out = _seen(u), []
  for p, items in _posts(u, now() - timedelta(days=LOOK_BACK_DAYS)):
    out.append({"id": rid(p), "name": p["name"], "emoji": p["emoji"] or "🛍️", "created": items[0]["created"],
                "new": aware(items[0]["created"]) > seen, "titles": [it["title"] or "a new photo" for it in items[:3]],
                "more": max(0, len(items) - 3)})
  if any(n["new"] for n in out):
    set_col(u, "follow_seen", now())
  return out


@anvil.server.callable(require_user=True)
def set_follow(place_id, on):
  u = current_user()
  return _set_follow(u, rid(approved_place(place_id)), bool(on))


@tables.in_transaction
def _set_follow(u, place_id, on):
  p = by_id(app_tables.places, place_id)
  b = next(iter(app_tables.bookmarks.search(user=u, place=p)), None)
  if b is None and not on:
    return {"follow": False, "bookmarks": p["bookmarks"] or 0}
  if b is None:
    b = app_tables.bookmarks.add_row(user=u, place=p, created=now(), pass_count=0)
    p["bookmarks"] = len(app_tables.bookmarks.search(place=p))
  if not set_col(b, "follow", on):
    raise Exception(WAIT)
  set_col(b, "follow_since", now() if on else None)
  return {"follow": on, "bookmarks": p["bookmarks"] or 0}


def followers(p):
  try:
    return len(app_tables.bookmarks.search(place=p, follow=True))
  except tables.TransactionConflict:
    raise
  except Exception as e:  # the follow column waits for the Schema Mismatch accept
    print("followers:", e)
    return 0


# ---------------------------------------------------------------- the daily email

def mail_state(u):
  return {"on": col(u, "follow_mail") is True, "email": u["email"] or ""}


@anvil.server.callable(require_user=True)
def set_follow_mail(on):
  u = current_user()
  if on and not u["email"]:
    raise Exception("Your account has no email address.")
  if on and not col(u, "follow_key") and not set_col(u, "follow_key", secrets.token_urlsafe(18)):
    raise Exception(WAIT)
  if not set_col(u, "follow_mail", bool(on)):
    raise Exception(WAIT)
  set_col(u, "follow_mail_at", now())  # when they said yes, or no
  return mail_state(u)


def letter(u, posts, key):
  from .shop_pages import origin
  o = origin()
  names = [p["name"] for p, _ in posts]
  subject = "%s posted something new" % names[0] if len(names) == 1 else "New today at %s and %d more" % (names[0], len(names) - 1)
  lines = []
  for p, items in posts[:12]:
    lines.append("%s: %s" % (p["name"], ", ".join(it["title"] or "a new photo" for it in items[:4])))
    lines.append("%s/s/%s\n" % (o, rid(p)))
  text = ("New at the shops you follow:\n\n%s\nYou get this because you switched on the daily note for shops you follow. One a "
          "day at most.\nStop these emails with one click: %s/stop/%s\n\n%s" % ("\n".join(lines), o, key, SENDER))
  return {"subject": re.sub(r"[\r\n]+", " ", subject)[:150], "text": text}


@anvil.server.callable(require_user=True)
def follow_preview():
  """Today's email for this person, or an example line when their shops posted nothing lately. Nothing is sent."""
  u = current_user()
  posts = _posts(u, now() - timedelta(days=LOOK_BACK_DAYS))
  return dict(letter(u, posts, "your-own-link"), empty=False) if posts else {"empty": True, "subject": "", "text": ""}


def tell(p):
  if p["is_demo"] or not followers(p):
    return
  try:
    anvil.server.launch_background_task("mail_followers", rid(p))
  except Exception as e:  # the post is saved and the note is in the app; only the email is missing
    print("mail_followers not started: %r" % (e,))


@anvil.server.background_task
def mail_followers(place_id):
  p = by_id(app_tables.places, place_id)
  if p is None or p["status"] != "approved":
    return 0
  n = 0
  for b in app_tables.bookmarks.search(place=p, follow=True):
    u = b["user"]
    if u is None or u == p["owner"] or not u["email"] or u["enabled"] is False or col(u, "follow_mail") is not True:
      continue
    since = _claim_day(u.get_id(), place_day(p).isoformat())
    if since is None:
      continue
    posts = _posts(u, since)
    if not posts:
      continue
    m = letter(u, posts, col(u, "follow_key"))
    try:
      anvil.email.send(to=u["email"], subject=m["subject"], text=m["text"], from_name="MonShop")
      n += 1
    except Exception as e:
      print("follow email failed:", e)
  return n


@tables.in_transaction
def _claim_day(user_id, day):
  """Takes today's one email for this person: the moment to report from, or None when today's is already used."""
  u = app_tables.users.get_by_id(user_id)
  if u is None or col(u, "follow_mail") is not True:
    return None
  last = aware(col(u, "follow_mailed"))
  if last is not None and (col(u, "follow_mail_day") == day or last > now() - timedelta(hours=MAIL_GAP_HOURS)):
    return None
  u["follow_mailed"], u["follow_mail_day"] = now(), day
  return max(last or now() - timedelta(days=1), now() - timedelta(days=LOOK_BACK_DAYS))


ROUTE = getattr(anvil.server, "route", None)
if ROUTE:
  @ROUTE("/stop/:key")
  def stop_mail(key, **params):
    from .shop_pages import BOTS, message_page
    ua = str((anvil.server.request.headers or {}).get("user-agent") or "")
    u = app_tables.users.get(follow_key=str(key)) if re.fullmatch(r"[\w-]{20,40}", str(key or "")) else None
    if u is None:
      return message_page("This link doesn't work any more", "Open MonShop, go to Saved, and switch the daily email off there.", 404)
    if not BOTS.search(ua or "bot"):  # a mail scanner opening links must not change anything
      set_col(u, "follow_mail", False)
      set_col(u, "follow_mail_at", now())
    return message_page("Done. No more emails.", "You still follow your shops, and their news is on your Saved page. You can "
                                                 "switch the daily email on again there.")
