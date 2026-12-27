"""Shared server helpers: users, ids, settings, geo maths and the dicts we send to the browser."""
import hashlib
import math
import unicodedata
from datetime import date, datetime, timedelta

import anvil.server
import anvil.users
import anvil.tz
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables, TransactionConflict
from . import AdminAccess
from . import hours as hours_mod

# Anyone signing in with one of these emails is an admin.
ADMIN_EMAILS = AdminAccess.ADMIN_EMAILS  # from the App Secret `admin_emails`

MAX_ITEMS = 20          # a shop's "top 20": the shelf, not a catalogue
MAX_PLACES_PER_USER = 3
MEMBER_DISCOUNT = 5     # % off for anyone who bookmarked the place
KINDS = ("shop", "restaurant")
PLACE_STATUSES = ("pending", "approved", "rejected", "suspended")
CURRENCIES = ("€", "$", "£", "kr", "zł", "CHF", "¥", "₹", "A$", "C$")
UNITS = ("", "each", "/kg", "/100g", "/l", "from", "per person", "/hour")
COLORS = ("g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8")

# Today's code word: printed on the shopper's pass and on the shopkeeper's dashboard.
WORDS = [
  ("🍐", "PEAR"), ("🦊", "FOX"), ("🌻", "SUNFLOWER"), ("🐝", "BEE"), ("🍋", "LEMON"), ("🦉", "OWL"),
  ("🌵", "CACTUS"), ("🐳", "WHALE"), ("🍒", "CHERRY"), ("🦔", "HEDGEHOG"), ("🌈", "RAINBOW"), ("🍄", "MUSHROOM"),
  ("🐙", "OCTOPUS"), ("🥨", "PRETZEL"), ("🪁", "KITE"), ("🐢", "TURTLE"), ("🍉", "MELON"), ("🦋", "BUTTERFLY"),
  ("⚓", "ANCHOR"), ("🎈", "BALLOON"), ("🐧", "PENGUIN"), ("🥥", "COCONUT"), ("🌙", "MOON"), ("🦒", "GIRAFFE"),
  ("🍯", "HONEY"), ("🐿️", "SQUIRREL"), ("🌷", "TULIP"), ("🐸", "FROG"), ("🧁", "CUPCAKE"), ("🦜", "PARROT"),
  ("🥕", "CARROT"), ("🐌", "SNAIL"), ("☂️", "UMBRELLA"), ("🦀", "CRAB"), ("🍓", "STRAWBERRY"), ("🐞", "LADYBUG"),
]
_WORD_SALT = "monshop-counter-word-v1"


# ---------------------------------------------------------------- time & ids

def now():
  return datetime.now(anvil.tz.tzutc())


def word_list(s):
  """Lower-case words without accents, for simple matching."""
  s = unicodedata.normalize("NFKD", str(s or "")).lower()
  return "".join(c if c.isalnum() else " " for c in s if not unicodedata.combining(c)).split()


def aware(d):
  if d is None:
    return None
  if isinstance(d, datetime) and d.tzinfo is None:
    return d.replace(tzinfo=anvil.tz.tzutc())
  return d


def rid(row):
  """Row id as a URL-safe token (Anvil ids look like [123,456])."""
  if row is None:
    return None
  return row.get_id().strip("[]").replace(",", "_")


def by_id(table, token):
  if not token:
    return None
  token = str(token)
  try:
    if "_" in token:
      return table.get_by_id("[" + token.replace("_", ",") + "]")
    return table.get_by_id(token)
  except TransactionConflict:
    raise  # two people saving at once: the transaction has to see this and run again
  except Exception:
    return None


def col(row, name, default=None):
  """A column that may not exist yet in the live database (new columns wait for the Schema Mismatch accept)."""
  try:
    v = row[name]
  except TransactionConflict:
    raise
  except Exception:
    return default
  return default if v is None else v


def set_col(row, name, value):
  """Write a new column on its own, so a missing column never breaks the rest of a save. True if it worked."""
  try:
    row[name] = value
    return True
  except TransactionConflict:
    raise
  except Exception as e:
    print("column %s not written: %s" % (name, e))
    return False


def table(name):
  """A table that may not exist yet in the live database (new tables wait for the Schema Mismatch accept), or None."""
  return getattr(app_tables, name, None)


def clean(s, limit=200):
  return (str(s) if s is not None else "").strip()[:limit]


def to_float(v):
  try:
    if v is None or v == "":
      return None
    f = float(str(v).replace(",", "."))
    if math.isnan(f) or math.isinf(f):
      return None
    return f
  except (TypeError, ValueError):
    return None


# ---------------------------------------------------------------- users

def _name_from_email(u):
  base = (u["email"] or "Friend").split("@")[0]
  return base.replace(".", " ").replace("_", " ").title()[:40]


def public_name(u, nobody="A member"):
  """The name other people may see: only one the person typed, never one made from their email address."""
  name = (u["display_name"] or "").strip() if u is not None else ""
  return name if name and name != _name_from_email(u) else nobody


