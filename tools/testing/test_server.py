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


# ================================================================================== New Dawn round 2
import base64  # noqa: E402
import json  # noqa: E402

api_streets, api_trails, api_follow, quick, pages, seed, common = (M[k] for k in (
    "api_streets", "api_trails", "api_follow", "quick_post", "shop_pages", "seed", "common"))
utc = dt.timezone.utc
JPG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 50).decode()


def body_of(resp):
    m = resp.body
    return (m if isinstance(m, str) else m.get_bytes().decode()), resp


def get_page(path, headers=None, **kw):
    anvil.server.request.headers = headers if headers is not None else {"user-agent": "Mozilla/5.0 (iPhone)"}
    return body_of(anvil.server.ENDPOINTS[path](**kw))


# ---- closing time: the shop's own zone, clock changes, bars after midnight, days off
P = lambda **k: dict({"hours_week": {}, "hours": "", "hours_today": None, "closures": None, "tz": "America/Toronto", "is_demo": False}, **k)  # noqa: E731
shop9 = P(hours="Every day 9:00-18:00")
assert hours.closing(shop9, now_utc=dt.datetime(2026, 12, 26, 20, tzinfo=utc)) == ("2026-12-26", dt.datetime(2026, 12, 26, 23, tzinfo=utc))
assert hours.closing(shop9, now_utc=dt.datetime(2026, 7, 1, 20, tzinfo=utc)) == ("2026-07-01", dt.datetime(2026, 7, 1, 22, tzinfo=utc)), "summer time"
assert hours.closing(shop9, now_utc=dt.datetime(2026, 11, 1, 5, tzinfo=utc))[1] == dt.datetime(2026, 11, 1, 23, tzinfo=utc), "the night the clocks go back"
assert hours.closing(shop9, now_utc=dt.datetime(2026, 12, 26, 23, 30, tzinfo=utc)) == ("2026-12-26", None), "after closing"
bar = P(hours="Every day 17:00-01:00")
assert hours.closing(bar, now_utc=dt.datetime(2026, 12, 27, 5, 30, tzinfo=utc)) == ("2026-12-26", dt.datetime(2026, 12, 27, 6, tzinfo=utc)), "00:30 is still Saturday's shift"
assert hours.closing(P(hours="Every day 9:00-18:00", hours_today={"day": "2026-12-26", "mode": "until", "close": "15:00"}),
                     now_utc=dt.datetime(2026, 12, 26, 18, tzinfo=utc))[1] == dt.datetime(2026, 12, 26, 20, tzinfo=utc)
assert hours.closing(P(hours="Every day 9:00-18:00", closures=[{"from": "2026-12-24", "to": "2027-01-02"}]),
                     now_utc=dt.datetime(2026, 12, 26, 18, tzinfo=utc))[1] is None

# ---- a street of shops, each with its own owner
owners = [person("shop%d@example.com" % i, "Owner %d" % i) for i in range(7)]
shops = []
for i, o in enumerate(owners):
    as_user(o)
    shops.append(call("create_place", {"kind": "shop", "category": ["books", "bakery", "flowers", "toys", "deli", "records", "pets"][i],
                                       "name": ["Alma", "Brioche", "Clover", "Dodo", "Epice", "Fuzz", "Gibier"][i], "emoji": "🛍️",
                                       "address": "Rue %d" % i, "lat": 45.60 + i * 0.001, "lng": -73.60, "hours": "Every day 0:00-24:00",
                                       "tz": "America/Toronto"})["id"])
row = lambda i: common.by_id(T.places, shops[i])  # noqa: E731
chair = person("chair@example.com", "Chair")
rival = person("rival@example.com", "Rival")
as_user(chair)
assert call("get_association") is None
sid = call("save_street", None, {"name": "Rue Test", "city": "Montreal", "about": "x"}, "America/Toronto")
a = call("get_association")
assert a["street"]["status"] == "pending" and a["shops"] == [] and a["weeks"] == []
code = a["street"]["code"]
as_user(None)
info = call("join_info", code)
assert info["name"] == "Rue Test" and info["mine"] == [] and not info["checked"]
assert denied("join_info", "nope") and denied("get_street", sid) and denied("get_association", sid)
as_user(rival)
rid2 = call("save_street", None, {"name": "Rue Rival"}, "Europe/Riga")
for fn, *args in (("get_association", sid), ("save_street", sid, {"name": "Mine now"}), ("new_join_code", sid), ("remove_shop", sid, shops[0]),
                  ("close_street", sid), ("set_card", sid, 2, "Coffee", "2027-01-01", 5), ("stop_card", sid),
                  ("save_trail", sid, None, {"title": "abc"})):
    assert denied(fn, *args), "%s: another association" % fn
