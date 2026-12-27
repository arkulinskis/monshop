from anvil import *

from ._anvil_designer import AdminSponsorRowTemplate
from ... import fmt, state


class AdminSponsorRow(AdminSponsorRowTemplate):
    """Admin: a request for the Sponsored place, or a run. Raises x-sponsor(run, action)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        r, d = self.item, self.dom_nodes
        going = r["status"] == "running" and not r["over"]
        state.set_attr(self.link, "href", "#shop/%s" % r["place"])
        state.text(d["name"], r["shop"])
        state.text(d["meta"], {"waiting": "Asked " + fmt.ago(r["asked"]), "declined": "Declined"}.get(
            r["status"], "%s: shown %d, opened %d. Visits counted %d, before %d." % (
                ("Running until " + fmt.fmt_when(r["ends"])) if going else "Finished", r["shown"], r["opened"], r["visits"], r["before"])))
        state.text(d["special"], "On the board now: %s" % r["now_special"] if r["now_special"] else "No special on the board right now, so it wouldn't show.")
        self.start_button.visible = self.no_button.visible = r["status"] == "waiting"
        self.stop_button.visible = going

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self.parent.raise_event("x-sponsor", run=self.item["id"], action="start")

    @handle("no_button", "click")
    def no_button_click(self, **event_args):
        self.parent.raise_event("x-sponsor", run=self.item["id"], action="no")

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        self.parent.raise_event("x-sponsor", run=self.item["id"], action="stop")
