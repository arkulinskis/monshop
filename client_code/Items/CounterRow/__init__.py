from anvil import *

from ._anvil_designer import CounterRowTemplate
from ... import state


class CounterRow(CounterRowTemplate):
    """An open member pass on the Counter. Raises x-count(m) and x-give(m)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        m, d = self.item, self.dom_nodes
        card = m.get("card") or {}
        state.text(d["code"], m["code"])
        state.text(d["name"], m["name"])
        bits = ["✓ Counted today" if m["counted"] else "5% off"]
        if card.get("every"):
            bits.append("visit %d of %d" % (card["stamps"], card["every"]) if m["counted"] or card["stamps"] else "first visit on the card")
        state.text(d["meta"], " · ".join(bits))
        self.count_button.visible = not m["counted"]
        due = card.get("due") or []
        self.give_button.visible = bool(due)
        self.give_button.text = "🎁 Give: %s" % due[0] if due else ""

    @handle("count_button", "click")
    def count_button_click(self, **event_args):
        self.count_button.enabled = False
        self.parent.raise_event("x-count", m=self.item)
        self.count_button.enabled = True

    @handle("give_button", "click")
    def give_button_click(self, **event_args):
        if state.ask("Hand it over now? It comes off their card.", yes="Given"):
            self.parent.raise_event("x-give", m=self.item)
