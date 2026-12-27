from anvil import *
from anvil.js import window

from ._anvil_designer import StreetPageTemplate
from ... import fmt, state


class StreetPage(StreetPageTemplate):
    """#streets/<id>: a merchants' association as shoppers see it: its shops, the street stamp card with my own stamps,
    and its walks."""

    def __init__(self, street_id=None, **properties):
        super().__init__(**properties)
        self.street_id = street_id
        self._shown = False
        self.body.visible = self.closed_box.visible = False

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        res = state.call("get_street", self.street_id, quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL:
            self.closed_box.visible = True
            return
        self.body.visible = True
        self.render(res)

    def render(self, s):
        d = self.dom_nodes
        window.document.title = "%s · MonShop" % s["name"]
        state.text(d["name"], s["name"])
        state.text(d["about"], s["about"] or ("The independent shops of %s." % s["name"]))
        open_n = sum(1 for p in s["shops"] if (p.get("open_state") or {}).get("open"))
        state.text(d["meta"], "%s%s, %d open now" % ((s["city"] + " · ") if s["city"] else "", fmt.plural(len(s["shops"]), "shop"), open_n))
        self.demo_note.visible, self.check_note.visible = s["is_demo"], not s["checked"]
        c, me = s["card"], s["me"] or {}
        self.card_sec.visible = bool(c)
        stamps = set(me.get("stamps") or [])
        if c:
            n = min(len(stamps), c["need"])
            d["dots"].innerHTML = "".join("<i%s></i>" % (" class='on'" if i < n else "") for i in range(c["need"]))
            state.text(d["card_t"], "%d different shops, then: %s" % (c["need"], c["perk"]))
            state.text(d["card_me"], "Thank you, you had yours." if me.get("given") else ("Full! Show your 5%% pass at %s." % (c["where"] or "any of these shops"))
                       if me.get("done") else "You have every stamp, but the last perk was already earned." if n >= c["need"]
                       else "%d of %d so far." % (n, c["need"]) if n else "")
            state.text(d["card_how"], "Bookmark a shop, open your 5%% pass at the counter, and the shopkeeper counts your visit. That's your stamp. "
                                      "Until %s, %s." % (fmt.fmt_day(c["until"]), "%d perks left" % c["left"] if c["left"] else "but all perks are taken"))
        self.walk_panel.items = s["walks"]
        self.walk_sec.visible = bool(s["walks"])
        self.shop_panel.items = [dict(p, stamped=p["id"] in stamps) for p in s["shops"]]
