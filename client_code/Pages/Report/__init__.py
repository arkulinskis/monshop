import datetime

from anvil import *
from anvil.js import window

from ._anvil_designer import ReportTemplate
from ... import fmt, lifetime, state


class Report(ReportTemplate):
    """#association/<id>/report: one page for the board meeting, ready to print (@media print in app.css shows only the
    sheet). The same numbers as the dashboard; part of the association pack."""

    def __init__(self, street_id=None, **properties):
        super().__init__(**properties)
        self.street_id = street_id
        self._shown = False
        self.body.visible = self.locked_box.visible = self.pack_box.visible = False
        state.set_attr(self.back_link, "href", "#association/%s" % street_id)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        res = state.call("get_association", self.street_id, quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL or res is None:
            self.locked_box.visible = True
        elif not res["pack"]:
            self.pack_box.visible = True
        else:
            self.body.visible = True
            self.render(res)

    def render(self, r):
        d, weeks, shops = self.dom_nodes, r["weeks"], r["shops"]
        today = datetime.date.today().isoformat()
        state.text(d["name"], r["street"]["name"])
        span = "Weeks of %s to %s. " % (fmt.fmt_day(weeks[0]["week"]), fmt.fmt_day(weeks[-1]["week"])) if len(weeks) > 1 else (
            "Week of %s. " % fmt.fmt_day(weeks[0]["week"]) if weeks else "")
        state.text(d["when"], span + "Printed %s %s." % (fmt.fmt_day(today), today[:4]))
        self.empty_note.visible, self.numbers.visible = not weeks, bool(weeks)
        if weeks:
            def total(key):
                known = [w[key] for w in weeks if w[key] is not None]
                return sum(known) if known else "Not shown"
            state.text(d["counted"], total("counted"))
            state.text(d["pages"], total("pages"))
            state.text(d["posts"], sum(w["posts"] for w in weeks))
            state.text(d["shops"], len(shops))
            self.bar_part.visible = any(w["counted"] is not None for w in weeks)
            if self.bar_part.visible:
                self.bars.show(weeks, "counted", "visits counted")
            names = []
            for w in reversed(weeks):
                for t in w["top"]:
                    line = "%s, %s (week of %s)" % (t["title"], t["shop"], fmt.fmt_day(w["week"]))
                    if len(names) < 8:
                        names.append(line)
            self._list(d["top"], names or ["No special was opened five times or more yet."])
        active = [x["name"] for x in shops if x["active"]]
        quiet = [x["name"] for x in shops if not x["active"]]
        state.text(d["active"], ", ".join(active) or "None in the last 14 days.")
        state.text(d["quiet"], ", ".join(quiet) or "None.")
        card = r["card"]
        state.text(d["card"], ("Street stamp card (%d shops, %s): %d of %d perks earned, %d handed over." % (
            card["need"], card["perk"], card["earned"], card["limit"], card["given"])) if card else "")
        state.text(d["rules"], "How we count: a visit is one person at one shop on one day, tapped by the shopkeeper. A page visit is one opening of a "
                               "shop's web page, robots left out. Totals cover all shops that were in for the whole week. A total is left out when fewer than %d shops "
                               "were in, or when the visits came from shops of fewer than %d shopkeepers besides whoever runs this page, so no shop's own number can be read from it." % (r["rules"]["shops"], r["rules"]["givers"]))

    def _list(self, box, lines):
        box.innerHTML = ""
        for line in lines:
            li = window.document.createElement("li")
            li.textContent = line
            box.appendChild(li)

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("pack_button", "click")
    def pack_button_click(self, **event_args):
        lifetime.offer("The board report", pack="street")
