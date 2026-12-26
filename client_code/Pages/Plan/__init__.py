import typing

from anvil import *

from ._anvil_designer import PlanTemplate
from ... import lifetime, router, state

DAYS = [("mo", "Monday"), ("tu", "Tuesday"), ("we", "Wednesday"), ("th", "Thursday"), ("fr", "Friday"),
        ("sa", "Saturday"), ("su", "Sunday")]


class Plan(PlanTemplate):
    """#sell/<id>/plan: set things once. Days off ahead (free), the week of specials and the regulars card (both part
    of the shopkeeper pack; the server checks it too)."""

    def __init__(self, place_id=None, **properties):
        super().__init__(**properties)
        self.place_id = place_id
        self._shown = False
        self.p = state.loose({})
        self.reward = state.loose(None)
        self.breaks = state.loose([])
        self.body.visible = self.locked_box.visible = False
        self.break_panel.add_event_handler("x-remove", self._remove_break)
        state.set_attr(self.back_link, "href", "#sell/%s" % place_id)
        for box, n, label in ((self.break_note, 60, "Reason (optional)"), (self.reward_box, 60, "The reward")):
            state.set_control_attr(box, "maxlength", n)
            state.set_control_attr(box, "aria-label", label)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        res = state.call("get_dashboard", self.place_id, state.tz(), quiet=True)
        self.loading_box.visible = False
        if res is state.FAIL or res is None:
            self.locked_box.visible = True
            return
        self.body.visible = True
        self.reward = res.get("reward")
        self._use(res["place"])

    def _use(self, place):
        self.p = place
        self.breaks = [{"from": c["from"], "to": c["to"], "note": c["note"], "text": c["text"]} for c in place.get("closures") or []]
        self.break_panel.items = self.breaks
        self.break_empty.visible = not self.breaks
        week = place.get("week_specials") or {}
        self.day_panel.items = [{"key": k, "label": n, "text": week.get(k) or ""} for k, n in DAYS]
        self.week_off_button.visible = bool(week)
        r = self.reward
        self.reward_box.text = r["text"] if r else ""
        self.dom_nodes["every"].value = str(r["every"]) if r else "8"
        self.reward_off_button.visible = bool(r)
        self._draw_card()
        tag = lifetime.badge()
        for node in (self.dom_nodes["week_tag"], self.dom_nodes["card_tag"]):
            state.text(node, "Shopkeeper pack" if tag else "")
            state.show(node, bool(tag))

    # ------------------------------------------------------------ days off
    def _save_breaks(self, rows, message):
        res = state.call("set_closures", self.place_id, [{"from": b["from"], "to": b["to"], "note": b["note"]} for b in rows], state.tz())
        if res is state.FAIL:
            return False
        self.p = res
        self.breaks = res.get("closures") or []
        self.break_panel.items = self.breaks
        self.break_empty.visible = not self.breaks
        state.toast(message, "ok")
        return True

    @handle("break_button", "click")
    def break_button_click(self, **event_args):
        d = self.dom_nodes
        a, b = str(d["from"].value or ""), str(d["to"].value or "")
        if not a:
            state.toast("Pick the first day you're closed.", "error")
            return
        row = {"from": a, "to": b or a, "note": (self.break_note.text or "").strip()}
        if self._save_breaks(self.breaks + [row], "Saved. Shoppers see it on your page now."):
            d["from"].value = d["to"].value = ""
            self.break_note.text = ""

    def _remove_break(self, row, **event_args):
        self._save_breaks([b for b in self.breaks if b is not row and b != row], "Removed.")

    # ------------------------------------------------------------ the week of specials
    @handle("week_button", "click")
    def week_button_click(self, **event_args):
        rows = [typing.cast(typing.Any, row) for row in self.day_panel.get_components()]
        week = {row.item["key"]: row.value() for row in rows}
        if not any(week.values()):
            state.toast("Write at least one day.", "error")
            return
        if lifetime.gate("Week of specials"):
            self._save_week(week, "Your week is set. It changes by itself every night.")

    @handle("week_off_button", "click")
    def week_off_button_click(self, **event_args):
        self._save_week({}, "Switched off.")

    def _save_week(self, week, message):
        res = state.call("set_week_specials", self.place_id, week, state.tz())
        if res is not state.FAIL:
            self._use(res)
            state.toast(message, "ok")

    # ------------------------------------------------------------ the regulars card
    def every_change(self, event):
        self._draw_card()

    @handle("reward_box", "change")
    def reward_box_change(self, **event_args):
        self._draw_card()

    def _draw_card(self):
        d = self.dom_nodes
        try:
            n = max(2, min(50, int(d["every"].value or 8)))
        except ValueError:
            n = 8
        box = d["dots"]
        box.innerHTML = "<i></i>" * n
        state.text(d["card_text"], "After %d visits: %s" % (n, (self.reward_box.text or "").strip() or "your reward"))

    @handle("reward_button", "click")
    def reward_button_click(self, **event_args):
        text = (self.reward_box.text or "").strip()
        if not text:
            state.toast("Write what they get, for example: a free coffee.", "error")
            return
        if lifetime.gate("Regulars card"):
            self._save_reward(self.dom_nodes["every"].value, text, "Your regulars card is on.")

    @handle("reward_off_button", "click")
    def reward_off_button_click(self, **event_args):
        if state.ask("Stop the card? Rewards people already earned stay theirs.", yes="Stop it"):
            self._save_reward(None, "", "The card is off.")

    def _save_reward(self, every, text, message):
        res = state.call("set_reward", self.place_id, every, text)
        if res is not state.FAIL:
            self.reward = res
            self._use(self.p)
            state.toast(message, "ok")
