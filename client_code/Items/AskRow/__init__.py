from anvil import *

from ._anvil_designer import AskRowTemplate
from ... import fmt, state


class AskRow(AskRowTemplate):
    """One of my questions with its answers. item = a dict from my_asks. Raises x-close(aid) and x-delete(aid)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        a, d = self.item, self.dom_nodes
        state.text(d["text"], a["text"])
        state.text(d["when"], fmt.ago(a.get("created")))
        self.answers_panel.items = a["replies"]
        bits = []
        if a["closed"]:
            bits.append("You found it.")
        elif a["waiting"]:
            bits.append("%s still looking." % ("1 shop is" if a["waiting"] == 1 else "%d shops are" % a["waiting"]))
        elif not a["replies"]:
            bits.append("Nobody has it today. Try other words, or ask again tomorrow.")
        if a["said_no"]:
            bits.append("%s looked and %s have it today." % (fmt.plural(a["said_no"], "shop"), "doesn't" if a["said_no"] == 1 else "don't"))
        state.text(d["state"], " ".join(bits))
        self.found_button.visible = not a["closed"] and bool(a["replies"])

    @handle("found_button", "click")
    def found_button_click(self, **event_args):
        self.parent.raise_event("x-close", aid=self.item["id"])

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete", aid=self.item["id"])
