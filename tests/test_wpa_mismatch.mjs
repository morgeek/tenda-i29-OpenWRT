// Unit test for T232: warn when 2.4 GHz and 5 GHz share an SSID with different WPA modes.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = fs.readFileSync(new URL('../luci-app-i29-pro/www/pro/app.js', import.meta.url), 'utf8');
const normMatch = src.match(/function normalizePssidEnc\(enc\) \{[\s\S]*?\n  \}/);
const findMatch = src.match(/function findSsidWpaMismatch\(primarySsids\) \{[\s\S]*?\n  \}/);
assert.ok(normMatch && findMatch, 'helpers must exist in app.js');

const ctx = {};
vm.runInNewContext(normMatch[0] + '\n' + findMatch[0], ctx);
const { normalizePssidEnc, findSsidWpaMismatch } = ctx;

// Alias normalization
assert.equal(normalizePssidEnc('psk2'), 'psk2-aes');
assert.equal(normalizePssidEnc('psk2+ccmp'), 'psk2-aes');
assert.equal(normalizePssidEnc('sae-mixed'), 'psk3-mixed-aes');
assert.equal(normalizePssidEnc('sae'), 'psk3-aes');
assert.equal(normalizePssidEnc('open'), 'none');

// Warning cases
assert.deepEqual(
  { ...findSsidWpaMismatch({
    '24g': { ssid: 'Home', encryption: 'psk2', disabled: false },
    '5g': { ssid: 'Home', encryption: 'sae-mixed', disabled: false }
  }) },
  { ssid: 'Home', e24: 'psk2-aes', e5: 'psk3-mixed-aes' }
);
assert.deepEqual(
  { ...findSsidWpaMismatch({
    '24g': { ssid: 'Home', encryption: 'none', disabled: false },
    '5g': { ssid: 'Home', encryption: 'psk2-aes', disabled: false }
  }) },
  { ssid: 'Home', e24: 'none', e5: 'psk2-aes' }
);

// Non-warning cases
assert.equal(findSsidWpaMismatch(null), null);
assert.equal(findSsidWpaMismatch({
  '24g': { ssid: 'Home', encryption: 'psk2', disabled: false },
  '5g': { ssid: 'Home', encryption: 'psk2-aes', disabled: false }
}), null);
assert.equal(findSsidWpaMismatch({
  '24g': { ssid: 'Home', encryption: 'sae-mixed', disabled: false },
  '5g': { ssid: 'Home', encryption: 'psk3-mixed-aes', disabled: false }
}), null);
assert.equal(findSsidWpaMismatch({
  '24g': { ssid: 'Home-IoT', encryption: 'psk2', disabled: false },
  '5g': { ssid: 'Home', encryption: 'sae-mixed', disabled: false }
}), null);
assert.equal(findSsidWpaMismatch({
  '24g': { ssid: 'Home', encryption: 'psk2', disabled: true },
  '5g': { ssid: 'Home', encryption: 'sae-mixed', disabled: false }
}), null);
assert.equal(findSsidWpaMismatch({
  '24g': { ssid: '', encryption: 'psk2', disabled: false },
  '5g': { ssid: '', encryption: 'sae-mixed', disabled: false }
}), null);

// Confirm HTML banner and 4-locale keys exist
const html = fs.readFileSync(new URL('../luci-app-i29-pro/www/pro/index.html', import.meta.url), 'utf8');
assert.ok(html.includes('id="pssid-wpa-warn"') && html.includes('id="pssid-wpa-match-btn"'), 'banner markup missing');
const i18n = ['en', 'fr', 'de', 'es'].map((l) => fs.readFileSync(new URL(`../luci-app-i29-pro/www/pro/i18n-${l}.js`, import.meta.url), 'utf8')).join('\n');
assert.equal((i18n.match(/pssid_wpa_mismatch:/g) || []).length, 4, 'pssid_wpa_mismatch must exist in 4 locales');
assert.equal((i18n.match(/pssid_wpa_match_btn:/g) || []).length, 4, 'pssid_wpa_match_btn must exist in 4 locales');

console.log('test_wpa_mismatch: ALL OK');
