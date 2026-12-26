"""Server tests against the strict mock of Anvil (tools/testing/mock).

    python tools/testing/test_server.py          -> prints ALL OK, or the first failure

call(name, ...) runs a server function the way the browser does: by name, with require_user enforced. MonShop's
replies carry datetimes and Media (Anvil sends those fine), so replies are not forced through JSON here; instead
dict keys must be strings (Anvil refuses others). Add tests for every new server function: the happy path, bad
input, and someone who isn't allowed.
"""
import datetime as dt
import importlib
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")  # the mock's tables follow the app's own schema
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
import anvil.secrets  # noqa: E402
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"  # the App Secret, faked
from anvil.tables import app_tables as T  # noqa: E402

M = {p.stem: importlib.import_module("app." + p.stem) for p in sorted((PROJECT / "server_code").glob("*.py"))}
now = dt.datetime.now(dt.timezone.utc)
RIGA = (56.9496, 24.1105)


def keys_ok(x, path="reply"):
    if isinstance(x, dict):
        for k, v in x.items():
            assert isinstance(k, str), "%s has a non-string key %r" % (path, k)
            keys_ok(v, path + "." + k)
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            keys_ok(v, "%s[%d]" % (path, i))


def call(name, *args):
    r = anvil.server.call(name, *args)
    keys_ok(r, name)
    return r


def as_user(row):
    anvil.users.CURRENT[0] = row
    anvil.server.session.use(row.get_id() if row is not None else None)


def denied(name, *args):
    try:
        call(name, *args)
    except anvil.server.PermissionDenied:
        return True
    return False


def person(email, name=None, **kw):
    return T.users.add_row(email=email, enabled=True, signed_up=now, display_name=name, **kw)


# ---------------------------------------------------------------------------------- accounts
admin = person("admin@example.com", "The Admin")
ana = person("ana@example.com", "Ana Shopper")
ben = person("ben@example.com", "Ben Baker")

as_user(None)
assert call("get_me") is None
assert denied("admin_overview")
as_user(admin)
me = call("get_me")
assert me["is_admin"] is True, "ADMIN_EMAILS become admins"
as_user(ana)
me = call("get_me")
assert me["name"] == "Ana Shopper" and me["is_admin"] is False and me["places"] == []
call("update_me", {"display_name": "Ana S."})
assert call("get_me")["name"] == "Ana S."
assert denied("admin_overview"), "shoppers aren't admins"

# ---------------------------------------------------------------------------------- the map (seeds the demo street)
as_user(None)
m = call("get_map_data", RIGA[0], RIGA[1], 3)
assert len(m["places"]) >= 10, "the Old Riga demo street appears on first map open"
first = m["places"][0]
assert "dist" in first and "items" in first and "thumbs" in first
fresh = call("get_fresh", RIGA[0], RIGA[1], 15, None, False)
assert fresh and "place" in fresh[0]
assert all(f["place"]["kind"] == "restaurant" for f in call("get_fresh", RIGA[0], RIGA[1], 15, "restaurant", False))
far = call("get_map_data", 45.5, -73.6, 3)
assert far["places"] == [] and far["anywhere"], "far away: empty list + how many places exist anywhere"
place = call("get_place", first["id"])
assert place["place"]["name"] == first["name"] and place["saved"] is False
assert denied("get_place", "999_999")

# ---------------------------------------------------------------------------------- shopper: bookmark + pass
assert denied("toggle_bookmark", first["id"]), "visitors must sign in to bookmark"
as_user(ana)
r = call("toggle_bookmark", first["id"])
assert r["saved"] is True
saved = call("get_saved")["places"]
assert [s["id"] for s in saved] == [first["id"]]
p = call("get_pass", first["id"])
assert p["discount"] == 5 and p["word"]["word"]
assert call("get_place", first["id"])["saved"] is True
item_id = place["items"][0]["id"] if place["items"] else None
if item_id:
    call("report_item", item_id, "Looks like a stock photo")

