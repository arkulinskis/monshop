from anvil import *

from ._anvil_designer import JoinPickTemplate
from ... import state


class JoinPick(JoinPickTemplate):
    """One of my shops on the join page. item = {id, name, emoji, live, in}. Raises x-join(pid)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p, d = self.item, self.dom_nodes
        state.text(d["name"], "%s %s" % (p["emoji"], p["name"]))
        state.text(d["state"], "✓ Joined" if p["in"] else "" if p["live"] else "Waiting for approval. Come back when it's live.")
        self.join_button.visible = p["live"] and not p["in"]
        self.join_button.text = "Join with %s" % p["name"]

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        self.parent.raise_event("x-join", pid=self.item["id"])