assert denied("join_street", code, shops[0]), "nobody adds somebody else's shop"
as_user(chair)
assert denied("join_street", code, shops[0]), "the association can't add a shop itself"
for i, o in enumerate(owners[:6]):
    as_user(o)
    assert call("join_street", code, shops[i])["mine"][0]["in"] is True
    call("join_street", code, shops[i])
assert len(T.street_shops.search(left=None, street=common.by_id(T.streets, sid))) == 6, "joining twice is once"
as_user(admin)
assert [x["name"] for x in call("admin_streets")][0:2] and denied is not None
call("review_street", sid, True)
as_user(rival)
assert denied("admin_streets") and denied("review_street", rid2, True)

# ---- finished weeks: totals only, nothing that gives one shop away
S = common.by_id(T.streets, sid)
z = hours.zone("America/Toronto")
monday = api_streets._monday(api_streets.today_of(S)) - dt.timedelta(days=7)
mid_week = dt.datetime(monday.year, monday.month, monday.day, 12, tzinfo=z) + dt.timedelta(days=2)
S["created"] = mid_week - dt.timedelta(days=9)
for m in T.street_shops.search(street=S):
    m["joined"] = mid_week - dt.timedelta(days=10)
for i, n in ((0, 3), (1, 1)):  # only two shops counted visits
    for k in range(n):
        T.visits.add_row(place=row(i), user=ana, day="w%d" % k, counted=mid_week, created=mid_week)
bun = T.items.add_row(place=row(1), title="Last buns", active=False, is_special=True, created=mid_week, taps=9)
T.items.add_row(place=row(2), title="Quiet one", active=False, is_special=True, created=mid_week, taps=2)
T.page_hits.add_row(place=row(0), day=mid_week.date().isoformat(), src="qr", n=4)
as_user(chair)
w = call("get_association", sid)["weeks"][-1]
assert w["counted"] is None and w["pages"] is None, "two shops' visits would give a neighbour away: %r" % w
assert [t["title"] for t in w["top"]] == ["Last buns"] and "taps" not in w["top"][0], "names, no numbers"
assert len(T.street_weeks.search(street=S)) == 2, "each finished week once"
T.street_weeks.delete_all_rows()
S["weeks_to"] = None
T.visits.add_row(place=row(2), user=ben, day="w9", counted=mid_week, created=mid_week)
assert call("get_association", sid)["weeks"][-1]["counted"] == 5
T.visits.add_row(place=row(3), user=ben, day="w9", counted=mid_week, created=mid_week)
assert call("get_association", sid)["weeks"][-1]["counted"] == 5, "a written week stays as it is: no before/after to compare"
runs = row(2)["owner"]  # the association runs one of the shops itself: it could take its own number off the total
row(2)["owner"] = S["owner"]
got = {shops[i]: 2 for i in (0, 1, 2)}
rows6 = [row(i) for i in range(6)]
assert api_streets._together(S, got, rows6) is None and api_streets._together(S, dict(got, **{shops[3]: 1}), rows6) == 7
row(2)["owner"] = runs
assert api_streets._together(S, got, rows6) == 6
raw = json.dumps(call("get_association", sid), default=str)
assert not [m for m in owners + [ana, ben] if m["email"] in raw] and '"views"' not in raw and '"passes' not in raw
as_user(owners[1])
call("leave_street", sid, shops[1])
as_user(chair)
a = call("get_association", sid)
assert a["weeks"][-1]["top"] == [] and len(a["shops"]) == 5, "a shop that leaves takes its name along"
Lifetime.unlocked = lambda user=None, s=None, was_free=False, product="": False
free = call("get_association", sid)
assert free["pack"] is False and len(free["weeks"]) == 1 and free["weeks_kept"] == 2
assert denied("set_card", sid, 3, "Free coffee", "2030-01-01", 5), "the card needs the pack, on the server"
Lifetime.unlocked = real

# ---- the street stamp card
assert "Only 5" in refused("set_card", sid, 6, "Free coffee", (now + dt.timedelta(days=30)).date().isoformat(), 5)
until = (now + dt.timedelta(days=30)).date().isoformat()
call("set_card", sid, 3, "Free coffee", until, 1, "")


def visit(i, who):
    """Pass open on the phone, counted by the shopkeeper: the only way to a stamp."""
    as_user(who)
    if not call("get_place", shops[i])["saved"]:
        call("toggle_bookmark", shops[i])
    pas = call("get_pass", shops[i])
    as_user(owners[i])
    m = [x for x in call("get_counter", shops[i])["passes"] if x["code"] == pas["code"]][0]["id"]
    return call("count_visit", shops[i], m, pas["code"])["result"], m, pas["code"]


