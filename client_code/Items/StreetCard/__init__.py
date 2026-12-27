from anvil import *

from ._anvil_designer import StreetCardTemplate
from ... import fmt, state


class StreetCard(StreetCardTemplate):
    """A street stamp card I started: one dot per shop. item = a row of api_streets.my_cards."""

    def __init__(self, **properties):
        super().__init__(**properties)
        c, d = self.item, self.dom_nodes
        state.set_node_attr(d["link"], "href", "#streets/%s" % c["id"])
        state.text(d["name"], c["name"])
        n = min(c["n"], c["need"])
        d["dots"].innerHTML = "".join("<i%s></i>" % (" class='on'" if i < n else "") for i in range(c["need"]))
        if c["full"]:
            line = "Full. Yours: %s. Show your 5%% pass at %s until %s." % (c["perk"], c["where"] or "any shop of the street", fmt.fmt_day(c["until"]))
        else:
            line = "%d of %d different shops, then: %s. Until %s%s." % (n, c["need"], c["perk"], fmt.fmt_day(c["until"]),
                                                                       "" if c["left"] else ", but all perks are taken")
        state.text(d["text"], line)
