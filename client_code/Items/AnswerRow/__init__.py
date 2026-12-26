from anvil import *

from ._anvil_designer import AnswerRowTemplate
from ... import fmt, state


class AnswerRow(AnswerRowTemplate):
    """A shop's yes (or "put aside until 18:00") to one of my questions, with the way there."""

    def __init__(self, **properties):
        super().__init__(**properties)
        r, d = self.item, self.dom_nodes
        p, held = r["place"], r["status"] == "hold"
        d["box"].classList.add("hold" if held and r["held"] else "yes")
        state.text(d["said"], ("Put aside until %s" % r["until"]) if held and r["held"] else
                   ("Was put aside until %s" % r["until"]) if held else "Yes, we have it")
        state.text(d["name"], "%s %s" % (p["emoji"], p["name"]))
        state.set_attr(self.link, "href", "#shop/%s" % p["id"])
        state.text(d["note"], "“%s”" % r["note"] if r.get("note") else "")
        fmt.open_pill(d["oc"], p)
        state.text(d["addr"], p.get("address") or "")
        d["way"].setAttribute("href", fmt.directions_url(p))
