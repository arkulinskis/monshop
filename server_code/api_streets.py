"""Merchants' associations: a shared page for one shopping street, and the street stamp card.

Shops JOIN BY THEMSELVES with the association's link and leave when they like. What the association sees:
  - what anyone can see: which member shops are live, when they last posted, their specials;
  - totals per finished week, for all shops together: visits counted at the counters and web page visits. Only for shops
    that were in for the whole week, only when at least 5 shops are in and 3 of them have visits, and never a total under 5.
    So nobody, neighbour or association, can work out one shop's number. Weeks are written down once (street_weeks) and not
    recalculated, so a shop that joins or leaves can't be read off the difference either.
  - never who the visitors are.
An association's public parts (street page, walks, stamp card) wait until a person at MonShop has checked it.

Street stamp card: every shop where the shopkeeper counted your visit (api_counter: once per person, shop and day) is one
stamp. `need` different shops fill the card. The perk, its number and the end date are the association's.
"""
import secrets
from datetime import date, datetime, timedelta

import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import Lifetime
from . import hours as hours_mod
from .common import (current_user, require_admin, owned_place, rid, by_id, clean, now, aware, col, set_col, table, special_of,
                     ends_at, ADMIN_EMAILS)

PACK = "street"          # lifetime_config.PRODUCTS
MAX_STREETS = 3
MAX_SHOPS = 300
MAX_STREETS_PER_SHOP = 3
MIN_SHOPS, MIN_GIVERS, MIN_TOTAL = 5, 3, 5
MAX_WEEKS = 26
ACTIVE_DAYS = 14
PICK_UP_DAYS = 14        # a full card can still be handed in this long after the end
LOCKED = "This is part of the association pack."


def unlocked(u):
  return Lifetime.unlocked(u, product=PACK)


def _zone(s):
  return hours_mod.zone(col(s, "tz")) or hours_mod.zone("UTC")


def today_of(s):
  return now().astimezone(_zone(s)).date()


def own_street(street_id):
  u = current_user()
  s = by_id(app_tables.streets, street_id)
  if s is None or s["owner"] != u:
    raise anvil.server.PermissionDenied("Only the association itself can open this page.")
  return s


def members(s):
  return [m for m in app_tables.street_shops.search(tables.order_by("joined"), street=s, left=None)
          if m["place"] is not None and m["place"]["status"] == "approved"]


def memberships(p):
  t = table("street_shops")
  return [] if t is None else [m for m in t.search(place=p, left=None) if m["street"] is not None]


def brief(p):
  """What anyone can see about a shop, small."""
  sp = special_of(p)
  return {"id": rid(p), "name": p["name"], "emoji": p["emoji"] or "🛍️", "color": p["color"] or "g1", "address": p["address"] or "",
          "kind": p["kind"] or "shop", "category": p["category"] or "", "lat": p["lat"], "lng": p["lng"],
          "open_state": hours_mod.open_state(p), "special": sp["text"] if sp else "", "special_until": sp["until"] if sp else None,
          "special_at": ends_at(p, sp["until"]) if sp else "", "last_post": p["last_post"], "is_demo": bool(p["is_demo"])}


def is_active(p):
  last = aware(p["last_post"])
  return special_of(p) is not None or (last is not None and last > now() - timedelta(days=ACTIVE_DAYS))


# ---------------------------------------------------------------- the association's account

@anvil.server.callable(require_user=True)
def save_street(street_id, data, tz=None):
  """Creates (street_id None) or changes an association's page. A new name is checked by a person again."""
  u, data = current_user(), data or {}
  name, city = clean(data.get("name"), 80), clean(data.get("city"), 60)
  if len(name) < 3:
    raise Exception("What's the street or association called?")
  about = clean(data.get("about"), 400)
  if not street_id:
    s = _new_street(u, name, city, about, tz if hours_mod.valid_tz(tz) else "UTC")
    from .api_seller import _notify
    _notify(sorted(ADMIN_EMAILS), "MonShop: new association to check: %s" % name,
            "%s made a page for \"%s\" (%s). Check that they really speak for it: MonShop admin page, Associations (#admin)."
            % (u["email"], name, city or "no city"))
    return rid(s)
  s = own_street(street_id)
  if name != s["name"] and s["status"] == "approved":
    s["status"] = "pending"
  s.update(name=name, city=city, about=about)
  return rid(s)


