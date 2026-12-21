(() => {
  const order = document.querySelector('[data-monitor-order]');
  if (!order || !order.form) return;
  order.addEventListener('change', () => {
    if (typeof order.form.requestSubmit === 'function') order.form.requestSubmit();
    else order.form.submit();
  });
})();
