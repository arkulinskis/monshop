/* Sample data for screenshots of member pages (new-dawn check): an admin switches auto-approval on, a shopkeeper opens
   three sample shops with posts, a neighbour bookmarks one and asks the street, the shopkeeper signs in again.
   window.msTest only exists on the local test server (client_code/startup.py). Resolves to window.SEED. */
(async function () {
  const T = window.msTest, pw = 'Ms-seed-93Kx-7q', tag = Date.now() + Math.floor(Math.random() * 1e6);
  const py = (o) => o, call = async (...a) => { const r = await T.call(...a); return r; };
  try {
    if (!/'ok': True/.test(await T.up('Admin', 'admin@example.com', pw))) await T.in('admin@example.com', pw);
    await call('set_auto_approve', 'shop', true); await call('set_auto_approve', 'restaurant', true); await T.out();
    const la = 45.52 + (tag % 997) / 9970, ln = -73.58 + (tag % 991) / 9910, keeper = 'keep' + tag + '@example.com', shopper = 'shop' + tag + '@example.com';
    const make = (name, kind, category, emoji, dx, hours) => call('create_place', { name: name, kind: kind, category: category, emoji: emoji, address: 'Sample street ' + dx, lat: la, lng: ln + dx * 0.0004, hours: hours, tz: 'America/Toronto', tagline: 'Sample shop for testing' });
    await T.up('Robin Keeper', keeper, pw);
    const a = await make('Sample Bakery', 'shop', 'bakery', '\ud83e\udd56', 1, 'Every day 0:00-24:00');
    const b = await make('Sample Bikes', 'shop', 'sports', '\ud83d\udeb2', 2, 'Mon-Fri 3:00-3:05');
    const c = await make('Sample Caf\u00e9', 'restaurant', 'cafe', '\u2615', 3, 'Every day 0:00-24:00');
    for (const [p, title, price] of [[a, 'Rye loaf', 6.5], [a, 'Cardamom bun', 3.25], [a, 'Rhubarb galette', 4], [b, 'Inner tube 28 inch', 9], [c, 'Flat white', 4.5]]) await call('add_item', p.id, null, null, { title: title, price: price });
    await call('set_special', a.id, 'Cardamom buns out at 3 pm', 8);
    await call('set_closures', a.id, [{ from: '2027-01-04', to: '2027-01-11', note: 'Winter break' }]);
    await T.out(); await T.up('Ana Neighbour', shopper, pw);
    await call('toggle_bookmark', a.id); await call('ask_shops', 'a small rye loaf, sliced', la, ln, null, null);
    await call('ask_shops', 'a birthday cake for Saturday', la, ln, null, a.id); await call('get_pass', a.id);
    // round 2: a street (owned by the shopkeeper here) with a walk and a stamp card, a follower, one Sponsored run
    const day = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
    await call('set_follow', a.id, true); await T.out(); await T.in(keeper, pw);
    const st = await call('save_street', null, { name: 'Sample Street', city: 'Testville', about: 'A sample street for testing.' }, 'America/Toronto');
    const code = (await call('get_association', st)).street.code;
    for (const p of [a, b, c]) await call('join_street', code, p.id);
    await T.out(); await T.in('admin@example.com', pw);
    await call('review_street', st, true); await call('admin_lifetime_grant', keeper, 'sample', 'street'); await call('admin_sponsor_switch', true); await T.out(); await T.in(keeper, pw);
    const walk = (await call('save_trail', st, null, { title: 'Winter lights walk', theme: 'winter', about: 'Three warm stops.', starts: day(-1), ends: day(40), first: '' })).trails[0].id;
    for (const [p, n] of [[a, 'Hot buns by the door'], [b, 'Lit bikes in the window'], [c, 'Hot chocolate']]) await call('join_trail', walk, p.id, n);
    await call('set_trail_live', walk, true); await call('set_card', st, 3, 'a free hot chocolate', day(40), 50, '');
    await call('ask_sponsor', a.id);
    await T.out(); await T.in('admin@example.com', pw);
    const runs = (await call('admin_sponsors')).runs; for (const r of runs) if (r.status === 'waiting') await call('review_sponsor', r.id, 'start');
    await T.out(); await T.in(shopper, pw);
    window.ms.store('loc', la.toFixed(5) + ',' + ln.toFixed(5));
    const who = /asshopper/.test(location.search) ? shopper : keeper;
    if (who === keeper) { await T.out(); await T.in(keeper, pw); }
    window.SEED = { dash: '#sell/' + a.id, assoc: '#association', report: '#association/' + st + '/report', join: '#join/' + code, street: '#streets/' + st, trail: '#trail/' + walk, st: st, walk: walk, plan: '#sell/' + a.id + '/plan', counter: '#sell/' + a.id + '/counter', settings: '#sell/' + a.id + '/settings', shop: '#shop/' + a.id, keeper: keeper, shopper: shopper, pw: pw, a: a.id, b: b.id, lat: la, lng: ln };
    return window.SEED;
  } catch (e) { return { error: String(e && e.message || e) }; }
})();