@tables.in_transaction
def _new_street(u, name, city, about, tz):
  u = app_tables.users.get_by_id(u.get_id())
  if len(app_tables.streets.search(owner=u)) >= MAX_STREETS:
    raise Exception("One account can run %d streets." % MAX_STREETS)
  set_col(u, "streets_at", now())  # two clicks at once meet here, so the limit holds
  return app_tables.streets.add_row(owner=u, name=name, city=city, about=about, status="pending", code=_code(), tz=tz,
                                    created=now(), is_demo=False, card_stamps=0, card_earned=0)


def _code():
  return "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))


def mine(u):
  t = table("streets")
  return [] if t is None else [{"id": rid(s), "name": s["name"]} for s in t.search(tables.order_by("created"), owner=u)]


@anvil.server.callable(require_user=True)
def get_association(street_id=None):
  """The dashboard, or None when this account runs no association yet."""
  u = current_user()
  if not street_id:
    s = next(iter(app_tables.streets.search(tables.order_by("created"), owner=u)), None)
    if s is None:
      return None
  else:
    s = own_street(street_id)
  _write_weeks(rid(s))
  from . import api_trails
  has = unlocked(u)
  ms = members(s)
  shops = [dict(brief(m["place"]), joined=m["joined"], active=is_active(m["place"])) for m in ms]
  weeks = [dict(w["data"], week=w["week"]) for w in app_tables.street_weeks.search(tables.order_by("week"), street=s)]
  monday = _monday(today_of(s))
  return {"street": _street_dict(s), "streets": mine(u), "shops": shops, "active": sum(1 for x in shops if x["active"]),
          "specials": [x for x in shops if x["special"]][:8], "weeks": (weeks if has else weeks[-1:])[-MAX_WEEKS:],
          "weeks_kept": len(weeks), "next_week": (monday + timedelta(days=7)).isoformat(), "pack": has,
          "rules": {"shops": MIN_SHOPS, "givers": MIN_GIVERS, "total": MIN_TOTAL, "active_days": ACTIVE_DAYS},
          "card": _card_admin(s), "trails": api_trails.of_street(s)}


def _street_dict(s):
  return {"id": rid(s), "name": s["name"], "city": s["city"] or "", "about": s["about"] or "", "status": s["status"],
          "code": s["code"], "created": s["created"], "is_demo": bool(s["is_demo"])}


@anvil.server.callable(require_user=True)
def new_join_code(street_id):
  """The old link and QR code stop working. Shops that are in stay in."""
  s = own_street(street_id)
  s["code"] = _code()
  return s["code"]


@anvil.server.callable(require_user=True)
def remove_shop(street_id, place_id):
  s = own_street(street_id)
  _leave(rid(s), place_id)
  return get_association(street_id)


@anvil.server.callable(require_user=True)
def close_street(street_id):
  s = own_street(street_id)
  today = today_of(s).isoformat()
  owed = sum(1 for c in app_tables.street_cards.search(street=s, given=None, done=q.not_(None)) if (c["valid_to"] or "") >= today)
  if owed:
    raise Exception("%s still to be handed over for a full card. Close the page after that, or when the pick-up time is over."
                    % ("1 perk is" if owed == 1 else "%d perks are" % owed))
  _erase(s)
  return True


def _erase(s):
  for t in app_tables.trails.search(street=s):
    for x in app_tables.trail_stops.search(trail=t):
      x.delete()
    t.delete()
  for tab in (app_tables.street_shops, app_tables.street_weeks, app_tables.street_cards):
    for r in tab.search(street=s):
      r.delete()
  s.delete()


# ---------------------------------------------------------------- shops join and leave

@anvil.server.callable
def join_info(code):
  """What a shopkeeper sees before joining: whose link it is, and which of their shops could join."""
  s = app_tables.streets.get(code=clean(code, 20)) if clean(code, 20) else None
  if s is None:
    raise anvil.server.PermissionDenied("This link has ended. Ask your association for the new one.")
  u = current_user(required=False)
  mine_ = []
  if u is not None:
    inside = {rid(m["place"]) for m in app_tables.street_shops.search(street=s, left=None) if m["place"] is not None}
    mine_ = [{"id": rid(p), "name": p["name"], "emoji": p["emoji"] or "🛍️", "live": p["status"] == "approved", "in": rid(p) in inside}
             for p in app_tables.places.search(tables.order_by("created"), owner=u)]
  return {"id": rid(s), "name": s["name"], "city": s["city"] or "", "about": s["about"] or "", "checked": s["status"] == "approved",
          "shops": len(members(s)), "mine": mine_}


