"""Shopkeeper actions: open a place, keep its details fresh, post to the top-20 shelf, see what works."""
import random
import re
from datetime import date, timedelta

import anvil.server
import anvil.email
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables, TransactionConflict

from .common import (current_user, owned_place, rid, by_id, clean, to_float, now, aware, place_dict, item_dict,
                     active_items, refresh_search_text, get_setting, word_of_day, col, set_col, KINDS, CURRENCIES, UNITS,
                     COLORS, MAX_ITEMS, MAX_PLACES_PER_USER, ADMIN_EMAILS, refresh_tonight, is_live,
                     km_between, places_near, place_day)
from . import Lifetime
from . import hours as hours_mod
from .api_counter import reward_of

OSM_REF = re.compile(r"^(node|way|relation)/\d{1,15}$")
TODAY_MODES = ("closed", "until", "normal")

MAX_PHOTO_BYTES = 6 * 1024 * 1024


def _check_photo(m, what="photo"):
  if m is None:
    return None
  ct = (m.content_type or "").lower()
  if ct and not ct.startswith("image/"):
    raise Exception(f"That {what} isn't an image.")
  if len(m.get_bytes()) > MAX_PHOTO_BYTES:
    raise Exception(f"That {what} is too big (6 MB max).")
  return m


def _clean_place_fields(data, creating=False):
  data = data or {}
  out = {}
  if creating or "name" in data:
    name = clean(data.get("name"), 80)
    if len(name) < 2:
      raise Exception("Your place needs a name (2+ characters).")
    out["name"] = name
  if creating or "kind" in data:
    kind = data.get("kind")
    out["kind"] = kind if kind in KINDS else "shop"
  for k, limit in (("category", 30), ("emoji", 8), ("tagline", 120), ("about", 1200), ("address", 160),
                   ("hours", 200), ("phone", 40), ("website", 200)):
    if k in data:
      out[k] = clean(data.get(k), limit)
  if out.get("website") and not out["website"].startswith(("http://", "https://")):
    out["website"] = "https://" + out["website"]
  if "currency" in data:
    out["currency"] = data.get("currency") if data.get("currency") in CURRENCIES else "€"
  if out.get("hours"):
    week = hours_mod.parse_hours(out["hours"])
    if week:  # store a clean table and a friendly line ("Mo-Sa 07:30-18:00" -> "Mon–Sat 7:30–18:00 · Sun closed")
      out["_week"] = hours_mod.week_to_store(week)
      out["hours"] = hours_mod.summary(week)[:200]
  if hours_mod.valid_tz(data.get("tz")):
    out["_tz"] = str(data.get("tz"))
  if creating and OSM_REF.match(str(data.get("osm_ref") or "")):
    out["_osm_ref"] = str(data.get("osm_ref"))
  if creating or "lat" in data or "lng" in data:
    lat, lng = to_float(data.get("lat")), to_float(data.get("lng"))
    if lat is None or lng is None or not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
      raise Exception("Set your location first: tap 'I'm at my shop', search your address, or tap the map.")
    out["lat"], out["lng"] = lat, lng
  return out


def _notify(to, subject, text):
  try:
    anvil.email.send(to=to, subject=subject, text=text, from_name="MonShop")
  except Exception as e:
    print("email failed:", e)


# ---------------------------------------------------------------- places

@anvil.server.callable(require_user=True)
def create_place(data):
  u = current_user()
  f = _clean_place_fields(data, creating=True)
  extra = {k[1:]: f.pop(k) for k in ("_week", "_tz", "_osm_ref") if k in f}
  p, rivals = _add_place(u, f, extra)
  auto = p["status"] == "approved"
  if not auto:
    kind = "restaurant" if p["kind"] == "restaurant" else "shop"
    note = "\n\nCareful: %d other account(s) asked for the same place." % len(rivals) if rivals else ""
    note += "\n\nThis is a claim of a place found on the map. Check that they really run it." if extra.get("osm_ref") else ""
    _notify(sorted(ADMIN_EMAILS), f"MonShop: new {kind} waiting for approval: {p['name']}",
            f"{u['display_name']} ({u['email']}) just opened \"{p['name']}\" at {p['address'] or 'an unnamed address'}."
            f"{note}\n\nReview it in the MonShop admin page (#admin).")
  return place_dict(p, owner_view=True)


