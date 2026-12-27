from anvil import *

from ._anvil_designer import StreetShopTemplate
from ... import fmt, state


class StreetShop(StreetShopTemplate):
    """A shop on a street's public page; `stamped` = I have its stamp."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p, d = self.item, self.dom_nodes
        state.set_node_attr(d["link"], "href", "#shop/%s" % p["id"])
        state.text(d["emoji"], p["emoji"])
        d["emoji"].classList.add(p["color"])
        state.text(d["name"], p["name"])
        fmt.open_pill(d["oc"], p)
        fmt.set_special(d["special"], p)
        state.show(d["stamp"], p["stamped"])
