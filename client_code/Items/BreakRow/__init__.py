from anvil import *

from ._anvil_designer import BreakRowTemplate
from ... import state


class BreakRow(BreakRowTemplate):
    """A planned break on the Plan page. Raises x-remove(row)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.text(self.dom_nodes["text"], self.item["text"])
        state.set_control_attr(self.remove_button, "aria-label", "Remove: " + self.item["text"])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", row=self.item)
