(function (w) {
  'use strict';

  var OUI = {
    '00:17:f2':'Apple','28:cf:e9':'Apple','3c:22:fb':'Apple','a4:83:e7':'Apple','f0:18:98':'Apple',
    '00:1a:11':'Google','3c:5a:b4':'Google','54:60:09':'Google','f4:f5:d8':'Google',
    '00:1e:c0':'Microchip','24:0a:c4':'Espressif','30:ae:a4':'Espressif','7c:9e:bd':'Espressif','a4:cf:12':'Espressif','cc:50:e3':'Espressif',
    'b8:27:eb':'Raspberry Pi','dc:a6:32':'Raspberry Pi','e4:5f:01':'Raspberry Pi','2c:cf:67':'Raspberry Pi',
    '00:15:5d':'Microsoft','28:18:78':'Microsoft','00:1d:d8':'Microsoft',
    '00:16:3e':'Xen','00:50:56':'VMware','08:00:27':'VirtualBox',
    '00:1f:3b':'Intel','3c:97:0e':'Intel','8c:ec:4b':'Dell','00:14:22':'Dell','f8:b1:56':'Dell',
    '18:fe:34':'Espressif','48:3f:da':'Espressif','84:cc:a8':'Espressif',
    '10:c3:7b':'Asus','2c:fd:a1':'Asus','04:d4:c4':'Asus','00:11:32':'Synology',
    '14:eb:b6':'TP-Link','50:c7:bf':'TP-Link','b0:be:76':'TP-Link','c0:06:c3':'TP-Link',
    '58:d9:d5':'Tenda','c8:3a:35':'Tenda','04:95:e6':'Tenda',
    '74:83:c2':'Ubiquiti','fc:ec:da':'Ubiquiti','24:5a:4c':'Ubiquiti','f0:9f:c2':'Ubiquiti',
    '34:ce:00':'Xiaomi','64:cc:2e':'Xiaomi','78:11:dc':'Xiaomi','04:cf:8c':'Xiaomi',
    '24:f5:aa':'Samsung','34:23:ba':'Samsung','50:01:bb':'Samsung','94:35:0a':'Samsung','cc:07:ab':'Samsung',
    'b8:e9:37':'Sonos','5c:aa:fd':'Sonos','48:a6:b8':'Sonos',
    '44:65:0d':'Amazon','74:c2:46':'Amazon','f0:27:2d':'Amazon','fc:65:de':'Amazon',
    '00:04:4b':'Nvidia','48:b0:2d':'Nvidia','70:b3:d5':'IEEE',
    'a8:6b:ad':'Nintendo','e8:4e:ce':'Nintendo','00:09:bf':'Nintendo',
    '00:d9:d1':'Sony','28:0d:fc':'Sony','bc:60:a7':'Sony','f8:46:1c':'Sony'
  };

  function lookupVendor(mac, privateLabel) {
    if (!mac || mac.length < 8) return '';
    var prefix = mac.slice(0, 8).toLowerCase();
    if (OUI[prefix]) return OUI[prefix];
    var b0 = parseInt(mac.slice(0, 2), 16);
    if (!isNaN(b0) && (b0 & 2) !== 0) return privateLabel || 'Private MAC';
    return '';
  }

  function fmtClientHost(h) {
    var s = String(h || '').trim();
    if (!s || s === '-') return '';
    return (s.indexOf('.') === -1) ? (s + '.lan') : s;
  }

  function txDbmToPct(dbm, mn, mx) {
    mn = Number(mn); mx = Number(mx); dbm = Number(dbm);
    if (!(mx > mn)) return 100;
    return Math.max(10, Math.min(100, Math.round(10 + ((dbm - mn) * 90) / (mx - mn))));
  }

  function txPctToDbm(pct, mn, mx) {
    mn = Number(mn); mx = Number(mx);
    pct = Math.max(10, Math.min(100, Number(pct) || 100));
    if (!(mx > mn)) return Math.round(mx || mn || 14);
    return Math.max(mn, Math.min(mx, Math.round(mn + ((pct - 10) * (mx - mn)) / 90)));
  }

  function fmtBytes(b) {
    if (b == null) return '-';
    if (b >= 1073741824) return (b / 1073741824).toFixed(2) + ' GiB';
    if (b >= 1048576) return (b / 1048576).toFixed(1) + ' MiB';
    if (b >= 1024) return Math.round(b / 1024) + ' KiB';
    return b + ' B';
  }

  function fmtRate(mbps) {
    if (!mbps || mbps <= 0) return '0';
    if (mbps >= 0.05) return mbps.toFixed(1) + ' Mbps';
    return Math.round(mbps * 1000) + ' kbps';
  }

  function fmtDur(sec) {
    sec = Number(sec) || 0;
    var d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (d > 0) return d + 'd ' + h + 'h';
    if (h > 0) return h + 'h ' + m + 'm';
    if (m > 0) return m + 'm ' + s + 's';
    return s + 's';
  }

  function fmtLinkSpeed(mb) {
    return mb >= 1000 ? (mb / 1000) + ' Gb/s' : (mb || 0) + ' Mb/s';
  }

  function scoreRf(sig, snr, retryRate, txFailed) {
    var score = 100;
    if (sig < -78) score -= 35; else if (sig < -72) score -= 20; else if (sig < -65) score -= 8;
    if (snr > 0 && snr < 15) score -= 25; else if (snr > 0 && snr < 22) score -= 10;
    if (retryRate > 15) score -= 25; else if (retryRate > 5) score -= 12;
    if ((txFailed || 0) > 0) score -= 10;
    score = Math.max(0, Math.min(100, score));
    return { score: score, cls: score >= 80 ? 'badge-ok' : (score >= 55 ? 'badge-warn' : 'badge-bad') };
  }

  w.I29_UTILS = {
    OUI: OUI,
    lookupVendor: lookupVendor,
    fmtClientHost: fmtClientHost,
    txDbmToPct: txDbmToPct,
    txPctToDbm: txPctToDbm,
    fmtBytes: fmtBytes,
    fmtRate: fmtRate,
    fmtDur: fmtDur,
    fmtLinkSpeed: fmtLinkSpeed,
    scoreRf: scoreRf
  };
})(window);
