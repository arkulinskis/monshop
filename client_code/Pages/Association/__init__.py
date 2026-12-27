import datetime

from anvil import *
from anvil.js import window

from ._anvil_designer import AssociationTemplate
from ... import fmt, lifetime, router, state

PACK = "street"


class Association(AssociationTemplate):
    """#association[/<id>]: for a merchants' association. Signed out or without a street: what it is, with a labelled
    example, and the form to start. Then the dashboard: the link shops join with, last week's totals, the shops, the
    street stamp card and the walks (server_code/api_streets.py says what may be shown to whom)."""

    def __init__(self, street_id=None, **properties):
        super().__init__(**properties)
        self.street_id = street_id
        self._shown = False
        self.d = state.loose(None)
        self.pitch.visible = self.locked_box.visible = self.dash.visible = self.form_box.visible = False
        self.member_panel.add_event_handler("x-remove", self._remove)
        self.trail_panel.add_event_handler("x-edit", lambda t, **e: self._trail(t))
        self.trail_panel.add_event_handler("x-live", self._trail_live)
        self.trail_panel.add_event_handler("x-delete", self._trail_delete)
        self.switch_panel.add_event_handler("x-pick", lambda key, **e: router.go("association/%s" % key))
        for box, n, label in ((self.name_box, 80, "Street or association"), (self.city_box, 60, "City"), (self.about_box, 400, "One sentence for shoppers"),
                              (self.perk_box, 80, "What people get")):
            state.set_control_attr(box, "maxlength", n)
            state.set_control_attr(box, "aria-label", label)
        state.set_control_attr(self.where_drop, "aria-label", "Where they pick it up")

    @handle("", "show")
    def form_show(self, **event_args):
        if not self._shown:
            self._shown = True
            self.load()

    def load(self):
        res = state.call("get_association", self.street_id, quiet=True) if state.logged_in() else None
        self.loading_box.visible = False
        self.locked_box.visible = res is state.FAIL
        self.pitch.visible = res is None
        self.form_box.visible = False
        if res is None:
            self.example_bars.show(EXAMPLE, "counted", "visits counted")
        elif res is not state.FAIL:
            self.use(res)

    def use(self, res):
        if res is state.FAIL:
            return
        self.d = res
        self.street_id = res["street"]["id"]
        self.dash.visible = True
        self.render()

    # ------------------------------------------------------------ start or change the page
    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        if not state.logged_in():
            if not state.ask_login("signup", reason="Make a free account for your association."):
                return
            self.pitch.visible = False
            self.load()
            if self.dash.visible:
                return
        self.pitch.visible = False
        self._open_form({})

    def _open_form(self, s):
        self.form_box.visible = True
        self.name_box.text, self.city_box.text, self.about_box.text = s.get("name") or "", s.get("city") or "", s.get("about") or ""
        self.save_button.text = "Save" if s else "Make our page"
        self.close_button.visible = bool(s)
        self.name_box.focus()

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.dash.visible = False
        self._open_form(self.d["street"])

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.load()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        sid = self.d["street"]["id"] if self.d else None
        res = state.call("save_street", sid, {"name": self.name_box.text, "city": self.city_box.text, "about": self.about_box.text}, state.tz())
        if res is not state.FAIL:
            self.street_id = res
            state.refresh_me()
            self.load()

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        if state.ask("Close %s for good? Its totals, walks and stamp cards go. The shops stay on MonShop." % self.d["street"]["name"], yes="Close it"):
            if state.call("close_street", self.street_id) is not state.FAIL:
                state.refresh_me()
                router.go("association")

    # ------------------------------------------------------------ the dashboard
    def render(self):
        d, n, s = self.d, self.dom_nodes, self.d["street"]
        shops, weeks = d["shops"], d["weeks"]
        many = d["streets"] if len(d["streets"]) > 1 else []
        self.switch_panel.items = [{"key": x["id"], "label": x["name"], "on": x["id"] == s["id"], "roles": ["ms-chip", "t"]} for x in many]
        state.text(n["title"], s["name"])
        state.text(n["sub"], "%s in, %d active" % (fmt.plural(len(shops), "shop"), d["active"]) if shops else "No shops yet. Send them the link below.")
        self.wait_note.visible = s["status"] != "approved"
        state.text(n["wait_text"], "A person at MonShop checks that you speak for this street, usually within a day. Your shops can join now. "
                   "The public page, walks and the card open after that." if s["status"] == "pending" else
                   "We couldn't confirm that you speak for this street, so its public page is closed. Write to us with Submit feedback at the bottom.")
        for a, href in ((self.public_link, "#streets/%s" % s["id"]), (self.report_link, "#association/%s/report" % s["id"])):
            state.set_attr(a, "href", href)
        self.link = "%s/#join/%s" % (fmt.site(), s["code"])
        state.text(n["link"], self.link)
        self._render_week(weeks)
        self.member_panel.items = shops
        self.member_sec.visible = bool(shops)
        self._render_card()
        self.trail_panel.items = d["trails"]
        state.show(n["trail_none"], not d["trails"])
        tag = "" if d["pack"] else "Association pack"
        for node in (n["card_tag"], n["report_tag"]):
            state.text(node, tag)
            state.show(node, bool(tag))

    def _render_week(self, weeks):
        n, r = self.dom_nodes, self.d["rules"]
        w = weeks[-1] if weeks else None
        self.week_sec.visible = bool(w)
        state.show(n["week_none"], not w)
        state.text(n["week_none"], "Your first weekly totals appear on Monday %s, for the shops that were in for the whole week."
                   % fmt.fmt_day(self.d["next_week"]))
        if not w:
            return
        state.text(n["week_t"], "The week of %s" % fmt.fmt_day(w["week"]))
        for key, node in (("counted", "w_counted"), ("pages", "w_pages")):
            state.text(n[node], "Not yet" if w[key] is None else w[key])
        state.text(n["w_active"], "%d of %d" % (w["active"], w["shops"]))
        state.text(n["w_posts"], w["posts"])
        state.text(n["week_why"], ("“Not yet” protects your shops: a total shows from %d shops on, when shops of at least %d other shopkeepers had visits." %
                                   (r["shops"], r["givers"])) if w["counted"] is None or w["pages"] is None else "")
        state.text(n["top"], "Opened most: " + ", ".join("%s (%s)" % (t["title"], t["shop"]) for t in w["top"]) if w["top"] else "")
        self.bars.visible = len(weeks) > 1 and any(x["counted"] is not None for x in weeks)
        if self.bars.visible:
            self.bars.show(weeks, "counted", "visits counted")
        more = self.d["weeks_kept"] - len(weeks)
        self.more_button.visible = more > 0
        self.more_button.text = "See the %d weeks before" % more if more > 1 else "See the week before"

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        lifetime.offer("The history", pack=PACK)

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if state.copy_text(self.link):
            state.toast("Link copied. Send it to your shops.", "ok")
        else:
            state.prompt("Copy your link:", initial=self.link, yes="Done")

    @handle("qr_button", "click")
    def qr_button_click(self, **event_args):
        box = self.dom_nodes["qr"]
        if str(box.innerHTML):
            box.innerHTML = ""
            return
        window.ms.loadScript("_/theme/ms-qr.js")
        box.innerHTML = window.ms.qrSvg(self.link)

    @handle("code_button", "click")
    def code_button_click(self, **event_args):
        if state.ask("Make a new link? The old one stops working. Shops that are in stay in.", yes="New link"):
            if state.call("new_join_code", self.street_id) is not state.FAIL:
                self.load()

    def _remove(self, m, **event_args):
        if state.ask("Take %s out of %s?" % (m["name"], self.d["street"]["name"]), yes="Take out"):
            self.use(state.call("remove_shop", self.street_id, m["id"]))

    # ------------------------------------------------------------ the street stamp card
    def _render_card(self):
        c, n, shops = self.d["card"], self.dom_nodes, self.d["shops"]
        self.where_drop.items = [("Any shop of the street", "")] + [(x["name"], x["id"]) for x in shops]
        self.where_drop.selected_value = c["where"] if c and c["where"] in [x["id"] for x in shops] else ""
        self.perk_box.text = c["perk"] if c else ""
        n["need"].value = str(c["need"] if c else max(2, min(5, len(shops))))
        n["limit"].value = str(c["limit"] if c else 100)
        n["until"].value = c["until"] if c and not c["over"] else ""
        self.stop_button.visible = bool(c and c["on"] and not c["over"])
        line = ""
        if c:
            line = "%s %d of %d perks earned, %d handed over." % ("Running until %s." % fmt.fmt_day(c["until"]) if c["running"] else
                "It starts when your association is checked." if c["on"] and not c["over"] else "This card has ended.", c["earned"], c["limit"], c["given"])
            if c["people"]:
                line += " %d people are collecting, %d stamps." % (c["people"], c["stamps"] or 0)
        state.text(n["card_line"], line)
        self._draw_dots()

    def _draw_dots(self):
        try:
            k = max(2, min(10, int(self.dom_nodes["need"].value or 5)))
        except ValueError:
            k = 5
        self.dom_nodes["dots"].innerHTML = "<i></i>" * k
        state.text(self.dom_nodes["card_text"], "%d different shops, then: %s" % (k, (self.perk_box.text or "").strip() or "your perk"))

    def need_change(self, event):
        self._draw_dots()

    @handle("perk_box", "change")
    def perk_box_change(self, **event_args):
        self._draw_dots()

    @handle("card_button", "click")
    def card_button_click(self, **event_args):
        n = self.dom_nodes
        if not (self.perk_box.text or "").strip() or not str(n["until"].value or ""):
            state.toast("Write what people get, and pick the last day.", "error")
            return
        if not lifetime.gate("The street stamp card", pack=PACK):
            return
        res = state.call("set_card", self.street_id, n["need"].value, self.perk_box.text, str(n["until"].value), n["limit"].value,
                         self.where_drop.selected_value or "")
        if res is not state.FAIL:
            self.use(res)
            state.toast("The card is on. Every visit your shops count is a stamp.", "ok")

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        if state.ask("Stop the card now? Perks people already earned can still be picked up.", yes="Stop it"):
            self.use(state.call("stop_card", self.street_id))

    # ------------------------------------------------------------ walks
    @handle("trail_button", "click")
    def trail_button_click(self, **event_args):
        if not self.d["pack"] and any(t["state"] != "over" for t in self.d["trails"]):
            lifetime.offer("A second walk at the same time", pack=PACK)
            return
        self._trail({})

    def _trail(self, t):
        from ...Dialogs.TrailEdit import TrailEdit

        def save(data):
            res = state.call("save_trail", self.street_id, t.get("id"), data)
            self.use(res)
            return res is not state.FAIL

        alert(TrailEdit(trail=t, today=datetime.date.today().isoformat(), on_save=save), buttons=[], role="app-dialog")

    def _trail_live(self, t, **event_args):
        res = state.call("set_trail_live", t["id"], t["status"] != "live")
        if res is not state.FAIL:
            self.use(res)
            state.toast("Open to everyone. It shows on the map nearby." if t["status"] != "live" else "Offline.", "ok")

    def _trail_delete(self, t, **event_args):
        if state.ask("Delete “%s”?" % t["title"], yes="Delete"):
            self.use(state.call("delete_trail", t["id"]))


EXAMPLE = [{"week": w, "counted": n} for w, n in (("2026-10-05", 118), ("2026-10-12", 131), ("2026-10-19", 126), ("2026-10-26", 149), ("2026-11-02", 143),
                                                  ("2026-11-09", 160), ("2026-11-16", 171), ("2026-11-23", 214))]
