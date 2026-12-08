(() => {
  'use strict';
  // This bridge belongs only to the related-app buttons on Android.
  if (!/Android/i.test(navigator.userAgent)) return;
  const fallback = 'https://play.google.com/store/apps/details?id=com.shihoshoshipass.app';
  const intent = 'intent://related-app/shihoshoshi#Intent;scheme=gyoseishoshipass-store;'
    + 'package=com.gyoseishoshipass.app;S.browser_fallback_url=' + encodeURIComponent(fallback) + ';end';
  document.querySelectorAll('.pass-related-nav a[href], .pass-related-footer a[href]').forEach(link => {
    if (link.getAttribute('href') !== 'https://shihoshoshipass.com/') return;
    link.href = intent;
    link.removeAttribute('target');
    link.textContent = '司法書士PASSへ（Google Play）';
  });
})();
