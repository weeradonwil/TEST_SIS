(() => {
  const panel = document.querySelector('.login-wait');
  if (!panel) return;
  const deadline = Date.now() + Number(panel.dataset.seconds) * 1000;
  const timer = panel.querySelector('[role="timer"]');
  const pad = n => String(n).padStart(2, '0');
  function tick() {
    const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    timer.textContent = pad(Math.floor(seconds / 60)) + ':' + pad(seconds % 60);
    if (seconds === 0) {
      clearInterval(interval);
      // Fetch a fresh CSRF token even after a 30-minute wait. Never replay the POST.
      window.location.replace(panel.dataset.url);
    }
  }
  const interval = setInterval(tick, 500);
  document.addEventListener('visibilitychange', tick);
})();
