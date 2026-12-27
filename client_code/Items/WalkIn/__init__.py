from anvil import *

from ._anvil_designer import WalkInTemplate
from ... import fmt, state


class WalkIn(WalkInTemplate):
    """A walk this shop can be a stop on. item = {t, pid}. Raises x-walk(rows)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t, d = self.item["t"], self.dom_nodes
        state.text(d["title"], "%s %s" % (t["emoji"], t["title"]))
        state.text(d["meta"], "%s to %s, %s so far" % (fmt.fmt_day(t["starts"]), fmt.fmt_day(t["ends"]), fmt.plural(t["stops"], "stop")))
        self.note_box.text = t["note"]
        state.set_control_attr(self.note_box, "maxlength", "100")
        state.set_control_attr(self.note_box, "aria-label", "What people find at your stop")
        self.join_button.text = "Save my line" if t["joined"] else "Be a stop"
        self.out_button.visible = t["joined"]

    def _done(self, res, message):
        if res is not state.FAIL:
            state.toast(message, "ok")
            self.parent.raise_event("x-walk", rows=res)

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        self._done(state.call("join_trail", self.item["t"]["id"], self.item["pid"], self.note_box.text or ""), "You're on the walk.")

    @handle("out_button", "click")
    def out_button_click(self, **event_args):
        self._done(state.call("leave_trail", self.item["t"]["id"], self.item["pid"]), "You're off the walk.")
