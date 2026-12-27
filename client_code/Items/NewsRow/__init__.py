from anvil import *

from ._anvil_designer import NewsRowTemplate
from ... import fmt, state


class NewsRow(NewsRowTemplate):
    """A shop you follow posted (Saved page). item = {id, name, emoji, created, new, titles, more}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        n, d = self.item, self.dom_nodes
        state.set_node_attr(d["link"], "href", "#shop/%s" % n["id"])
        state.text(d["emoji"], n["emoji"])
        state.text(d["name"], n["name"])
        state.text(d["what"], ", ".join(n["titles"]) + (" and %d more" % n["more"] if n["more"] else ""))
        state.text(d["when"], fmt.ago(n["created"]))
        state.show(d["dot"], bool(n["new"]))
