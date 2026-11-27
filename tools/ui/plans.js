/* Paid plans (local App Server, no Stripe key = gate off), MonShop version (sign-in is a dialog, not #auth): signs in as the ADMIN_EMAILS address, opens
   Admin -> "Paid plans", checks it says the gate is off, closes it. Same file in every app (tools/lifetime_rollout.py).
   Resolves to {ok, log}. If the local database already has admin@example.com with another password (from the
   app's own smoke/admin tests), sign-in times out: `docker volume rm <key>-data` (local test data only) and rerun. */
(async function () {
  const log = [];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const ok = (c, m) => { if (!c) throw new Error('FAILED: ' + m); log.push('ok   ' + m); };
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  try {
    // MonShop has no #auth page: the header's "Sign in" button opens a dialog (same flow as tools/ui/smoke.js).
    const visible = (el) => !!el && el.getClientRects().length > 0;
    const modal = () => $$('.modal, .anvil-modal').find((m) => visible(m) && m.innerText.trim().length > 5);
    const button = (re, root) => {
      const sel = (root || '').split(',').map((r) => (r.trim() + ' button').trim()).join(', ');
      return $$(sel).find((b) => re.test(b.textContent.trim()) && visible(b));
    };
    const signedIn = () => !modal() && visible($('.anvil-role-ms-avatar button'));
    await until(() => window.UI_READY && (signedIn() || button(/^Sign in$/, '.ms-header')), 'the header', 40000);
    async function authDialog(mode, password) {
      button(/^Sign in$/, '.ms-header').click();
      const dlg = await until(modal, 'sign-in dialog');
      await sleep(400);
      if (mode === 'signup') { button(/Create an account/, '.anvil-modal, .modal').click(); await sleep(300); }
      const inputs = $$('input:not([type=checkbox]):not([type=hidden]):not([type=radio])').filter((i) => visible(i) && dlg.contains(i));
      if (mode === 'signup') { type(inputs[0], 'Admin Tester'); type(inputs[1], 'admin@example.com'); type(inputs[2], password); }
      else { type(inputs[0], 'admin@example.com'); type(inputs[1], password); }
      const tick = Array.from(dlg.querySelectorAll('input[type=checkbox]')).find(visible);
      if (mode === 'signup' && tick && !tick.checked) tick.click();
      button(mode === 'signup' ? /Create my account/ : /^Sign in$/, '.anvil-modal, .modal').click();
      const end = Date.now() + 20000;
      while (Date.now() < end) {
        if (signedIn()) return true;
        const msg = dlg.querySelector('.anvil-role-msg-error');
        if (msg && visible(msg) && msg.textContent.trim()) break;
        await sleep(200);
      }
      const x = button(/Close|Cancel|Not now|×/, '.anvil-modal, .modal'); if (x) x.click();
      await until(() => !modal(), 'sign-in dialog closes', 5000).catch(() => {});
      return false;
    }
    const pw = 'Ms-smoke-adm-93Kx-7q';   // the smoke test's admin password
    if (!signedIn() && !(await authDialog('signup', pw)) && !(await authDialog('login', pw))) throw new Error('admin sign-in failed');
    ok(true, 'signed in as admin');
    window.UI_READY = false; location.hash = '#admin/overview';
    const btn = await until(() => $$('button').find((b) => /Paid plans/.test(b.textContent) && b.offsetParent), 'the Paid plans button on #admin', 40000);
    ok(true, 'admin has the Paid plans button');
    btn.click();
    await until(() => $('.plan-admin') && /Gate off/.test($('.plan-admin').textContent), 'Paid plans dialog', 30000);
    ok(/No plans yet|on trial/.test($('.plan-admin').textContent), 'Paid plans: gate off, list drawn');
    $$('.plan-admin button').find((b) => /Close/.test(b.textContent)).click();
    await until(() => !$('.plan-admin'), 'dialog closes');
    ok(true, 'Paid plans closes');
    log.push('PASSED');
    return { ok: true, log };
  } catch (e) {
    log.push(String(e && e.message || e));
    return { ok: false, log };
  }
})();