@anvil.server.callable(require_user=True)
def join_street(code, place_id):
  p = owned_place(place_id, allow_admin=False)
  if p["status"] != "approved":
    raise Exception("Your shop has to be live on MonShop first.")
  _join(clean(code, 20), rid(p))
  return join_info(code)


@tables.in_transaction
def _join(code, place_id):
  s = app_tables.streets.get(code=code)
  if s is None:
    raise anvil.server.PermissionDenied("This link has ended. Ask your association for the new one.")
  p = by_id(app_tables.places, place_id)
  if len(app_tables.street_shops.search(street=s, place=p, left=None)):
    return
  if len(memberships(p)) >= MAX_STREETS_PER_SHOP:
    raise Exception("A shop can be in %d associations." % MAX_STREETS_PER_SHOP)
  if len(app_tables.street_shops.search(street=s, left=None)) >= MAX_SHOPS:
    raise Exception("This association is full.")
  s["changed"] = now()  # a double tap meets here, so a shop is in only once
  app_tables.street_shops.add_row(street=s, place=p, joined=now(), left=None)


@anvil.server.callable(require_user=True)
def leave_street(street_id, place_id):
  p = owned_place(place_id, allow_admin=False)
  _leave(street_id, rid(p))
  return for_shop(p)


@tables.in_transaction
def _leave(street_id, place_id):
  s, p = by_id(app_tables.streets, street_id), by_id(app_tables.places, place_id)
  if s is None or p is None:
    return
  for m in app_tables.street_shops.search(street=s, place=p, left=None):
    m["left"] = now()
  _forget_in(s, p)


def _forget_in(s, p):
  """The shop's name leaves the walks, the pick-up spot and the "most opened" lists. Totals stay totals."""
  pid = rid(p)
  for t in app_tables.trails.search(street=s):
    for x in app_tables.trail_stops.search(trail=t, place=p):
      x.delete()
  for w in app_tables.street_weeks.search(street=s):
    top = w["data"].get("top") or []
    if any(x["pid"] == pid for x in top):
      w["data"] = dict(w["data"], top=[x for x in top if x["pid"] != pid])
  c = s["card"]
  if c and c.get("where") == pid:
    s["card"] = dict(c, where="")
  for r in app_tables.street_cards.search(street=s, given=None):
    if r["pick_up"] == pid:
      r["pick_up"] = ""


def forget_place(p):
  """The shop closes its page for good (api_seller.close_place)."""
  if table("street_shops") is None:
    return
  for m in app_tables.street_shops.search(place=p):
    if m["street"] is not None:
      _forget_in(m["street"], p)
    m.delete()
  for tab in (app_tables.trail_stops, app_tables.sponsors):
    for r in tab.search(place=p):
      r.delete()


def for_shop(p):
  """The shopkeeper's side: the associations this shop is in, and walks it can join."""
  from . import api_trails
  out = []
  for m in memberships(p):
    s = m["street"]
    out.append({"id": rid(s), "name": s["name"], "joined": m["joined"], "checked": s["status"] == "approved",
                "card": _card_public(s), "walks": api_trails.for_shop(s, p)})
  return out


def around(p):
  """For the public shop page: the checked associations with something going on here."""
  from . import api_trails
  out = []
  for m in memberships(p):
    s = m["street"]
    if s["status"] != "approved":
      continue
    card, walks = _card_public(s), api_trails.live_with(s, p)
    if card or walks:
      out.append({"id": rid(s), "name": s["name"], "card": card, "walks": walks, "is_demo": bool(s["is_demo"])})
  return out


# ---------------------------------------------------------------- finished weeks

def _monday(d):
  return d - timedelta(days=d.weekday())


def _utc(s, day):
  return datetime(day.year, day.month, day.day, tzinfo=_zone(s))