def ensure_defaults(u):
  ch = {}
  if not u["display_name"]:
    ch["display_name"] = _name_from_email(u)
  admin = AdminAccess.may_promote(u)
  if admin and not u["is_admin"]:
    ch["is_admin"] = True
  if ch:
    u.update(**ch)


def current_user(required=True):
  u = anvil.users.get_user()
  if u is None:
    if required:
      raise anvil.server.PermissionDenied("Please sign in first.")
    return None
  if u["enabled"] is False:
    raise anvil.server.PermissionDenied("This account is switched off. Contact MonShop support.")
  ensure_defaults(u)
  return u


def require_admin():
  u = current_user()
  if not u["is_admin"]:
    raise anvil.server.PermissionDenied("Admins only.")
  return u


def initials(name):
  parts = [p for p in (name or "?").split() if p]
  if not parts:
    return "?"
  if len(parts) == 1:
    return parts[0][:2].upper()
  return (parts[0][0] + parts[-1][0]).upper()


def owned_place(place_id, allow_admin=True):
  """The place, if the signed-in user owns it (or is an admin). Otherwise PermissionDenied."""
  u = current_user()
  p = by_id(app_tables.places, place_id)
  if p is None:
    raise anvil.server.PermissionDenied("That place doesn't exist any more.")
  if p["owner"] != u and not (allow_admin and u["is_admin"]):
    raise anvil.server.PermissionDenied("Only the owner can change this place.")
  return p


# ---------------------------------------------------------------- settings

SETTING_DEFAULTS = {
  "auto_approve_shop": False,
  "auto_approve_restaurant": False,
  "demo_seeded": False,
}


def get_setting(key):
  row = app_tables.settings.get(key=key)
  if row is None or row["value"] is None:
    return SETTING_DEFAULTS.get(key)
  return row["value"]


def set_setting(key, value):
  row = app_tables.settings.get(key=key)
  if row is None:
    app_tables.settings.add_row(key=key, value=value)
  else:
    row["value"] = value


# ---------------------------------------------------------------- geo

def km_between(lat1, lng1, lat2, lng2):
  if None in (lat1, lng1, lat2, lng2):
    return None
  r = 6371.0
  p1, p2 = math.radians(lat1), math.radians(lat2)
  dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
  a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
  return 2 * r * math.asin(math.sqrt(a))


def places_near(lat, lng, radius_km, statuses=("approved",)):
  """[(km, place_row)] within radius, nearest first. Fine for thousands of places; swap for a
  geohash column if MonShop ever outgrows that."""
  lat, lng = to_float(lat), to_float(lng)
  radius_km = max(0.5, min(80.0, to_float(radius_km) or 8.0))
  out = []
  rows = app_tables.places.search(status=q.any_of(*statuses))
  for p in rows:
    if p["lat"] is None or p["lng"] is None:
      continue
    d = km_between(lat, lng, p["lat"], p["lng"]) if lat is not None else 0.0
    if d is not None and d <= radius_km:
      out.append((d, p))
  out.sort(key=lambda t: t[0])
  return out


# ---------------------------------------------------------------- code word

def place_day(p):
  """Today's date where the shop is (UTC when its time zone isn't known): the word and the visit count change at the
  shop's own midnight, not in the middle of the evening."""
  z = hours_mod.zone(hours_mod.place_tz(p))
  return now().astimezone(z).date() if z is not None else now().date()


def word_of_day(place, day=None):
  day = day or place_day(place)
  h = hashlib.sha256(f"{_WORD_SALT}|{rid(place)}|{day.isoformat()}".encode("utf-8")).hexdigest()
  emoji, word = WORDS[int(h[:8], 16) % len(WORDS)]
  return {"emoji": emoji, "word": word}


# ---------------------------------------------------------------- dicts for the browser

def special_of(p):
  """{text, until, src} of what is on the board right now, or None. Never something that has ended: "until we close"
  ends at the shop's own closing time, and a line from the week of specials stops when that day's opening does."""
  text = p["special"] or ""
  until = aware(p["special_until"])
  if text and (until is None or until >= now()):
    return {"text": text, "until": until, "src": "typed"}
  return _planned_special(p)


def _planned_special(p):
  """Today's line from the week of specials (set once, changes by itself at the shop's midnight)."""
  week = col(p, "week_specials")
  if not isinstance(week, dict):
    return None
  day, end = hours_mod.closing(p)
  if end is None:  # closed for the rest of the day: nobody should come for it
    return None
  text = clean(week.get(hours_mod.DAYS[date.fromisoformat(day).weekday()]), 140)
  return {"text": text, "until": end, "src": "week"} if text else None


def ends_at(p, until):
  """"18:00" in the shop's own time when `until` is less than a day away, else ""."""
  until = aware(until)
  if until is None or not now() < until < now() + timedelta(hours=24):
    return ""
  z = hours_mod.zone(hours_mod.place_tz(p)) or anvil.tz.tzutc()
  return until.astimezone(z).strftime("%H:%M")


def is_live(it):
  """On the shelf for shoppers: a post marked "only today" leaves by itself when the shop closes."""
  ends = aware(col(it, "ends"))
  return bool(it["active"]) and (ends is None or ends > now())


