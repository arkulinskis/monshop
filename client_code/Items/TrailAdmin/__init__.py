from anvil import *

from ._anvil_designer import TrailAdminTemplate
from ... import fmt, state


class TrailAdmin(TrailAdminTemplate):
    """A walk on the association's page. item = a row of api_trails.of_street. Raises x-edit(t), x-live(t), x-delete(t)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t, d = self.item, self.dom_nodes
        state.set_attr(self.link, "href", "#trail/%s" % t["id"])
        state.text(d["title"], "%s %s" % (t["emoji"], t["title"]))
        what = "Over" if t["state"] == "over" else "Draft, only you see it" if t["status"] != "live" else "Live" if t["state"] == "on" else "Live, starts " + fmt.fmt_day(t["starts"])
        state.text(d["meta"], "%s to %s. %s." % (fmt.fmt_day(t["starts"]), fmt.fmt_day(t["ends"]), what))
        state.text(d["stops"], ("Stops: " + ", ".join(x["name"] for x in t["shops"])) if t["shops"] else
                   "No stops yet. Your shops see this walk on their own dashboard and join it there. It needs 3.")
        self.live_button.text = "Take it offline" if t["status"] == "live" else "Open it to everyone"
        self.live_button.visible = t["state"] != "over"

    @handle("live_button", "click")
    def live_button_click(self, **event_args):
        self.parent.raise_event("x-live", t=self.item)

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.parent.raise_event("x-edit", t=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete", t=self.item)
