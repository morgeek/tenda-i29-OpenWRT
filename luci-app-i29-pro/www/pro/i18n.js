(function (w) {
  'use strict';

  var KEY = 'i29_lang';
  var LANGS = ['en', 'fr', 'de', 'es'];
  var DICT = w.I29_I18N_DICTS || {};

  function norm(code) {
    if (!code) return 'en';
    var c = String(code).toLowerCase().slice(0, 2);
    return LANGS.indexOf(c) !== -1 ? c : 'en';
  }

  function detectLang() {
    try {
      var saved = w.localStorage.getItem(KEY);
      if (saved && LANGS.indexOf(saved) !== -1) return saved;
    } catch (e) {}
    return norm(w.navigator && (w.navigator.language || (w.navigator.languages && w.navigator.languages[0])));
  }

  var cur = detectLang();
  document.documentElement.lang = cur;

  function setLang(code) {
    cur = norm(code);
    document.documentElement.lang = cur;
    try { w.localStorage.setItem(KEY, cur); } catch (e) {}
    return cur;
  }

  // '_ow' on Linux 6.12: a text with that suffix replaces the stock system's.
  var variant = '';
  function setVariant(v) { variant = v || ''; }

  function t(key, vars) {
    var d = DICT[cur] || DICT.en;
    if (variant && DICT.en[key + variant] != null) key += variant;
    var s = (d && d[key] != null) ? d[key] : (DICT.en[key] != null ? DICT.en[key] : key);
    if (!vars) return s;
    return String(s).replace(/\{(\w+)\}/g, function (_, k) {
      return vars[k] != null ? String(vars[k]) : '';
    });
  }

  function applyDom(root) {
    var r = root || document;
    r.querySelectorAll('[data-i18n]').forEach(function (el) {
      el.textContent = t(el.getAttribute('data-i18n'));
    });
    r.querySelectorAll('[data-i18n-placeholder]').forEach(function (el) {
      el.setAttribute('placeholder', t(el.getAttribute('data-i18n-placeholder')));
    });
    r.querySelectorAll('[data-i18n-title]').forEach(function (el) {
      el.setAttribute('title', t(el.getAttribute('data-i18n-title')));
    });
    r.querySelectorAll('[data-i18n-aria]').forEach(function (el) {
      el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria')));
    });
    document.title = t('page_title');
  }

  w.I29_I18N = {
    LANGS: LANGS,
    STORAGE_KEY: KEY,
    detectLang: detectLang,
    getLang: function () { return cur; },
    setLang: setLang,
    setVariant: setVariant,
    t: t,
    applyDom: applyDom
  };
})(window);