r, m0, c0 = visit(0, ana)
assert r["street"][0]["n"] == 1 and not r["street"][0]["full"]
r, _, _ = visit(0, ana)
assert r["already"] and not r["street"], "the same shop again is no second stamp"
as_user(chair)
assert call("get_association", sid)["card"]["people"] is None, "one person collecting isn't shown as a number"
assert "Keep the promise" in refused("set_card", sid, 3, "Nothing", until, 1, "")
assert "easier" in refused("set_card", sid, 5, "Free coffee", until, 1, "")
visit(2, ana)
r, m3, c3 = visit(3, ana)
assert r["street"][0]["full"] and r["street"][0]["perk"] == "Free coffee"
for i in (0, 2, 3):
    r, _, _ = visit(i, ben)
assert not r["street"][0]["full"], "the limit holds: one perk, already earned"
as_user(ana)
cards = call("get_saved")["cards"]
assert cards[0]["full"] and cards[0]["perk"] == "Free coffee"
card_id = common.rid(next(iter(T.street_cards.search(user=ana))))
assert denied("give_street_perk", shops[3], m3, c3, card_id), "a shopper can't tick it off"
as_user(owners[3])
due = [x for x in call("get_counter", shops[3])["passes"] if x["id"] == m3][0]["perks"]
assert [d["id"] for d in due] == [card_id]
assert call("give_street_perk", shops[3], m3, c3, card_id)
assert "already" in refused("give_street_perk", shops[3], m3, c3, card_id)
as_user(ana)
assert call("get_saved")["cards"] == []
as_user(None)
st = call("get_street", sid)
assert st["card"]["left"] == 0 and st["me"]["stamps"] == [] and "ana" not in json.dumps(st, default=str).lower()

# ---- walks
as_user(chair)
days = {"starts": api_streets.today_of(S).isoformat(), "ends": until}
tr = call("save_trail", sid, None, dict(days, title="Winter market", theme="winter", first=shops[4]))["trails"][0]["id"]
assert "at least 3" in refused("set_trail_live", tr, True)
assert denied("join_trail", tr, shops[0]), "the association can't put a shop on the walk"
as_user(owners[6])
assert denied("join_trail", tr, shops[6]), "only member shops"
for i in (0, 3, 4, 2):
    as_user(owners[i])
    s_ = call("join_trail", tr, shops[i], "Hello %d" % i)
    assert s_[0]["walks"][0]["joined"]
as_user(None)
assert denied("get_trail", tr), "not live yet"
as_user(chair)
call("set_trail_live", tr, True)
as_user(None)
t_ = call("get_trail", tr)
assert [x["name"] for x in t_["places"]] == ["Epice", "Dodo", "Clover", "Alma"] and t_["state"] == "on" and t_["km"] > 0.3
assert t_["places"][0]["open_state"]["open"] is True and t_["places"][0]["note"] == "Hello 4"
assert [x["title"] for x in call("get_map_data", 45.602, -73.6, 3)["trails"]] == ["Winter market"]
Lifetime.unlocked = lambda user=None, s=None, was_free=False, product="": False
as_user(chair)
assert denied("save_trail", sid, None, dict(days, title="A second one")), "one at a time without the pack"
Lifetime.unlocked = real
as_user(rival)
assert denied("set_trail_live", tr, False) and denied("delete_trail", tr)
as_user(owners[0])
assert call("leave_trail", tr, shops[0])[0]["walks"][0]["joined"] is False
as_user(None)
assert len(call("get_trail", tr)["places"]) == 3

# ---- follow a shop, notes and the one email a day
as_user(ana)
f = call("set_follow", shops[0], True)
assert f["follow"] and denied is not None
call("set_follow", shops[2], True)
assert call("get_saved")["mail"]["on"] is False, "no email unless they ask for it"
for b in T.bookmarks.search(user=ana):
    if b["follow"]:
        b["follow_since"] = now - dt.timedelta(days=1)
