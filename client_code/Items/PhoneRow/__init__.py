from anvil import *

from ._anvil_designer import PhoneRowTemplate
from ... import catalog, fmt, state


class PhoneRow(PhoneRowTemplate):
    """An independent shop from OpenStreetMap that isn't on MonShop, with a number to ring. item = a ghost dict."""

    def __init__(self, **properties):
        super().__init__(**properties)
        g, d = self.item, self.dom_nodes
        state.text(d["emoji"], catalog.cat_emoji(g.get("cat"), g.get("kind")))
        state.text(d["name"], g["name"])
        state.text(d["meta"], " · ".join(x for x in (catalog.cat_label(g.get("cat")), fmt.fmt_km(g.get("dist")), g.get("open_label")) if x))
        d["call"].textContent = "📞 " + g["phone"]
        d["call"].setAttribute("href", "tel:" + "".join(c for c in g["phone"] if c.isdigit() or c == "+"))
