"""Page addresses (the same ones the classic version had, so shared links keep working):

    #welcome (= #landing)  the landing page          #map[/search words]   the map (search in the address)
    #fresh                 newest posts nearby       #shop/<id>            a place, as shoppers see it
    #saved                 bookmarks + passes        #sell                 my shop (pitch / first-time setup / dashboard)
    #sell/new              open another place        #sell/<id>            that place's dashboard
    #sell/<id>/settings    shop details              #council              the Shopkeepers' Council
    #sell/<id>/poster      the window QR poster      #sell/new/osm/node/123  claim a place from OpenStreetMap
    #sell/<id>/counter     passes open right now    #sell/<id>/plan       days off, week of specials, regulars card
    #ask[/words]           ask the shops nearby     #ask/to/<id>          ask one shop
    #street                the street in 3D         #admin                admin front desk
    #association[/<id>]    a merchants' association: what it is, or its dashboard     #association/<id>/report  to print
    #join/<code>           a shop joins an association      #streets/<id>  an association's public page
    #trail/<id>            a seasonal walk on the map       #shop/<id>/ask  a shop's page, at the question box
A claim opened while signed out shows the shopkeeper pitch and is remembered (browser storage "claim") until the
person has signed in. Every shop also has a plain web page outside the app: /s/<id> (server_code/shop_pages.py).
The bare address opens #welcome for visitors and #map for signed-in people. Unknown addresses open the map.
Links in templates are plain <a href="#fresh">; code calls router.go("shop/123_456").
Signing in happens in a dialog (state.ask_login), so pages decide themselves what visitors see.
"""
import anvil
import anvil.js
from anvil.js import window

from . import state

APP_NAME = "MonShop"
_r: dict = {"listening": False, "page": None}


def current_route():
    h = window.location.hash or ""
    h = h[1:] if h.startswith("#") else h
    try:
        return str(window.decodeURIComponent(h))
    except Exception:
        return h


def _pick(parts):
    """(Form class, kwargs, nav key, shell mode, tab title) for the address parts."""
    head = parts[0] if parts else ""
    arg = parts[1] if len(parts) > 1 else None
    if head == "":
        head = "map" if state.logged_in() else "welcome"
    if head in ("welcome", "landing"):
        from .Pages.Landing import Landing
        return Landing, {}, None, "landing", "MonShop · the shops on your street, open"
    if head == "fresh":
        from .Pages.Fresh import Fresh
        return Fresh, {}, "fresh", "", "Fresh near you · MonShop"
    if head == "ask":
        from .Pages.Ask import Ask
        to = parts[2] if arg == "to" and len(parts) > 2 else None
        return Ask, {"text": "" if to else "/".join(parts[1:]), "place_id": to}, "ask", "", "Ask the street · MonShop"
    if head == "street":
        from .Pages.Street import Street
        return Street, {}, "map", "", "Walk down the street · MonShop"
    if head == "shop" and arg:
        from .Pages.Shop import Shop
        return Shop, {"place_id": arg, "ask": "ask" in parts[2:]}, "map", "", APP_NAME
    if head == "association":
        if arg and len(parts) > 2 and parts[2] == "report":
            from .Pages.Report import Report
            return Report, {"street_id": arg}, "sell", "", "Street report · MonShop"
        from .Pages.Association import Association
        return Association, {"street_id": arg}, "sell", "", "Your street · MonShop"
    if head == "join" and arg:
        from .Pages.Join import Join
        return Join, {"code": arg}, "sell", "", "Join your street · MonShop"
    if head == "streets" and arg:
        from .Pages.StreetPage import StreetPage
        return StreetPage, {"street_id": arg}, "map", "", "Street · MonShop"
    if head == "trail" and arg:
        from .Pages.Trail import Trail
        return Trail, {"trail_id": arg}, "map", "", "A walk · MonShop"
    if head == "saved":
        from .Pages.Saved import Saved
        return Saved, {}, "saved", "", "Saved & 5% off · MonShop"
    if head == "sell":
        return _sell(parts)
    if head == "council":
        from .Pages.Council import Council
        return Council, {}, "sell", "", "Shopkeepers' Council · MonShop"
    if head == "admin":
        from .Pages.Admin import Admin
        return Admin, {}, "admin", "", "Admin · MonShop"
    from .Pages.MapPage import MapPage
    query = "/".join(parts[1:]) if head == "map" else ""
    return MapPage, {"query": query}, "map", "map", "Explore · MonShop"