def same_place(name, lat, lng, osm_ref=None, but=None):
  """Other places (any status but rejected) that look like the same shop: the same map reference, or a similar name
  within 35 metres."""
  from .api_osm import MATCH_KM, similar
  found = {}
  if osm_ref:
    try:
      for p in app_tables.places.search(osm_ref=osm_ref):
        found[rid(p)] = p
    except TransactionConflict:
      raise  # two people adding the same shop at once: the transaction runs again and finds the other one
    except Exception as e:  # osm_ref waits for the Schema Mismatch accept
      print("same_place:", e)
  for d, p in places_near(lat, lng, 0.5, ("approved", "pending", "suspended")):
    if d <= MATCH_KM and similar(name, p["name"]):
      found[rid(p)] = p
  return [p for p in found.values() if p != but and p["status"] != "rejected" and not p["is_demo"]]


def home_currency(tz):
  """The price sign a new shop starts with, from its time zone. Shop details changes it."""
  tz = tz or ""
  signs = {"Europe/London": "£", "Europe/Zurich": "CHF", "Europe/Warsaw": "zł", "Europe/Stockholm": "kr", "Europe/Oslo": "kr",
           "Europe/Copenhagen": "kr", "Asia/Tokyo": "¥", "Asia/Kolkata": "₹", "Asia/Calcutta": "₹"}
  return signs.get(tz) or ("$" if tz.startswith(("America/", "Australia/", "Pacific/Auckland")) else "€")


@tables.in_transaction
def _add_place(u, f, extra):
  """The look for twins is in here too, so two people adding the same shop at once can't both slip through."""
  rivals = same_place(f["name"], f["lat"], f["lng"], extra.get("osm_ref"))
  if any(r["owner"] == u for r in rivals):
    raise Exception("You already opened this place. It's under My shop.")
  if any(r["status"] in ("approved", "suspended") for r in rivals):
    raise Exception("This place is already on MonShop and someone else runs it. If it's really yours, press Submit "
                    "feedback and tell us: a person will look into it.")
  # A claim ("I run this place") always waits for a person, and so does a place someone else is asking for too.
  auto = bool(get_setting("auto_approve_" + f["kind"])) and not extra.get("osm_ref") and not rivals
  if len(app_tables.places.search(owner=u)) >= MAX_PLACES_PER_USER and not u["is_admin"]:
    raise Exception(f"You can run up to {MAX_PLACES_PER_USER} places on MonShop. Write to us if you need more.")
  t = now()
  p = app_tables.places.add_row(
    owner=u, status="approved" if auto else "pending", created=t, updated=t, reviewed_at=t if auto else None,
    views=0, bookmarks=0, passes_shown=0, is_demo=False, color=random.choice(COLORS),
    currency=f.pop("currency", None) or home_currency(extra.get("tz") or f.get("tz")), **f)
  _write_extra(p, extra)
  refresh_search_text(p)
  return p, rivals


@anvil.server.callable(require_user=True)
def update_place(place_id, data):
  p = owned_place(place_id)
  f = _clean_place_fields(data)
  extra = {k[1:]: f.pop(k) for k in ("_week", "_tz", "_osm_ref") if k in f}
  extra.pop("osm_ref", None)
  if "hours" in f and "week" not in extra and (data or {}).get("hours") is not None:
    extra["week"] = None  # free text we can't read replaces the saved table
  recheck = _became_another_place(p, f)
  if recheck:
    f["status"] = "pending"
  if f:
    f["updated"] = now()
    p.update(**f)
    refresh_search_text(p)
  _write_extra(p, extra)
  if "week" in extra:
    refresh_tonight(p)
  if recheck:
    _notify(sorted(ADMIN_EMAILS), "MonShop: please check again: %s" % p["name"],
            "%s was approved, then got a new name or moved: %s. It waits in the approval queue (#admin)."
            % (p["name"], recheck))
  return place_dict(p, owner_view=True)


def _became_another_place(p, f):
  """Approved as one shop, then renamed into another or moved across town? Then a person looks again. Small fixes to
  the name or the pin don't count. '' when nothing big changed."""
  u = current_user()
  if p["status"] != "approved" or p["is_demo"] or u["is_admin"]:
    return ""
  from .api_osm import similar
  if "name" in f and not similar(f["name"], p["name"]):
    return "new name, it was \"%s\"" % p["name"]
  d = km_between(p["lat"], p["lng"], f.get("lat", p["lat"]), f.get("lng", p["lng"]))
  return "the pin moved %.1f km" % d if d is not None and d > 0.3 else ""


