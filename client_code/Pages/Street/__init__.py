import math

from anvil import *

from ._anvil_designer import StreetTemplate
from ... import fmt, mapkit, router, state
from ...Components.Street3D import shop_json

WALK_MAX = 12


def walk_order(places, lat, lng):
    """Nearest first, then always the next closest door: the way you'd walk it."""
    left, out, at = list(places), [], (lat, lng)
    while left and len(out) < WALK_MAX:
        k = math.cos(math.radians(at[0]))
        nxt = min(left, key=lambda p: (p["lat"] - at[0]) ** 2 + ((p["lng"] - at[1]) * k) ** 2)
        left.remove(nxt)
        out.append(nxt)
        at = (nxt["lat"], nxt["lng"])
    return out


class Street(StreetTemplate):
    """#street: a walk past the real shops around you in 3D (Components/Street3D), in walking order. Lights on or
    shutter down comes from each shop's own hours; the board outside is its special. Every shop is also a plain row
    with a link below, and the map stays the main way around."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self._shown = False
        self.walk = state.loose([])
        self.scene.on_pick = self._open
        self.scene.on_focus = self._focus
        self.walk_panel.add_event_handler("x-look", lambda i, **e: self.scene.go(i))
        for part in (self.body, self.empty_box, self.demo_note, self.error_box):
            part.visible = False

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        v = state.view()
        if v:
            self.load(v[0], v[1])
        elif state.saved_loc():
            self.load(*state.saved_loc())
        else:
            mapkit.locate(self.load, on_fail=lambda: self.load(*state.DEMO_CENTER), quiet=True)

    def load(self, lat, lng):
        res = state.call("get_map_data", lat, lng, 2.0, state.tz(), quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL:
            self.error_box.visible = True
            return
        self.walk = walk_order([p for p in res.get("places") or [] if p.get("lat") is not None], lat, lng)
        self.empty_box.visible = not self.walk
        self.body.visible = bool(self.walk)
        if not self.walk:
            return
        self.demo_note.visible = all(p.get("is_demo") for p in self.walk)
        open_n = sum(1 for p in self.walk if (p.get("open_state") or {}).get("open"))
        state.text(self.dom_nodes["sum"], "%s on this walk, %d open right now." % (fmt.plural(len(self.walk), "shop"), open_n))
        self.walk_panel.items = [{"p": p, "i": i} for i, p in enumerate(self.walk)]
        start = next((i for i, p in enumerate(self.walk) if (p.get("open_state") or {}).get("open")), 0)
        self.scene.show_shops([shop_json(p) for p in self.walk], start)
        self._focus(start)

    def _open(self, pid):
        router.go("shop/%s" % pid)

    def _focus(self, i):
        if not 0 <= i < len(self.walk):
            return
        p, d = self.walk[i], self.dom_nodes
        state.text(d["name"], p["name"])
        state.text(d["meta"], "%s · %s · %d of %d" % (fmt.cat_line(p), fmt.fmt_km(p.get("dist")), i + 1, len(self.walk)))
        fmt.open_pill(d["oc"], p)
        state.text(d["special"], ("✨ " + p["special"]) if p.get("special") else "")
        state.show(d["special"], bool(p.get("special")))
        state.set_attr(self.go_link, "href", "#shop/%s" % p["id"])
        self.prev_button.enabled = i > 0
        self.next_button.enabled = i < len(self.walk) - 1

    @handle("prev_button", "click")
    def prev_button_click(self, **event_args):
        self.scene.step(-1)

    @handle("next_button", "click")
    def next_button_click(self, **event_args):
        self.scene.step(1)
