from anvil import *

from ._anvil_designer import WalkRowTemplate
from ... import fmt, state


class WalkRow(WalkRowTemplate):
    """One shop on the Street page. item = {p, i}; "Look" turns the 3D street to it (x-look(i)), the name opens it."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p, d = self.item["p"], self.dom_nodes
        state.text(d["emoji"], p.get("emoji") or "")
        state.text(d["name"], p["name"])
        state.set_attr(self.link, "href", "#shop/%s" % p["id"])
        state.text(d["meta"], " · ".join(x for x in (fmt.cat_line(p), fmt.fmt_km(p.get("dist"))) if x))
        fmt.set_special(d["special"], p)
        fmt.open_pill(d["oc"], p)
        state.show(d["demo"], bool(p.get("is_demo")))
        state.set_control_attr(self.look_button, "aria-label", "Show %s in the 3D street" % p["name"])

    @handle("look_button", "click")
    def look_button_click(self, **event_args):
        self.parent.raise_event("x-look", i=self.item["i"])
