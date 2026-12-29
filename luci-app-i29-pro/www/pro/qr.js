(function (w) {
  'use strict';

  // ISO/IEC 18004 Byte-mode EC-L QR Code SVG Generator (Versions 1-10)
  function makeQrSvg(text) {
    var utf8 = unescape(encodeURIComponent(text));
    var bytes = [];
    for (var i = 0; i < utf8.length; i++) bytes.push(utf8.charCodeAt(i) & 255);
    var SPEC = [
      [1, 26, 1, 19, 0, 0, 7], [2, 44, 1, 34, 0, 0, 10], [3, 70, 1, 55, 0, 0, 15],
      [4, 100, 1, 80, 0, 0, 20], [5, 134, 1, 108, 0, 0, 26], [6, 172, 2, 68, 0, 0, 18],
      [7, 196, 2, 78, 0, 0, 20], [8, 242, 2, 97, 0, 0, 24], [9, 292, 2, 116, 0, 0, 30],
      [10, 346, 2, 68, 2, 69, 18]
    ];
    var ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
    var VERBITS = { 7: 0x07c94, 8: 0x085bc, 9: 0x09a99, 10: 0x0a4d3 };
    var sp = null;
    for (var si = 0; si < SPEC.length; si++) {
      var c = SPEC[si], dc = c[2] * c[3] + c[4] * c[5], ov = c[0] >= 10 ? 3 : 2;
      if (bytes.length <= dc - ov) { sp = c; break; }
    }
    if (!sp) return null;
    var ver = sp[0], sz = ver * 4 + 17, dataCap = sp[2] * sp[3] + sp[4] * sp[5], ecLen = sp[6];
    var bits = [], pushBits = function (val, len) { for (var b = len - 1; b >= 0; b--) bits.push((val >> b) & 1); };
    pushBits(4, 4); pushBits(bytes.length, ver >= 10 ? 16 : 8);
    bytes.forEach(function (b) { pushBits(b, 8); });
    for (var t0 = 0; t0 < 4 && bits.length < dataCap * 8; t0++) bits.push(0);
    while (bits.length % 8) bits.push(0);
    var cws = [];
    for (var ci = 0; ci < bits.length; ci += 8) {
      var v = 0; for (var bi = 0; bi < 8; bi++) v = (v << 1) | bits[ci + bi];
      cws.push(v);
    }
    for (var pi = 0; cws.length < dataCap; pi++) cws.push(pi % 2 === 0 ? 0xec : 0x11);
    var EXP = new Array(512), LOG = new Array(256), x = 1;
    for (var g = 0; g < 255; g++) { EXP[g] = EXP[g + 255] = x; LOG[x] = g; x = (x << 1) ^ (x & 128 ? 0x11d : 0); }
    var gfMul = function (a, b) { return (a && b) ? EXP[LOG[a] + LOG[b]] : 0; };
    var gen = [1];
    for (var gi = 0; gi < ecLen; gi++) {
      var ng = new Array(gen.length + 1);
      for (var k0 = 0; k0 < ng.length; k0++) ng[k0] = 0;
      for (var k1 = 0; k1 < gen.length; k1++) { ng[k1] ^= gen[k1]; ng[k1 + 1] ^= gfMul(gen[k1], EXP[gi]); }
      gen = ng;
    }
    var rsRem = function (blk) {
      var rem = blk.slice(); for (var rz = 0; rz < ecLen; rz++) rem.push(0);
      for (var ri = 0; ri < blk.length; ri++) {
        var f = rem[ri]; if (!f) continue;
        for (var rj = 0; rj < gen.length; rj++) rem[ri + rj] ^= gfMul(gen[rj], f);
      }
      return rem.slice(blk.length);
    };
    var dBlks = [], eBlks = [], off = 0;
    for (var b1 = 0; b1 < sp[2]; b1++) { var bk1 = cws.slice(off, off + sp[3]); off += sp[3]; dBlks.push(bk1); eBlks.push(rsRem(bk1)); }
    for (var b2 = 0; b2 < sp[4]; b2++) { var bk2 = cws.slice(off, off + sp[5]); off += sp[5]; dBlks.push(bk2); eBlks.push(rsRem(bk2)); }
    var fin = [];
    for (var dIdx = 0; dIdx < Math.max(sp[3], sp[5]); dIdx++) dBlks.forEach(function (bk) { if (dIdx < bk.length) fin.push(bk[dIdx]); });
    for (var eIdx = 0; eIdx < ecLen; eIdx++) eBlks.forEach(function (eb) { fin.push(eb[eIdx]); });
    var m = [], func = [];
    for (var r0 = 0; r0 < sz; r0++) { m.push(new Array(sz)); func.push(new Array(sz)); }
    var setMod = function (r, c, val, isF) { if (r >= 0 && r < sz && c >= 0 && c < sz) { m[r][c] = val ? 1 : 0; if (isF) func[r][c] = 1; } };
    var drawFinder = function (r0, c0) {
      for (var dr = -1; dr <= 7; dr++) for (var dc = -1; dc <= 7; dc++) {
        var on = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6 && (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setMod(r0 + dr, c0 + dc, on, true);
      }
    };
    drawFinder(0, 0); drawFinder(0, sz - 7); drawFinder(sz - 7, 0);
    var ac = ALIGN[ver - 1];
    for (var ar = 0; ar < ac.length; ar++) for (var aci = 0; aci < ac.length; aci++) {
      var cr = ac[ar], cc = ac[aci];
      if ((cr <= 8 && cc <= 8) || (cr <= 8 && cc >= sz - 9) || (cr >= sz - 9 && cc <= 8)) continue;
      for (var dr2 = -2; dr2 <= 2; dr2++) for (var dc2 = -2; dc2 <= 2; dc2++) {
        setMod(cr + dr2, cc + dc2, Math.max(Math.abs(dr2), Math.abs(dc2)) !== 1, true);
      }
    }
    for (var ti = 8; ti < sz - 8; ti++) { setMod(6, ti, ti % 2 === 0, true); setMod(ti, 6, ti % 2 === 0, true); }
    setMod(sz - 8, 8, 1, true);
    for (var fi = 0; fi < 15; fi++) func[fi < 6 ? fi : (fi < 8 ? fi + 1 : sz - 15 + fi)][8] = func[8][fi < 8 ? sz - 1 - fi : (fi < 9 ? 7 : 14 - fi)] = 1;
    if (VERBITS[ver]) {
      var vb = VERBITS[ver];
      for (var vi = 0; vi < 18; vi++) {
        var von = (vb >> vi) & 1, vr = Math.floor(vi / 3), vc = sz - 11 + (vi % 3);
        setMod(vr, vc, von, true); setMod(vc, vr, von, true);
      }
    }
    var bitIdx = 0, totalBits = fin.length * 8, up = true;
    for (var col = sz - 1; col >= 1; col -= 2) {
      if (col === 6) col--;
      for (var step = 0; step < sz; step++) {
        var row = up ? (sz - 1 - step) : step;
        for (var dx = 0; dx < 2; dx++) {
          var cc2 = col - dx;
          if (!func[row][cc2]) {
            var db = (bitIdx < totalBits) ? ((fin[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1) : 0;
            bitIdx++;
            setMod(row, cc2, db ^ ((row + cc2) % 2 === 0 ? 1 : 0), false);
          }
        }
      }
      up = !up;
    }
    var FMT = 0x77c4; // EC_L + mask 0
    for (var f0 = 0; f0 < 15; f0++) {
      var fBit = (FMT >> f0) & 1;
      setMod(f0 < 6 ? f0 : (f0 < 8 ? f0 + 1 : sz - 15 + f0), 8, fBit, true);
      setMod(8, f0 < 8 ? sz - 1 - f0 : (f0 < 9 ? 7 : 14 - f0), fBit, true);
    }
    var qz = 4, full = sz + qz * 2, dStr = '', ns = 'http://www.w3.org/2000/svg';
    for (var ry = 0; ry < sz; ry++) for (var rx = 0; rx < sz; rx++) {
      if (m[ry][rx]) dStr += 'M' + (rx + qz) + ',' + (ry + qz) + 'h1v1h-1z';
    }
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + full + ' ' + full);
    svg.setAttribute('role', 'img');
    var bg = document.createElementNS(ns, 'rect');
    bg.setAttribute('width', String(full)); bg.setAttribute('height', String(full)); bg.setAttribute('fill', '#fff');
    var pathEl = document.createElementNS(ns, 'path');
    pathEl.setAttribute('d', dStr); pathEl.setAttribute('fill', '#000');
    svg.appendChild(bg); svg.appendChild(pathEl);
    return svg;
  }
  function wifiQrUri(ssid, key) {
    var esc = function (s) { return String(s || '').replace(/([\\;,:"])/g, '\\$1'); };
    if (!key) return 'WIFI:T:nopass;S:' + esc(ssid) + ';;';
    return 'WIFI:T:WPA;S:' + esc(ssid) + ';P:' + esc(key) + ';;';
  }


  w.I29_QR = { makeQrSvg: makeQrSvg, wifiQrUri: wifiQrUri };
})(window);
