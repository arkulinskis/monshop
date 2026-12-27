import datetime
import json

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import Street3DTemplate
from ... import fmt, state


def shop_json(p, items=None):
    """What a shopfront is drawn from: only what the shop told MonShop (theme/assets/ms-nd.js)."""
    st = p.get("open_state") or {}
    goods = items if items is not None else p.get("thumbs") or []
    return {"id": p["id"], "name": p["name"], "emoji": p.get("emoji") or "", "color": p.get("color") or "g1",
            "tone": st.get("tone") or "", "label": st.get("label") or "", "special": fmt.special(p), "ends": fmt.iso(p["special_until"]) if fmt.special(p) and p.get("special_until") else "",
            "items": [{"url": fmt.media_url(t.get("thumb")) or "", "emoji": t.get("emoji") or "",
                       "color": t.get("color") or "g3", "sold": bool(t.get("sold_out"))} for t in goods[:3]]}


class Street3D(Street3DTemplate):
    """The street in 3D (window.msStreet, theme/assets/ms-nd.js on the ND.stage kit): one shopfront per place, open or
    shuttered as it is right now. The flat row of names underneath is what people without 3D see.
    show_shops(list of shop_json, start) / show_one(shop_json) / show_example(); step(n), go(i)
    on_pick(place id) and on_focus(index) are plain functions set by the page."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.on_pick = state.loose(None)
        self.on_focus = state.loose(None)
        self._h = state.loose(None)
        self._json = ""
        self._clock = state.loose(None)

    def show_example(self):
        self._mount(json.dumps(json.loads(window.JSON.stringify(window.msStreet.example))) if window.get("msStreet") else "")

    def show_shops(self, shops, start=0):
        hour = datetime.datetime.now().hour
        self._mount(json.dumps({"shops": shops, "start": start, "night": hour >= 18 or hour < 7}))

    def show_one(self, shop):
        self._mount(json.dumps({"single": True, "shops": [shop]}))

    def _mount(self, data):
        if not data:
            return
        self._json = data
        self._draw_still(json.loads(data)["shops"])
        if self._h is not None:
            self._h.set(data)
            return
        node = self.dom_nodes["stage"]
        if window.get("msStreet"):
            self._h = window.msStreet.mount(node, data, {"onPick": self._picked, "onFocus": self._focused})

    def _draw_still(self, shops):
        box = self.dom_nodes["still"]
        box.innerHTML = ""
        for s in shops[:6]:
            f = window.document.createElement("div")
            f.className = "s3-front " + s["color"] + (" shut" if s["tone"] == "closed" else "")
            for cls, txt in (("e", s["emoji"]), ("n nm", s["name"])):
                x = window.document.createElement("span")
                x.className = cls
                x.textContent = txt
                f.appendChild(x)
            box.appendChild(f)

    def _wipe_boards(self):
        """A special that has ended comes off the board outside, also while someone is looking at it."""
        if not self._json:
            return
        now, data = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), json.loads(self._json)
        gone = [s for s in data["shops"] if s.get("special") and s.get("ends") and s["ends"] <= now]
        for s in gone:
            s["special"] = s["ends"] = ""
        if gone:
            self._mount(json.dumps(data))

    def _picked(self, pid, *args):
        if self.on_pick is not None:
            self.on_pick(str(pid))

    def _focused(self, i, *args):
        if self.on_focus is not None:
            self.on_focus(int(i))

    def step(self, n):
        if self._h is not None:
            self._h.step(n)

    def go(self, i):
        if self._h is not None:
            self._h.go(i)
        else:
            self._focused(i)

    @handle("", "hide")
    def form_hide(self, **event_args):
        if self._clock is not None:
            window.clearInterval(self._clock)
            self._clock = None
        if self._h is not None:
            self._h.dispose()
            self._h = None

    @handle("", "show")
    def form_show(self, **event_args):
        if self._clock is None:
            self._clock = window.setInterval(self._wipe_boards, 10000)
        if self._h is None and self._json:
            self._mount(self._json)
