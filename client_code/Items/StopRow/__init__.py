from anvil import *

from ._anvil_designer import StopRowTemplate
from ... import fmt, state


class StopRow(StopRowTemplate):
    """A stop on a walk. item = {p, i}; hovering lifts its pin (x-hover(pid))."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p, d = self.item["p"], self.dom_nodes
        state.text(d["n"], self.item["i"] + 1)
        state.set_attr(self.link, "href", "#shop/%s" % p["id"])
        state.text(d["name"], "%s %s" % (p["emoji"], p["name"]))
        state.text(d["note"], p.get("note") or p.get("address") or "")
        fmt.open_pill(d["oc"], p)
        fmt.set_special(d["special"], p)
        d["row"].addEventListener("mouseenter", lambda e: self.parent.raise_event("x-hover", pid=p["id"]))
        d["row"].addEventListener("mouseleave", lambda e: self.parent.raise_event("x-hover", pid=None))