@anvil.server.callable(require_user=True)
def ask_review(place_id):
  """The owner of a place we didn't approve fixed the details and asks for another look."""
  p = owned_place(place_id, allow_admin=False)
  if p["status"] == "pending":
    return place_dict(p, owner_view=True)
  if p["status"] != "rejected":
    raise Exception("This place isn't waiting for a new check. If it's paused, press Submit feedback and tell us.")
  p.update(status="pending", updated=now())
  _notify(sorted(ADMIN_EMAILS), "MonShop: %s asks for another look" % p["name"],
          "Last time you wrote: %s\n\nReview it in the MonShop admin page (#admin)." % (p["reject_reason"] or "no reason"))
  return place_dict(p, owner_view=True)


def _write_extra(p, extra):
  """New columns (hours_week, tz, osm_ref), each written on its own: see common.set_col."""
  if "week" in extra:
    set_col(p, "hours_week", extra["week"])
  if extra.get("tz"):
    set_col(p, "tz", extra["tz"])
  if extra.get("osm_ref"):
    set_col(p, "osm_ref", extra["osm_ref"])


# ---------------------------------------------------------------- opening hours

@anvil.server.callable(require_user=True)
def set_hours(place_id, week, tz=None):
  """Save the weekly table from Shop details. week = {"mo": [["07:30", "18:00"]], ..., "su": []}, or None to clear."""
  p = owned_place(place_id)
  if week is None:
    set_col(p, "hours_week", None)
    p["hours"] = None
  else:
    w = hours_mod.week_from_store(week)
    if w is None:
      raise Exception("Those hours don't look right. Check each day has an opening and a closing time.")
    if not set_col(p, "hours_week", hours_mod.week_to_store(w)):
      raise Exception("Opening hours can't be saved until MonShop's database is updated. Try again later.")
    p["hours"] = hours_mod.summary(w)[:200]
  if hours_mod.valid_tz(tz):
    set_col(p, "tz", str(tz))
  refresh_tonight(p)
  p["updated"] = now()
  return place_dict(p, owner_view=True, tz=tz)


@anvil.server.callable(require_user=True)
def set_today(place_id, mode, until=None, tz=None):
  """The dashboard's Today card: "closed" (closed today), "until" (open until HH:MM today) or "normal". Works for the
  place's own date only, so it ends by itself at midnight shop time."""
  p = owned_place(place_id)
  if mode not in TODAY_MODES:
    raise Exception("Pick Closed today, Open until, or Back to normal.")
  if hours_mod.valid_tz(tz) and not col(p, "tz"):
    set_col(p, "tz", str(tz))
  if mode == "normal":
    set_col(p, "hours_today", None)
    refresh_tonight(p)
    return place_dict(p, owner_view=True, tz=tz)
  day, zone_name = hours_mod.local_today(p, tz)
  if day is None:
    raise Exception("We don't know your shop's time zone yet. Open Shop details and save your hours once.")
  value = {"day": day, "mode": mode}
  if mode == "until":
    t = str(until or "").strip()
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t):
      raise Exception("Pick the time you close today.")
    value["close"] = t.zfill(5)
  if not set_col(p, "hours_today", value):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  refresh_tonight(p)
  p["updated"] = now()
  return place_dict(p, owner_view=True, tz=tz)


@anvil.server.callable(require_user=True)
def set_closures(place_id, closures, tz=None):
  """Days off planned ahead: [{"from": "2026-12-25", "to": "2027-01-02", "note": "Winter break"}]. Replaces the list."""
  p = owned_place(place_id)
  if hours_mod.valid_tz(tz) and not col(p, "tz"):
    set_col(p, "tz", str(tz))
  asked = list(closures or [])
  out = hours_mod.closures_from_store(asked)
  if len(out) != len(asked):
    raise Exception("Check the dates: the last day can't be before the first.")
  if len(out) > 12:
    raise Exception("12 breaks at a time is the most.")
  today = place_day(p)
  for c in out:
    if (date.fromisoformat(c["to"]) - date.fromisoformat(c["from"])).days > 120:
      raise Exception("A break can be 120 days at most.")
    if (date.fromisoformat(c["from"]) - today).days > 400:
      raise Exception("That's more than a year away.")
  out = [c for c in out if date.fromisoformat(c["to"]) >= today]
  if not set_col(p, "closures", out or None):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  refresh_tonight(p)
  p["updated"] = now()
  return place_dict(p, owner_view=True, tz=tz)


