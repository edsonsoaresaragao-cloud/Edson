(() => {
  document.querySelectorAll('[data-monitor-history-row]').forEach((row) => {
    const link = row.querySelector('a.plate-link[href]');
    if (!link) return;

    row.classList.add('monitor-history-row');
    row.addEventListener('click', (event) => {
      if (
        event.defaultPrevented || event.button !== 0 ||
        event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
        !(event.target instanceof Element) ||
        event.target.closest('a, button, input, select, textarea, label, summary, [contenteditable], [role="button"], [role="link"]')
      ) return;

      const selection = window.getSelection();
      if (selection && !selection.isCollapsed && (
        row.contains(selection.anchorNode) || row.contains(selection.focusNode)
      )) return;

      window.location.assign(link.href);
    });
  });
})();