# ---------------------------------------------------------------------------------- shopkeeper: open a place
as_user(ben)
assert call("get_dashboard", None) is None, "no place yet: the page sends people to onboarding"
new = call("create_place", {"kind": "shop", "name": "Ben's Bakery", "category": "bakery", "emoji": "🥖",
                            "address": "Kalēju iela 12, Rīga", "lat": 56.948, "lng": 24.107, "hours": "", "phone": ""})
assert new["status"] in ("pending", "approved")
dash = call("get_dashboard", new["id"])
assert dash["place"]["name"] == "Ben's Bakery" and dash["max_items"] == 20 and "word" in dash
sp = call("set_special", new["id"], "Cardamom buns at 3", 5)
assert sp["special"] == "Cardamom buns at 3"
assert call("set_special", new["id"], "", None)["special"] == ""
up = call("update_place", new["id"], {"name": "Ben's Bakery", "tagline": "Rye bread", "about": "", "kind": "shop",
                                      "category": "bakery", "emoji": "🥖", "hours": "", "phone": "", "website": "",
                                      "currency": "€", "address": "Kalēju iela 12, Rīga", "lat": 56.948, "lng": 24.107})
assert up["tagline"] == "Rye bread"
as_user(ana)
assert denied("update_place", new["id"], {"name": "Hijack"}), "only the owner edits a place"

# ---------------------------------------------------------------------------------- the council
as_user(ana)
assert call("list_ideas")["can_vote"] is False, "shoppers read along"
as_user(ben)
assert call("list_ideas")["can_vote"] is True
call("post_idea", "Let me post holiday opening hours", "")
idea = [i for i in call("list_ideas")["ideas"] if i["title"].startswith("Let me post holiday")][0]
assert "votes" in call("toggle_vote", idea["id"])

# ---------------------------------------------------------------------------------- admin
as_user(admin)
ov = call("admin_overview")
assert "kpis" in ov and "pending" in ov and "settings" in ov
assert isinstance(call("admin_places", None, ""), list)
assert isinstance(call("admin_reports"), list)
if new["status"] == "pending":
    call("review_place", new["id"], "approve", "")
call("set_auto_approve", "shop", True)
assert call("admin_overview")["settings"]["auto_approve_shop"] is True
call("set_idea_status", idea["id"], "planned", "Good one")
assert call("admin_clear_demo") >= 10
assert call("admin_seed_demo") >= 10

# ---------------------------------------------------------------------------------- New Dawn: counter, asks, claims
import anvil.email  # noqa: E402
Lifetime = M["Lifetime"]
hours = M["hours"]


def refused(name, *args):
    """The error text, or '' when the call went through."""
    try:
        call(name, *args)
    except Exception as e:
        return str(e) or "refused"
    return ""


carl = person("carl@example.com", "Carl Other")
SPOT = {"kind": "shop", "category": "sports", "emoji": "🚲", "address": "Rue 1", "lat": 45.5200, "lng": -73.5800,
        "tz": "America/Toronto"}
as_user(ben)
bike = call("create_place", dict(SPOT, name="Velo Ben", hours="Every day 0:00-24:00"))["id"]  # auto-approve is on for shops
as_user(ana)
assert call("toggle_bookmark", bike)["saved"]
p1 = call("get_pass", bike)
assert len(p1["code"]) == 4 and p1["counted"] is False
as_user(ben)
c = call("get_counter", bike)
assert [x["code"] for x in c["passes"]] == [p1["code"]] and c["today"] == 0, "an open pass shows up; opening isn't a visit"
mid = c["passes"][0]["id"]
as_user(carl)
assert denied("get_counter", bike) and denied("count_visit", bike, mid, p1["code"]), "only the owner counts visits"
as_user(ana)
assert denied("count_visit", bike, mid, p1["code"]), "a shopper can't count their own visit"
p2 = call("get_pass", bike)
assert call("pass_state", bike, p1["code"])["live"] is False or p1["code"] == p2["code"], "opening it again ends the old copy"
as_user(ben)
if p1["code"] != p2["code"]:
    assert "closed" in refused("count_visit", bike, mid, p1["code"]), "an old code is worthless"
