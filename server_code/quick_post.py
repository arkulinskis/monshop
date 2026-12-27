"""Post from the phone's home screen: a private link per shop, /post/<key>. Photo, price, send. No sign-in, no app to learn.

    make_post_link(place_id) -> {url, place}   a new link; an older one stops working at that moment
    end_post_link(place_id)                    the link is over
    /post/<key>                                the page (plain HTML, English, French or Latvian after the phone's language)
    /_/api/quickpost                           where that page sends the post, and its Undo

Whoever has the link can add posts to this one shelf, and take back what the link added in the last ten minutes. Nothing
else: no numbers, no names, no settings. Only a fingerprint of the key is stored, so nobody can read it back out of the
database; that's why the full link is shown once.
"""
import base64
import hashlib
import html
import json
import re
import secrets
from datetime import timedelta

import anvil
import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import hours as hours_mod
from .common import owned_place, rid, by_id, now, aware, col, set_col, clean, place_dict, refresh_search_text

KEY = re.compile(r"^[\w-]{24,64}$")
UNDO_MINUTES = 10
MAX_PER_DAY = 40
MAX_BYTES = 6 * 1024 * 1024
e = html.escape


def _mark(key):
  return hashlib.sha256(("monshop-post:" + key).encode("utf-8")).hexdigest()


def shop_of(key):
  if not KEY.match(str(key or "")):
    return None
  try:
    p = app_tables.places.get(post_key=_mark(str(key)))
  except tables.TransactionConflict:
    raise
  except Exception as ex:  # post_key waits for the Schema Mismatch accept
    print("post_key:", ex)
    return None
  return p if p is not None and p["status"] in ("approved", "pending") else None


@anvil.server.callable(require_user=True)
def make_post_link(place_id):
  from .shop_pages import origin
  p = owned_place(place_id, allow_admin=False)
  key = secrets.token_urlsafe(24)
  if not set_col(p, "post_key", _mark(key)):
    raise Exception("This can't be saved until MonShop's database is updated. Try again later.")
  set_col(p, "post_key_at", now())
  set_col(p, "post_key_used", None)
  return {"url": "%s/post/%s" % (origin(), key), "place": place_dict(p, owner_view=True)}


@anvil.server.callable(require_user=True)
def end_post_link(place_id):
  p = owned_place(place_id)
  set_col(p, "post_key", None)
  set_col(p, "post_key_at", None)
  return place_dict(p, owner_view=True)


# ---------------------------------------------------------------- sending

def _photo(data, name):
  if not data:
    return None
  try:
    raw = base64.b64decode(str(data), validate=True)
  except ValueError:
    raise Exception("photo")
  if len(raw) > MAX_BYTES or not raw.startswith(b"\xff\xd8\xff"):  # the page always sends a JPEG it drew itself
    raise Exception("photo")
  return anvil.BlobMedia("image/jpeg", raw, name=name)


def receive(body):
  """The page's request -> (status, reply)."""
  p = shop_of(body.get("key"))
  if p is None:
    return 410, {"error": "ended"}
  if body.get("undo"):
    it = by_id(app_tables.items, body["undo"])
    if it is None or it["place"] != p or col(it, "via") != "link" or aware(it["created"]) < now() - timedelta(minutes=UNDO_MINUTES):
      return 409, {"error": "late"}
    for r in app_tables.reports.search(item=it):
      r.delete()
    it.delete()
    refresh_search_text(p)
    return 200, {"ok": True}
  if not body.get("photo"):
    return 400, {"error": "photo"}
  try:
    photo, thumb = _photo(body.get("photo"), "photo.jpg"), _photo(body.get("thumb"), "thumb.jpg")
  except Exception:
    return 400, {"error": "photo"}
  if len(app_tables.items.search(place=p, via="link", created=q.greater_than(now() - timedelta(days=1)))) >= MAX_PER_DAY:
    return 429, {"error": "many"}
  from .api_seller import put_on_shelf
  from . import api_follow
  data = {"title": clean(body.get("title"), 80), "price": body.get("price"), "tonight": bool(body.get("tonight"))}
  if data["tonight"] and hours_mod.closing(p)[1] is None:
    return 409, {"error": "closed"}
  it, _ = put_on_shelf(rid(p), photo, thumb, data, via="link")
  set_col(p, "post_key_used", now())
  if p["status"] == "approved":
    api_follow.tell(p)
  return 200, {"ok": True, "id": rid(it), "live": p["status"] == "approved"}


