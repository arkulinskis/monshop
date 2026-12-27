"""Formatting for people: money and units, distances, "3 h ago", media URLs, category lines, directions links."""
import datetime

import anvil.tz

from . import catalog


def esc(s):
    """HTML-escape (only for the few strings the map engine draws: pins, popups, search highlights)."""
    if s is None:
        return ""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def money(price, currency="€", unit=""):
    if price is None:
        return ""
    try:
        p = float(price)
    except (TypeError, ValueError):
        return ""
    amount = str(int(round(p))) if abs(p - round(p)) < 0.005 else "%.2f" % p
    cur = currency or "€"
    s = ("%s %s" % (amount, cur)) if cur in ("kr", "zł", "CHF") else (cur + amount)
    return ("from " + s) if unit == "from" else s


def unit_suffix(unit):
    if not unit or unit == "from":
        return ""
    return unit if unit.startswith("/") else " " + unit


def price_text(item, currency):
    if item.get("price") is None:
        return ""
    return money(item.get("price"), currency, item.get("unit")) + unit_suffix(item.get("unit"))


def fmt_km(d):
    if d is None:
        return ""
    if d < 1:
        return "%d m" % int(round(d * 1000 / 10.0) * 10)
    if d < 10:
        return "%.1f km" % d
    return "%d km" % int(round(d))


def _naive_utc(d):
    try:
        if d.tzinfo is not None:
            return d.astimezone(anvil.tz.tzutc()).replace(tzinfo=None)
    except Exception:
        pass
    return d


def ago(d):
    if d is None:
        return ""
    try:
        secs = (datetime.datetime.utcnow() - _naive_utc(d)).total_seconds()
    except Exception:
        return ""
    if secs < 60:
        return "just now"
    if secs < 3600:
        return "%d min ago" % int(secs // 60)
    if secs < 86400:
        return "%d h ago" % int(secs // 3600)
    days = int(secs // 86400)
    if days == 1:
        return "yesterday"
    if days < 7:
        return "%d days ago" % days
    if days < 60:
        return "%d wk ago" % (days // 7)
    return "%d mo ago" % (days // 30)


def over(until):
    """Has this moment passed? None = never ends."""
    if until is None:
        return False
    try:
        return _naive_utc(until) <= datetime.datetime.utcnow()
    except Exception:
        return False


def special(p):
    """The line on a place's board right now, or "" when it has ended since the page was loaded."""
    return "" if over(p.get("special_until")) else (p.get("special") or "")


def iso(d):
    return _naive_utc(d).strftime("%Y-%m-%dT%H:%M:%SZ")


def ends(node, until, at=""):
    """The element leaves the page by itself at that moment (window.ms.tick in theme/assets/monshop.js)."""
    if until is None:
        node.removeAttribute("data-ends")
    else:
        node.setAttribute("data-ends", iso(until))
        node.setAttribute("data-at", at or "")


def set_special(node, p, lead="✨ "):
    """Writes the special with "until 18:00" (then "42 min left") into an anvil:dom-node; hides it when there is none."""
    from anvil.js import window
    text = special(p)
    node.textContent = lead + text if text else ""
    node.style.display = "" if text else "none"
    ends(node, p.get("special_until") if text else None, p.get("special_at"))
    if text and p.get("special_at"):
        left = window.document.createElement("span")
        left.className = "ms-left"
        left.textContent = "until " + p["special_at"]
        node.appendChild(window.document.createTextNode(" "))
        node.appendChild(left)
        window.ms.tick()


def days_old(d):
    try:
        return int((datetime.datetime.utcnow() - _naive_utc(d)).total_seconds() // 86400)
    except Exception:
        return 0


def photo_age(node, it):
    """How old the photo is, counted from its upload. Green on the first day, amber with "ask first" after two weeks."""
    days = days_old(it.get("created")) if it.get("created") else 0
    photo = it.get("has_photo")
    node.textContent = ("Photo added " if photo else "Posted ") + ago(it.get("created")) + (", ask first" if photo and days > 14 else "")
    for name, on in (("ms2-fresh", photo and days < 1), ("ms2-old", photo and days > 14)):
        if on:
            node.classList.add(name)
        else:
            node.classList.remove(name)


def fmt_day(iso_day):
    """'2027-02-24' -> '24 Feb'."""
    y, m, d = str(iso_day).split("-")
    return "%d %s" % (int(d), MONTHS[int(m) - 1])


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_when(d):
    """'Tue 14:30' style, in the viewer's time zone."""
    if d is None:
        return ""
    try:
        if d.tzinfo is not None:
            d = d.astimezone(anvil.tz.tzlocal())
    except Exception:
        pass
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return "%s %02d:%02d" % (days[d.weekday()], d.hour, d.minute)


def is_fresh(d, days=3):
    if d is None:
        return False
    try:
        return (datetime.datetime.utcnow() - _naive_utc(d)).total_seconds() < days * 86400
    except Exception:
        return False


def media_url(m):
    if m is None:
        return None
    try:
        return m.url
    except Exception:
        return None


def place_pic(place, thumbs=None):
    """(image url or None, colour class, emoji) for a place's square picture: cover, else a post photo, else emoji."""
    u = media_url(place.get("cover"))
    if u:
        return u, "", ""
    for t in thumbs or []:
        u = media_url(t.get("thumb"))
        if u:
            return u, "", ""
    return None, place.get("color") or "g1", place.get("emoji") or "🛍️"


def cat_line(place):
    label = catalog.cat_label(place.get("category")) or catalog.KIND_LABEL.get(place.get("kind"), "")
    return ("%s %s" % (place.get("emoji") or "", label)).strip()


def directions_url(place):
    return "https://www.google.com/maps/dir/?api=1&destination=%s,%s" % (place.get("lat"), place.get("lng"))


SITE = "https://monshop.ca"


def site():
    """https://monshop.ca, or the local test server's own address, so links work there too."""
    from anvil.js import window
    host = str(window.location.hostname or "")
    return str(window.location.origin) if host in ("localhost", "127.0.0.1") else SITE


def share_url(pid, src=None, lang=""):
    """The shop's own web page (server_code/shop_pages.py): https://monshop.ca/s/<id>. src="qr" marks poster scans;
    lang "fr" or "lv" opens the page in that language."""
    q = "&".join(x for x in (("src=" + src) if src else "", ("l=" + lang) if lang and lang != "en" else "") if x)
    return "%s/s/%s%s" % (site(), pid, ("?" + q) if q else "")


def open_pill(node, place):
    """Fill an "Open · closes 18:00" pill (an anvil:dom-node) from place["open_state"]; hidden when we can't say."""
    st = place.get("open_state")
    for t in ("open", "soon", "closed"):
        node.classList.remove(t)
    if not st or not st.get("label"):
        node.style.display = "none"
        return False
    node.style.display = ""
    node.classList.add(st.get("tone") or "closed")
    node.textContent = st["label"]
    return True


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def picture(node, url, color, emoji):
    """Fill a .pic box (an anvil:dom-node): a photo as background, or the emoji on a colour."""
    node.style.backgroundImage = ("url('%s')" % url) if url else ""
    for g in ("g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8"):
        node.classList.remove(g)
    if color:
        node.classList.add(color)