def refresh_tonight(p):
  """The shop changed today's hours: everything promised "until we close" moves with the new closing time."""
  day, end = hours_mod.closing(p)
  if day is None:
    return
  if col(p, "special_day") == day and p["special"]:
    p["special_until"] = end or now()
  for it in app_tables.items.search(place=p, active=True):
    if col(it, "ends_day") == day:
      it["ends"] = end or now()


def place_dict(p, dist=None, owner_view=False, tz=None):
  """tz = the viewer's time zone (from the browser), used when the place has none saved."""
  sp = special_of(p)
  week = hours_mod.week_of(p)
  d = {
    "id": rid(p), "name": p["name"] or "Unnamed place", "kind": p["kind"] or "shop",
    "category": p["category"] or "", "emoji": p["emoji"] or ("🍽️" if p["kind"] == "restaurant" else "🛍️"),
    "tagline": p["tagline"] or "", "about": p["about"] or "", "address": p["address"] or "",
    "lat": p["lat"], "lng": p["lng"], "hours": p["hours"] or "", "phone": p["phone"] or "",
    "website": p["website"] or "", "currency": p["currency"] or "€", "cover": p["cover"],
    "color": p["color"] or "g1", "special": sp["text"] if sp else "", "special_until": sp["until"] if sp else None,
    "special_at": ends_at(p, sp["until"]) if sp else "",
    "bookmarks": p["bookmarks"] or 0, "status": p["status"] or "pending",
    "last_post": p["last_post"], "is_demo": bool(p["is_demo"]),
    "open_state": hours_mod.open_state(p, tz, week=week),
    "closures": hours_mod.closures_of(p, tz), "special_src": sp["src"] if sp else "",
    "asks": p["status"] == "approved" and not p["is_demo"] and p["owner"] is not None and not col(p, "asks_off", False),
    "hours_week": hours_mod.week_to_store(week), "hours_line": hours_mod.summary(week) if week else (p["hours"] or ""),
    "osm_ref": col(p, "osm_ref", ""),
  }
  if dist is not None:
    d["dist"] = round(dist, 2)
  if owner_view:
    d.update({
      "reject_reason": p["reject_reason"] or "", "views": p["views"] or 0, "passes_shown": p["passes_shown"] or 0,
      "created": p["created"], "special_raw": p["special"] or "", "special_until_raw": p["special_until"],
      "hours_saved": hours_mod.week_to_store(hours_mod.week_from_store(col(p, "hours_week"))),
      "hours_today": col(p, "hours_today"), "tz": col(p, "tz", ""), "asks_off": bool(col(p, "asks_off", False)),
      "week_specials": col(p, "week_specials") or {}, "reward": col(p, "reward"),
      "post_link": {"since": col(p, "post_key_at"), "used": col(p, "post_key_used")} if col(p, "post_key") else None,
    })
  return d


def item_dict(it, with_place=None):
  d = {
    "id": rid(it), "title": it["title"] or "", "price": it["price"], "unit": it["unit"] or "",
    "note": it["note"] or "", "special": bool(it["is_special"]), "sold_out": bool(it["sold_out"]),
    "pinned": bool(it["pinned"]), "photo": it["photo"], "thumb": it["thumb"] or it["photo"],
    "emoji": it["emoji"] or "", "color": it["color"] or "g3", "created": it["created"], "taps": int(col(it, "taps", 0)),
    "has_photo": it["photo"] is not None or it["thumb"] is not None, "ends": col(it, "ends"), "ended": not is_live(it),
    "ends_at": ends_at(with_place if with_place is not None else it["place"], col(it, "ends")) if col(it, "ends") else "",
    "only_today": bool(col(it, "ends_day")),
  }
  if with_place is not None:
    p = with_place
    d["place"] = {"id": rid(p), "name": p["name"], "emoji": p["emoji"], "kind": p["kind"],
                  "currency": p["currency"] or "€", "lat": p["lat"], "lng": p["lng"], "is_demo": bool(p["is_demo"])}
  return d


def shelf_sort_key(it):
  """The shopkeeper's own pins, then the newest. Nothing else moves a post, and nothing paid ever does."""
  c = aware(it["created"]) or datetime(2000, 1, 1, tzinfo=anvil.tz.tzutc())
  return (0 if it["pinned"] else 1, -c.timestamp())


def active_items(place, ended=False):
  """The shelf in order. ended=True (the owner's own view) also gives the "only today" posts that are over."""
  rows = [it for it in app_tables.items.search(place=place, active=True) if ended or is_live(it)]
  rows.sort(key=shelf_sort_key)
  return rows


def refresh_search_text(place):
  """Keep a flat text copy of the shop + shelf for admin search and future server-side search."""
  bits = [place["name"], place["category"], place["tagline"], place["about"], place["address"], place["special"]]
  for it in app_tables.items.search(place=place, active=True):
    bits.append(it["title"])
    bits.append(it["note"])
  place["search_text"] = " ".join(b for b in bits if b).lower()[:4000]