anvil.email.OUTBOX.clear()
as_user(owners[0])
call("add_item", shops[0], None, None, {"title": "Paper stars"})
assert not anvil.email.OUTBOX and call("get_dashboard", shops[0])["followers"] == 1
as_user(ana)
assert call("get_me")["follow_new"] == 1
nn = call("get_saved")["news"]
assert nn[0]["titles"] == ["Paper stars"] and nn[0]["new"] and call("get_me")["follow_new"] == 0
assert "Paper stars" in call("follow_preview")["text"]
assert call("set_follow_mail", True)["on"] is True
as_user(owners[2])
call("add_item", shops[2], None, None, {"title": "Holly"})
as_user(owners[0])
call("add_item", shops[0], None, None, {"title": "More stars"})
assert [m["to"] for m in anvil.email.OUTBOX] == ["ana@example.com"], "one email a day, also with two shops"
mail = anvil.email.OUTBOX[0]
assert "Holly" in mail["text"] and "Paper stars" in mail["text"] and "Arkvital" in mail["text"]
key = mail["text"].split("/stop/")[1].split()[0]
as_user(None)
get_page("/stop/:key", {"user-agent": "Slackbot"}, key=key)
assert ana["follow_mail"] is True, "a robot opening the link changes nothing"
assert "No more emails" in get_page("/stop/:key", key=key)[0] and ana["follow_mail"] is False
assert get_page("/stop/:key", key="x" * 24)[1].status == 404
assert denied("set_follow", shops[0], True) and denied("set_follow_mail", True)

# ---- "until we close" and "only today": gone by themselves everywhere
as_user(owners[0])
sp = call("set_special", shops[0], "Last loaves", None, True)
assert sp["special"] == "Last loaves" and sp["special_until"] > now
it = call("add_item", shops[0], None, None, {"title": "Tonight only", "tonight": True})["item"]
assert it["only_today"] and not it["ended"]
html0 = get_page("/s/:place_id", place_id=shops[0])
assert "Last loaves" in html0[0] and "Tonight only" in html0[0] and "data-until" in html0[0]
call("set_today", shops[0], "closed", None, None)
as_user(None)
gone = call("get_place", shops[0])
assert gone["place"]["special"] == "" and "Tonight only" not in [x["title"] for x in gone["items"]]
h1 = get_page("/s/:place_id", place_id=shops[0])[0]
assert "Last loaves" not in h1 and "Tonight only" not in h1 and "closed right now" in h1
assert "Tonight only" not in json.dumps(call("get_map_data", 45.602, -73.6, 3), default=str)
as_user(owners[0])
assert "closed for the rest" in refused("set_special", shops[0], "Too late", None, True)
assert [x for x in call("get_dashboard", shops[0])["items"] if x["title"] == "Tonight only"][0]["ended"], "the owner still sees it"
call("set_today", shops[0], "normal")

# ---- the window code: three languages, old photos say so, a stable address
anvil.server.request.query_params = {"src": "qr", "l": "fr"}
fr = get_page("/s/:place_id", place_id=shops[0])[0]
assert 'lang="fr"' in fr and "En rayon" in fr and "Ouvert" in fr
anvil.server.request.query_params = {"l": "xx"}
assert 'lang="en"' in get_page("/s/:place_id", place_id=shops[0])[0]
anvil.server.request.query_params = {}
for x in T.items.search(place=row(0)):
    x["created"] = now - dt.timedelta(days=40)
assert "40 days old" in get_page("/s/:place_id", place_id=shops[0])[0]
assert get_page("/s/:place_id", place_id="9_9")[1].status == 404

# ---- the private posting link


def post(**kw):
    anvil.server.request.body = json.dumps(kw).encode()
    r_ = anvil.server.ENDPOINTS["/quickpost"]()
    return r_.status, json.loads(r_.body)


as_user(ana)
assert denied("make_post_link", shops[2])
as_user(owners[2])
link = call("make_post_link", shops[2])
key = link["url"].split("/post/")[1]
assert link["place"]["post_link"] and row(2)["post_key"] != key and key not in json.dumps(call("get_dashboard", shops[2]), default=str)
as_user(None)
assert "post_link" not in call("get_place", shops[2])["place"]
page_ = get_page("/post/:key", {"accept-language": "fr-CA,fr;q=0.9"}, key=key)
assert "Prendre une photo" in page_[0] and page_[1].headers["Cache-Control"] == "no-store"
assert post(key=key, photo=JPG, thumb=JPG, title="Dahlias", price="4.5", tonight=True)[1]["live"] is True
new_ = [x for x in call("get_place", shops[2])["items"] if x["title"] == "Dahlias"][0]
assert new_["price"] == 4.5 and new_["has_photo"] and new_["only_today"]
assert post(key=key, title="No photo")[0] == 400 and post(key=key, photo=base64.b64encode(b"<svg>").decode())[0] == 400
assert post(key="A" * 32, photo=JPG)[0] == 410
other_ = [x for x in T.items.search(place=row(0))][0]
assert post(key=key, undo=common.rid(other_))[0] == 409, "the link can't touch another shop's post"
hand = [x for x in T.items.search(place=row(2)) if x["title"] == "Holly"][0]
assert post(key=key, undo=common.rid(hand))[0] == 409, "nor what wasn't posted with the link"
assert post(key=key, undo=new_["id"])[1]["ok"]
as_user(owners[2])
again = call("make_post_link", shops[2])["url"].split("/post/")[1]
assert post(key=key, photo=JPG)[0] == 410, "a new link ends the old one"
call("end_post_link", shops[2])
assert post(key=again, photo=JPG)[0] == 410 and get_page("/post/:key", key=again)[1].status == 410

