from anvil import *
from anvil.js import window

from ._anvil_designer import SellTemplate
from ... import catalog, fmt, photos, router, state
from ...Components.Street3D import shop_json
from ...pitch_words import WORDS

SPECIAL_FOR = [("today", "Until we close"), ("3d", "3 days"), ("week", "A week"), ("none", "Until I clear it")]
FLIP_TOAST = {"pinned": ("📌 Pinned to the top", "Unpinned"), "special": ("✨ Marked as special", "No longer special"),
              "sold_out": ("🚫 Marked sold out", "Back in stock")}


class Sell(SellTemplate):
    """#sell[/<id>]: visitors get the pitch (sign up as a shopkeeper); shopkeepers get their dashboard: one giant
    Snap & post button (photo shrunk on the phone, then Dialogs/Composer), the top-20 shelf (Items/ShelfItem: edit,
    pin, special, sold out, delete), today's special, today's member word, numbers and the Council."""

    def __init__(self, place_id=None, claim=None, lang="", **properties):
        super().__init__(**properties)
        self.place_id = place_id
        self.claim = claim or state.stored("claim")
        self.data = state.loose(None)  # get_dashboard's reply
        self.place = state.loose({})
        self.items = state.loose([])
        self.special_for = "today"
        self._shown = False
        for part in (self.pitch, self.loading_box, self.locked_box, self.dash):
            part.visible = False
        self.switch_panel.add_event_handler("x-pick", lambda key, **e: router.go("sell/%s" % key))
        self.until_panel.add_event_handler("x-pick", self._pick_until)
        self.shelf_panel.add_event_handler("x-edit", self._edit_item)
        self.shelf_panel.add_event_handler("x-flip", self._flip)
        self.shelf_panel.add_event_handler("x-delete", self._delete_item)
        self.inbox_panel.add_event_handler("x-answer", self._answer)
        self.street_panel.add_event_handler("x-street", self._street_changed)
        self.dom_nodes["cam_input"].addEventListener("change", self._picked)
        self.dom_nodes["gal_input"].addEventListener("change", self._picked)
        state.set_control_attr(self.special_box, "maxlength", "140")
        state.set_control_attr(self.special_box, "aria-label", "Today's special")
        state.set_control_attr(self.try_box, "maxlength", "80")
        self._try_timer = state.loose(None)
        self.until_row.visible = False
        self.claim_note.visible = bool(self.claim)
        self._speak(lang)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._shown:
            return
        self._shown = True
        if not state.logged_in():
            self.pitch.visible = True
            self.try_box.text = state.stored("shop_name") or ""
            if self.claim:  # they scanned a neighbour's invite: their own name is already on the sign
                g = state.claim() or state.call("get_osm_place", self.claim, quiet=True)
                if g and g is not state.FAIL:
                    self.try_box.text = g.get("name") or ""
            self._try_sign()
        else:
            self.load()

    # ------------------------------------------------------------ signed out: the pitch
    def _speak(self, lang):
        """The pitch in the language of the invite they scanned (client_code/pitch_words.py)."""
        words, d = WORDS.get(lang), self.dom_nodes
        state.show(d["lang_note"], bool(words))
        if not words:
            return
        for box in (d["pitch_words"], d["pitch_steps"], d["lang_note"]):
            state.set_node_attr(box, "lang", lang)
        for box in (d["pitch_words"], d["pitch_steps"]):
            for el in getattr(box, "querySelectorAll")("[data-t]"):
                state.text(el, words[str(el.getAttribute("data-t"))])
        self.claim_note.text, self.join_button.text, self.login_button.text = words["claim"], words["join"], words["login"]
        state.text(d["lang_note"], words["note"])

    def _try_sign(self):
        """Their name on a 3D shopfront while they type. The opening form starts with it too (Pages/Onboard)."""
        self._try_timer = None
        name = (self.try_box.text or "").strip()[:80]
        state.stored("shop_name", name)
        self.try_scene.show_one({"id": "try", "name": name or "Your shop", "emoji": "🏪", "color": "g2", "tone": "open",
                                 "label": "", "special": "Your special goes here",
                                 "items": [{"url": "", "emoji": e, "color": c, "sold": False}
                                           for e, c in (("🥐", "g3"), ("🏺", "g6"), ("📚", "g5"))]})

    @handle("try_box", "change")
    def try_box_change(self, **event_args):
        if self._try_timer is not None:
            window.clearTimeout(self._try_timer)
        self._try_timer = window.setTimeout(self._try_sign, 350)

    @handle("try_box", "pressed_enter")
    def try_box_pressed_enter(self, **event_args):
        self.join_button_click()

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        if state.ask_login("signup", keeper=True):
            self._after_sign_in("sell/new")

    @handle("login_button", "click")
    def login_button_click(self, **event_args):
        if state.ask_login("login", keeper=True):
            self._after_sign_in(None)

    def _after_sign_in(self, route):
        claim = state.stored("claim")
        if claim:
            router.go("sell/new/osm/" + claim)  # the place they tapped "I run this place" on, before signing in
        elif route:
            router.go(route)
        else:
            router.show()

    # ------------------------------------------------------------ dashboard
    def load(self):
        self.loading_box.visible = True
        res = state.call("get_dashboard", self.place_id, state.tz(), quiet=True)
        self.loading_box.visible = False
        if res is None:
            router.go("sell/new")
            return
        if res is state.FAIL:
            self.locked_box.visible = True
            return
        self.data, self.place, self.items = res, res["place"], res["items"]
        self.place_id = self.place["id"]
        self.dash.visible = True
        self.render()

    def render(self):
        d, p, n = self.data, self.place, self.dom_nodes
        st = d["stats"]
        places = d["places"]
        self.switch_panel.visible = len(places) > 1
        self.switch_panel.items = [{"key": x["id"], "label": "%s %s" % (x["emoji"], x["name"]), "on": x["id"] == p["id"],
                                    "roles": ["ms-chip", "t"]} for x in places] if len(places) > 1 else []
        state.text(n["title"], "%s %s" % (p["emoji"], p["name"]))
        what = "restaurant" if p["kind"] == "restaurant" else "shop"
        state.text(n["subtitle"], "Your %s on MonShop · %s · %s" % (what, catalog.cat_label(p.get("category")),
                                                                   p.get("address") or "No address yet"))
        state.set_attr(self.shopper_link, "href", "#shop/%s" % p["id"])
        state.set_attr(self.details_link, "href", "#sell/%s/settings" % p["id"])
        self._render_status()
        self.snap.classes["pulse"] = not self.items
        state.text(n["word"], "%s %s" % (d["word"]["emoji"], d["word"]["word"]))
        state.text(n["st_members"], st["members"])
        state.text(n["st_counted"], st.get("counted_week") or 0)
        state.text(n["st_members_l"], "Members" + ((" (+%d this week)" % st["members_week"]) if st["members_week"] else ""))
        state.text(n["st_week"], st["visits_week"])
        state.text(n["st_views"], st["views"])
        state.text(n["st_passes"], st["passes"])
        state.text(n["st_follow"], d.get("followers") or 0)
        self._render_street()
        self._render_sponsor()
        state.text(n["council_text"], "%s shopkeeper ideas are being built right now, %s already shipped. Suggest the next "
                                      "one, or vote." % (d["council"]["building"], d["council"]["shipped"]))
        for link, page in ((self.counter_link, "counter"), (self.plan_link, "plan")):
            state.set_attr(link, "href", "#sell/%s/%s" % (p["id"], page))
        self._render_special()
        self._render_today()
        self._render_spread()
        self._render_shelf()
        self._render_asks(d["asks"])
        self._render_front()
        if state.just_opened():
            state.confetti(["🏪", "🎉", "📸", "✨"])

    def _render_status(self):
        s, n = self.place.get("status"), self.dom_nodes
        self.status_box.visible = s != "approved"
        if s == "approved":
            return
        self.status_box.classes["pending"] = s == "pending"
        self.status_box.classes["rejected"] = s != "pending"
        state.text(n["status_icon"], "⏳" if s == "pending" else "⚠️")
        if s == "pending":
            state.text(n["status_title"], "Waiting for a quick check")
            state.text(n["status_text"], "A MonShop admin approves new places, usually within a day. Start posting now: "
                                         "everything goes live the moment you're approved.")
            self.status_link.visible = self.review_button.visible = False
        else:
            state.text(n["status_title"], "Not approved yet" if s == "rejected" else "Your page is paused")
            state.text(n["status_text"], self.place.get("reject_reason") or "")
            self.status_link.visible = True
            self.review_button.visible = s == "rejected"
            state.set_attr(self.status_link, "href", "#sell/%s/settings" % self.place_id)

    @handle("review_button", "click")
    def review_button_click(self, **event_args):
        res = state.call("ask_review", self.place_id)
        if res is not state.FAIL:
            self.place = res
            self._render_status()
            state.toast("Thanks. We'll look again, usually within a day.", "ok")

    def _render_front(self):
        """The shop in 3D, drawn from what is saved right now."""
        self.front.show_one(shop_json(self.place, self.items))

    # ------------------------------------------------------------ neighbours are asking
    def _render_asks(self, box):
        n = self.dom_nodes
        on = not self.place.get("asks_off")
        closes = (self.place.get("open_state") or {}).get("closes") or ""
        closes = closes.zfill(5) if ":" in closes else "18:00"
        self.asks_on.checked = on
        self.inbox_panel.items = [dict(a, closes=closes) for a in box["waiting"]] if on else []
        self.held_box.visible = bool(box["held"])
        self.held_panel.items = box["held"]
        state.show(n["inbox_empty"], not on or not box["waiting"])
        state.text(n["inbox_empty"], ("Nobody is waiting for an answer. When someone nearby looks for something, their question "
                                      "lands here and in your email.") if on else "Questions are off. Nobody can ask your shop.")

    @handle("asks_on", "change")
    def asks_on_change(self, **event_args):
        off = not self.asks_on.checked
        res = state.call("set_asks_off", self.place_id, off)
        if res is not state.FAIL:
            self.place["asks_off"] = off
            state.toast("Questions are off." if off else "You're taking questions again.", "ok")
        self._render_asks(self.data["asks"])

    def _answer(self, rid, answer, note, until, text, **event_args):
        res = state.call("answer_ask", rid, answer, note, until)
        if res is state.FAIL:
            self.load()  # taken back or already found: show what's really waiting
            return
        self.data["asks"] = res
        self._render_asks(res)
        state.refresh_me()
        if answer == "no":
            state.toast("Thanks for looking.")
            return
        state.toast("🤝 Told them you're keeping it." if answer == "hold" else "✓ Told them you have it.", "ok")
        if not any((it.get("title") or "").lower() == text.lower() for it in self.items) and state.ask(
                "Others may be looking for this too. Put “%s” on your shelf?" % text, yes="Put it on the shelf", no="No thanks"):
            new = state.call("add_item", self.place_id, None, None, {"title": text[:1].upper() + text[1:]})
            if new is not state.FAIL:
                state.toast("On your shelf. Tap it to add a price or a note.", "ok")
                self.load()

    # ------------------------------------------------------------ today's special
    def _render_special(self):
        p, n = self.place, self.dom_nodes
        self.special_now.visible = bool(p.get("special"))
        state.text(n["special_text"], p.get("special") or "")
        planned = p.get("special_src") == "week"
        until = "until you clear it"
        if p.get("special_until"):
            until = "until " + (p.get("special_at") or fmt.fmt_when(p["special_until"]))
        state.text(n["special_until"], ("From your week of specials, %s. Type something else to show that instead." % until) if planned
                   else "Live on your page and map pin %s." % until)
        fmt.ends(n["special_text"], p.get("special_until") if p.get("special") else None, p.get("special_at"))
        self.clear_button.visible = not planned
        self.special_box.text = "" if planned else (p.get("special") or "")
        self._draw_until()

    def _draw_until(self):
        self.until_panel.items = [{"key": k, "label": t, "on": k == self.special_for, "roles": ["ms-chip", "s"]}
                                  for k, t in SPECIAL_FOR]

    def _pick_until(self, key, **event_args):
        self.special_for = key
        self._draw_until()

    def _special_hours(self):
        return {"3d": 72, "week": 168}.get(self.special_for)

    @handle("special_box", "pressed_enter")
    def special_box_pressed_enter(self, **event_args):
        self.special_button_click()

    @handle("special_button", "click")
    def special_button_click(self, **event_args):
        text = (self.special_box.text or "").strip()
        if not text:
            return self.clear_button_click()
        res = state.call("set_special", self.place_id, text, self._special_hours(), self.special_for == "today", state.tz())
        if res is not state.FAIL:
            self.place = res
            self._render_special()
            self._render_front()
            state.toast("✨ Special is live%s." % ((" until " + res["special_at"]) if res.get("special_at") else ""), "ok")

    @handle("clear_button", "click")
    def clear_button_click(self, **event_args):
        res = state.call("set_special", self.place_id, "", None)
        if res is not state.FAIL:
            self.place = res
            self._render_special()
            self._render_front()
            state.toast("Special cleared.")

    # ------------------------------------------------------------ today (Open now)
    def _render_today(self):
        p, n = self.place, self.dom_nodes
        has_hours = bool(p.get("hours_week"))
        fmt.open_pill(n["today_oc"], p)
        st = p.get("open_state") or {}
        mode = (p.get("hours_today") or {}).get("mode") if st.get("override") else ""
        if not has_hours:
            state.text(n["today_text"], "Add your weekly hours and shoppers see Open or Closed on your pin and page."
                       + ((" Right now they see your hours as typed: “%s”." % p["hours"]) if p.get("hours") else ""))
        elif mode == "closed":
            state.text(n["today_text"], "You're marked closed for today.")
        elif mode == "planned":
            state.text(n["today_text"], "You're on a break: %s." % ((p.get("closures") or [{}])[0].get("text") or "closed"))
        elif mode == "until":
            state.text(n["today_text"], "Today you close at %s." % (p.get("hours_today") or {}).get("close", ""))
        else:
            state.text(n["today_text"], p.get("hours_line") or "")
        self.today_acts.visible = has_hours
        self.normal_button.visible = mode in ("closed", "until")
        self.closed_today_button.visible = mode != "closed"
        state.show(n["today_hint"], has_hours)
        state.text(n["hours_link_text"], "🗓️ Change your weekly hours" if has_hours else "🗓️ Set your weekly opening hours")
        state.set_attr(self.hours_link, "href", "#sell/%s/settings" % p["id"])
        self.until_row.visible = False

    def _set_today(self, mode, until=None):
        res = state.call("set_today", self.place_id, mode, until, state.tz())
        if res is state.FAIL:
            return
        self.place = res
        self._render_today()
        self._render_front()
        state.toast({"closed": "🚪 Marked closed for today. Back to normal tomorrow.",
                     "until": "⏰ Saved. Shoppers see your new closing time.",
                     "normal": "↩️ Back to your usual hours."}.get(mode, "Saved."), "ok")

    @handle("closed_today_button", "click")
    def closed_today_button_click(self, **event_args):
        self._set_today("closed")

    @handle("until_button", "click")
    def until_button_click(self, **event_args):
        self.until_row.visible = not self.until_row.visible
        if self.until_row.visible:
            inp = self.dom_nodes["until_input"]
            if not inp.value:
                inp.value = (self.place.get("open_state") or {}).get("closes") or "17:00"
                if ":" not in inp.value:
                    inp.value = "17:00"
            getattr(inp, "focus")()

    @handle("until_save_button", "click")
    def until_save_button_click(self, **event_args):
        t = str(self.dom_nodes["until_input"].value or "")
        if not t:
            state.toast("Pick the time you close today.", "error")
            return
        self._set_today("until", t)

    @handle("normal_button", "click")
    def normal_button_click(self, **event_args):
        self._set_today("normal")

    # ------------------------------------------------------------ spreading the word (shop page + poster)
    def _render_spread(self):
        n, st = self.dom_nodes, self.data["stats"]
        url = fmt.share_url(self.place_id)
        link = n["page_link"]
        link.textContent = url.replace("https://", "").replace("http://", "")
        link.setAttribute("href", url)
        state.set_attr(self.poster_link, "href", "#sell/%s/poster" % self.place_id)
        live = self.place.get("status") == "approved"
        state.text(n["spread_stats"], ("📷 %s · 🔗 %s this week" % (fmt.plural(st.get("scans_week") or 0, "poster scan"),
                                                                    fmt.plural(st.get("page_week") or 0, "page visit")))
                   if live else "Your page goes live as soon as your shop is approved.")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        url = fmt.share_url(self.place_id)
        if state.copy_text(url):
            state.toast("Link copied 🔗 Paste it into your Instagram bio, Google profile or newsletter.")
        else:
            state.prompt("Copy your shop's link:", initial=url, yes="Done")

    # ------------------------------------------------------------ the shelf
    def _render_shelf(self):
        d, n = self.data, self.dom_nodes
        mx = d["max_items"]
        state.text(n["top_title"], "Your top %d" % mx)
        state.text(n["top_count"], "%d / %d on your shelf" % (len(self.items), mx))
        ages = [fmt.days_old(it.get("created")) for it in self.items if it.get("has_photo") and not it.get("ended")]
        old = min(ages) if ages else 0
        state.text(n["old_note"], ("Your newest photo is %d days old, and shoppers see that. One new photo puts you first again." % old)
                   if old > 14 else "")
        state.show(n["old_note"], old > 14)
        pct = min(100, int(100 * len(self.items) / mx))
        n["meter_fill"].style.width = "%d%%" % pct
        n["meter"].setAttribute("aria-valuenow", str(pct))
        cur = self.place.get("currency")
        self.shelf_panel.items = [{"it": it, "currency": cur} for it in self.items]
        self.shelf_empty.visible = not self.items

    def _item(self, iid):
        return next((it for it in self.items if it["id"] == iid), None)

    def _flip(self, iid=None, key=None, **event_args):
        it = self._item(iid)
        if it is None:
            return
        res = state.call("update_item", iid, {key: not it.get(key)})
        if res is state.FAIL:
            return
        it.update(res)
        on_off = FLIP_TOAST.get(str(key), ("Saved", "Saved"))
        state.toast(on_off[0] if res.get(key) else on_off[1])
        self._resort()

    def _resort(self):
        self.items.sort(key=lambda it: 0 if it.get("pinned") else 1)
        self._render_shelf()

    def _edit_item(self, iid=None, **event_args):
        from ...Dialogs.Composer import compose
        it = self._item(iid)
        if it is None:
            return

        def save(data):
            res = state.call("update_item", iid, data)
            if res is state.FAIL:
                return False
            it.update(res)
            self._render_front()
            state.toast("Saved.", "ok")
            return True

        out = compose(self.place, item=it, on_save=save)
        if out == "deleted":
            self.items = [x for x in self.items if x["id"] != iid]
            state.toast("Deleted.")
            self.render()
        elif out:
            self._resort()

    def _delete_item(self, iid=None, **event_args):
        if not state.ask("Delete this post for good?", yes="Delete"):
            return
        if state.call("delete_item", iid) is not state.FAIL:
            self.items = [x for x in self.items if x["id"] != iid]
            state.toast("Deleted.")
            self.render()

    # ------------------------------------------------------------ posting from the home screen, the street, the Sponsored place
    @handle("link_button", "click")
    def link_button_click(self, **event_args):
        from ...Dialogs.PostLink import PostLink
        form = PostLink(place=self.place)
        alert(form, buttons=[], role="app-dialog")
        self.place = form.place

    def _render_street(self):
        rows = self.data.get("streets") or []
        code = state.stored("join")  # they opened a street's link before they had a shop (Pages/Join)
        self.join_link.visible = bool(code)
        state.set_attr(self.join_link, "href", "#join/%s" % code)
        self.street_sec.visible = bool(rows or code)
        self.street_panel.items = [{"s": s, "pid": self.place_id} for s in rows]

    def _street_changed(self, rows, **event_args):
        self.data["streets"] = rows
        self._render_street()

    def _render_sponsor(self):
        sp, n = self.data.get("sponsor"), self.dom_nodes
        self.sponsor_sec.visible = bool(sp)
        if not sp:
            return
        run = next(iter(sp["runs"]), None)
        going = bool(run) and (run["status"] == "waiting" or (run["status"] == "running" and not run["over"]))
        self.sponsor_button.visible = sp["on"] and not going
        self.sponsor_stop.visible = going
        self.sponsor_stop.text = "Take it back" if run and run["status"] == "waiting" else "Stop it now"
        line = ""
        if run and run["status"] == "waiting":
            line = "Waiting for a person at MonShop to look at it."
        elif run and run["status"] == "declined":
            line = "Your last request was not taken."
        elif run:
            line = ("%s. Shown %d times, opened %d times. You counted %d visits in those days, whoever came, and %d in the same time before."
                    % (("Running until " + fmt.fmt_when(run["ends"])) if going else "Finished", run["shown"], run["opened"],
                       run["visits"], run["before"]))
        state.text(n["sponsor_text"], line)

    @handle("sponsor_button", "click")
    def sponsor_button_click(self, **event_args):
        self._sponsor(state.call("ask_sponsor", self.place_id), "Asked. A person at MonShop looks at it first.")

    @handle("sponsor_stop", "click")
    def sponsor_stop_click(self, **event_args):
        self._sponsor(state.call("stop_sponsor", self.data["sponsor"]["runs"][0]["id"]), "Stopped.")

    def _sponsor(self, res, message):
        if res is not state.FAIL:
            self.data["sponsor"] = res
            self._render_sponsor()
            state.toast(message, "ok")

    # ------------------------------------------------------------ posting
    def _picked(self, event):
        from ...Dialogs.Composer import compose
        prepared = photos.prepare(event.target)
        if prepared is None:
            return

        def post(data):
            try:
                full = photos.blob_media(prepared.full, "photo.jpg")
                thumb = photos.blob_media(prepared.thumb, "thumb.jpg")
            except Exception:
                state.toast("We couldn't prepare that photo. Try again?", "error")
                return False
            res = state.call("add_item", self.place_id, full, thumb, data)
            if res is state.FAIL:
                return False
            self.items.insert(0, res["item"])
            if res.get("retired"):
                state.toast("Posted! “%s” retired to keep your top 20." % res["retired"], "ok")
            elif res.get("live"):
                state.toast("📣 Posted! It's on the map now.", "ok")
            else:
                state.toast("Saved! It goes live as soon as your shop is approved.", "ok")
            return True

        if compose(self.place, prepared=prepared, on_save=post):
            if len(self.items) > self.data["max_items"]:
                self.load()
            else:
                self.render()
                if len(self.items) == 1:
                    state.confetti(["📸", "🎉", "✨", self.place.get("emoji") or "🛍️"])

    # ------------------------------------------------------------ spreading the word
    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        link = fmt.share_url(self.place_id)
        text = "We're on MonShop! Bookmark %s and get 5%% off every visit: %s" % (self.place["name"], link)
        nav = window.navigator
        try:
            if nav.share:
                nav.share({"title": self.place["name"], "text": "We're on MonShop! Bookmark %s and get 5%% off every visit."
                           % self.place["name"], "url": link})
                return
        except Exception:
            pass
        if state.copy_text(text):
            state.toast("Copied! Paste it into your Instagram bio, newsletter or window sign.")
        else:
            state.prompt("Copy this and share it with your customers:", initial=text, yes="Done")
