(function () {
  'use strict';
  if (window.top !== window.self) {
    try { window.top.location = window.self.location; } catch (e) {}
  }
  try {
    var m = document.querySelector('meta[name="color-scheme"]');
    if (m) m.content = localStorage.getItem('color-scheme') || 'light dark';
  } catch (e) {}
})();
