from anvil import *
from anvil.js import window

from ._anvil_designer import CounterTemplate
from ... import router, state


class Counter(CounterTemplate):
    """#sell/<id>/counter: the screen to leave open by the till. Member passes that are open right now appear on
    their own; one tap counts the visit (server_code/api_counter.py: once per person and day) and hands over a
    regulars' reward. Checks every 4 seconds while the page is in view."""

    def __init__(self, place_id=None, **properties):
        super().__init__(**properties)
        self.place_id = place_id
        self._timer = state.loose(None)
        self._last = ""
        self._busy = False
        self.board.visible = self.locked_box.visible = False
        state.set_attr(self.back_link, "href", "#sell/%s" % place_id)
        state.live(self.news)
        self.pass_panel.add_event_handler("x-count", self._count)
        self.pass_panel.add_event_handler("x-give", self._give)
        self.pass_panel.add_event_handler("x-perk", self._perk)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._timer is None:
            self._load()
            self._timer = window.setInterval(self._load, 4000)

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    def _load(self):
        if window.document.hidden or self._busy:
            return
        res = state.call("get_counter", self.place_id, quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL:
            if self.board.visible:
                self.news.text = "No connection. Trying again…"
            else:
                self.locked_box.visible = True
                self.leave()
            return
        self._draw(res)

    def _draw(self, res):
        d = self.dom_nodes
        self.board.visible = True
        state.text(d["name"], "%s %s" % (res["emoji"], res["name"]))
        state.text(d["today"], res["today"])
        state.text(d["word"], "%s %s" % (res["word"]["emoji"], res["word"]["word"]))
        if self.news.text.startswith("No connection"):
            self.news.text = ""
        key = repr([(p["id"], p["code"], p["counted"], p["card"], p.get("perks")) for p in res["passes"]])
        if key != self._last:  # redraw only on a change, so a finger never loses its button
            self._last = key
            self.pass_panel.items = res["passes"]
        self.empty_box.visible = not res["passes"]

    def _act(self, fn, m, *more):
        self._busy = True
        res = state.call(fn, self.place_id, m["id"], m["code"], *more)
        self._busy = False
        if res is not state.FAIL:
            self._draw(res)
        return res

    def _count(self, m, **event_args):
        res = self._act("count_visit", m)
        if res is state.FAIL:
            return
        r = res["result"]
        if r["already"]:
            self.news.text = "%s was already counted today." % m["name"]
        elif r["earned"]:
            self.news.text = "%s just earned: %s" % (m["name"], r["earned"])
            state.confetti(["🎁", "🎉", "✨"])
        else:
            self.news.text = "Counted. Give %s 5%% off." % m["name"]
        for s in r.get("street") or []:
            if s["full"]:
                self.news.text += " Their %s card is full: %s." % (s["name"], s["perk"])
                state.confetti(["🏘️", "🎁", "✨"])
            else:
                self.news.text += " %s card: %d of %d shops." % (s["name"], min(s["n"], s["need"]), s["need"])

    def _give(self, m, **event_args):
        res = self._act("give_reward", m)
        if res is not state.FAIL:
            self.news.text = "Given to %s: %s" % (m["name"], res["given"])

    def _perk(self, m, perk, **event_args):
        if self._act("give_street_perk", m, perk["id"]) is not state.FAIL:
            self.news.text = "Given to %s: %s (%s)" % (m["name"], perk["perk"], perk["street"])

    @handle("retry_button", "click")
    def retry_button_click(self, **event_args):
        router.show()
