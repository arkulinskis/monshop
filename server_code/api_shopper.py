"""Shopper actions: bookmarks (= membership = 5% off), taps on posts, and reporting a post. The pass is in api_counter."""
from datetime import timedelta

import typing

import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables, TransactionConflict

from .api_counter import approved_place, card_of
from .common import current_user, rid, by_id, clean, now, place_dict, col, set_col, is_live, active_items


@anvil.server.callable(require_user=True)
def toggle_bookmark(place_id):
  u = current_user()
  return _toggle(u, approved_place(place_id))


@tables.in_transaction
def _toggle(u, p):
  p = approved_place(rid(p))  # read again in here: two people bookmarking at once both have to count
  rows = list(app_tables.bookmarks.search(user=u, place=p))
  if rows:
    for r in rows:
      r.delete()
    saved = False
  else:
    app_tables.bookmarks.add_row(user=u, place=p, created=now(), pass_count=0)
    saved = True
  p["bookmarks"] = len(app_tables.bookmarks.search(place=p))
  return {"saved": saved, "bookmarks": p["bookmarks"]}


@anvil.server.callable(require_user=True)
def get_saved(tz=None):
  """{places: bookmarked places, joined: places this person wished for (Not on MonShop yet) that have joined since,
  and that they haven't bookmarked yet}."""
  u = current_user()
  out, saved_ids = [], set()
  for b in app_tables.bookmarks.search(tables.order_by("created", ascending=False), user=u):
    p = b["place"]
    if p is None or p["status"] != "approved":
      continue
    d = place_dict(p, tz=tz)
    d["saved_on"] = b["created"]
    d["passes"] = b["pass_count"] or 0
    d["card"] = card_of(p, b)
    d["n_items"] = len(active_items(p))
    d["follow"] = bool(col(b, "follow", False))
    out.append(d)
    saved_ids.add(d["id"])
  from . import api_follow, api_streets
  return {"places": out, "joined": _joined(u, saved_ids), "news": api_follow.news(u), "mail": api_follow.mail_state(u),
          "cards": api_streets.my_cards(u)}


def _joined(u, saved_ids):
  try:
    refs = {w["osm_ref"]: w for w in app_tables.wishes.search(user=u) if w["osm_ref"]}
    if not refs:
      return []
    joined = []
    for p in app_tables.places.search(status="approved", osm_ref=q.any_of(*refs.keys())):
      pid = rid(p)
      if pid in saved_ids:
        continue
      joined.append({"id": pid, "name": p["name"], "emoji": p["emoji"] or "🛍️", "address": p["address"] or ""})
    return joined
  except TransactionConflict:
    raise
  except Exception as e:  # wishes / osm_ref wait for the Schema Mismatch accept
    print("joined:", e)
    return []


@anvil.server.callable
def tap_item(item_id):
  """Someone opened a post: +1 for the shopkeeper's "taps" number (a count only; once per visit; not the owner)."""
  it = by_id(app_tables.items, item_id)
  if it is None or not is_live(it) or it["place"] is None or it["place"]["status"] != "approved":
    return False
  u = current_user(required=False)
  seen = list(anvil.server.session.get("tapped") or [])
  if rid(it) in seen or (u is not None and it["place"]["owner"] == u):
    return False
  session = typing.cast(typing.Any, anvil.server.session)
  session["tapped"] = (seen + [rid(it)])[-200:]
  return _tap(rid(it))


@tables.in_transaction
def _tap(item_id):
  it = by_id(app_tables.items, item_id)
  return it is not None and set_col(it, "taps", int(col(it, "taps", 0)) + 1)


@anvil.server.callable(require_user=True)
def report_item(item_id, reason):
  u = current_user()
  it = by_id(app_tables.items, item_id)
  if it is None:
    return False
  recent = app_tables.reports.search(user=u, created=q.greater_than(now() - timedelta(hours=1)))
  if len(recent) > 10:
    raise anvil.server.PermissionDenied("That's a lot of reports. Give our team a moment to catch up.")
  app_tables.reports.add_row(item=it, place=it["place"], user=u, reason=clean(reason, 500), created=now(),
                             resolved=False)
  return True