@tables.in_transaction
def _write_weeks(street_id):
  """Writes down every finished week that isn't there yet (there is no timer: it happens when the page is opened)."""
  s = by_id(app_tables.streets, street_id)
  if s is None:
    return
  this = _monday(today_of(s))
  first = _monday(aware(s["created"]).astimezone(_zone(s)).date())
  if s["weeks_to"]:
    first = date.fromisoformat(s["weeks_to"]) + timedelta(days=7)
  first = max(first, this - timedelta(days=7 * MAX_WEEKS))
  if first >= this:
    return
  while first < this:
    data = _week(s, first)
    if data["shops"]:
      app_tables.street_weeks.add_row(street=s, week=first.isoformat(), data=data)
    first += timedelta(days=7)
  s["weeks_to"] = (this - timedelta(days=7)).isoformat()


def _together(s, per_shop, rows):
  """The total of all shops, or None when it could give one shop away. Whoever runs the association may have shops in it
  and knows their numbers, so what is left without them must still come from MIN_GIVERS different shopkeepers."""
  others = {rid(p): ("shop", rid(p)) if p["owner"] is None else ("user", p["owner"].get_id()) for p in rows if p["owner"] != s["owner"] or p["owner"] is None}
  givers = {others[pid] for pid, n in per_shop.items() if n and pid in others}
  total = int(sum(per_shop.values()))
  return total if len(rows) >= MIN_SHOPS and len(givers) >= MIN_GIVERS and total >= MIN_TOTAL else None


def _week(s, monday):
  a, b = _utc(s, monday), _utc(s, monday + timedelta(days=7))
  rows = [m["place"] for m in members(s) if aware(m["joined"]) <= a]
  out = {"shops": len(rows), "active": 0, "posts": 0, "counted": None, "pages": None, "top": []}
  if not rows:
    return out
  shops, visits, pages, posts, specials = q.any_of(*rows), {}, {}, {}, []
  for v in app_tables.visits.search(place=shops, counted=q.between(a, b)):
    visits[rid(v["place"])] = visits.get(rid(v["place"]), 0) + 1
  for h in app_tables.page_hits.search(place=shops, day=q.between(monday.isoformat(), (monday + timedelta(days=7)).isoformat())):
    pages[rid(h["place"])] = pages.get(rid(h["place"]), 0) + (h["n"] or 0)
  for it in app_tables.items.search(place=shops, created=q.between(a, b)):
    pid = rid(it["place"])
    posts[pid] = posts.get(pid, 0) + 1
    if it["is_special"] and int(col(it, "taps", 0)) >= MIN_TOTAL:
      specials.append((-int(col(it, "taps", 0)), {"pid": pid, "shop": it["place"]["name"], "emoji": it["place"]["emoji"] or "",
                                                 "title": it["title"] or "A special"}))
  specials.sort(key=lambda t: (t[0], t[1]["shop"], t[1]["title"]))
  out.update(active=len(posts), posts=sum(posts.values()), counted=_together(s, visits, rows), pages=_together(s, pages, rows),
             top=[x for _, x in specials[:5]])
  return out


# ---------------------------------------------------------------- the street stamp card

def _card(s):
  c = col(s, "card")
  return c if isinstance(c, dict) and c.get("perk") else None


def _running(s):
  c = _card(s)
  return c if c and c.get("on") and s["status"] == "approved" and c["until"] >= today_of(s).isoformat() else None


def _where_name(c):
  p = by_id(app_tables.places, c.get("where")) if c.get("where") else None
  return p["name"] if p is not None else ""


def _card_public(s):
  c = _running(s)
  if c is None:
    return None
  return {"need": c["need"], "perk": c["perk"], "until": c["until"], "where": _where_name(c),
          "left": max(0, c["limit"] - int(s["card_earned"] or 0))}


def _card_admin(s):
  c = _card(s)
  if c is None:
    return None
  given = len(app_tables.street_cards.search(street=s, round=c["round"], given=q.not_(None)))
  people = len(app_tables.street_cards.search(street=s, round=c["round"]))
  stamps = int(s["card_stamps"] or 0)
  return dict(c, running=_running(s) is not None, over=c["until"] < today_of(s).isoformat(), earned=int(s["card_earned"] or 0),
              given=given, people=people if people >= MIN_TOTAL else None, stamps=stamps if stamps >= MIN_TOTAL else None,
              started=people > 0)


