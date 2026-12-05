(function () {
  var overlay = document.getElementById('loading-overlay');
  function showLoader() { if (overlay) overlay.classList.add('show'); }

  // Loading indicator on every valid form submit (opt out with data-no-loader).
  document.querySelectorAll('form:not([data-no-loader])').forEach(function (form) {
    form.addEventListener('submit', function () {
      if (form.checkValidity && !form.checkValidity()) return;
      showLoader();
    });
  });
  window.addEventListener('pageshow', function () { if (overlay) overlay.classList.remove('show'); });

  // Auto-dismiss success/info alerts.
  setTimeout(function () {
    document.querySelectorAll('.alert.auto-dismiss').forEach(function (el) {
      if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close();
    });
  }, 6000);

  // Browser geolocation (no maps, no external APIs).
  var errorText = {
    1: 'Location permission was denied. Please enter your coordinates manually below.',
    2: 'Your location could not be determined. Please enter your coordinates manually below.',
    3: 'Location request timed out. Please try again or enter coordinates manually.'
  };

  function setStatus(sel, text, kind) {
    var el = sel ? document.querySelector(sel) : null;
    if (!el) return;
    el.className = 'small mt-2 text-' + (kind || 'muted');
    el.textContent = text;
  }

  function locate(btn) {
    var statusSel = btn.dataset.status;
    if (!navigator.geolocation) {
      setStatus(statusSel, 'Your browser does not support GPS. Please enter coordinates manually.', 'danger');
      return;
    }
    setStatus(statusSel, 'Detecting your location…', 'muted');
    btn.disabled = true;
    navigator.geolocation.getCurrentPosition(function (pos) {
      var lat = pos.coords.latitude.toFixed(6), lon = pos.coords.longitude.toFixed(6);
      document.querySelector(btn.dataset.lat).value = lat;
      document.querySelector(btn.dataset.lon).value = lon;
      setStatus(statusSel, 'Location found: ' + lat + ', ' + lon, 'success');
      btn.disabled = false;
      if (btn.dataset.submit) { showLoader(); document.querySelector(btn.dataset.submit).submit(); }
    }, function (err) {
      btn.disabled = false;
      setStatus(statusSel, errorText[err.code] || errorText[2], 'danger');
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  }

  document.querySelectorAll('.js-gps').forEach(function (btn) {
    btn.addEventListener('click', function () { locate(btn); });
  });
  var auto = document.querySelector('.js-gps[data-auto="1"]');
  if (auto) locate(auto);
})();
