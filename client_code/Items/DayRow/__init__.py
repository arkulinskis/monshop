from anvil import *

from ._anvil_designer import DayRowTemplate
from ... import state


class DayRow(DayRowTemplate):
    """One weekday's special on the Plan page: line() is (day key, what's typed)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.text(self.dom_nodes["day"], self.item["label"])
        self.box.text = self.item.get("text") or ""
        state.set_control_attr(self.box, "aria-label", "%s's special" % self.item["label"])
        state.set_control_attr(self.box, "maxlength", "140")

    def line(self):
        return self.item["key"], (self.box.text or "").strip()
