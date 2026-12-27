from anvil import *
from anvil.js import window

from ._anvil_designer import PassTemplate
from ... import state


class Pass(PassTemplate):
    """The live 5% member pass: moving stripes, a ticking clock (window.ms.liveClock), today's word and a code that is
    new at every opening. While it's open it checks in with the server, so it shows up on the shop's Counter page;
    when the shopkeeper counts the visit, the pass says so. res = the reply of get_pass(place_id)."""

    def __init__(self, res=None, place_id=None, **properties):
        super().__init__(**properties)
        self.res, self.place_id = res or {}, place_id
        res = self.res
        self._timer = state.loose(None)
        p, d = res.get("place") or {}, self.dom_nodes
        word = res.get("word") or {}
        state.text(d["five"], "%s%%" % res.get("discount", 5))
        state.text(d["shop"], "%s %s" % (p.get("emoji") or "", p.get("name") or ""))
        state.text(d["who"], "for %s · member since %s" % (res.get("member") or "you", res.get("since") or ""))
        state.text(d["word_emoji"], word.get("emoji") or "")
        state.text(d["word"], word.get("word") or "")
        state.text(d["code"], res.get("code") or "")
        if p.get("is_demo"):
            state.text(d["note"], "This is a demo shop, so the pass is only an example.")
        self._draw(bool(res.get("counted")), res.get("card"), res.get("street"))

    def _draw(self, counted, card, street=None):
        d = self.dom_nodes
        state.text(d["street"], " ".join(
            "🏘️ %s card: %s" % (s["name"], ("full. Ask for: %s." % s["perk"]) if s["done"] and not s["given"] else
                                "done, thank you." if s["given"] else "%d of %d shops to: %s." % (min(s["n"], s["need"]), s["need"], s["perk"]))
            for s in street or []))
        state.show(d["street"], bool(street))
        state.text(d["ok"], "✓ Visit counted today" if counted else "")
        state.show(d["ok"], counted)
        self.card_box.visible = bool(card)
        if not card:
            return
        n, every = card["stamps"], card["every"]
        d["dots"].innerHTML = "".join("<i%s></i>" % (" class='on'" if i < n else "") for i in range(every))
        state.text(d["card_text"], ("%d of %d visits to: %s" % (n, every, card["text"])) if every else "")
        state.text(d["due"], ("🎁 Yours now: " + ", ".join(card["due"])) if card["due"] else "")
        state.show(d["due"], bool(card["due"]))

    def _check(self):
        if window.document.hidden:
            return
        res = state.call("pass_state", self.place_id, self.res.get("code"), quiet=True)
        d = self.dom_nodes
        if res is state.FAIL:
            state.text(d["note"], "No connection right now. The shop can still check the word and the moving stripes.")
            return
        if not res["live"]:
            self._stop()
            state.text(d["note"], "This pass was opened again somewhere else, so this copy has ended. Close it and open it again.")
            state.text(d["code"], "----")
            return
        self._draw(res["counted"], res["card"], res.get("street"))

    def _stop(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    @handle("", "show")
    def form_show(self, **event_args):
        try:
            window.ms.liveClock(self.dom_nodes["clock"])
        except Exception:
            pass
        if self._timer is None and self.place_id:
            self._timer = window.setInterval(self._check, 6000)

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._stop()

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self._stop()
        self.raise_event("x-close-alert", value=None)


def show_pass(place_id):
    res = state.call("get_pass", place_id)
    if res is state.FAIL:
        return
    form = Pass(res=res, place_id=place_id)
    alert(form, buttons=[], role=["app-dialog", "pass-dialog"])
    form.form_hide()
