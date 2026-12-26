from anvil import *

from ._anvil_designer import HeldRowTemplate
from ... import state


class HeldRow(HeldRowTemplate):
    """Something put aside today: what, for whom, until when. "Collected" is x-gone(rid)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        h = self.item
        state.text(self.dom_nodes["what"], h["text"])
        state.text(self.dom_nodes["who"], "for %s, until %s" % (h.get("who") or "a neighbour", h["until"]))
