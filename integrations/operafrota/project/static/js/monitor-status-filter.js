(() => {
  document.querySelectorAll('[data-monitor-status-filter]').forEach((details) => {
    const summary = details.querySelector('summary');
    const panel = details.querySelector('.monitor-status-panel');
    const search = details.querySelector('[data-status-search]');
    const options = [...details.querySelectorAll('[data-status-option]')];
    const empty = details.querySelector('[data-status-empty]');
    if (!summary || !panel || !search) return;
    summary.setAttribute('aria-expanded', String(details.open));

    const normalize = (value) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR');
    details.querySelector('[data-status-search-field]').hidden = false;
    panel.style.transform = 'none';

    function position() {
      if (!details.open) return;
      const margin = 12;
      const rect = summary.getBoundingClientRect();
      const width = Math.min(320, window.innerWidth - margin * 2);
      panel.style.width = `${width}px`;
      const height = panel.getBoundingClientRect().height;
      const below = window.innerHeight - rect.bottom - margin - 6;
      const above = rect.top - margin - 6;
      const preferred = height <= below || below >= above ? rect.bottom + 6 : rect.top - height - 6;
      panel.style.left = `${Math.max(margin, Math.min(rect.left, window.innerWidth - width - margin))}px`;
      panel.style.top = `${Math.max(margin, Math.min(preferred, window.innerHeight - height - margin))}px`;
    }

    details.addEventListener('toggle', () => {
      summary.setAttribute('aria-expanded', String(details.open));
      if (details.open) {
        position();
        search.focus({ preventScroll: true });
      }
    });
    search.addEventListener('input', () => {
      const query = normalize(search.value.trim());
      options.forEach((option) => { option.hidden = !normalize(option.textContent).includes(query); });
      empty.hidden = options.length === 0 || options.some((option) => !option.hidden);
      position();
    });
    document.addEventListener('pointerdown', (event) => {
      if (details.open && !details.contains(event.target)) details.open = false;
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && details.open) {
        event.preventDefault();
        details.open = false;
        summary.focus({ preventScroll: true });
      }
    });
    details.addEventListener('focusout', () => {
      requestAnimationFrame(() => {
        if (details.open && !details.contains(document.activeElement)) details.open = false;
      });
    });
    window.addEventListener('resize', position);
    window.addEventListener('scroll', position, { capture: true, passive: true });
    position();
  });
})();
