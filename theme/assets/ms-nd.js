/* MonShop's street in 3D: one shopfront per real place, drawn with ND.stage (nd-stage.js).
   msStreet.mount(el, json, {onPick(id), onFocus(i)}) -> {go(i), step(n), set(json), focus(), dispose()}
   json = {single: bool, shops: [{id, name, emoji, color: "g1".."g8", kind, tone: "open"|"soon"|"closed"|"", label,
           special, items: [{url, emoji, color, sold}], reward}]}
   What you see is what the shop told MonShop: open = lights on and the door ajar, closed = the shutter is down, today's
   special stands on the board outside, the shelf photos are in the window. No hours known = lights on, no Open sign.
   Every shop is a few draw calls: one merged body, one picture atlas, one pane of glass, one swinging sign. */
(function () {
  if (window.msStreet) return;
  var WALL = { g1: '#E8937A', g2: '#6FB3A8', g3: '#E9BE62', g4: '#A493D1', g5: '#82AFD9', g6: '#DE92AC', g7: '#9DBE78', g8: '#C9A483' };
  var AWN = { g1: '#C83E24', g2: '#0F7D73', g3: '#C9851A', g4: '#5B45B0', g5: '#2C6AA8', g6: '#B83D6A', g7: '#4E7D2C', g8: '#8A5A34' };
  var SOFT = { g1: '#FFD5C6', g2: '#C2E8E0', g3: '#FFE4A0', g4: '#E4DCF7', g5: '#CBE3FB', g6: '#FAD0DF', g7: '#D8EBC0', g8: '#EBD9C5' };
  var INK = '#211C33', CREAM = '#FFF8EF';

  function hash(s) { var h = 7; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0; return h; }
  function rnd(seed) { return function () { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; }; }

  // ---------------------------------------------------------------- one merged, vertex-coloured mesh per shop
  function Kit(T) {
    var pos = [], nor = [], col = [], m = new T.Matrix4(), e = new T.Euler(), q = new T.Quaternion(), c = new T.Color();
    function put(geo, x, y, z, color, o) {
      o = o || {};
      var g = geo.index ? geo.toNonIndexed() : geo;
      m.compose(new T.Vector3(x, y, z), q.setFromEuler(e.set(o.rx || 0, o.ry || 0, o.rz || 0)), new T.Vector3(o.sx || 1, o.sy || 1, o.sz || 1));
      g.applyMatrix4(m); c.set(color);
      var p = g.attributes.position.array, n = g.attributes.normal.array;
      for (var i = 0; i < p.length; i++) { pos.push(p[i]); nor.push(n[i]); }
      for (i = 0; i < p.length / 3; i++) col.push(c.r, c.g, c.b);
      g.dispose(); if (g !== geo) geo.dispose();
    }
    return {
      put: put,
      box: function (w, h, d, x, y, z, color, o) { put(new T.BoxGeometry(w, h, d), x, y, z, color, o); },
      soft: function (w, h, d, r, x, y, z, color, o) {   // a box with rounded, bevelled edges
        var s = new T.Shape(), b = Math.min(r, d / 2 - 0.001), a = w / 2 - b, t = h / 2 - b, k = Math.max(0.001, r - b * 0.4);
        s.moveTo(-a + k, -t); s.lineTo(a - k, -t); s.quadraticCurveTo(a, -t, a, -t + k); s.lineTo(a, t - k); s.quadraticCurveTo(a, t, a - k, t);
        s.lineTo(-a + k, t); s.quadraticCurveTo(-a, t, -a, t - k); s.lineTo(-a, -t + k); s.quadraticCurveTo(-a, -t, -a + k, -t);
        var g = new T.ExtrudeGeometry(s, { depth: Math.max(0.001, d - 2 * b), bevelEnabled: true, bevelSize: b, bevelThickness: b, bevelSegments: 2, curveSegments: 3 });
        g.translate(0, 0, -(d - 2 * b) / 2); put(g, x, y, z, color, o);
      },
      mesh: function (mat) {
        var g = new T.BufferGeometry();
        g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(nor, 3));
        g.setAttribute('color', new T.Float32BufferAttribute(col, 3));
        var o = new T.Mesh(g, mat); o.castShadow = o.receiveShadow = true; return o;
      }
    };
  }

  // ---------------------------------------------------------------- the picture atlas: sign, window goods, special board, door card
  function wrap(x, text, max, lines) {
    var words = String(text).split(/\s+/), out = [''], cut = false;
    words.forEach(function (w) {
      var t = (out[out.length - 1] + ' ' + w).trim();
      if (x.measureText(t).width <= max || !out[out.length - 1]) out[out.length - 1] = t;
      else if (out.length < lines) out.push(w); else cut = true;
    });
    if (cut) out[out.length - 1] += '…';
    return out;
  }
  function fit(x, text, font, size, max, min) {
    do { x.font = font.replace('$', size); size -= 2; } while (x.measureText(text).width > max && size > min);
    while (x.measureText(text).width > max && text.length > 3) text = text.replace(/…?$/, '').slice(0, -1).trim() + '…';
    return text;
  }
  var R = { sign: [0, 0, 1024, 168], board: [0, 176, 300, 420], card: [310, 176, 260, 130], blade: [580, 176, 180, 180], goods: [310, 370, 714, 226] };
  function atlas(T, shop, done) {
    var cv = document.createElement('canvas'), x = cv.getContext('2d'); cv.width = 1024; cv.height = 600;
    var tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 4;
    var shut = shop.tone === 'closed';
    function draw(pics) {
      var awn = AWN[shop.color] || AWN.g1, r, name;
      x.clearRect(0, 0, 1024, 600); x.textBaseline = 'middle';
      x.fillStyle = CREAM; x.fillRect(0, 0, 1024, 168);
      x.strokeStyle = awn; x.lineWidth = 6; x.strokeRect(14, 14, 996, 140);
      x.fillStyle = INK; x.textAlign = 'center';
      name = fit(x, shop.name, '800 $px Figtree, "Segoe UI", sans-serif', 92, 940, 44); x.fillText(name, 512, 88);
      r = R.board; x.fillStyle = '#2B2740'; x.fillRect(r[0], r[1], r[2], r[3]);
      x.strokeStyle = '#B98A55'; x.lineWidth = 16; x.strokeRect(r[0] + 8, r[1] + 8, r[2] - 16, r[3] - 16);
      x.fillStyle = '#FFC845'; x.font = '800 34px Figtree, sans-serif'; x.fillText('Today', 150, r[1] + 58);
      x.fillStyle = '#FFF8EF'; x.font = '700 38px Figtree, sans-serif';
      wrap(x, shop.special || '', 244, 6).forEach(function (l, i) { x.fillText(l, 150, r[1] + 120 + i * 47); });
      r = R.card; x.fillStyle = shut ? '#5B5670' : '#157548'; x.fillRect(r[0], r[1], r[2], r[3]);
      x.fillStyle = '#fff'; x.font = '800 52px Figtree, sans-serif'; x.fillText(shut ? 'Closed' : 'Open', r[0] + 130, r[1] + 68);
      r = R.blade; x.fillStyle = CREAM; x.fillRect(r[0], r[1], r[2], r[3]);
      x.font = '112px "Segoe UI Emoji", "Apple Color Emoji", sans-serif'; x.fillText(shop.emoji || '🛍️', r[0] + 90, r[1] + 98);
      r = R.goods;
      for (var i = 0; i < 3; i++) {
        var it = (shop.items || [])[i], gx = r[0] + i * 238 + 4, gy = r[1] + 4, s = 226;
        x.fillStyle = it ? (SOFT[it.color] || SOFT.g3) : '#EFE3D2'; x.fillRect(gx, gy, s, 218);
        if (!it) continue;
        var im = pics[i];
        if (im) { var k = Math.max(s / im.width, 218 / im.height), w = s / k, h = 218 / k; x.drawImage(im, (im.width - w) / 2, (im.height - h) / 2, w, h, gx, gy, s, 218); }
        else { x.font = '120px "Segoe UI Emoji", "Apple Color Emoji", sans-serif'; x.fillText(it.emoji || shop.emoji || '🛍️', gx + s / 2, gy + 116); }
        if (it.sold) { x.fillStyle = 'rgba(33,28,51,.72)'; x.fillRect(gx, gy + 150, s, 68); x.fillStyle = '#fff'; x.font = '800 36px Figtree, sans-serif'; x.fillText('Sold out', gx + s / 2, gy + 186); }
      }
      tex.needsUpdate = true;
    }
    var pics = []; draw(pics);
    if (document.fonts && document.fonts.load) document.fonts.load('800 60px Figtree').then(function () { draw(pics); done(); }, function () {});
    (shop.items || []).slice(0, 3).forEach(function (it, i) {
      if (!it.url) return;
      var im = new Image(); im.crossOrigin = 'anonymous'; im.onload = function () { pics[i] = im; try { draw(pics); done(); } catch (e) { console.warn('street photo', e); } };
      im.src = it.url;   // the app's own media: same origin
    });
    return tex;
  }
  function quads(T) {
    var pos = [], nor = [], uv = [], idx = [], o = new T.Object3D(), v = new T.Vector3();
    return {
      add: function (r, w, h, x, y, z, rx, ry, rz) {
        o.position.set(x, y, z); o.rotation.set(rx || 0, ry || 0, rz || 0); o.updateMatrix();
        var b = pos.length / 3, u0 = r[0] / 1024, u1 = (r[0] + r[2]) / 1024, v1 = 1 - r[1] / 600, v0 = 1 - (r[1] + r[3]) / 600;
        [[-1, -1, u0, v0], [1, -1, u1, v0], [1, 1, u1, v1], [-1, 1, u0, v1]].forEach(function (p) {
          v.set(p[0] * w / 2, p[1] * h / 2, 0).applyMatrix4(o.matrix); pos.push(v.x, v.y, v.z);
          v.set(0, 0, 1).applyEuler(o.rotation); nor.push(v.x, v.y, v.z); uv.push(p[2], p[3]);
        });
        idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
      },
      mesh: function (mat) {
        var g = new T.BufferGeometry(); g.setIndex(idx);
        g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(nor, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(uv, 2));
        return new T.Mesh(g, mat);
      }
    };
  }

  // ---------------------------------------------------------------- a shopfront. Its ground line is y = 0, its front is z = 0
  function front(T, mats, shop, redraw) {
    var rand = rnd(hash(shop.id + shop.name)), g = new T.Group(), k = Kit(T), q = quads(T);
    var W = 4.3 + Math.round(rand() * 2) * 0.3, storeys = 1 + Math.floor(rand() * 2.2), H = 3.5 + storeys * 2.05, L = -W / 2;
    var wall = WALL[shop.color] || WALL.g1, awn = AWN[shop.color] || AWN.g1, trim = '#FFF3E2', shut = shop.tone === 'closed', lit = !shut;
    var flip = rand() > 0.5 ? -1 : 1, doorX = flip * (W / 2 - 0.95), winX = -flip * 0.62, winW = W - 2.1;
    var mullion = new T.Color(awn).lerp(new T.Color(INK), 0.25).getStyle();
    // walls around the openings (the shop has a real inside)
    k.box(W, H - 2.85, 0.5, 0, 2.85 + (H - 2.85) / 2, -0.25, wall);
    k.box(0.22, 2.85, 0.5, L + 0.11, 1.425, -0.25, wall); k.box(0.22, 2.85, 0.5, -L - 0.11, 1.425, -0.25, wall);
    k.soft(winW + 0.16, 0.62, 0.34, 0.05, winX, 0.31, -0.13, mullion);
    for (var p = 0; p < 3; p++) k.soft(winW / 3 - 0.14, 0.36, 0.05, 0.02, winX - winW / 3 + p * winW / 3, 0.32, 0.055, awn);
    k.box(0.16, 2.85, 0.42, winX + flip * (winW / 2 + 0.08), 1.425, -0.2, mullion);
    // the inside: back wall, floor, two shelves
    k.box(W - 0.4, 2.8, 0.08, 0, 1.45, -1.55, lit ? '#FFE9C4' : '#6B6478'); k.box(W - 0.4, 0.08, 1.4, 0, 0.04, -0.95, '#B98A55');
    k.box(0.08, 2.8, 1.3, L + 0.24, 1.42, -0.95, lit ? '#F6D9A8' : '#5B5568'); k.box(0.08, 2.8, 1.3, -L - 0.24, 1.42, -0.95, lit ? '#F6D9A8' : '#5B5568');
    k.box(winW, 0.07, 0.42, winX, 1.02, -0.42, '#C99A62');
    [1.2, 1.72].forEach(function (y, row) {
      k.box(winW * 0.92, 0.06, 0.26, winX, y, -1.34, '#C99A62');
      for (var n = 0; n < 7; n++) { var c = ['#C83E24', '#0F7D73', '#E0A314', '#F7E3C4', '#5B45B0'][Math.floor(rand() * 5)], h = 0.18 + rand() * 0.2; k.soft(0.17, h, 0.15, 0.03, winX - winW * 0.39 + n * winW * 0.13, y + 0.03 + h / 2, -1.32, c); }
    });
    // goods in the window: three pictures on small easels
    var gs = Math.min(0.92, winW / 3 - 0.05);
    for (var i = 0; i < 3; i++) {
      var gx = winX + (i - 1) * (winW / 3), tilt = (rand() - 0.5) * 0.09;
      if (!(shop.items || [])[i]) continue;
      k.soft(gs + 0.07, gs + 0.07, 0.05, 0.02, gx, 1.07 + gs / 2, -0.4, '#FFFDF8', { rx: -0.13, rz: tilt });
      q.add([R.goods[0] + i * 238 + 5, R.goods[1] + 5, 224, 216], gs - 0.02, gs - 0.02, gx, 1.072 + gs / 2, -0.368, -0.13, 0, tilt);
    }
    // window frame, lintel, sign, cornice
    k.box(0.07, 1.98, 0.1, winX - winW / 6, 1.62, -0.02, mullion); k.box(0.07, 1.98, 0.1, winX + winW / 6, 1.62, -0.02, mullion);
    k.soft(W - 0.1, 0.16, 0.42, 0.04, 0, 2.7, 0, mullion);
    k.soft(W - 0.12, 0.74, 0.16, 0.05, 0, 3.32, 0.07, trim); q.add(R.sign, W - 0.42, 0.62, 0, 3.32, 0.158);
    k.soft(W + 0.02, 0.13, 0.4, 0.04, 0, 3.78, 0.05, trim);
    k.soft(W + 0.12, 0.2, 0.62, 0.06, 0, H, 0.03, trim); k.soft(W, 0.12, 0.5, 0.04, 0, H - 0.2, 0.03, trim);
    for (i = 0; i < 9; i++) k.box(0.13, 0.15, 0.14, L + 0.35 + i * (W - 0.7) / 8, H - 0.33, 0.07, trim);
    // the door: ajar when open
    var ajar = shop.tone === 'open' || shop.tone === 'soon', dw = 0.98;
    var hinge = doorX + flip * dw / 2, ang = ajar ? flip * 0.85 : 0, cx = hinge - flip * Math.cos(ang) * dw / 2, cz = -0.28 - Math.abs(Math.sin(ang)) * dw / 2;
    function onDoor(w, h, d, dx, y, dz, color) { k.box(w, h, d, cx + Math.cos(ang) * dx + Math.sin(ang) * dz, y, cz - Math.sin(ang) * dx + Math.cos(ang) * dz, color, { ry: ang }); }
    onDoor(0.13, 2.45, 0.08, -dw / 2 + 0.065, 1.27, 0, awn); onDoor(0.13, 2.45, 0.08, dw / 2 - 0.065, 1.27, 0, awn);
    onDoor(dw, 0.6, 0.08, 0, 0.35, 0, awn); onDoor(dw, 0.15, 0.08, 0, 2.44, 0, awn); onDoor(0.05, 0.3, 0.08, -flip * (dw / 2 - 0.09), 1.2, 0.08, '#E0A314');
    k.soft(1.25, 0.14, 0.7, 0.04, doorX, 0.07, 0.2, '#D9CCB8');
    if (shop.tone) q.add(R.card, 0.6, 0.3, cx + Math.sin(ang) * 0.06, 1.5, cz + Math.cos(ang) * 0.06, 0, ang, 0);
    // closed: the shutter
    if (shut) for (i = 0; i < 15; i++) k.put(new T.CylinderGeometry(0.075, 0.075, winW + 0.02, 6, 1, false), winX, 0.72 + i * 0.132, 0.0, i % 2 ? '#B9B2C2' : '#A9A1B4', { rz: Math.PI / 2 });
    // the awning: striped cloth on a curve with a scalloped edge; rolled up when closed
    var stripes = Math.round((W - 0.2) / 0.3), sw = (W - 0.2) / stripes;
    if (shut) k.put(new T.CylinderGeometry(0.13, 0.13, W - 0.2, 10), 0, 2.9, 0.24, awn, { rz: Math.PI / 2 });
    else for (i = 0; i < stripes; i++) {
      var ax = L + 0.1 + sw * (i + 0.5), ac = i % 2 ? CREAM : awn, prev = null;
      for (var s = 0; s <= 5; s++) {
        var t = s / 5, pz = 0.16 + 1.12 * t, py = 2.98 - 0.62 * t * t - 0.12 * t;
        if (prev) { var dy = py - prev[0], dz = pz - prev[1], len = Math.hypot(dy, dz); k.box(sw, 0.03, len + 0.012, ax, (py + prev[0]) / 2, (pz + prev[1]) / 2, ac, { rx: Math.atan2(-dy, dz) }); }
        prev = [py, pz];
      }
      k.box(sw, 0.13, 0.03, ax, 2.18, 1.28, ac);
      k.put(new T.CylinderGeometry(sw / 2, sw / 2, 0.03, 12, 1, false, Math.PI / 2, Math.PI), ax, 2.12, 1.28, ac, { rx: Math.PI / 2 });
    }
    // upstairs: windows with sills, frames, flower boxes and shutters
    var cols = W > 4.5 ? 3 : 2;
    for (var f = 0; f < storeys; f++) for (i = 0; i < cols; i++) {
      var wx = (i - (cols - 1) / 2) * (W / cols), wy = 4.85 + f * 2.0;
      k.soft(0.92, 1.36, 0.14, 0.04, wx, wy, 0.02, trim); k.box(0.72, 1.16, 0.05, wx, wy, 0.075, rand() > 0.7 ? '#FFD98A' : '#8FB3C4');
      k.box(0.05, 1.16, 0.05, wx, wy, 0.1, trim); k.box(0.72, 0.05, 0.05, wx, wy + 0.16, 0.1, trim); k.soft(1.08, 0.1, 0.32, 0.03, wx, wy - 0.72, 0.12, trim);
      if (rand() > 0.55) {
        k.soft(0.86, 0.2, 0.24, 0.04, wx, wy - 0.57, 0.22, '#A65B3A');
        for (var b = 0; b < 9; b++) k.put(new T.IcosahedronGeometry(0.075 + rand() * 0.05, 0), wx - 0.36 + b * 0.09, wy - 0.42 + rand() * 0.1, 0.2 + rand() * 0.1, b % 3 ? '#4E7D2C' : ['#EE5235', '#F7B9CF', '#FFC845'][Math.floor(rand() * 3)]);
      }
    }
    // outside: the special on a board, a plant
    var side = -flip;
    if (shop.special && lit) {
      var bx = winX + side * (winW / 2 - 0.45);
      k.box(0.86, 1.2, 0.05, bx, 0.6, 1.88, '#B98A55', { rx: -0.2 }); k.box(0.8, 1.14, 0.05, bx, 0.58, 1.52, '#9A6E3E', { rx: 0.2 });
      q.add(R.board, 0.82, 1.148, bx, 0.605, 1.911, -0.2, 0, 0);
    }
    var tx = shop.special && lit ? winX - side * 0.5 : winX + side * (winW / 2 - 0.3);
    k.put(new T.CylinderGeometry(0.24, 0.17, 0.42, 14), tx, 0.21, 0.62, '#A65B3A'); k.put(new T.CylinderGeometry(0.26, 0.26, 0.07, 14), tx, 0.42, 0.62, '#B96B48');
    for (i = 0; i < 9; i++) { var a = i * 2.4, rr = 0.03 + i * 0.016; k.put(new T.IcosahedronGeometry(0.17 - i * 0.006, 1), tx + Math.cos(a) * rr, 0.58 + i * 0.06, 0.62 + Math.sin(a) * rr, i % 2 ? '#5E8F3A' : '#4A7A33'); }
    g.add(k.mesh(mats.body));
    var tex = atlas(T, shop, redraw), pm = new T.MeshStandardMaterial({ map: tex, roughness: 0.75, emissive: 0xffffff, emissiveMap: tex, emissiveIntensity: 0.16 });
    var pics = q.mesh(pm); pics.receiveShadow = true; g.add(pics);
    if (lit) { var glow = new T.Mesh(new T.PlaneGeometry(W - 0.5, 2.7), mats.glow); glow.position.set(0, 1.45, -1.5); g.add(glow); }
    if (!shut) { var glass = new T.Mesh(new T.PlaneGeometry(winW, 1.98), mats.glass); glass.position.set(winX, 1.62, 0.01); g.add(glass); }
    // the swinging sign over the door
    var hang = new T.Group(); hang.position.set(doorX - flip * 0.1, 4.6, 0.62);
    var kb = Kit(T); kb.box(0.05, 0.05, 1.0, 0, 0.04, -0.12, INK); g.add(place(kb.mesh(mats.body), hang.position));
    var ks = Kit(T); ks.soft(0.64, 0.64, 0.07, 0.06, 0, -0.42, 0, awn); ks.box(0.02, 0.14, 0.02, -0.2, -0.04, 0, INK); ks.box(0.02, 0.14, 0.02, 0.2, -0.04, 0, INK);
    var qs = quads(T); qs.add(R.blade, 0.52, 0.52, 0, -0.42, 0.04); qs.add(R.blade, 0.52, 0.52, 0, -0.42, -0.04, 0, Math.PI, 0);
    hang.add(ks.mesh(mats.body)); hang.add(qs.mesh(pm)); hang.rotation.y = -flip * 0.5; g.add(hang);
    var hit = new T.Mesh(new T.BoxGeometry(W, H, 2.4), mats.none); hit.position.set(0, H / 2, 0.6); hit.userData.id = shop.id; g.add(hit);
    return { group: g, W: W, H: H, hang: hang, hit: hit, phase: rand() * 6, lit: lit };
  }
  function place(o, p) { o.position.copy(p); return o; }

  function ground(T, k, x0, x1, single) {
    var w = x1 - x0, c = (x0 + x1) / 2;
    k.soft(w, 0.2, 3.3, 0.06, c, -0.1, 1.35, '#E6D8C3'); k.soft(w, 0.16, 0.22, 0.05, c, -0.12, 3.06, '#CDBCA3');
    for (var x = x0 + 0.6; x < x1 - 0.3; x += 1.1) k.box(0.025, 0.012, 3.0, x, 0.003, 1.4, '#D3C2A8');
    k.box(w - 0.1, 0.012, 0.025, c, 0.003, 1.9, '#D3C2A8');
    if (!single) {
      k.box(w, 0.1, 3.4, c, -0.26, 4.8, '#8C8698');
      for (x = x0 + 1.2; x < x1 - 1; x += 2.6) k.box(1.2, 0.012, 0.13, x, -0.2, 5.1, '#EDE6DA');
    }
  }
  function lamp(T, k, x) {
    k.put(new T.CylinderGeometry(0.16, 0.2, 0.3, 12), x, 0.15, 2.62, INK); k.put(new T.CylinderGeometry(0.05, 0.07, 3.3, 10), x, 1.8, 2.62, INK);
    k.put(new T.CylinderGeometry(0.2, 0.12, 0.42, 8), x, 3.62, 2.62, '#FFE9B0'); k.put(new T.ConeGeometry(0.28, 0.2, 8), x, 3.93, 2.62, INK);
  }
  function tree(T, k, x, n) {
    k.put(new T.CylinderGeometry(0.13, 0.2, 2.6, 9), x, 1.3, 0.9, '#8A5A34'); k.put(new T.CylinderGeometry(0.62, 0.62, 0.06, 18), x, 0.03, 0.9, '#8A6A48');
    [[0, 3.5, 0, 1.15], [0.75, 3.1, 0.15, 0.75], [-0.7, 3.05, 0.1, 0.8], [0.15, 4.35, -0.1, 0.8], [0.1, 2.9, 0.6, 0.65]].forEach(function (b, i) {
      k.put(new T.IcosahedronGeometry(b[3], 2), x + b[0], b[1] + (n % 2) * 0.25, 0.9 + b[2], (i + n) % 2 ? '#7FA653' : '#6B9345');
    });
  }
  function bench(k, x) {
    [0, 0.17, 0.34].forEach(function (d) { k.soft(1.5, 0.06, 0.13, 0.02, x, 0.48, 2.2 + d, '#B98A55'); });
    [-0.6, 0.6].forEach(function (d) { k.box(0.07, 0.46, 0.42, x + d, 0.23, 2.37, INK); });
  }

  function build(state, on) {
    return function (ctx) {
      var T = ctx.THREE, sc = ctx.scene, cam = ctx.camera, r = ctx.renderer, world = null, shops = [], look = 0, aim = 0, sun, drag = null, h2 = new T.Vector3();
      r.shadowMap.enabled = true; r.shadowMap.type = T.PCFSoftShadowMap; r.shadowMap.autoUpdate = false;
      r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.12;
      var night = !!state.data.night; ctx.el.classList.toggle('s3-night', night);   // evening: moonlight, street lamps on, open shops shine
      sc.add(night ? new T.HemisphereLight(0xA9B8F0, 0x6B5A6E, 1.05) : new T.HemisphereLight(0xFFF6E8, 0xD8B796, 1.55));
      sun = new T.DirectionalLight(night ? 0xAFC0FF : 0xFFE3B8, night ? 0.9 : 2.7); sun.castShadow = true; sun.shadow.mapSize.set(ctx.small ? 1024 : 2048, 1024); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sc.add(sun, sun.target);
      var rim = new T.DirectionalLight(0xBFD4FF, 0.7); rim.position.set(-8, 5, 6); sc.add(rim);
      var mats = { body: new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.82 }), none: new T.MeshBasicMaterial({ visible: false }), glow: new T.MeshBasicMaterial({ color: 0xFFDF9E }),
        glass: new T.MeshStandardMaterial({ color: 0xDDF0F6, transparent: true, opacity: 0.13, roughness: 0.05, metalness: 0.2, depthWrite: false }) };
      function redraw() { if (state.handle) state.handle.redraw(); }
      function fill() {
        if (world) { sc.remove(world); world.traverse(function (o) { if (o.geometry) o.geometry.dispose(); if (o.material && o.material.map) { o.material.map.dispose(); o.material.dispose(); } }); }
        world = new T.Group(); sc.add(world); ctx.pickables.length = 0; shops = [];
        var x = 0, kit = Kit(T), list = state.data.shops, single = state.data.single;
        var last = '';
        list.forEach(function (s, i) {
          var c = s.color; if (c === last) c = 'g' + ((+String(c).slice(1) || 1) + 2) % 8; if (c === 'g0') c = 'g8'; last = c;   // two neighbours never share a colour
          var f = front(T, mats, Object.assign({}, s, { color: c }), redraw); x += f.W / 2; f.x = x; f.group.position.set(x, 0, single ? 0 : (hash(s.name) % 3) * -0.09); x += f.W / 2 + 0.06;
          if (!single && i % 3 === 0 && i < list.length - 1) { lamp(T, kit, f.x + f.W / 2); if (night) { var pl = new T.PointLight(0xFFC477, 26, 11, 1.7); pl.position.set(f.x + f.W / 2, 3.5, 3.1); world.add(pl); var bulb = new T.Mesh(new T.SphereGeometry(0.25, 12, 8), mats.glow); bulb.position.set(f.x + f.W / 2, 3.62, 2.62); world.add(bulb); } } if (!single && i % 3 === 1) bench(kit, f.x);
          world.add(f.group); shops.push(f); ctx.pickables.push(f.hit);
        });
        ground(T, kit, -(single ? 0.5 : 9), x + (single ? 0.5 : 9), single);
        if (!single) [-1.5, -4.4, x + 1.5, x + 4.4].forEach(function (tx, n) { tree(T, kit, tx, n); });
        world.add(kit.mesh(mats.body));
        var mid = x / 2, half = x / 2 + 3; sun.position.set(mid + 6, 12, 11); sun.target.position.set(mid, 0, 0);
        var c = sun.shadow.camera; c.left = -half; c.right = half; c.top = 12; c.bottom = -6; c.near = 1; c.far = 40; c.updateProjectionMatrix(); r.shadowMap.needsUpdate = true;
        state.i = Math.max(0, Math.min(state.i, shops.length - 1)); aim = shops.length ? shops[state.i].x : 0; look = ctx.started ? look : aim; ctx.started = true;
      }
      function frameCam() {
        var a = cam.aspect, single = state.data.single, need = single ? 6.1 : (a < 0.9 ? 5.6 : 6.6), t = Math.tan(cam.fov * Math.PI / 360);
        var d = Math.max(need / 2 / t, (single ? 5.6 : 5.4) / 2 / (t * a)) + 1.2, up = need / 2 - 0.45;
        cam.position.set(look + (single ? 1.7 : d * 0.1), up + (single ? 0.5 : 0.7), d); cam.lookAt(look, up - 0.1, 0);
      }
      function limit(v) { return shops.length ? Math.max(shops[0].x, Math.min(shops[shops.length - 1].x, v)) : 0; }
      function nearest() { var b = 0; shops.forEach(function (s, i) { if (Math.abs(s.x - aim) < Math.abs(shops[b].x - aim)) b = i; }); return b; }
      function report() { var n = nearest(); if (n !== state.i) { state.i = n; if (on.onFocus) on.onFocus(n); } }
      var el = ctx.el;
      function down(e) { if (state.data.single || e.target.closest('a,button')) return; drag = { x: e.clientX, aim: aim, moved: false }; }
      function move(e) { if (!drag) return; var dx = e.clientX - drag.x; if (Math.abs(dx) > 6) drag.moved = true; if (drag.moved) { aim = limit(drag.aim - dx * 0.016); if (ctx.still) { look = aim; frameCam(); redraw(); } report(); } }
      function up() { if (drag && drag.moved) { state.dragged = Date.now(); aim = shops[state.i].x; if (ctx.still) { look = aim; frameCam(); redraw(); } } drag = null; }
      if (!state.data.single) { el.addEventListener('pointerdown', down); window.addEventListener('pointermove', move); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up); }
      state.fill = function () { fill(); frameCam(); redraw(); };
      state.go = function (i) { if (!shops.length) return; state.i = Math.max(0, Math.min(shops.length - 1, i)); aim = shops[state.i].x; if (ctx.still) { look = aim; frameCam(); } redraw(); if (on.onFocus) on.onFocus(state.i); };
      fill();
      return {
        frame: function (t, dt) {
          look += (aim - look) * Math.min(1, dt * 4.5); if (Math.abs(aim - look) < 0.002) look = aim;
          frameCam();
          for (var i = 0; i < shops.length; i++) shops[i].hang.rotation.x = Math.sin(t * 1.3 + shops[i].phase) * 0.055;
        },
        resize: frameCam,
        pick: function (o) { if (Date.now() - (state.dragged || 0) > 250 && on.onPick) on.onPick(o.userData.id); },
        dispose: function () { el.removeEventListener('pointerdown', down); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up); }
      };
    };
  }

  window.msStreet = {
    mount: function (el, json, on) {
      var state = { data: JSON.parse(json), i: 0 };
      on = on || {};
      if (!window.ND || !state.data.shops.length) return null;
      state.i = state.data.start || 0;
      state.handle = window.ND.stage(el, { fov: 30, camera: [0, 3, 12], look: [0, 2.6, 0], build: build(state, on) });
      return {
        go: function (i) { if (state.go) state.go(i); else { state.i = Math.max(0, Math.min(state.data.shops.length - 1, i)); if (on.onFocus) on.onFocus(state.i); } },
        step: function (n) { this.go(state.i + n); },
        focus: function () { return state.i; },
        set: function (j) { var d = JSON.parse(j); if (!d.shops.length) return; state.data = d; if (state.fill) state.fill(); },
        dispose: function () { if (state.handle) state.handle.dispose(); }
      };
    }
  };

  // Open every place's special and hours: the example street on the landing page. Invented shops, always labelled so.
  window.msStreet.example = { start: 2, shops: [
    { id: 'x1', name: 'Example Books', emoji: '📚', color: 'g4', tone: 'closed', label: 'Closed · opens 11:00', special: '', items: [{ emoji: '📙', color: 'g3' }, { emoji: '📖', color: 'g5' }] },
    { id: 'x2', name: 'Example Flowers', emoji: '💐', color: 'g6', tone: 'open', label: 'Open · closes 20:00', special: 'Tulips, ten for $9', items: [{ emoji: '🌷', color: 'g6' }, { emoji: '🪴', color: 'g7' }, { emoji: '🌻', color: 'g3' }] },
    { id: 'x3', name: 'Example Bakery', emoji: '🥖', color: 'g1', tone: 'open', label: 'Open · closes 18:00', special: 'Cardamom buns out at 3 pm', items: [{ emoji: '🍞', color: 'g8' }, { emoji: '🥐', color: 'g3' }, { emoji: '🥧', color: 'g1' }] },
    { id: 'x4', name: 'Example Bikes', emoji: '🚲', color: 'g2', tone: 'soon', label: 'Closing soon · 17:30', special: 'Inner tubes, all sizes', items: [{ emoji: '🚲', color: 'g5' }, { emoji: '🔔', color: 'g3' }, { emoji: '🧰', color: 'g1' }] },
    { id: 'x5', name: 'Example Records', emoji: '🎧', color: 'g5', tone: 'open', label: 'Open · closes 21:00', special: '', items: [{ emoji: '💿', color: 'g4' }, { emoji: '📻', color: 'g8' }, { emoji: '🎷', color: 'g3', sold: true }] },
    { id: 'x6', name: 'Example Cheese', emoji: '🧀', color: 'g3', tone: 'closed', label: 'Closed · opens Tue 9:00', special: '', items: [{ emoji: '🧀', color: 'g3' }] }] };
})();