# ---- the Sponsored place
as_user(owners[2])
assert call("get_dashboard", shops[2])["sponsor"] is None and "closed" in refused("ask_sponsor", shops[2])
as_user(ana)
assert call("get_sponsored", 45.602, -73.6) is None and denied("admin_sponsor_switch", True)
as_user(admin)
call("admin_sponsor_switch", True)
as_user(owners[2])
assert "special" in refused("ask_sponsor", shops[2])
call("set_special", shops[2], "Two bunches for one", None, True)
run = call("ask_sponsor", shops[2])["runs"][0]
assert run["status"] == "waiting" and "already" in refused("ask_sponsor", shops[2])
assert denied("review_sponsor", run["id"], "start")
order = [x["id"] for x in call("get_map_data", 45.602, -73.6, 3)["places"]]
as_user(None)
assert call("get_sponsored", 45.602, -73.6) is None, "nothing shows before a person said yes"
as_user(admin)
call("review_sponsor", run["id"], "start")
as_user(None)
anvil.server.session.use("visitor-1")
got = call("get_sponsored", 45.602, -73.6)
assert got["place"]["id"] == shops[2] and got["place"]["special"] == "Two bunches for one"
call("get_sponsored", 45.602, -73.6)
call("open_sponsored", got["run"])
call("open_sponsored", got["run"])
assert call("get_sponsored", 56.94, 24.1) is None, "only nearby"
assert [x["id"] for x in call("get_map_data", 45.602, -73.6, 3)["places"]] == order, "the order never changes"
as_user(owners[2])
call("get_sponsored", 45.602, -73.6)
res = call("get_dashboard", shops[2])["sponsor"]["runs"][0]
assert (res["shown"], res["opened"]) == (1, 1), "once per visit, and never the shop itself"
call("set_today", shops[2], "closed", None, None)
as_user(None)
assert call("get_sponsored", 45.602, -73.6) is None, "a closed shop isn't shown"
as_user(ana)
assert denied("stop_sponsor", run["id"])

# ---- the association pack is its own pack
import anvil.http  # noqa: E402,F401
T.lifetime_purchases.add_row(user=chair, email="chair@example.com", status="paid", created=now, updated=now)
T.lifetime_purchases.add_row(user=rival, email="rival@example.com", status="paid", product="street", created=now, updated=now)
gate = Lifetime.gate_on
Lifetime.gate_on = lambda s=None: True
assert Lifetime.unlocked(chair) and not Lifetime.unlocked(chair, product="street")
assert Lifetime.unlocked(rival, product="street") and not Lifetime.unlocked(rival)
as_user(chair)
assert call("lifetime_status", "street")["price"] == 149 and call("lifetime_status")["price"] == 49
Lifetime.gate_on = gate

# ---- the demo street, a new link, closing down
as_user(None)
call("get_map_data", RIGA[0], RIGA[1], 3)
demo_tr = call("get_map_data", RIGA[0], RIGA[1], 3)["trails"][0]
assert demo_tr["is_demo"] and len(call("get_trail", demo_tr["id"])["places"]) == 6
as_user(admin)
assert not [x for x in call("admin_streets") if "demo" in x["name"]]
as_user(chair)
fresh_code = call("new_join_code", sid)
assert denied("join_info", code) and call("join_info", fresh_code)["id"] == sid
as_user(owners[4])
call("close_place", shops[4])
assert len(call("get_street", sid)["shops"]) == 4 and not len(T.trail_stops.search(trail=common.by_id(T.trails, tr), note="Hello 4"))
as_user(chair)
assert call("close_street", sid) is True and not len(T.street_cards.search())
as_user(admin)
call("admin_clear_demo")
assert not len(T.streets.search(is_demo=True))
for i, o in enumerate(owners):
    if i != 4:
        as_user(o)
        call("close_place", shops[i])

# ---------------------------------------------------------------------------------- closing a place
as_user(ben)
call("close_place", new["id"])
assert call("get_me")["places"] == []

print("ALL OK")
