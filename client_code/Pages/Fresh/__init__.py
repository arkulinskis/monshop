from anvil import *

from ._anvil_designer import FreshTemplate
from ... import fmt, mapkit, router, state

FILTERS = [("all", "Everything"), ("shop", "🛍️ Shops"), ("restaurant", "🍽️ Food & drink"), ("special", "✨ Specials")]


class Fresh(FreshTemplate):
    """#fresh: the newest posts from places within 15 km, newest first (the 'window-shopping' feed). A card opens the
    post (Dialogs/ItemView)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.filter = "all"
        self.center = state.saved_loc() or state.DEMO_CENTER
        self._shown = False
        self.filter_panel.add_event_handler("x-pick", self._pick)
        self.spon_box.visible = False
        self.spon = state.loose(None)
        self._states("loading")
        self._draw_filters()

    def _states(self, which):
        self.loading_box.visible = which == "loading"
        self.error_box.visible = which == "error"
        self.empty_box.visible = which == "empty"
        self.grid_panel.visible = which == "grid"

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        loc, v = state.saved_loc(), state.view()
        if loc:
            self.load(loc[0], loc[1])
        elif v:
            self.load(v[0], v[1])
        else:
            self._locate(False)

    def _locate(self, loud):
        mapkit.locate(lambda la, ln: self.load(la, ln), on_fail=lambda: self.load(*state.DEMO_CENTER), quiet=not loud)

    @handle("me_button", "click")
    def me_button_click(self, **event_args):
        self._locate(True)

    @handle("demo_button", "click")
    def demo_button_click(self, **event_args):
        self.load(*state.DEMO_CENTER)

    def _draw_filters(self):
        self.filter_panel.items = [{"key": k, "label": t, "on": k == self.filter} for k, t in FILTERS]

    def _pick(self, key, **event_args):
        self.filter = key
        self._draw_filters()
        self.load(*self.center)

    def load(self, lat, lng):
        self.center = (lat, lng)
        kind = self.filter if self.filter in ("shop", "restaurant") else None
        res = state.call("get_fresh", lat, lng, 15, kind, self.filter == "special", quiet=True)
        if res is state.FAIL:
            self._states("error")
            return
        items = res or []
        self.grid_panel.items = [{"it": it, "tall": i % 3 == 1} for i, it in enumerate(items)]
        self._states("grid" if items else "empty")
        self._load_sponsored(lat, lng)

    def _load_sponsored(self, lat, lng):
        """The one Sponsored place, apart from the posts (server_code/api_sponsor.py; off until an admin switches it on)."""
        res = state.call("get_sponsored", lat, lng, state.tz(), quiet=True)
        self.spon = state.loose(None if res is state.FAIL else res)
        self.spon_box.visible = bool(self.spon)
        if not self.spon:
            return
        p, d = self.spon["place"], self.dom_nodes
        state.text(d["spon_e"], p["emoji"])
        state.text(d["spon_name"], p["name"])
        state.text(d["spon_meta"], "%s · %s" % (fmt.fmt_km(p.get("dist")), (p.get("open_state") or {}).get("label") or ""))
        fmt.set_special(d["spon_text"], p)

    @handle("spon_button", "click")
    def spon_button_click(self, **event_args):
        run = self.spon or {}
        state.call("open_sponsored", run["run"], quiet=True)
        router.go("shop/%s" % run["place"]["id"])
