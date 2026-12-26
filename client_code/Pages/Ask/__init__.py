from anvil import *
from anvil.js import window

from ._anvil_designer import AskTemplate
from ... import fmt, mapkit, router, state

WHO = [("", "Any shop"), ("shop", "🛍️ Shops"), ("restaurant", "🍽️ Food & drink")]


class Ask(AskTemplate):
    """#ask[/words] and #ask/to/<place id>: one question to the shops nearby ("Do you have...?"), answered with one
    tap (server_code/api_asks.py). Below it, this person's questions with the answers. Where no MonShop place can be
    asked yet, the page lists the independent shops on the map that have a phone number instead."""

    def __init__(self, text="", place_id=None, **properties):
        super().__init__(**properties)
        self.place_id = place_id
        self.who = ""
        self._shown = False
        self._timer = state.loose(None)
        self.words.text = text or ""
        self.who_panel.add_event_handler("x-pick", self._pick)
        self.asks_panel.add_event_handler("x-close", self._close)
        self.asks_panel.add_event_handler("x-delete", self._delete)
        self.phone_box.visible = self.mine_box.visible = self.one_box.visible = False
        state.set_control_attr(self.words, "maxlength", "140")
        state.set_control_attr(self.words, "aria-label", "What are you looking for?")
        state.live(self.status_label)
        self._draw_who()

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        if self.place_id:
            res = state.call("get_place", self.place_id, state.tz(), quiet=True)
            if res is state.FAIL:
                self.place_id = None
            else:
                self.one_box.visible, self.who_panel.visible = True, False
                state.text(self.dom_nodes["one_name"], "%s %s" % (res["place"].get("emoji") or "", res["place"]["name"]))
        self.load()
        self._timer = window.setInterval(self._tick, 20000)

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    def _tick(self):
        """New answers appear on their own while the page is open."""
        if state.logged_in() and not window.document.hidden:
            self.load()

    def load(self):
        self.example_box.visible = not state.logged_in()
        if not state.logged_in():
            return
        res = state.call("my_asks", quiet=True)
        if res is state.FAIL:
            self.status_label.text = "Couldn't load your questions. Check your connection."
            return
        self.asks_panel.items = res
        self.mine_box.visible = bool(res)
        self.example_box.visible = not res
        me = state.me()
        if me and me.get("asks_new"):
            me["asks_new"] = 0
            state.redraw_shell()

    # ------------------------------------------------------------ asking
    def _draw_who(self):
        self.who_panel.items = [{"key": k, "label": t, "on": k == self.who} for k, t in WHO]

    def _pick(self, key, **event_args):
        self.who = key or ""
        self._draw_who()

    @handle("words", "pressed_enter")
    def words_pressed_enter(self, **event_args):
        self.ask_button_click()

    @handle("ask_button", "click")
    def ask_button_click(self, **event_args):
        text = (self.words.text or "").strip()
        if len(text) < 3:
            self.status_label.text = "Write what you're looking for, for example: a 28 inch inner tube."
            self.words.focus()
            return
        if not state.logged_in() and not state.ask_login("signup", reason="Make a free account so the shops can answer you."):
            return
        if self.place_id:
            self._send(text, None, None)
            return
        v = state.saved_loc()
        if v:
            self._send(text, v[0], v[1])
        else:
            self.status_label.text = "Finding the shops around you…"
            mapkit.locate(lambda la, ln: self._send(text, la, ln), on_fail=self._no_loc, quiet=True)

    def _no_loc(self):
        self.status_label.text = "We need to know which street to ask. Allow your location, or open the map and move it there first."

    def _send(self, text, lat, lng):
        done = state.busy(self.ask_button, "Asking…")
        res = state.call("ask_shops", text, lat, lng, self.who or None, self.place_id)
        done()
        if res is state.FAIL:
            return
        if not res["sent"]:
            self._phones(lat, lng)
            return
        self.phone_box.visible = False
        self.words.text = ""
        self.status_label.text = "Asked %s. Answers show up here, and we email you the first yes." % (
            "them" if self.place_id else fmt.plural(res["sent"], "shop") + " nearby")
        state.confetti(["🙋", "💬", "✨"])
        self.load()

    def _phones(self, lat, lng):
        """Nobody on MonShop to ask here yet: the independents on the map you can ring instead."""
        ghosts = state.call("get_ghosts", lat, lng, 1.5, state.tz(), quiet=True)
        rows = [g for g in ([] if ghosts is state.FAIL else ghosts) if g.get("phone") and (not self.who or g.get("kind") == self.who)]
        self.status_label.text = "No shop on MonShop around here takes questions yet, so nothing was sent."
        self.phone_box.visible = True
        self.phone_panel.items = rows[:12]
        state.show(self.dom_nodes["phone_none"], not rows)
        state.show(self.dom_nodes["phone_some"], bool(rows))

    # ------------------------------------------------------------ my questions
    def _close(self, aid, **event_args):
        if state.call("close_ask", aid) is not state.FAIL:
            state.toast("Glad you found it. The shops can stop looking.", "ok")
            self.load()

    def _delete(self, aid, **event_args):
        if state.ask("Delete this question and its answers?", yes="Delete") and state.call("delete_ask", aid) is not state.FAIL:
            self.load()

    @handle("all_button", "click")
    def all_button_click(self, **event_args):
        router.go("ask")
