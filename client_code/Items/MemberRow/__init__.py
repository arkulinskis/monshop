from anvil import *

from ._anvil_designer import MemberRowTemplate
from ... import fmt, state


class MemberRow(MemberRowTemplate):
    """A shop of the association, with what anyone can see about it. Raises x-remove(m)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        m, d = self.item, self.dom_nodes
        state.set_attr(self.link, "href", "#shop/%s" % m["id"])
        state.text(d["emoji"], m["emoji"])
        state.text(d["name"], m["name"])
        d["state"].className = "ms2-act" + (" on" if m["active"] else "")
        state.text(d["state"], "Active" if m["active"] else "Quiet")
        state.text(d["meta"], ("Last post " + fmt.ago(m["last_post"])) if m.get("last_post") else "Nothing posted yet")
        fmt.set_special(d["special"], m)
        state.set_control_attr(self.remove_button, "aria-label", "Take %s out" % m["name"])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", m=self.item)