@anvil.server.callable(require_user=True)
def set_card(street_id, need, perk, until, limit, where=""):
  s = own_street(street_id)
  if not unlocked(current_user()):
    raise anvil.server.PermissionDenied(LOCKED)
  perk = clean(perk, 80)
  if len(perk) < 3:
    raise Exception("What do people get for a full card?")
  try:
    need, limit, day = int(need), int(limit), date.fromisoformat(str(until))
  except (TypeError, ValueError):
    raise Exception("Check the numbers and the end date.")
  if not 2 <= need <= 10:
    raise Exception("Pick between 2 and 10 shops.")
  if not 1 <= limit <= 5000:
    raise Exception("How many can you give away? Pick between 1 and 5000.")
  if not today_of(s) <= day <= today_of(s) + timedelta(days=366):
    raise Exception("The last day has to be in the coming year.")
  _set_card(rid(s), need, perk, day.isoformat(), limit, clean(where, 40))
  return get_association(street_id)


@tables.in_transaction
def _set_card(street_id, need, perk, until, limit, where):
  s = by_id(app_tables.streets, street_id)
  ms = {rid(m["place"]) for m in members(s)}
  if need > len(ms):
    raise Exception("Only %s in so far. The card can't ask for more." % ("1 shop is" if len(ms) == 1 else "%d shops are" % len(ms)))
  if where and where not in ms:
    raise Exception("The pick-up shop has to be one of your shops.")
  old = _card(s)
  going = old and old.get("on") and old["until"] >= today_of(s).isoformat()
  if going and len(app_tables.street_cards.search(street=s, round=old["round"])):
    if perk != old["perk"] or where != old["where"]:
      raise Exception("People are already collecting for: %s. Keep the promise until this card ends." % old["perk"])
    if need > old["need"] or until < old["until"] or limit < old["limit"]:
      raise Exception("People are already collecting. You can only make it easier: fewer shops, a later last day, more perks.")
  if going:
    n = old["round"]
  else:
    n = (old["round"] if old else 0) + 1
    s["card_stamps"], s["card_earned"] = 0, 0
  s["card"] = {"round": n, "need": need, "perk": perk, "until": until, "limit": limit, "where": where, "on": True}
  for r in app_tables.street_cards.search(street=s, round=n, done=None):  # an easier card: some are full now
    _award(s, r)


@anvil.server.callable(require_user=True)
def stop_card(street_id):
  _stop_card(rid(own_street(street_id)))
  return get_association(street_id)


@tables.in_transaction
def _stop_card(street_id):
  s = by_id(app_tables.streets, street_id)
  if _card(s):
    s["card"] = dict(s["card"], on=False)


def _award(s, r):
  c = s["card"]
  if r["done"] is not None or len(r["stamps"] or {}) < c["need"] or int(s["card_earned"] or 0) >= c["limit"]:
    return False
  s["card_earned"] = int(s["card_earned"] or 0) + 1
  r.update(done=now(), perk=c["perk"], pick_up=c["where"],
           valid_to=(date.fromisoformat(c["until"]) + timedelta(days=PICK_UP_DAYS)).isoformat())
  return True


def stamp_visit(p, u):
  """A visit was just counted: one stamp on the card of every street this shop is in. Runs inside the caller's
  transaction. The street row is written for every new stamp, so two shops counting the same person in the same second
  (the 4th and the 5th stamp) meet there: one waits for the other, and the full card is noticed."""
  out = []
  for m in memberships(p):
    s = by_id(app_tables.streets, rid(m["street"]))
    c = _running(s) if s is not None else None
    if c is None or s["owner"] == u:
      continue
    r = app_tables.street_cards.get(street=s, user=u, round=c["round"])
    stamps = dict(r["stamps"] or {}) if r is not None else {}
    if rid(p) in stamps:
      continue
    s["card_stamps"] = int(s["card_stamps"] or 0) + 1
    stamps[rid(p)] = today_of(s).isoformat()
    if r is None:
      r = app_tables.street_cards.add_row(street=s, user=u, round=c["round"], stamps=stamps, started=now(), done=None, given=None)
    else:
      r["stamps"] = stamps
    out.append({"name": s["name"], "n": len(stamps), "need": c["need"], "full": _award(s, r), "perk": c["perk"]})
  return out


def _mine(s, u, c):
  r = app_tables.street_cards.get(street=s, user=u, round=c["round"]) if u is not None else None
  return {"stamps": list((r["stamps"] or {}).keys()) if r is not None else [], "done": r is not None and r["done"] is not None,
          "given": r is not None and r["given"] is not None}