@anvil.server.http_endpoint("/quickpost", methods=["POST"])
def quickpost(**kw):
  b = anvil.server.request.body
  raw = b"" if b is None else getattr(b, "get_bytes")() if hasattr(b, "get_bytes") else b.encode("utf-8") if isinstance(b, str) else bytes(b)
  try:
    body = json.loads(raw.decode("utf-8"))
  except ValueError:
    body = None
  if not isinstance(body, dict):
    status, reply = 400, {"error": "photo"}
  else:
    status, reply = receive(body)
  return anvil.server.HttpResponse(status, json.dumps(reply), headers={"Content-Type": "application/json", "Cache-Control": "no-store"})


# ---------------------------------------------------------------- the page

TEXT = {
  "en": {"title": "Post to {shop}", "photo": "Take a photo", "again": "Take another", "gallery": "or pick one from your phone",
         "what": "What is it? (optional)", "price": "Price (optional)", "today": "Only today: it comes off by itself when we close",
         "send": "Put it on the shelf", "sending": "Sending…", "done": "It's on your shelf.", "wait": "Saved. It shows as soon as your shop is approved.",
         "undo": "Take it back", "undone": "Taken back.", "next": "Post another", "ended": "This link has ended. Make a new one on your MonShop dashboard.",
         "ph": "That photo didn't work. Try another one.", "closed": "You're closed for the rest of today. Untick \"Only today\" and send again.",
         "many": "That's a lot of posts in one day. Go on tomorrow, or in the app.", "late": "Too late to take it back here. Use your dashboard.",
         "net": "No connection. Your photo is still here: press send again.", "num": "The price should be a number, like 4.50.",
         "home": "Keep it one tap away: open your browser's menu and choose \"Add to Home screen\". Don't share this link: whoever has it can post here."},
  "fr": {"title": "Publier pour {shop}", "photo": "Prendre une photo", "again": "En prendre une autre", "gallery": "ou en choisir une sur votre téléphone",
         "what": "Qu'est-ce que c'est ? (facultatif)", "price": "Prix (facultatif)", "today": "Aujourd'hui seulement : retiré automatiquement à la fermeture",
         "send": "Mettre en rayon", "sending": "Envoi…", "done": "C'est en rayon.", "wait": "Enregistré. Visible dès que votre commerce est approuvé.",
         "undo": "Annuler", "undone": "Annulé.", "next": "Publier autre chose", "ended": "Ce lien n'est plus valable. Créez-en un nouveau dans votre tableau de bord MonShop.",
         "ph": "Cette photo n'a pas fonctionné. Essayez-en une autre.", "closed": "Vous êtes fermé pour le reste de la journée. Décochez « Aujourd'hui seulement » et renvoyez.",
         "many": "Beaucoup de publications en un jour. Continuez demain, ou dans l'application.", "late": "Trop tard pour annuler ici. Passez par votre tableau de bord.",
         "net": "Pas de connexion. Votre photo est toujours là : appuyez de nouveau.", "num": "Le prix doit être un nombre, par exemple 4,50.",
         "home": "Gardez cette page à portée de main : dans le menu du navigateur, choisissez « Ajouter à l'écran d'accueil ». Ne partagez pas ce lien : qui l'a peut publier ici."},
  "lv": {"title": "Ielikt plauktā: {shop}", "photo": "Nofotografēt", "again": "Nofotografēt vēlreiz", "gallery": "vai izvēlēties no telefona",
         "what": "Kas tas ir? (nav obligāti)", "price": "Cena (nav obligāti)", "today": "Tikai šodien: pazūd pats, kad slēdzam",
         "send": "Ielikt plauktā", "sending": "Sūta…", "done": "Ir plauktā.", "wait": "Saglabāts. Būs redzams, tiklīdz veikals būs apstiprināts.",
         "undo": "Atsaukt", "undone": "Atsaukts.", "next": "Pievienot vēl", "ended": "Šī saite vairs nedarbojas. Izveidojiet jaunu savā MonShop panelī.",
         "ph": "Šī fotogrāfija neder. Pamēģiniet citu.", "closed": "Šodien jau esat slēgti. Noņemiet ķeksi \"Tikai šodien\" un sūtiet vēlreiz.",
         "many": "Šodien jau daudz ierakstu. Turpiniet rīt vai lietotnē.", "late": "Šeit atsaukt vairs nevar. Izmantojiet savu paneli.",
         "net": "Nav savienojuma. Fotogrāfija ir saglabāta: nospiediet vēlreiz.", "num": "Cenai jābūt skaitlim, piemēram, 4,50.",
         "home": "Lai lapa būtu pa rokai: pārlūka izvēlnē izvēlieties \"Pievienot sākuma ekrānam\". Nedodiet saiti citiem: kam tā ir, tas var šeit publicēt."},
}

