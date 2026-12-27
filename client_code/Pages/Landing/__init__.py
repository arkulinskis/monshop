from anvil import *

from ._anvil_designer import LandingTemplate
from anvil.js import window

from ... import lifetime, state

# The app's video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "7hR4RnsYm2M"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "cXZUgCgL_A8"


class Landing(LandingTemplate):
    """#welcome (Persuade): the headline over a 3D example street (Components/Street3D with invented, labelled shops),
    Ask the street, how it works for shoppers, the shopkeeper side, the promises and the Watch section (YouTube)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)

        self.scene.on_focus = self._focused
        self.scene.on_pick = self._picked
        self.pack_row.visible = lifetime.gate_on()
        if self.pack_row.visible:
            state.text(self.dom_nodes["pack_text"], "A stamp card for your regulars and specials that change by themselves: "
                       "$%d once, no subscription." % int(lifetime.status().get("price") or 0))
        self.scene.show_example()
        if state.call("sponsor_is_on", quiet=True) is True:  # never promise what isn't true
            state.text(self.dom_nodes["ads_line"], "One place on the Fresh page can be sponsored, and it always says so.")

    def _focused(self, i):
        s, d = window.msStreet.example.shops[i], self.dom_nodes
        state.text(d["ex_name"], s.name)
        d["ex_oc"].className = "ms-oc " + s.tone
        state.text(d["ex_oc"], s.label)

    def _picked(self, pid):
        shops = window.msStreet.example.shops
        for i in range(len(shops)):
            if shops[i].id == pid:
                self.scene.go(i)

    def prev_click(self, event):
        self.scene.step(-1)

    def next_click(self, event):
        self.scene.step(1)

    def _play(self, event):
        """Swap the video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_VIDEO + '?autoplay=1&rel=0&playsinline=1" '
            'title="MonShop video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')


    def _play_howto(self, event):
        """Swap the how-to video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame_howto"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_HOWTO + '?autoplay=1&rel=0&playsinline=1" '
            'title="MonShop how-to video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')