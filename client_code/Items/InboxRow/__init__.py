from anvil import *

from ._anvil_designer import InboxRowTemplate
from ... import fmt, state


class InboxRow(InboxRowTemplate):
    """A neighbour's question on the shopkeeper's dashboard. Raises x-answer(rid, answer, note, until, text)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        a, d = self.item, self.dom_nodes
        state.text(d["text"], a["text"])
        state.text(d["when"], ("Asked only you, " if a["direct"] else "Asked the street, ") + fmt.ago(a.get("created")))
        self.hold_row.visible = False
        d["until"].value = a.get("closes") or "18:00"
        state.set_control_attr(self.note_box, "maxlength", "140")
        state.set_control_attr(self.note_box, "aria-label", "A short note (optional)")

    def _send(self, answer, until=None):
        self.parent.raise_event("x-answer", rid=self.item["id"], answer=answer, note=(self.note_box.text or "").strip(),
                                until=until, text=self.item["text"])

    @handle("yes_button", "click")
    def yes_button_click(self, **event_args):
        self._send("yes")

    @handle("no_button", "click")
    def no_button_click(self, **event_args):
        self._send("no")

    @handle("hold_button", "click")
    def hold_button_click(self, **event_args):
        self.hold_row.visible = not self.hold_row.visible

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        self._send("hold", str(self.dom_nodes["until"].value or ""))