@anvil.server.callable(require_user=True)
def set_week_specials(place_id, week, tz=None):
  """{"mo": "Lentil soup", ...}: each day's special shows by itself (part of the shopkeeper pack). Empty = off."""
  p = owned_place(place_id)
  week = week if isinstance(week, dict) else {}
  clean_week = {d: clean(week.get(d), 140) for d in hours_mod.DAYS if clean(week.get(d), 140)}
  if clean_week and not Lifetime.unlocked(current_user()):
    raise anvil.server.PermissionDenied("The week of specials is part of the shopkeeper pack.")
  if hours_mod.valid_tz(tz) and not col(p, "tz"):
    set_col(p, "tz", str(tz))
  if not set_col(p, "week_specials", clean_week or None):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  p["updated"] = now()
  return place_dict(p, owner_view=True, tz=tz)


@anvil.server.callable(require_user=True)
def set_cover(place_id, media):
  p = owned_place(place_id)
  p["cover"] = _check_photo(media, "cover photo")
  return place_dict(p, owner_view=True)


@anvil.server.callable(require_user=True)
def set_special(place_id, text, hours=None, tonight=False, tz=None):
  """tonight=True: until the shop closes today, in the shop's own time; it moves along when today's hours change."""
  p = owned_place(place_id)
  text = clean(text, 140)
  if hours_mod.valid_tz(tz) and not col(p, "tz"):
    set_col(p, "tz", str(tz))
  h = to_float(hours)
  until, day = (now() + timedelta(hours=max(0.25, min(24 * 60, h)))) if (text and h) else None, None
  if text and tonight:
    day, until = tonight_end(p)
  p["special"] = text or None
  p["special_until"] = until
  set_col(p, "special_day", day)
  p["updated"] = now()
  refresh_search_text(p)
  return place_dict(p, owner_view=True)


def tonight_end(p):
  """(day, closing time) for "until we close today", or a friendly refusal when the shop is done for the day."""
  day, end = hours_mod.closing(p)
  if end is None:
    raise Exception("You're closed for the rest of today, so nobody would find it. Pick a longer time, or press Open "
                    "until first.")
  return day, end


@anvil.server.callable(require_user=True)
def close_place(place_id):
  """The owner removes their place and everything posted to it."""
  p = owned_place(place_id, allow_admin=False)
  for it in app_tables.items.search(place=p):
    for r in app_tables.reports.search(item=it):
      r.delete()
    it.delete()
  for table in (app_tables.bookmarks, app_tables.visits, app_tables.ask_replies, app_tables.page_hits):
    for r in table.search(place=p):
      r.delete()
  for idea in app_tables.ideas.search(place=p):
    idea["place"] = None
  from . import api_streets
  api_streets.forget_place(p)
  p.delete()
  return True


# ---------------------------------------------------------------- the shelf

def _item_fields(data):
  data = data or {}
  out = {}
  if "title" in data:
    out["title"] = clean(data.get("title"), 80)
  if "note" in data:
    out["note"] = clean(data.get("note"), 280)
  if "price" in data:
    price = to_float(data.get("price"))
    out["price"] = round(price, 2) if price is not None and 0 <= price <= 1000000 else None
  if "unit" in data:
    out["unit"] = data.get("unit") if data.get("unit") in UNITS else ""
  for k, col in (("special", "is_special"), ("sold_out", "sold_out"), ("pinned", "pinned")):
    if k in data:
      out[col] = bool(data.get(k))
  return out


@anvil.server.callable(require_user=True)
def add_item(place_id, photo, thumb, data):
  p = owned_place(place_id)
  _check_photo(photo)
  _check_photo(thumb)
  it, retired = put_on_shelf(rid(p), photo, thumb, data)
  if p["status"] == "approved":
    from . import api_follow
    api_follow.tell(p)
  return {"item": item_dict(it), "retired": retired, "live": p["status"] == "approved"}


