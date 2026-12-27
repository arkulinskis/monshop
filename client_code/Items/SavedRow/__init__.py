from anvil import *

from ._anvil_designer import SavedRowTemplate
from ... import fmt, state


class SavedRow(SavedRowTemplate):
    """A bookmarked place: link to its page, its live pass, Follow (a note when they post)
    and ✕ (raises x-remove(pid) for the page to confirm)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p, d = self.item, self.dom_nodes
        state.set_attr(self.card, "href", "#shop/%s" % p["id"])
        url, color, emo = fmt.place_pic(p)
        fmt.picture(d["pic"], url, color, emo)
        state.text(d["pic_emo"], emo)
        state.text(d["name"], p["name"])
        passes = p.get("passes") or 0
        state.text(d["meta"], "%s · %d on the shelf%s" % (fmt.cat_line(p), p.get("n_items") or 0,
                                                          (" · opened your pass %d×" % passes) if passes else ""))
        card = p.get("card") or {}
        line = ("🎁 Yours now: " + ", ".join(card["due"])) if card.get("due") else (
            "🎁 %d of %d visits to: %s" % (card["stamps"], card["every"], card["text"]) if card.get("every") else "")
        state.text(d["card"], line)
        state.show(d["card"], bool(line))
        fmt.set_special(d["special"], p)
        self._draw_follow()
        state.set_control_attr(self.remove_button, "aria-label", "Remove the bookmark for %s" % p["name"])

    def _draw_follow(self):
        on = bool(self.item.get("follow"))
        self.follow_button.text = "🔔 Following" if on else "🔔 Follow"
        self.follow_button.role = ["ms-btn", "ghost", "ms2-on"] if on else ["ms-btn", "ghost"]
        state.set_control_attr(self.follow_button, "aria-pressed", "true" if on else "false")
        state.set_control_attr(self.follow_button, "aria-label", "Follow %s: a note when they post something new" % self.item["name"])

    @handle("follow_button", "click")
    def follow_button_click(self, **event_args):
        res = state.call("set_follow", self.item["id"], not self.item.get("follow"))
        if res is not state.FAIL:
            self.item["follow"] = res["follow"]
            self._draw_follow()
            self.parent.raise_event("x-follow", on=res["follow"], name=self.item["name"])

    @handle("pass_button", "click")
    def pass_button_click(self, **event_args):
        from ...Dialogs.Pass import show_pass
        show_pass(self.item["id"])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", pid=self.item["id"])
