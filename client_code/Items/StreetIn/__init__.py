from anvil import *

from ._anvil_designer import StreetInTemplate
from ... import fmt, state


class StreetIn(StreetInTemplate):
    """On the shop dashboard: one association this shop is in. item = {s, pid}. Raises x-street(rows) after a change."""

    def __init__(self, **properties):
        super().__init__(**properties)
        s, d = self.item["s"], self.dom_nodes
        state.text(d["name"], s["name"])
        c = s["card"]
        state.text(d["sub"], ("Every visit you count fills people's street card: %d shops, then %s." % (c["need"], c["perk"])) if c else
                   "They see your street's totals, never your own numbers." if s["checked"] else "MonShop is still checking this association.")
        self.walk_panel.items = [{"t": t, "pid": self.item["pid"]} for t in s["walks"]]
        self.walk_panel.add_event_handler("x-walk", lambda rows, **e: self.parent.raise_event("x-street", rows=rows))

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        s = self.item["s"]
        if state.ask("Leave %s? You also leave its walks, and your name comes off its lists." % s["name"], yes="Leave"):
            res = state.call("leave_street", s["id"], self.item["pid"])
            if res is not state.FAIL:
                state.toast("You left %s." % s["name"], "ok")
                self.parent.raise_event("x-street", rows=res)