assert "shopkeeper pack" not in refused("set_reward", bike, 2, "Free tube"), "free while payments are off"
r = call("count_visit", bike, mid, p2["code"])
assert r["result"]["counted"] and r["today"] == 1
r = call("count_visit", bike, mid, p2["code"])
assert r["result"]["already"] and r["today"] == 1, "one visit per person and day"
as_user(ana)
assert call("pass_state", bike, p2["code"])["counted"] is True
assert call("get_place", bike)["card"]["stamps"] == 1
for v in T.visits.search(user=ana):  # yesterday's visit
    v["day"] = "2020-01-01"
as_user(ben)
r = call("count_visit", bike, mid, p2["code"])
assert r["result"]["earned"] == "Free tube" and r["passes"][0]["card"]["due"] == ["Free tube"]
card = next(b for b in T.bookmarks.search(user=ana) if b["stamps"] is not None)
card["stamps"] = 1
assert "longer" in refused("set_reward", bike, 9, "Free tube"), "someone is collecting"
call("set_reward", bike, None, "")
assert "longer" in refused("set_reward", bike, 9, "Free tube"), "switching it off and on doesn't stretch it either"
card["stamps"] = 0
assert call("set_reward", bike, 9, "Free tube")["every"] == 9, "nobody is collecting: any length"
call("set_reward", bike, None, "")
assert call("give_reward", bike, mid, p2["code"])["given"] == "Free tube", "an earned reward survives the end of the card"
assert "already" in refused("give_reward", bike, mid, p2["code"])
as_user(ben)
call("toggle_bookmark", bike)
own = call("get_pass", bike)
assert call("get_dashboard", bike)["stats"]["passes"] == 1, "the owner's own pass isn't a visit"
assert not [x for x in call("get_counter", bike)["passes"] if x["code"] == own["code"] and x["name"].startswith("Ben")]
call("toggle_bookmark", bike)

# ask the street
as_user(ana)
assert "links" in refused("ask_shops", "see www.spam.com", 45.52, -73.58, None, None)
sent = call("ask_shops", "a 28 inch inner tube", 45.521, -73.581, None, None)
assert sent["sent"] == 1 and sent["ask"]["waiting"] == 1
assert not [r for r in T.ask_replies.search() if r["place"]["is_demo"]], "demo shops are never asked"
assert "already asked" in refused("ask_shops", "a 28 inch inner tube", 45.521, -73.581, None, None)
as_user(ben)
box = call("get_dashboard", bike)["asks"]["waiting"]
assert box[0]["text"] == "a 28 inch inner tube" and "who" not in box[0]
as_user(carl)
assert denied("answer_ask", box[0]["id"], "yes"), "another shop can't answer for you"
as_user(ben)
assert call("get_me")["asks_waiting"] == 1
assert "Until what time" in refused("answer_ask", box[0]["id"], "hold", "", "")
anvil.email.OUTBOX.clear()
held = call("answer_ask", box[0]["id"], "hold", "Behind the counter", "23:59")
assert held["held"][0]["who"] == "Ana" and not held["waiting"]
assert [m["to"] for m in anvil.email.OUTBOX] == ["ana@example.com"]
call("answer_ask", box[0]["id"], "yes")
assert len(anvil.email.OUTBOX) == 1, "one email per question"
as_user(ana)
assert call("get_me")["asks_new"] == 1
mine = call("my_asks")
assert mine[0]["replies"][0]["place"]["name"] == "Velo Ben"
assert call("get_me")["asks_new"] == 0
call("close_ask", mine[0]["id"])
as_user(carl)
assert denied("delete_ask", mine[0]["id"])
as_user(ben)
assert "found it" in refused("answer_ask", box[0]["id"], "no")
call("set_asks_off", bike, True)
as_user(ana)
assert "take questions" in refused("ask_shops", "anything else", None, None, None, bike)
call("delete_ask", mine[0]["id"])
assert not len(T.ask_replies.search())