def _sell(parts):
    arg = parts[1] if len(parts) > 1 else None
    if state.logged_in() and state.me() is None:
        me = state.call("get_me", quiet=True)
        state.set_me(None if me is state.FAIL else me)
    osm_ref = "/".join(parts[3:5]) if arg == "new" and len(parts) >= 5 and parts[2] == "osm" else None
    if osm_ref and not state.logged_in():
        state.stored("claim", osm_ref)  # resumed after sign-in (Pages/Sell)
    if state.logged_in() and arg == "new":
        from .Pages.Onboard import Onboard
        if osm_ref:
            state.stored("claim", "")
            return Onboard, {"first": not state.my_places(), "osm_ref": osm_ref}, "sell", "", "Claim your place · MonShop"
        return Onboard, {"first": False}, "sell", "", "Open your place · MonShop"
    if state.logged_in() and arg and len(parts) > 2 and parts[2] == "poster":
        from .Pages.Poster import Poster
        return Poster, {"place_id": arg}, "sell", "", "Window poster · MonShop"
    if state.logged_in() and arg and len(parts) > 2 and parts[2] == "counter":
        from .Pages.Counter import Counter
        return Counter, {"place_id": arg}, "sell", "", "Counter · MonShop"
    if state.logged_in() and arg and len(parts) > 2 and parts[2] == "plan":
        from .Pages.Plan import Plan
        return Plan, {"place_id": arg}, "sell", "", "Set it once · MonShop"
    if state.logged_in() and arg and len(parts) > 2 and parts[2] == "settings":
        from .Pages.ShopSettings import ShopSettings
        return ShopSettings, {"place_id": arg}, "sell", "", "Shop details · MonShop"
    if state.logged_in() and not arg and not state.my_places():
        from .Pages.Onboard import Onboard
        return Onboard, {"first": True}, "sell", "", "Open your place · MonShop"
    from .Pages.Sell import Sell
    kwargs = {"place_id": arg if state.logged_in() and arg != "new" else None, "claim": osm_ref, "lang": parts[-1]}
    return Sell, kwargs, "sell", "", "My shop · MonShop"


def show():
    """Open the page for the current address."""
    parts = [p for p in current_route().split("/") if p != ""]
    form_cls, kwargs, nav, mode, title = _pick(parts)
    window.document.title = title
    window.UI_READY = False
    _r["turn"] = turn = _r.get("turn", 0) + 1
    old = _r["page"]
    if old is not None and hasattr(old, "leave"):
        old.leave()
    page = form_cls(**kwargs)
    if turn != _r["turn"]:
        return  # they moved on while this page was loading: the newer one is the page to show
    _r["page"] = page
    anvil.open_form(page)
    shell = getattr(page, "layout", None)
    if shell is not None and hasattr(shell, "refresh"):
        shell.refresh(nav, mode)  # Anvil reuses the layout between pages: tell it who is signed in and which page is open
    window.scrollTo(0, 0)
    window.UI_READY = True  # tests and screenshots wait for this


def refresh_shell():
    """Redraw the header for the person now signed in (keeps the open page and its menu highlight)."""
    page = _r["page"]
    shell = getattr(page, "layout", None) if page is not None else None
    if shell is not None and hasattr(shell, "refresh"):
        shell.refresh(False, False)


def go(route):
    """Go to an address like 'shop/123_456'. Same address again = reload the page."""
    route = route or ""
    if current_route() == route:
        show()
    else:
        window.location.hash = route


def _on_hash(event):
    show()


def start():
    if not _r["listening"]:
        window.addEventListener("hashchange", anvil.js.report_exceptions(_on_hash))
        _r["listening"] = True
    show()
