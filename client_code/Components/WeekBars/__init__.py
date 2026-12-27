from anvil import *
from anvil.js import window

from ._anvil_designer import WeekBarsTemplate
from ... import fmt, state


class WeekBars(WeekBarsTemplate):
    """One number per week as bars, with the same numbers in a table. show(weeks, key, what): weeks = rows of
    api_streets (oldest first), key "counted" or "pages". A week whose total is withheld is a gap that says so."""

    def __init__(self, **properties):
        super().__init__(**properties)

    def show(self, weeks, key, what):
        d, doc = self.dom_nodes, window.document
        vals = [w.get(key) for w in weeks]
        top = max([v for v in vals if v] or [1])
        box, body = d["bars"], d["rows"]
        box.innerHTML = body.innerHTML = ""
        best = max(range(len(vals)), key=lambda i: vals[i] or 0) if vals else 0
        for i, (w, v) in enumerate(zip(weeks, vals)):
            day = fmt.fmt_day(w["week"])
            col = doc.createElement("div")
            col.className = "ms2-bar"
            col.setAttribute("tabindex", "0")
            tip = "Week of %s: %s" % (day, "too few shops to show" if v is None else "%d %s" % (v, what))
            col.setAttribute("data-tip", tip)
            col.setAttribute("aria-label", tip)
            col.setAttribute("role", "img")
            if v is not None and i in (best, len(vals) - 1):
                n = doc.createElement("b")
                n.textContent = str(v)
                col.appendChild(n)
            bar = doc.createElement("i")
            bar.className = "none" if v is None else ""
            bar.setAttribute("style", "height:%.1f%%" % (max(1.5, 82.0 * v / top) if v is not None else 1.5))
            col.appendChild(bar)
            lab = doc.createElement("span")
            lab.textContent = day if (len(weeks) - 1 - i) % max(1, -(-len(weeks) // 5)) == 0 else ""
            col.appendChild(lab)
            box.appendChild(col)
            tr = doc.createElement("tr")
            for txt in (day, "not shown" if v is None else str(v)):
                td = doc.createElement("td")
                td.textContent = txt
                tr.appendChild(td)
            body.appendChild(tr)
        state.text(d["what"], what[:1].upper() + what[1:])