# days off + the week of specials
today = dt.datetime.now(dt.timezone.utc).astimezone(hours.zone("America/Toronto")).date()
as_user(ben)
off = call("set_closures", bike, [{"from": today.isoformat(), "to": (today + dt.timedelta(days=20)).isoformat(), "note": "Trip"}])
back = today + dt.timedelta(days=21)
assert off["open_state"]["open"] is False and str(back.day) in off["open_state"]["label"], off["open_state"]
assert "before the first" in refused("set_closures", bike, [{"from": "2030-02-02", "to": "2030-01-01"}])
assert call("set_closures", bike, [])["open_state"]["open"] is True
day = hours.DAYS[today.weekday()]
w = call("set_week_specials", bike, {day: "Free air today", "xx": "no"})
assert w["special"] == "Free air today" and w["special_src"] == "week"
assert call("set_special", bike, "Typed one", 5)["special"] == "Typed one", "what they type today comes first"
call("set_special", bike, "", None)
as_user(carl)
for fn, *a in (("set_closures", []), ("set_week_specials", {}), ("set_reward", 5, "x"), ("set_asks_off", True)):
    assert denied(fn, bike, *a), "%s: another shop's data" % fn
real = Lifetime.unlocked
Lifetime.unlocked = lambda *a, **k: False
as_user(ben)
assert denied("set_week_specials", bike, {day: "x"}) and denied("set_reward", bike, 5, "Coffee"), "the server checks the pack"
assert call("set_week_specials", bike, {})["special"] == "", "switching off is always free"
Lifetime.unlocked = real

# claims
as_user(carl)
assert "already on MonShop" in refused("create_place", dict(SPOT, name="Vélo Ben")), "the same shop can't be opened twice"
claim = call("create_place", dict(SPOT, name="Cafe Claim", lat=45.53, osm_ref="node/77"))
assert claim["status"] == "pending", "a claim waits for a person even when approval is automatic"
as_user(ana)
other = call("create_place", dict(SPOT, name="Cafe Claim", lat=45.53, osm_ref="node/77"))
as_user(admin)
row = [x for x in call("admin_overview")["pending"] if x["id"] == other["id"]][0]
assert row["claim"] and row["rivals"][0]["email"] == "carl@example.com"
call("approve_all_pending")
assert T.places.get(name="Cafe Claim", owner=ana)["status"] == "pending", "approve all skips claims"
call("review_place", claim["id"], "approve", "")
assert "already live" in refused("review_place", other["id"], "approve", "")
call("review_place", other["id"], "reject", "Not theirs")
as_user(ana)
assert call("ask_review", other["id"])["status"] == "pending"
call("close_place", other["id"])
as_user(carl)
assert call("update_place", claim["id"], {"name": "Cafe Claim Mtl"})["status"] == "approved", "small fixes stay live"
assert call("update_place", claim["id"], {"name": "Rolex Boutique"})["status"] == "pending", "a new identity is checked"
call("close_place", claim["id"])
as_user(None)
it0 = call("get_place", first["id"]) if not denied("get_place", first["id"]) else None
as_user(ben)
post = call("add_item", bike, None, None, {"title": "Inner tube"})["item"]["id"]
as_user(ana)
assert call("tap_item", post) is True and call("tap_item", post) is False
assert denied("update_item", post, {"title": "x"}) and denied("delete_item", post)
as_user(ben)
assert call("get_dashboard", bike)["items"][0]["taps"] == 1
call("close_place", bike)

# ---------------------------------------------------------------------------------- closing a place
as_user(ben)
call("close_place", new["id"])
assert call("get_me")["places"] == []

print("ALL OK")
