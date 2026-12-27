"""The one Sponsored place: a real special of a shop that is open now and nearby, at the top of the Fresh page, always
labelled, apart from the posts. OFF until an admin switches it on (Admin, Sponsored).

What it can't do: it never changes the order of posts, search results, the map or a pin. MonShop's promise "nobody can pay
to rank" holds. A person at MonShop starts every run. Runs cost nothing in the app: selling them is a decision for later.

Counting: shown = once per visitor and visit; opened = once per visitor and visit; visits = everybody the shop counted at its
counter in those days, whoever sent them, beside the same number of days before. We don't follow people from the ad to the
till, so we don't claim to know who came because of it.
"""
from datetime import timedelta

import typing

import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from .common import (current_user, require_admin, owned_place, rid, by_id, now, aware, get_setting, set_setting, places_near,
                     special_of, place_dict, table)
from . import hours as hours_mod

RUN_DAYS = 7
NEAR_KM = 3.0


def is_on():
  return bool(get_setting("sponsor_on")) and table("sponsors") is not None


def _running(r):
  return r["status"] == "running" and aware(r["ends"]) > now()


def _run(r):
  p = r["place"]
  d = {"id": rid(r), "status": r["status"], "special": r["special"] or "", "asked": r["asked"], "starts": r["starts"], "ends": r["ends"],
       "shown": int(r["shown"] or 0), "opened": int(r["opened"] or 0), "visits": 0, "before": 0,
       "over": r["status"] == "running" and not _running(r)}
  if r["starts"] is not None and p is not None:
    a, b = aware(r["starts"]), min(aware(r["ends"]), now())
    d["visits"] = len(app_tables.visits.search(place=p, counted=q.between(a, b)))
    d["before"] = len(app_tables.visits.search(place=p, counted=q.between(a - (b - a), a)))
  return d


def for_shop(p):
  """{on, runs} for the owner, or None while the Sponsored place is switched off and this shop never had a run."""
  if table("sponsors") is None:
    return None
  runs = [_run(r) for r in app_tables.sponsors.search(tables.order_by("asked", ascending=False), place=p)][:5]
  return {"on": is_on(), "runs": runs, "days": RUN_DAYS, "km": NEAR_KM} if (is_on() or runs) and not p["is_demo"] else None


@anvil.server.callable(require_user=True)
def ask_sponsor(place_id):
  p = owned_place(place_id, allow_admin=False)
  if not is_on():
    raise Exception("The Sponsored place is closed at the moment.")
  if p["status"] != "approved" or p["is_demo"]:
    raise Exception("Your shop has to be live first.")
  sp = special_of(p)
  if sp is None:
    raise Exception("Put a special on your board first. That's what people will see.")
  _ask(rid(p), sp["text"])
  return for_shop(p)


@tables.in_transaction
def _ask(place_id, text):
  p = by_id(app_tables.places, place_id)
  if any(r["status"] == "waiting" or _running(r) for r in app_tables.sponsors.search(place=p)):
    raise Exception("You already have one waiting or running.")
  p["updated"] = now()  # two taps at once meet here
  app_tables.sponsors.add_row(place=p, special=text, status="waiting", asked=now(), shown=0, opened=0)


@anvil.server.callable(require_user=True)
def stop_sponsor(run_id):
  """The shop takes its own run back."""
  r = by_id(app_tables.sponsors, run_id)
  if r is None:
    raise Exception("That one is already gone.")
  p = owned_place(rid(r["place"]), allow_admin=False)
  if r["status"] == "waiting":
    r.delete()
  elif _running(r):
    r["ends"] = now()
  return for_shop(p)


# ---------------------------------------------------------------- what shoppers see

@anvil.server.callable
def get_sponsored(lat, lng, tz=None):
  """One place dict, or None. Only a shop that runs, is open right now, has a special right now, within 3 km."""
  if not is_on():
    return None
  runs = {rid(r["place"]): r for r in app_tables.sponsors.search(status="running", ends=q.greater_than(now())) if r["place"] is not None}
  if not runs:
    return None
  best = None
  for d, p in places_near(lat, lng, NEAR_KM):
    r = runs.get(rid(p))
    if r is None or p["is_demo"] or special_of(p) is None:
      continue
    st = hours_mod.open_state(p, tz)
    if not st or not st["open"]:
      continue
    if best is None or (r["shown"] or 0) < (best[0]["shown"] or 0):  # everyone running gets shown about equally often
      best = (r, d, p)
  if best is None:
    return None
  r, d, p = best
  _once(r, "shown")
  return {"run": rid(r), "place": place_dict(p, d, tz=tz)}


@anvil.server.callable
def open_sponsored(run_id):
  r = by_id(app_tables.sponsors, run_id) if is_on() else None
  if r is not None and _running(r):
    _once(r, "opened")
  return True


def _once(r, what):
  """Counts a visitor once per visit, and never the shop itself."""
  u = current_user(required=False)
  if u is not None and r["place"]["owner"] == u:
    return
  key = "sp_%s_%s" % (what, rid(r))
  if anvil.server.session.get(key):
    return
  typing.cast(typing.Any, anvil.server.session)[key] = True
  _add(rid(r), what)


@tables.in_transaction
def _add(run_id, what):
  r = by_id(app_tables.sponsors, run_id)
  if r is not None:
    r[what] = int(r[what] or 0) + 1


@anvil.server.callable
def sponsor_is_on():
  return is_on()


# ---------------------------------------------------------------- admin

@anvil.server.callable(require_user=True)
def admin_sponsors():
  require_admin()
  rows = []
  for r in app_tables.sponsors.search(tables.order_by("asked", ascending=False)):
    if r["place"] is None:
      continue
    sp = special_of(r["place"])
    rows.append(dict(_run(r), shop=r["place"]["name"], place=rid(r["place"]), now_special=sp["text"] if sp else ""))
  rows.sort(key=lambda d: 0 if d["status"] == "waiting" else 1)
  return {"on": bool(get_setting("sponsor_on")), "runs": rows[:100]}


@anvil.server.callable(require_user=True)
def admin_sponsor_switch(on):
  require_admin()
  set_setting("sponsor_on", bool(on))
  return admin_sponsors()


@anvil.server.callable(require_user=True)
def review_sponsor(run_id, action):
  require_admin()
  r = by_id(app_tables.sponsors, run_id)
  if r is None:
    raise Exception("That one is gone.")
  if action == "start" and r["status"] == "waiting":
    r.update(status="running", starts=now(), ends=now() + timedelta(days=RUN_DAYS))
  elif action == "no" and r["status"] == "waiting":
    r["status"] = "declined"
  elif action == "stop" and _running(r):
    r["ends"] = now()
  else:
    raise Exception("That's already decided.")
  return admin_sponsors()
