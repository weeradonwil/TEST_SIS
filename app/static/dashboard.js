(() => {
  const dashboard = document.querySelector('.dashboard');
  const indicator = document.getElementById('dashboardLive');
  const refreshButton = document.getElementById('refreshDash');
  let panels = document.getElementById('dashboardPanels');
  let current;

  function placePoints(container) {
    container.querySelectorAll('.plot-zone').forEach(zone => {
      zone.style.setProperty('--y', (100 * Number(zone.dataset.y) / 160) + '%');
      zone.classList.toggle('near-top', Number(zone.dataset.y) < 80);
    });
  }
  placePoints(panels);
  if (!window.bootstrap) {
    document.querySelectorAll('.alert .btn-close').forEach(button => {
      button.addEventListener('click', () => button.closest('.alert').remove());
    });
  }

  async function refresh(period = panels.dataset.period, manual = false) {
    if (current) {
      if (!manual) return;
      current.abort();
    }
    const request = new AbortController();
    current = request;
    const timeout = setTimeout(() => request.abort(), 12000);
    const url = new URL(dashboard.dataset.metrics, location.origin);
    url.search = new URLSearchParams({fragment: '1', period});
    indicator.classList.remove('is-error');
    indicator.textContent = 'กำลังอัปเดตข้อมูล…';
    dashboard.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(url, {signal: request.signal, credentials: 'same-origin'});
      if (response.status === 401 || response.status === 403) {
        location.reload();
        return;
      }
      if (!response.ok) throw new Error();
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const updated = doc.getElementById('dashboardPanels');
      if (!updated || updated.dataset.period !== period) throw new Error();
      if (current !== request) return;
      panels.querySelectorAll('details[open]').forEach(item => {
        const replacement = doc.getElementById(item.id);
        if (replacement) replacement.open = true;
      });
      const focus = document.activeElement;
      const oldControls = [...panels.querySelectorAll('a,summary,.plot-zone')];
      const nextFocus = [...updated.querySelectorAll('a,summary,.plot-zone')][oldControls.indexOf(focus)];
      placePoints(updated);
      panels.replaceWith(updated);
      panels = updated;
      if (nextFocus && nextFocus.getAttribute('href') === focus.getAttribute('href'))
        nextFocus.focus({preventScroll: true});
      if (manual) {
        const page = new URL(location.href);
        page.searchParams.set('period', period);
        history.replaceState(null, '', page);
      }
      indicator.textContent = 'อัปเดต ' + panels.dataset.updated + ' น. · ทุก 30 วินาที';
    } catch {
      if (current !== request) return;
      indicator.classList.add('is-error');
      indicator.textContent = 'อัปเดตไม่สำเร็จ · แสดงข้อมูลเดิม';
    } finally {
      clearTimeout(timeout);
      if (current === request) {
        dashboard.removeAttribute('aria-busy');
        current = null;
      }
    }
  }

  dashboard.addEventListener('click', event => {
    const link = event.target.closest('.dash-periods a');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    refresh(link.dataset.period, true);
  });
  refreshButton.addEventListener('click', () => refresh(panels.dataset.period, true));
  setInterval(() => {
    if (!document.hidden) refresh();
  }, 30000);
})();
