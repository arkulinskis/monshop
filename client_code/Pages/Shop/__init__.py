from anvil import *
import anvil.server
from anvil.js import window

from ._anvil_designer import ShopTemplate
from ... import catalog, fmt, state


DAYS = ("mo", "tu", "we", "th", "fr", "sa", "su")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _t(hhmm):
    """'07:30' -> '7:30' (the week table reads like people write hours)."""
    h, m = str(hhmm).split(":")
    return "%d:%s" % (int(h), m)


def _day_text(ranges):
    if not ranges:
        return "Closed"
    if len(ranges) == 1 and ranges[0][0] == "00:00" and ranges[0][1] in ("24:00", "00:00"):
        return "Open 24 hours"
    return ", ".join("%s–%s" % (_t(a), _t(b)) for a, b in ranges)


class Shop(ShopTemplate):
    """#shop/<id>: one shop or restaurant as a shopper sees it: the hero, today's special, the shelf (top 20), the 5%
    bookmark (and the live pass once bookmarked), contact details and a small map. Owners see a "Manage" bar."""

    def __init__(self, place_id=None, ask=False, **properties):
        super().__init__(**properties)
        self.place_id, self._to_ask = place_id, ask
        self._timer = state.loose(None)
        state.set_control_attr(self.ask_words, "maxlength", "140")
        state.set_control_attr(self.ask_words, "aria-label", "What are you looking for?")
        self._shown = False
        self.data, self.p, self.items = {}, {}, []
        self.body.visible = False
        self.closed_box.visible = False
        self.shelf_panel.add_event_handler("x-open", self._open_item)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        try:
            res = anvil.server.call("get_place", self.place_id, state.tz())
        except Exception as e:
            self.loading_box.visible = False
            self.closed_box.visible = True
            msg = state.clean_msg(e)
            if msg:
                self.closed_text.text = msg
            return
        self.data, self.p, self.items = res, res["place"], res["items"]
        window.document.title = "%s · MonShop" % self.p["name"]
        self.loading_box.visible = False
        self.body.visible = True
        self.render()
        if self._to_ask and self.ask_box.visible:
            self.ask_words.focus()

    def render(self):
        p, items, d = self.p, self.items, self.dom_nodes
        self.owner_bar.visible = bool(self.data.get("is_owner"))
        state.set_attr(self.manage_link, "href", "#sell/%s" % p["id"])
        # hero: the cover, else the first post photo, else the place's emoji on its colour
        cover = fmt.media_url(p.get("cover"))
        if not cover:
            for it in items:
                cover = fmt.media_url(it.get("photo"))
                if cover:
                    break
        self.hero.classes["no-photo"] = not cover
        bg = d["hero_bg"]
        if cover:
            bg.style.backgroundImage = "url('%s')" % cover
        else:
            bg.classList.add("emo")
            bg.classList.add(p.get("color") or "g1")
            state.text(bg, p.get("emoji"))
        state.cls(d["hero_shade"], "light", not cover)
        restaurant = p["kind"] == "restaurant"
        state.text(d["kind_pill"], catalog.KIND_LABEL.get(p["kind"], ""))
        state.cls(d["kind_pill"], "teal" if restaurant else "tomato")
        status = p.get("status")
        state.show(d["status_pill"], status != "approved")
        state.text(d["status_pill"], "⏳ Waiting for approval" if status == "pending" else "Not public")
        state.text(d["name"], p["name"])
        state.text(d["tag"], fmt.cat_line(p) + ((" · " + p["tagline"]) if p.get("tagline") else ""))
        # today's special
        self.special_box.visible = bool(fmt.special(p))
        state.text(d["special_label"], "Today at %s" % p["name"])
        fmt.set_special(d["special_text"], p, "")
        self.demo_note.visible = bool(p.get("is_demo"))
        self.ask_box.visible = bool(p.get("asks")) and not self.data.get("is_owner")
        self._render_ask()
        self.street_panel.items = self.data.get("streets") or []
        breaks = " · ".join(c["text"] for c in p.get("closures") or [])
        state.show(d["breaks_row"], bool(breaks))
        state.text(d["breaks"], breaks)
        # the shelf
        state.text(d["shelf_count"], "%d of their top 20" % len(items))
        self.shelf_panel.items = [{"it": it, "currency": p.get("currency")} for it in items]
        self.shelf_empty.visible = not items
        # contact
        state.text(d["address"], p.get("address") or "Address coming soon")
        d["directions"].setAttribute("href", fmt.directions_url(p))
        self._render_hours()
        state.show(d["phone_row"], bool(p.get("phone")))
        state.text(d["phone"], p.get("phone") or "")
        d["phone"].setAttribute("href", "tel:" + (p.get("phone") or ""))
        web = p.get("website") or ""
        state.show(d["web_row"], bool(web))
        state.text(d["web"], web.replace("https://", "").replace("http://", "").rstrip("/"))
        href = web if web.startswith("http") else ("https://" + web)
        d["web"].setAttribute("href", href if web else "#")
        state.show(d["about"], bool(p.get("about")))
        state.text(d["about"], p.get("about") or "")
        self._render_five()
        self.map_box.visible = p.get("lat") is not None
        if p.get("lat") is not None:
            mv = self.map_view.setup(center=(p["lat"], p["lng"]), zoom=16, scroll_zoom=False)
            mv.add_place(p)

    def _render_hours(self):
        """Open now: the pill in the hero, and the week's hours as a table with today in bold (or the text as typed)."""
        p, d = self.p, self.dom_nodes
        fmt.open_pill(d["oc"], p)
        week = p.get("hours_week")
        st = p.get("open_state") or {}
        state.show(d["hours_row"], bool(week or p.get("hours")))
        state.show(d["week"], bool(week))
        state.show(d["hours"], not week)
        state.text(d["hours"], p.get("hours") or "")
        body = d["week_body"]
        body.innerHTML = ""
        if not week:
            return
        today = st.get("today") or ""
        for key, name in zip(DAYS, DAY_NAMES):
            tr = window.document.createElement("tr")
            if key == today:
                tr.className = "today"
            for txt in (name, _day_text(week.get(key) or [])):
                td = window.document.createElement("td")
                td.textContent = txt
                tr.appendChild(td)
            body.appendChild(tr)
        if st.get("override") == "closed":
            note = window.document.createElement("tr")
            note.className = "note"
            td = window.document.createElement("td")
            td.setAttribute("colspan", "2")
            td.textContent = "Closed today, back to normal tomorrow."
            note.appendChild(td)
            body.appendChild(note)

    def _render_five(self):
        n = self.p.get("bookmarks") or 0
        saved = bool(self.data.get("saved"))
        members = fmt.plural(n, "member") if n else "Be the first member"
        self.five_title.text = "You're a member here" if saved else "Bookmark for 5% off"
        self.five_text.text = ("Show your live pass at the counter for 5% off." if saved
                               else "Bookmark %s and get 5%% off every visit. %s." % (self.p["name"], members))
        r = self.data.get("reward")
        if r:
            self.five_text.text += " After %d visits: %s." % (r["every"], r["text"])
        self.follow_box.visible = saved
        self.follow_box.checked = bool(self.data.get("follow"))
        self.pass_button.visible = saved
        self.unsave_button.visible = saved
        self.save_button.visible = not saved

    # ------------------------------------------------------------ one question to this shop, answered with one tap
    def _render_ask(self):
        a, d = self.data.get("ask"), self.dom_nodes
        self.ans_box.visible = bool(a)
        self.ask_street.visible = bool(a) and (a["status"] == "no" or a["old"])
        waiting = bool(a) and a["status"] == "waiting" and not a["old"]
        if waiting and self._timer is None:
            self._timer = window.setInterval(self._check_answer, 8000)
        elif not waiting:
            self.leave()
        if not a:
            return
        state.set_attr(self.ask_street, "href", "#ask/" + str(window.encodeURIComponent(a["text"])))
        state.text(d["ask_street_t"], "Ask the whole street instead" if a["status"] == "no" else "No answer yet? Ask the whole street instead.")
        hold = a["status"] == "hold"
        said = {"waiting": "No answer" if a["old"] else "Waiting…", "yes": "Yes, they have it", "no": "Not today",
                "hold": "Put aside until %s" % a["until"] if a["held"] else "Was put aside until %s" % a["until"]}[a["status"]]
        self.ans_box.classes["hold"] = hold
        state.text(d["ans_said"], said)
        state.text(d["ans_q"], a["text"])
        state.text(d["ans_note"], "“%s”" % a["note"] if a["note"] else "Their answer appears here, and we email you a yes." if waiting else "")

    def _check_answer(self):
        if window.document.hidden or not state.logged_in():
            return
        res = state.call("ask_answer", self.place_id, quiet=True)
        if res is not state.FAIL:
            self.data["ask"] = res
            self._render_ask()

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    @handle("ask_words", "pressed_enter")
    def ask_words_pressed_enter(self, **event_args):
        self.ask_button_click()

    @handle("ask_button", "click")
    def ask_button_click(self, **event_args):
        text = (self.ask_words.text or "").strip()
        if len(text) < 3:
            state.toast("Write what you're looking for, for example: a 28 inch inner tube.", "error")
            self.ask_words.focus()
            return
        if not state.logged_in() and not state.ask_login("signup", reason="Make a free account so %s can answer you." % self.p["name"]):
            return
        done = state.busy(self.ask_button, "Asking…")
        res = state.call("ask_shops", text, None, None, None, self.place_id)
        done()
        if res is not state.FAIL:
            self.ask_words.text = ""
            self._check_answer()

    # ------------------------------------------------------------ actions
    @handle("follow_box", "change")
    def follow_box_change(self, **event_args):
        res = state.call("set_follow", self.place_id, bool(self.follow_box.checked))
        if res is state.FAIL:
            self.follow_box.checked = not self.follow_box.checked
            return
        self.data["follow"] = res["follow"]
        state.toast("🔔 Their news waits on your Saved page." if res["follow"] else "No more notes from %s." % self.p["name"], "ok")

    def _toggle_save(self):
        if self.data.get("saved") and self.data.get("card") and not state.ask(
                "Remove the bookmark? The visits and rewards on your card here go too.", yes="Remove"):
            return
        if not state.logged_in():
            if not state.ask_login("signup", reason="Create a free account to bookmark %s and get 5%% off there." % self.p["name"]):
                return
        res = state.call("toggle_bookmark", self.place_id)
        if res is state.FAIL:
            return
        self.data["saved"], self.data["follow"] = res["saved"], False
        self.p["bookmarks"] = res["bookmarks"]
        self._render_five()
        if res["saved"]:
            state.confetti(["🔖", "🧡", "✨", self.p.get("emoji") or "🛍️"])
            state.toast("Bookmarked! You get 5%% off at %s from now on." % self.p["name"], "ok")
        state.refresh_me()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self._toggle_save()

    @handle("unsave_button", "click")
    def unsave_button_click(self, **event_args):
        self._toggle_save()

    @handle("pass_button", "click")
    def pass_button_click(self, **event_args):
        from ...Dialogs.Pass import show_pass
        show_pass(self.place_id)

    def _open_item(self, it=None, **event_args):
        from ...Dialogs.ItemView import open_item
        if it:
            state.call("tap_item", it["id"], quiet=True)
        open_item(it, self.p)

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        link = fmt.share_url(self.place_id)
        nav = window.navigator
        try:
            if nav.share:
                nav.share({"title": self.p["name"], "text": "%s on MonShop" % self.p["name"], "url": link})
                return
        except Exception:
            pass
        if state.copy_text(link):
            state.toast("Link copied 🔗")
