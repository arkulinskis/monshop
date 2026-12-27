from anvil import *
from anvil.js import window

from ._anvil_designer import TrailTemplate
from ... import fmt, state


class Trail(TrailTemplate):
    """#trail/<id>: a seasonal walk of a merchants' association on the map: numbered stops in walking order, open or closed
    right now, each shop's own line. Only shops that joined by themselves are on it (server_code/api_trails.py)."""

    def __init__(self, trail_id=None, **properties):
        super().__init__(**properties)
        self.trail_id = trail_id
        self._shown, self._hot = False, None
        self.t = state.loose({})
        self.body.visible = self.closed_box.visible = False
        self.stop_panel.add_event_handler("x-hover", self._hover)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        res = state.call("get_trail", self.trail_id, quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL:
            self.closed_box.visible = True
            return
        self.t = res
        self.body.visible = True
        self.render()

    def render(self):
        t, d, ps = self.t, self.dom_nodes, self.t["places"]
        window.document.title = "%s · MonShop" % t["title"]
        state.text(d["title"], "%s %s" % (t["emoji"], t["title"]))
        state.text(d["about"], t["about"])
        when = {"soon": "Starts %s, until %s" % (fmt.fmt_day(t["starts"]), fmt.fmt_day(t["ends"])), "on": "Until %s" % fmt.fmt_day(t["ends"]),
                "over": "This walk ended on %s" % fmt.fmt_day(t["ends"])}[t["state"]]
        n = sum(1 for p in ps if (p.get("open_state") or {}).get("open"))
        state.text(d["meta"], "%s · %s, about %s on foot · %d open now" % (when, fmt.plural(len(ps), "stop"), fmt.fmt_km(t["km"]), n))
        state.set_attr(self.street_link, "href", "#streets/%s" % t["street"]["id"])
        state.text(d["by"], "By %s" % t["street"]["name"])
        self.demo_note.visible = bool(t["is_demo"])
        self.preview_note.visible = bool(t["preview"])
        self.stop_panel.items = [{"p": p, "i": i} for i, p in enumerate(ps)]
        pts = [(p["lat"], p["lng"]) for p in ps]
        if not pts:
            return
        self.mv = self.map_view.setup(center=pts[0], zoom=16)
        for i, p in enumerate(ps):
            self.mv.add_place(dict(p, num=i + 1), on_click=lambda pid=p["id"]: self._go(pid))
        self.mv.line(pts)
        self.mv.fit(pts, max_zoom=17)
        window.setTimeout(lambda: self.mv.fit(pts, max_zoom=17), 900)
        stops = "/".join("%s,%s" % pt for pt in pts[:10])
        d["way"].setAttribute("href", "https://www.google.com/maps/dir/%s/data=!4m2!4m1!3e2" % stops)

    def _go(self, pid):
        from ... import router
        router.go("shop/%s" % pid)

    def _hover(self, pid=None, **event_args):
        if self._hot:
            self.mv.highlight(self._hot, False)
        self._hot = pid
        if pid:
            self.mv.highlight(pid, True)

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        if state.copy_text("%s/#trail/%s" % (fmt.site(), self.trail_id)):
            state.toast("Link copied 🔗", "ok")
