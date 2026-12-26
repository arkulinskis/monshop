from anvil import *
from anvil.js import window

from ._anvil_designer import InviteTemplate
from ... import state

TEXTS = {
    "en": ("English", "Hello! I'd love to see {shop} on MonShop. You take a photo of something in your shop and people "
                      "nearby see it on the map. It's free for shops, and I'd bookmark you first. Your place is ready to "
                      "claim here: {url}"),
    "fr": ("Français", "Bonjour ! J'aimerais voir {shop} sur MonShop. Vous prenez en photo un article de votre commerce et "
                       "les gens du quartier le voient sur la carte. C'est gratuit pour les commerces. Votre fiche vous "
                       "attend ici : {url}"),
    "lv": ("Latviešu", "Labdien! Es gribētu redzēt {shop} vietnē MonShop. Jūs nofotografējat kaut ko savā veikalā, un "
                       "apkārtnes cilvēki to redz kartē. Veikaliem tas ir bez maksas. Jūsu vieta gaida šeit: {url}"),
}
NOBODY = {"en": "your shop", "fr": "votre commerce", "lv": "jūsu veikalu"}


class Invite(InviteTemplate):
    """A shopper asks a shop to join: a QR code the shopkeeper scans off the shopper's phone (it opens the claim form with
    name, address and hours filled in) and a message to copy, in three languages. name="" = any shop."""

    def __init__(self, url="", name="", **properties):
        super().__init__(**properties)
        self.url, self.shop = url, name
        self.lang = first_language()
        self.heading.text = "Invite %s" % name if name else "Invite a shop"
        state.text(self.dom_nodes["how"], "In the shop? Let them scan this. It opens the form with their name and address "
                   "filled in." if name else "In the shop? Let them scan this. It opens the shop form on their phone.")
        self.lang_panel.add_event_handler("x-pick", self._pick)
        self._draw()

    def _link(self):
        return self.url + ("" if self.lang == "en" else "/" + self.lang)  # the page they land on speaks it too

    def _message(self):
        return TEXTS[self.lang][1].format(shop=self.shop or NOBODY[self.lang], url=self._link())

    def _draw(self):
        self.lang_panel.items = [{"key": k, "label": v[0], "on": k == self.lang, "roles": ["ms-chip", "t"]}
                                 for k, v in TEXTS.items()]
        state.text(self.dom_nodes["text"], self._message())
        try:
            window.ms.loadScript("_/theme/ms-qr.js")
            self.dom_nodes["qr"].innerHTML = window.ms.qrSvg(self._link())
        except Exception as e:
            print("Invite QR: %r" % (e,))
            state.text(self.dom_nodes["qr"], "The QR code couldn't load. The message below has the link.")
        state.set_node_attr(self.dom_nodes["text"], "lang", self.lang)

    def _pick(self, key, **event_args):
        self.lang = key
        self._draw()

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if state.copy_text(self._message()):
            self.copy_button.text = "✓ Copied"
        else:
            state.toast("Your browser didn't allow copying. Select the text instead.", "error")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)


def first_language():
    code = str(window.navigator.language or "en")[:2].lower()
    return code if code in TEXTS else "en"
