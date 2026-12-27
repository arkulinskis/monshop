from anvil import *
from anvil.js import window

from ._anvil_designer import PostLinkTemplate
from ... import fmt, state


class PostLink(PostLinkTemplate):
    """The private posting link for the phone's home screen (server_code/quick_post.py). The full link is shown once, right
    after it was made; `place` holds the fresh dashboard dict afterwards."""

    def __init__(self, place=None, **properties):
        super().__init__(**properties)
        self.place, self.url = place or {}, ""
        self._draw()

    def _draw(self):
        d, link = self.dom_nodes, self.place.get("post_link")
        self.new_box.visible = bool(self.url)
        self.end_button.visible = bool(link)
        self.make_button.text = "Make a new link" if link else "Make my link"
        self.make_button.role = ["ms-btn", "ghost"] if self.url else ["ms-btn", "teal"]
        if self.url:
            state.text(d["status"], "")
            state.text(d["url"], self.url)
        elif link:
            state.text(d["status"], "You have a link since %s, %s. We can't show it again. A new one ends the old one." % (
                fmt.fmt_when(link["since"]), ("last used " + fmt.ago(link["used"])) if link.get("used") else "not used yet"))
        else:
            state.text(d["status"], "")

    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        if self.place.get("post_link") and self.make_button.text != "Sure? The old link ends":
            self.make_button.text = "Sure? The old link ends"
            return
        res = state.call("make_post_link", self.place["id"])
        if res is state.FAIL:
            return
        self.url, self.place = res["url"], res["place"]
        self._draw()
        try:
            window.ms.loadScript("_/theme/ms-qr.js")
            self.dom_nodes["qr"].innerHTML = window.ms.qrSvg(self.url)
        except Exception as e:
            print("Post link QR: %r" % (e,))
            state.text(self.dom_nodes["qr"], "The QR code couldn't load. Copy the link instead.")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if state.copy_text(self.url):
            self.copy_button.text = "✓ Copied"
        else:
            state.toast("Your browser didn't allow copying. Select the link instead.", "error")

    @handle("end_button", "click")
    def end_button_click(self, **event_args):
        res = state.call("end_post_link", self.place["id"])
        if res is not state.FAIL:
            self.place, self.url = res, ""
            self._draw()
            state.toast("The link is over. Nobody can post with it any more.", "ok")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