@tables.in_transaction
def put_on_shelf(place_id, photo, thumb, data, via=None):
  """Adds a post and keeps the shelf at 20 (two posts at once can't both take the last spot). -> (row, retired title)"""
  p = by_id(app_tables.places, place_id)
  if p is None:
    raise Exception("That place doesn't exist any more.")
  live = active_items(p, ended=True)
  retired = None
  if len(live) >= MAX_ITEMS:
    # The one to go: something that already ended by itself, else the oldest unpinned post.
    candidates = [it for it in live if not is_live(it)] or [it for it in live if not it["pinned"]] or live
    oldest = min(candidates, key=lambda it: aware(it["created"]) or now())
    retired = (oldest["title"] or "your oldest post") if is_live(oldest) else None
    oldest["active"] = False
  t = now()
  f = _item_fields(data)
  day, end = tonight_end(p) if (data or {}).get("tonight") else (None, None)
  it = app_tables.items.add_row(place=p, photo=photo, thumb=thumb, active=True, created=t, updated=t,
                                color=random.choice(COLORS), is_demo=False, pinned=f.pop("pinned", False),
                                sold_out=f.pop("sold_out", False), **f)
  if day:
    it["ends"], it["ends_day"] = end, day
  if via:
    set_col(it, "via", via)
  p["last_post"] = t
  refresh_search_text(p)
  return it, retired


def _owned_item(item_id):
  it = by_id(app_tables.items, item_id)
  if it is None:
    raise Exception("That post is already gone.")
  owned_place(rid(it["place"]))
  return it


@anvil.server.callable(require_user=True)
def update_item(item_id, data):
  it = _owned_item(item_id)
  f = _item_fields(data)
  if "tonight" in (data or {}):
    day, end = tonight_end(it["place"]) if data["tonight"] else (None, None)
    set_col(it, "ends", end)
    set_col(it, "ends_day", day)
  if f:
    f["updated"] = now()
    it.update(**f)
    refresh_search_text(it["place"])
  return item_dict(it)


@anvil.server.callable(require_user=True)
def delete_item(item_id):
  it = _owned_item(item_id)
  p = it["place"]
  for r in app_tables.reports.search(item=it):
    r.delete()
  it.delete()
  refresh_search_text(p)
  return True


# ---------------------------------------------------------------- dashboard

@anvil.server.callable(require_user=True)
def get_dashboard(place_id=None, tz=None):
  u = current_user()
  mine = list(app_tables.places.search(tables.order_by("created"), owner=u))
  if place_id:
    p = owned_place(place_id)
  elif mine:
    p = mine[0]
  else:
    return None
  week_ago = now() - timedelta(days=7)
  visits_week = len(app_tables.visits.search(place=p, created=q.greater_than(week_ago)))
  members_week = len(app_tables.bookmarks.search(place=p, created=q.greater_than(week_ago)))
  ideas = app_tables.ideas.search()
  building = sum(1 for i in ideas if i["status"] in ("planned", "building"))
  shipped = sum(1 for i in ideas if i["status"] == "shipped")
  scans = pages = 0
  try:
    since = (now() - timedelta(days=6)).date().isoformat()
    for h in app_tables.page_hits.search(place=p, day=q.greater_than_or_equal_to(since)):
      if h["src"] == "qr":
        scans += h["n"] or 0
      else:
        pages += h["n"] or 0
  except Exception as e:  # the page_hits table waits for the Schema Mismatch accept
    print("page_hits:", e)
  from . import api_asks, api_follow, api_sponsor, api_streets
  try:
    asks = api_asks.inbox(p)
    counted = len(app_tables.visits.search(place=p, counted=q.greater_than(week_ago)))
  except Exception as e:  # the asks tables and visits.counted wait for the Schema Mismatch accept
    print("dashboard extras:", e)
    asks, counted = {"waiting": [], "held": []}, 0
  return {
    "asks": asks, "reward": reward_of(p),
    "place": place_dict(p, owner_view=True, tz=tz),
    "items": [item_dict(it) for it in active_items(p, ended=True)],
    "followers": api_follow.followers(p), "streets": api_streets.for_shop(p), "sponsor": api_sponsor.for_shop(p),
    "places": [{"id": rid(x), "name": x["name"], "emoji": x["emoji"], "status": x["status"]} for x in mine],
    "stats": {"members": p["bookmarks"] or 0, "members_week": members_week, "views": p["views"] or 0,
              "visits_week": visits_week, "counted_week": counted, "passes": p["passes_shown"] or 0, "scans_week": scans,
              "page_week": pages + scans},
    "word": word_of_day(p), "max_items": MAX_ITEMS,
    "council": {"building": building, "shipped": shipped},
  }
