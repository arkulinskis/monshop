from anvil import *
from anvil.js import window

from ._anvil_designer import SavedTemplate
from ... import state


class Saved(SavedTemplate):
    """#saved: bookmarked places = memberships. Each row opens the live 5% pass; ✕ removes the bookmark.
    Visitors see an invitation to make an account instead. On top: "🎉 X joined MonShop" for places this person
    wished for on the map (Not on MonShop yet) that have joined since and aren't bookmarked yet."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self._shown = False
        self.list_panel.add_event_handler("x-remove", self._remove)
        self.list_panel.add_event_handler("x-follow", self._followed)
        self.joined_box.visible = self.news_box.visible = self.cards_box.visible = self.mail_box.visible = False
        self._states(None)

    def _states(self, which):
        self.join_box.visible = which == "join"
        self.error_box.visible = which == "error"
        self.empty_box.visible = which == "empty"
        self.list_panel.visible = which == "list"

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        self.load()

    def load(self):
        if not state.logged_in():
            self._states("join")
            return
        res = state.call("get_saved", state.tz(), quiet=True)
        if res is state.FAIL:
            self._states("error")
            return
        self._render_joined(res.get("joined") or [])
        self.places = res.get("places") or []
        self.list_panel.items = self.places
        self._states("list" if self.places else "empty")
        self._render_extras(res)

    def _render_extras(self, res):
        """Notes from shops you follow, your street stamp cards, and the switch for the daily email."""
        news, cards, self.mail = res.get("news") or [], res.get("cards") or [], res.get("mail") or {}
        self.news_box.visible, self.news_panel.items = bool(news), news
        self.cards_box.visible, self.cards_panel.items = bool(cards), cards
        self._render_mail()
        me = state.me()
        if me and me.get("follow_new"):
            me["follow_new"] = 0
            state.redraw_shell()

    def _render_mail(self):
        self.mail_box.visible = any(p.get("follow") for p in self.places) or bool(self.mail.get("on"))
        self.mail_on.checked = bool(self.mail.get("on"))
        state.text(self.dom_nodes["mail_text"], ("On. It goes to %s. Every email has a link that stops it with one click." if self.mail.get("on")
                   else "Off. If you switch it on, it goes to %s.") % (self.mail.get("email") or "your address"))

    def _followed(self, on, name, **event_args):
        self._render_mail()
        state.toast(("🔔 You'll see %s here when they post." % name) if on else "No more notes from %s." % name, "ok" if on else None)

    @handle("mail_on", "change")
    def mail_on_change(self, **event_args):
        res = state.call("set_follow_mail", bool(self.mail_on.checked))
        if res is not state.FAIL:
            self.mail = res
            state.toast("One email a day at most, only when a shop you follow posts." if res["on"] else "No more emails.", "ok")
        self._render_mail()

    @handle("mail_look", "click")
    def mail_look_click(self, **event_args):
        res = state.call("follow_preview")
        if res is not state.FAIL:
            alert("Nothing new from your shops in the last three days, so no email would go out today." if res["empty"]
                  else "%s\n\n%s" % (res["subject"], res["text"]), title="Today's email", buttons=[("Close", None)], role="app-dialog")

    def _render_joined(self, joined):
        d = self.dom_nodes
        self.joined_box.visible = bool(joined)
        box = d["joined_list"]
        box.innerHTML = ""
        if not joined:
            return
        state.text(d["joined_title"], ("%s joined MonShop" % joined[0]["name"]) if len(joined) == 1 else
                   "%d places you asked for joined MonShop" % len(joined))
        doc = window.document
        for j in joined:
            a = doc.createElement("a")
            a.className = "sv-joined-row"
            a.setAttribute("href", "#shop/%s" % j["id"])
            e = doc.createElement("span")
            e.className = "e"
            e.setAttribute("aria-hidden", "true")
            e.textContent = j.get("emoji") or "🛍️"
            t = doc.createElement("span")
            t.className = "grow"
            b = doc.createElement("b")
            b.className = "nm"
            b.textContent = j["name"]
            sub = doc.createElement("span")
            sub.className = "small sv-joined-sub"
            sub.textContent = "You asked for them. Bookmark them now for 5% off."
            t.appendChild(b)
            t.appendChild(sub)
            go = doc.createElement("span")
            go.className = "go"
            go.textContent = "Open →"
            for part in (e, t, go):
                a.appendChild(part)
            box.appendChild(a)

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        if state.ask_login("signup"):
            self.load()

    def _remove(self, pid=None, **event_args):
        p = next((x for x in self.places if x["id"] == pid), None)
        name = p["name"] if p else "this place"
        if not state.ask("Remove %s from your saved places? You'll lose the 5%% there%s." % (
            name, " and the visits on your card" if (p or {}).get("card") else ""), yes="Remove"):
            return
        if state.call("toggle_bookmark", pid) is not state.FAIL:
            state.toast("Removed.")
            state.refresh_me()
            self.load()
