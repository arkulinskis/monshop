"""Seasonal walks (trails) of an association: a route past the member shops that said yes, on the app's own map.

    save_trail / set_trail_live / delete_trail     the association
    join_trail / leave_trail                       a member shop puts itself on the walk, with one line of its own
    get_trail(id)                                  the public page #trail/<id>: stops in walking order, open or closed now

The walking order is worked out from the pins: from the first stop always to the nearest shop that is left.
"""
import math
from datetime import date, timedelta

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from .common import current_user, owned_place, rid, by_id, clean, now, km_between, table

THEMES = {"winter": "🎄", "terrace": "☂️", "food": "🥐", "own": "🚶"}
MIN_STOPS = 3
MAX_TRAILS = 12
SOON_DAYS = 14


def _today(t):
  from .api_streets import today_of
  return today_of(t["street"])


def _state(t):
  today = _today(t).isoformat()
  return "over" if today > t["ends"] else "soon" if today < t["starts"] else "on"


def _shown(t):
  """Can anyone see it?"""
  return t["status"] == "live" and t["street"] is not None and t["street"]["status"] == "approved"


def stops(t):
  """The shops that said yes, in walking order."""
  rows = [x for x in app_tables.trail_stops.search(tables.order_by("joined"), trail=t)
          if x["place"] is not None and x["place"]["status"] == "approved" and x["place"]["lat"] is not None]
  if not rows:
    return []
  first = next((x for x in rows if rid(x["place"]) == t["first"]), None) or min(rows, key=lambda x: (x["place"]["lng"], x["place"]["lat"]))
  out, left = [first], [x for x in rows if x is not first]
  while left:
    at = out[-1]["place"]
    k = math.cos(math.radians(at["lat"]))
    nxt = min(left, key=lambda x: (x["place"]["lat"] - at["lat"]) ** 2 + ((x["place"]["lng"] - at["lng"]) * k) ** 2)
    left = [x for x in left if x is not nxt]
    out.append(nxt)
  return out


def _dict(t, n=None):
  return {"id": rid(t), "title": t["title"], "theme": t["theme"], "emoji": THEMES.get(t["theme"], "🚶"), "about": t["about"] or "",
          "starts": t["starts"], "ends": t["ends"], "status": t["status"], "state": _state(t), "first": t["first"] or "",
          "stops": len(stops(t)) if n is None else n, "is_demo": bool(t["is_demo"])}


def of_street(s):
  return [dict(_dict(t), shops=[{"id": rid(x["place"]), "name": x["place"]["name"]} for x in stops(t)])
          for t in app_tables.trails.search(tables.order_by("created", ascending=False), street=s)]


def public_of(s):
  return [_dict(t) for t in app_tables.trails.search(tables.order_by("starts"), street=s) if _shown(t) and _state(t) != "over"]


def near(rows):
  """Walks on now or soon that pass one of these places (the map's own data), for one line on the map page."""
  tab = table("trail_stops")
  if tab is None or not rows:
    return []
  ids, seen, out = {rid(p) for p in rows}, set(), []
  for t in app_tables.trails.search(status="live"):
    if not _shown(t) or _state(t) == "over" or date.fromisoformat(t["starts"]) > _today(t) + timedelta(days=SOON_DAYS):
      continue
    ss = stops(t)
    if len(ss) >= MIN_STOPS and any(rid(x["place"]) in ids for x in ss) and rid(t) not in seen:
      seen.add(rid(t))
      out.append(_dict(t, len(ss)))
  return out[:3]


def for_shop(s, p):
  """The walks a member shop can join or is on."""
  out = []
  for t in app_tables.trails.search(tables.order_by("starts"), street=s):
    if _state(t) == "over":
      continue
    x = next(iter(app_tables.trail_stops.search(trail=t, place=p)), None)
    out.append(dict(_dict(t), joined=x is not None, note=(x["note"] or "") if x is not None else ""))
  return out


def live_with(s, p):
  return [_dict(t) for t in app_tables.trails.search(street=s) if _shown(t) and _state(t) != "over"
          and len(app_tables.trail_stops.search(trail=t, place=p))]


# ---------------------------------------------------------------- the association

def _own(trail_id):
  from .api_streets import own_street
  t = by_id(app_tables.trails, trail_id)
  if t is None:
    raise anvil.server.PermissionDenied("That walk is gone.")
  own_street(rid(t["street"]))
  return t


