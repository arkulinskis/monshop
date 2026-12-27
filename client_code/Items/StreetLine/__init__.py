from anvil import *

from ._anvil_designer import StreetLineTemplate
from ... import state


class StreetLine(StreetLineTemplate):
    """On a shop's page: what its street has going on. item = {id, name, card, walks, is_demo}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        s, d = self.item, self.dom_nodes
        c = s["card"]
        self.card_link.visible = bool(c)
        if c:
            state.set_attr(self.card_link, "href", "#streets/%s" % s["id"])
            state.text(d["card"], "Visit %d different shops of %s and get %s." % (c["need"], s["name"], c["perk"]))
        self.walk_panel.items = s["walks"]