PAGE = """<!doctype html><html lang="%(lang)s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>%(title)s</title><meta name="robots" content="noindex, nofollow"><meta name="referrer" content="no-referrer"><meta name="theme-color" content="#0F7D73">
<meta name="apple-mobile-web-app-title" content="%(short)s"><link rel="apple-touch-icon" href="/_/theme/apple-touch-icon.png"><link rel="icon" href="/_/theme/favicon.png">
<style>
*{box-sizing:border-box}body{margin:0;background:#FFF8EF;color:#211C33;font:18px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:480px;margin:0 auto;padding:22px 18px 40px;display:flex;flex-direction:column;gap:16px}
h1{font-size:27px;line-height:1.15;margin:0;overflow-wrap:anywhere}
.cam{position:relative;display:grid;place-items:center;align-content:center;gap:10px;min-height:46vh;border-radius:26px;background:#0F7D73 center/cover;color:#fff;font-size:25px;font-weight:800;cursor:pointer;text-align:center;padding:16px}
.cam .i{font-size:62px;line-height:1}.cam.has{align-content:end}.cam.has .i{display:none}.cam.has b{background:rgba(33,28,51,.86);border-radius:12px;padding:8px 16px;font-size:18px}
input[type=file]{position:absolute;width:1px;height:1px;opacity:0}.cam:focus-within,button:focus-visible,input:focus-visible{outline:4px solid #211C33;outline-offset:3px}
.gal{color:#0A5F57;font-weight:700;text-align:center;padding:10px;position:relative;cursor:pointer;text-decoration:underline}
label.f{font-weight:700;display:flex;flex-direction:column;gap:6px}input[type=text]{font:600 20px system-ui,sans-serif;padding:14px;border:2px solid #8B8169;border-radius:14px;width:100%%;background:#fff;color:#211C33}
label.c{display:flex;gap:12px;align-items:center;font-weight:600;min-height:48px}label.c input{width:28px;height:28px;flex-shrink:0;accent-color:#0F7D73}
button{font:800 21px system-ui,sans-serif;border:0;border-radius:18px;padding:18px;min-height:62px;cursor:pointer;background:#0F7D73;color:#fff}button:disabled{background:#DAD2C4;color:#4B4560;cursor:default}
button.g{background:none;color:#0A5F57;box-shadow:inset 0 0 0 2px #0A5F57}#say{font-weight:700;margin:0;min-height:27px}#say.bad{color:#A3271B}.home{font-size:15.5px;color:#5B5670;margin:6px 0 0}
[hidden]{display:none!important}.big{text-align:center;font-size:70px;margin:18px 0 0}
</style></head><body><main>
<h1>%(title)s</h1>
<div id="form" style="display:contents">
<label class="cam" id="cam"><input type="file" accept="image/*" capture="environment" id="f1"><span class="i" aria-hidden="true">📸</span><b id="camt">%(photo)s</b></label>
<label class="gal"><input type="file" accept="image/*" id="f2">%(gallery)s</label>
<label class="f">%(price)s<input type="text" inputmode="decimal" id="price" maxlength="9" autocomplete="off"></label>
<label class="f">%(what)s<input type="text" id="title" maxlength="80" autocomplete="off"></label>
<label class="c"><input type="checkbox" id="today"><span>%(today)s</span></label>
<button id="send" type="button" disabled>%(send)s</button></div>
<p id="say" role="status"></p>
<div id="done" hidden style="display:grid;gap:12px"><button id="next" type="button">%(next)s</button><button id="undo" type="button" class="g">%(undo)s</button></div>
<p class="home">%(home)s</p></main>
<script>
(function(){'use strict';
var T=%(words)s,key=location.pathname.split('/').pop(),full=null,thumb=null,last=null,busy=false,$=function(i){return document.getElementById(i)};
function say(t,bad){$('say').textContent=t||'';$('say').className=bad?'bad':'';}
function draw(img,max,sq){var w=img.naturalWidth,h=img.naturalHeight,s=Math.min(w,h),sx=sq?(w-s)/2:0,sy=sq?(h-s)/2:0,sw=sq?s:w,sh=sq?s:h,k=Math.min(1,max/Math.max(sw,sh));
var c=document.createElement('canvas');c.width=Math.max(1,Math.round(sw*k));c.height=Math.max(1,Math.round(sh*k));var x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.imageSmoothingQuality='high';
x.drawImage(img,sx,sy,sw,sh,0,0,c.width,c.height);return c.toDataURL('image/jpeg',.82);}
function pick(ev){var f=ev.target.files&&ev.target.files[0];ev.target.value='';if(!f)return;var u=URL.createObjectURL(f),img=new Image();
img.onload=function(){var a=draw(img,1440,false);thumb=draw(img,560,true).split(',')[1];full=a.split(',')[1];URL.revokeObjectURL(u);$('cam').style.backgroundImage='url('+a+')';$('cam').classList.add('has');$('camt').textContent=T.again;$('send').disabled=false;say('');};
img.onerror=function(){URL.revokeObjectURL(u);say(T.ph,true);};img.src=u;}
$('f1').onchange=pick;$('f2').onchange=pick;
function post(o){o.key=key;return fetch('/_/api/quickpost',{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify(o)}).then(function(r){return r.json();});}
var WHY={ended:T.ended,photo:T.ph,closed:T.closed,many:T.many,late:T.late};
$('send').onclick=function(){if(busy||!full)return;var raw=$('price').value.trim().replace(',','.').replace(/[^0-9.\\-]/g,'');
if($('price').value.trim()&&!/^\\d+(\\.\\d+)?$/.test(raw)){say(T.num,true);return;}
busy=true;$('send').disabled=true;say(T.sending);
post({photo:full,thumb:thumb,title:$('title').value,price:raw,tonight:$('today').checked}).then(function(r){busy=false;$('send').disabled=false;
if(!r.ok){say(WHY[r.error]||T.net,true);return;}last=r.id;full=thumb=null;$('form').style.display='none';$('done').hidden=false;$('undo').hidden=false;say(r.live?T.done:T.wait);$('next').focus();},
function(){busy=false;$('send').disabled=false;say(T.net,true);});};
$('undo').onclick=function(){if(busy||!last)return;busy=true;post({undo:last}).then(function(r){busy=false;if(r.ok){last=null;$('undo').hidden=true;say(T.undone);}else say(WHY[r.error]||T.net,true);},function(){busy=false;say(T.net,true);});};
$('next').onclick=function(){$('form').style.display='contents';$('done').hidden=true;$('price').value='';$('title').value='';$('today').checked=false;$('cam').style.backgroundImage='';$('cam').classList.remove('has');$('camt').textContent=T.photo;$('send').disabled=true;say('');};
$('done').hidden=true;})();
</script></body></html>"""


def language(header):
  for part in str(header or "").lower().split(","):
    code = part.strip()[:2]
    if code in TEXT:
      return code
  return "en"


def page(p, lang):
  t = {k: v.replace("{shop}", p["name"] or "MonShop") for k, v in TEXT[lang].items()}
  words = json.dumps({k: t[k] for k in ("photo", "again", "sending", "done", "wait", "undone", "ended", "ph", "closed", "many", "late", "net", "num")},
                     ensure_ascii=False).replace("</", "<\\/")
  return PAGE % dict({k: e(v) for k, v in t.items()}, lang=lang, words=words, short=e((p["name"] or "MonShop")[:14]))


ROUTE = getattr(anvil.server, "route", None)
if ROUTE:
  @ROUTE("/post/:key")
  def post_page(key, **params):
    from .shop_pages import message_page
    p = shop_of(key)
    lang = language((anvil.server.request.headers or {}).get("accept-language"))
    if p is None:
      return message_page(TEXT[lang]["ended"], "", 410, lang)
    return anvil.server.HttpResponse(200, anvil.BlobMedia("text/html; charset=utf-8", page(p, lang).encode("utf-8")),
                                     headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"})
