from anvil import *

from ._anvil_designer import TrailEditTemplate
from ... import state

THEMES = [("winter", "🎄 Winter"), ("terrace", "☂️ Terraces"), ("food", "🥐 Food"), ("own", "🚶 Something else")]
IDEAS = {"winter": "Winter lights walk", "terrace": "Terrace walk", "food": "Taste the street", "own": ""}


class TrailEdit(TrailEditTemplate):
    """A walk's name, theme, days and first shop. on_save(data) returns True to close."""

    def __init__(self, trail=None, shops=(), today="", on_save=None, **properties):
        super().__init__(**properties)
        t, d = trail or {}, self.dom_nodes
        self.on_save, self.theme = state.loose(on_save), t.get("theme") or "winter"
        self.title_box.text = t.get("title") or IDEAS[self.theme]
        self.about_box.text = t.get("about") or ""
        d["from"].value, d["to"].value = t.get("starts") or today, t.get("ends") or ""
        stops = [(x["name"], x["id"]) for x in t.get("shops") or []]
        self.first_drop.items = [("Pick the best start for me", "")] + stops
        self.first_drop.selected_value = t.get("first") if t.get("first") in [v for _, v in stops] else ""
        self.first_part.visible = bool(stops)
        for box, n, label in ((self.title_box, 70, "Name of the walk"), (self.about_box, 300, "One or two sentences")):
            state.set_control_attr(box, "maxlength", n)
            state.set_control_attr(box, "aria-label", label)
        state.set_control_attr(self.first_drop, "aria-label", "First shop")
        self.theme_panel.add_event_handler("x-pick", self._pick)
        self._draw()

    def _draw(self):
        self.theme_panel.items = [{"key": k, "label": t, "on": k == self.theme, "roles": ["ms-chip", "t"]} for k, t in THEMES]

    def _pick(self, key, **event_args):
        if (self.title_box.text or "") in IDEAS.values():
            self.title_box.text = IDEAS[key]
        self.theme = key
        self._draw()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        d = self.dom_nodes
        if self.on_save({"title": self.title_box.text or "", "theme": self.theme, "about": self.about_box.text or "",
                         "starts": str(d["from"].value or ""), "ends": str(d["to"].value or ""), "first": self.first_drop.selected_value or ""}):
            self.raise_event("x-close-alert", value=True)

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
