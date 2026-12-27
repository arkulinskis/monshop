from anvil import *

from ._anvil_designer import TrailLinkTemplate
from ... import fmt, state


class TrailLink(TrailLinkTemplate):
    """One line on the map page (and a street's page): a seasonal walk nearby. item = a trail dict (server_code/api_trails.py)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t, d = self.item, self.dom_nodes
        state.set_node_attr(d["link"], "href", "#trail/%s" % t["id"])
        state.text(d["emoji"], t["emoji"])
        state.text(d["title"], t["title"])
        state.text(d["meta"], "%s, %s%s" % (fmt.plural(t["stops"], "stop"), "until " + fmt.fmt_day(t["ends"]) if t["state"] == "on"
                                            else "from " + fmt.fmt_day(t["starts"]), " (demo)" if t.get("is_demo") else ""))
