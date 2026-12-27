from anvil import *

from ._anvil_designer import AdminStreetRowTemplate
from ... import fmt, state


class AdminStreetRow(AdminStreetRowTemplate):
    """Admin: an association to check. Raises x-street(sid, ok)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        s, d = self.item, self.dom_nodes
        state.text(d["name"], "%s%s" % (s["name"], (", " + s["city"]) if s["city"] else ""))
        state.text(d["meta"], "%s · %s · %s · made %s" % ({"pending": "Waiting for you", "approved": "Checked", "rejected": "Refused"}.get(s["status"], s["status"]),
                                                           s["email"], fmt.plural(s["shops"], "shop"), fmt.ago(s["created"])))
        state.text(d["about"], s["about"])
        self.yes_button.visible = s["status"] != "approved"
        self.no_button.visible = s["status"] != "rejected"

    @handle("yes_button", "click")
    def yes_button_click(self, **event_args):
        self.parent.raise_event("x-street", sid=self.item["id"], ok=True)

    @handle("no_button", "click")
    def no_button_click(self, **event_args):
        self.parent.raise_event("x-street", sid=self.item["id"], ok=False)
