(() => {
  if (!window.bootstrap?.Tooltip) return;
  let active = null;

  document.querySelectorAll('[data-parts-history]').forEach((button) => {
    const tooltip = new window.bootstrap.Tooltip(button, {
      container: document.body,
      trigger: 'manual',
      html: false,
      animation: false,
      customClass: 'parts-history-tooltip',
      placement: 'top',
      fallbackPlacements: ['bottom', 'right', 'left'],
    });
    let hovered = false, tooltipHovered = false, focused = false, pinned = false;
    let timer;
    const close = () => {
      clearTimeout(timer);
      tooltip.hide();
      pinned = tooltipHovered = false;
      if (active?.button === button) active = null;
    };
    const show = () => {
      clearTimeout(timer);
      if (active?.button === button) return;
      active?.close();
      tooltip.show();
      active = {button, close};
    };
    const scheduleClose = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!hovered && !tooltipHovered && !focused && !pinned) close();
      }, 150);
    };
    button.addEventListener('pointerenter', () => { hovered = true; show(); });
    button.addEventListener('pointerleave', () => { hovered = false; scheduleClose(); });
    button.addEventListener('focus', () => { focused = true; show(); });
    button.addEventListener('blur', () => { focused = false; scheduleClose(); });
    button.addEventListener('click', () => {
      if (pinned) close();
      else { pinned = true; show(); }
    });
    button.addEventListener('inserted.bs.tooltip', () => {
      const bubble = document.getElementById(button.getAttribute('aria-describedby'));
      bubble?.addEventListener('pointerenter', () => {
        tooltipHovered = true;
        clearTimeout(timer);
      });
      bubble?.addEventListener('pointerleave', () => {
        tooltipHovered = false;
        scheduleClose();
      });
    });
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') active?.close();
  });
  document.addEventListener('pointerdown', (event) => {
    if (!active || active.button.contains(event.target)) return;
    const bubble = document.getElementById(active.button.getAttribute('aria-describedby'));
    if (!bubble?.contains(event.target)) active.close();
  });
})();
