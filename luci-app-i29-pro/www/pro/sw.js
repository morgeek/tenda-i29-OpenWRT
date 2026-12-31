/* Service Worker for i29 Pro PWA */
'use strict';

var CACHE = 'i29pro-v4.2.17';
var ASSETS = ['./', 'index.html', 'style.css', 'theme-init.js', 'i18n-en.js', 'i18n-fr.js', 'i18n-de.js', 'i18n-es.js', 'i18n.js', 'utils.js', 'qr.js', 'charts.js', 'topology.js', 'homeassistant.js', 'cmdk_wizard.js', 'alerts.js', 'clients.js', 'wifi.js', 'network.js', 'security.js', 'system.js', 'overview.js', 'rf_tools.js', 'ext_parity.js', 'forms.js', 'sec_tools.js', 'app.js', 'manifest.json', 'icon.svg'];
// Absolute paths of the app shell; nothing else is ever cached.
var ASSET_PATHS = ASSETS.map(function (a) { return new URL(a, self.registration.scope).pathname; });

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(ASSETS); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    return Promise.all(ks.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

/*
 * Network-first for the app shell, cache only as an offline fallback (router
 * rebooting/unreachable). On a LAN the extra round-trip is negligible, and a firmware
 * upgrade is picked up on the very next load instead of serving the previous
 * app.js/i18n.js (possibly mixed versions) until a second reload.
 * Authenticated endpoints (/ubus, /cgi-bin/) are never handled here.
 */
self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (ASSET_PATHS.indexOf(url.pathname) === -1) return;
  e.respondWith(
    fetch(req).then(function (resp) {
      if (resp && resp.ok && resp.type === 'basic') {
        var copy = resp.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
      }
      return resp;
    }).catch(function () {
      return caches.match(req, { ignoreSearch: true }).then(function (cached) {
        return cached || Response.error();
      });
    })
  );
});
