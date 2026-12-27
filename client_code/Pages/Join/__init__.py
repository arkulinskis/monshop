from anvil import *

from ._anvil_designer import JoinTemplate
from ... import fmt, router, state


class Join(JoinTemplate):
    """#join/<code>: a shopkeeper decides whether to join a merchants' association. Says in plain words what the
    association sees; only the shop's owner can join, and can leave again on the dashboard."""

    def __init__(self, code=None, **properties):
        super().__init__(**properties)
        self.code = code
        self._shown = False
        self.body.visible = self.closed_box.visible = False
        self.mine_panel.add_event_handler("x-join", self._join)

    @handle("", "show")
    def form_show(self, **event_args):
        if not self._shown:
            self._shown = True
            self.load()

    def load(self):
        res = state.call("join_info", self.code, quiet=True)
        self.loading_box.visible = False
        self.closed_box.visible = res is state.FAIL
        self.body.visible = res is not state.FAIL
        if res is not state.FAIL:
            self.render(res)

    def render(self, s):
        d = self.dom_nodes
        state.text(d["title"], "Join %s?" % s["name"])
        state.text(d["about"], s["about"])
        state.text(d["meta"], "%s%s in so far.%s" % ((s["city"] + ", ") if s["city"] else "", fmt.plural(s["shops"], "shop"), "" if s["checked"] else
                                                     " A person at MonShop still has to check this association. You can join already."))
        signed = state.logged_in()
        self.signin_button.visible = not signed
        self.open_link.visible = signed and not s["mine"]
        self.mine_panel.items = s["mine"]
        state.stored("join", "" if any(p["in"] for p in s["mine"]) else self.code)  # the dashboard reminds them after they opened a shop
        self.done_link.visible = any(p["in"] for p in s["mine"])

    def _join(self, pid, **event_args):
        res = state.call("join_street", self.code, pid)
        if res is not state.FAIL:
            self.render(res)
            state.confetti(["🏘️", "🎉", "✨"])
            state.toast("You're in. You can leave any time on your dashboard.", "ok")

    @handle("signin_button", "click")
    def signin_button_click(self, **event_args):
        if state.ask_login("login", keeper=True):
            router.show()