def on_pass(u, p):
  """The street cards this shop stamps, for the open pass."""
  out = []
  for m in memberships(p):
    s = m["street"]
    c = _running(s)
    if c is None or s["is_demo"]:
      continue
    me = _mine(s, u, c)
    out.append({"name": s["name"], "n": len(me["stamps"]), "need": c["need"], "perk": c["perk"], "done": me["done"],
                "given": me["given"], "left": max(0, c["limit"] - int(s["card_earned"] or 0))})
  return out


def my_cards(u):
  """Started or full cards for the Saved page."""
  t = table("street_cards")
  out = []
  for r in t.search(tables.order_by("started", ascending=False), user=u) if t is not None else []:
    s = r["street"]
    if s is None or r["given"] is not None:
      continue
    c = _running(s)
    full = r["done"] is not None and (r["valid_to"] or "") >= today_of(s).isoformat()
    if not full and (c is None or c["round"] != r["round"]):
      continue
    spot = by_id(app_tables.places, r["pick_up"]) if full and r["pick_up"] else None
    out.append({"id": rid(s), "name": s["name"], "n": len(r["stamps"] or {}), "need": c["need"] if c else len(r["stamps"] or {}),
                "perk": r["perk"] if full else c["perk"], "full": full, "until": r["valid_to"] if full else c["until"],
                "where": spot["name"] if spot is not None else "", "left": max(0, c["limit"] - int(s["card_earned"] or 0)) if c else 0})
  return out


def due_perks(u, p):
  """Full cards of this person that this shop may hand over."""
  t = table("street_cards")
  if t is None:
    return []
  inside = {rid(m["street"]) for m in memberships(p)}
  return [{"id": rid(r), "street": r["street"]["name"], "perk": r["perk"]}
          for r in t.search(user=u, given=None, done=q.not_(None)) if r["street"] is not None and _may_give(r, p, inside)]


def _may_give(r, p, inside):
  return ((r["valid_to"] or "") >= today_of(r["street"]).isoformat() and rid(r["street"]) in inside
          and r["pick_up"] in ("", None, rid(p)))


def hand_over(p, u, card_id):
  """Inside the caller's transaction (api_counter._give_perk)."""
  r = by_id(app_tables.street_cards, card_id)
  if r is None or r["user"] != u or r["done"] is None:
    raise Exception("That card isn't full.")
  if r["given"] is not None:
    raise Exception("That perk was already handed over.")
  if not _may_give(r, p, {rid(m["street"]) for m in memberships(p)}):
    raise Exception("This perk can't be handed over here, or its time is over.")
  r["given"] = now()
  return r["perk"]


# ---------------------------------------------------------------- the public street page

@anvil.server.callable
def get_street(street_id):
  """#streets/<id>: the shops of a street, its walks and its stamp card. Checked associations only (and their own preview)."""
  s = by_id(app_tables.streets, street_id)
  u = current_user(required=False)
  if s is None or (s["status"] != "approved" and (u is None or s["owner"] != u)):
    raise anvil.server.PermissionDenied("We couldn't find that street.")
  from . import api_trails
  c = _running(s)
  shops = [brief(m["place"]) for m in members(s)]
  me = _mine(s, u, c) if c else None
  return {"id": rid(s), "name": s["name"], "city": s["city"] or "", "about": s["about"] or "", "is_demo": bool(s["is_demo"]),
          "checked": s["status"] == "approved", "is_owner": u is not None and s["owner"] == u, "shops": shops,
          "card": _card_public(s), "me": me, "walks": api_trails.public_of(s)}


# ---------------------------------------------------------------- admin

@anvil.server.callable(require_user=True)
def admin_streets():
  require_admin()
  out = []
  for s in app_tables.streets.search(tables.order_by("created", ascending=False), is_demo=False):
    out.append({"id": rid(s), "name": s["name"], "city": s["city"] or "", "about": s["about"] or "", "status": s["status"],
                "email": s["owner"]["email"] if s["owner"] else "", "shops": len(members(s)), "created": s["created"]})
  out.sort(key=lambda d: 0 if d["status"] == "pending" else 1)
  return out


@anvil.server.callable(require_user=True)
def review_street(street_id, ok):
  require_admin()
  s = by_id(app_tables.streets, street_id)
  if s is None:
    raise Exception("That association is gone.")
  s["status"] = "approved" if ok else "rejected"
  return admin_streets()
