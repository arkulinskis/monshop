"""The app starts here (anvil.yaml: startup module). One server call to learn who is signed in (Anvil's loading
spinner shows meanwhile), the Privacy & Terms kit, then the page for the address in the browser bar."""
import anvil.server

from . import legal, router, state
from . import session_guard

session_guard.start()  # an expired server session reloads quietly instead of "Session expired, refresh now"

LEGAL_THEME = {"accent": "#EE5235"}  # colours for the Privacy & Terms page (MonShop tomato, --tomato in app.css)

legal.setup(LEGAL_THEME)
if state.logged_in():
    state.set_me(anvil.server.call("get_me"))
    legal.refresh_soon()
from . import lifetime  # one-time unlock: free until the App Secret stripe_secret_key is set
lifetime.handle_return()
router.start()

from anvil.js import window
if str(window.location.hostname) in ("localhost", "127.0.0.1"):  # tools/ui/seed.js on the local test server only
    from . import auth
    window.msTest = {"call": lambda fn, *a: state.call(fn, *a), "up": lambda n, e, p: str(auth.sign_up(n, e, p)),
                     "in": lambda e, p: str(auth.sign_in(e, p)), "out": lambda: auth.sign_out()}