@anvil.server.callable(require_user=True)
def save_trail(street_id, trail_id, data):
  from .api_streets import own_street, get_association
  s, data = own_street(street_id), data or {}
  title = clean(data.get("title"), 70)
  if len(title) < 3:
    raise Exception("Give the walk a name.")
  try:
    a, b = date.fromisoformat(str(data.get("starts"))), date.fromisoformat(str(data.get("ends")))
  except ValueError:
    raise Exception("Pick the first and the last day.")
  if b < a or (b - a).days > 200:
    raise Exception("Check the days: a walk lasts 200 days at most, and ends after it starts.")
  theme = data.get("theme") if data.get("theme") in THEMES else "own"
  values = dict(title=title, theme=theme, about=clean(data.get("about"), 300), starts=a.isoformat(), ends=b.isoformat(),
                first=clean(data.get("first"), 40))
  if trail_id:
    t = _own(trail_id)
    if t["street"] != s:
      raise anvil.server.PermissionDenied("That walk belongs to another street.")
    t.update(**values)
  else:
    _new_trail(rid(s), values, current_user())
  return get_association(street_id)


def _may_open_another(s, u):
  from .api_streets import unlocked
  return unlocked(u) or not any(_state(t) != "over" for t in app_tables.trails.search(street=s))


@tables.in_transaction
def _new_trail(street_id, values, u):
  from .api_streets import LOCKED
  s = by_id(app_tables.streets, street_id)
  if not _may_open_another(s, u):
    raise anvil.server.PermissionDenied("One walk at a time is free. More at once: " + LOCKED[0].lower() + LOCKED[1:])
  if len(app_tables.trails.search(street=s)) >= MAX_TRAILS:
    raise Exception("That's %d walks. Delete an old one first." % MAX_TRAILS)
  s["changed"] = now()  # two clicks at once meet here
  app_tables.trails.add_row(street=s, status="draft", created=now(), is_demo=False, **values)


@anvil.server.callable(require_user=True)
def set_trail_live(trail_id, live):
  from .api_streets import get_association
  t = _own(trail_id)
  if live and len(stops(t)) < MIN_STOPS:
    raise Exception("A walk needs at least %d shops. Your shops join from their own dashboard." % MIN_STOPS)
  t["status"] = "live" if live else "draft"
  return get_association(rid(t["street"]))


@anvil.server.callable(require_user=True)
def delete_trail(trail_id):
  from .api_streets import get_association
  t = _own(trail_id)
  sid = rid(t["street"])
  for x in app_tables.trail_stops.search(trail=t):
    x.delete()
  t.delete()
  return get_association(sid)


# ---------------------------------------------------------------- a member shop

@anvil.server.callable(require_user=True)
def join_trail(trail_id, place_id, note=""):
  from .api_streets import for_shop as streets_for_shop
  p = owned_place(place_id, allow_admin=False)
  _join_trail(trail_id, rid(p), clean(note, 100))
  return streets_for_shop(p)


@tables.in_transaction
def _join_trail(trail_id, place_id, note):
  t, p = by_id(app_tables.trails, trail_id), by_id(app_tables.places, place_id)
  if t is None or _state(t) == "over":
    raise Exception("This walk is over.")
  if not len(app_tables.street_shops.search(street=t["street"], place=p, left=None)):
    raise anvil.server.PermissionDenied("This walk is for the shops of %s." % t["street"]["name"])
  x = next(iter(app_tables.trail_stops.search(trail=t, place=p)), None)
  if x is None:
    t["changed"] = now()  # a double tap meets here
    app_tables.trail_stops.add_row(trail=t, place=p, note=note, joined=now())
  else:
    x["note"] = note


@anvil.server.callable(require_user=True)
def leave_trail(trail_id, place_id):
  from .api_streets import for_shop as streets_for_shop
  p = owned_place(place_id, allow_admin=False)
  t = by_id(app_tables.trails, trail_id)
  if t is not None:
    for x in app_tables.trail_stops.search(trail=t, place=p):
      x.delete()
  return streets_for_shop(p)


# ---------------------------------------------------------------- the walk itself

@anvil.server.callable
def get_trail(trail_id):
  from .api_streets import brief
  t = by_id(app_tables.trails, trail_id)
  u = current_user(required=False)
  own = t is not None and u is not None and t["street"]["owner"] == u
  if t is None or not (_shown(t) or own):
    raise anvil.server.PermissionDenied("This walk isn't open. It may be over, or not ready yet.")
  ss = stops(t)
  km = sum(km_between(a["place"]["lat"], a["place"]["lng"], b["place"]["lat"], b["place"]["lng"]) or 0 for a, b in zip(ss, ss[1:]))
  s = t["street"]
  return dict(_dict(t, len(ss)), street={"id": rid(s), "name": s["name"], "city": s["city"] or ""}, km=round(km, 2),
              preview=not _shown(t), places=[dict(brief(x["place"]), note=x["note"] or "") for x in ss])
