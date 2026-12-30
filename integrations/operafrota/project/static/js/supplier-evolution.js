(() => {
  const source = document.getElementById('supplier-evolution-data');
  const canvas = document.getElementById('supplier-evolution-chart');
  if (!source || !canvas || !window.Chart) return;
  const toggle = document.querySelector('[data-evolution-chart-toggle]');
  const status = document.getElementById('evolution-chart-mode');
  const preferenceKey = 'operafrota-supplier-evolution-chart-type';
  let type = 'bar';
  try {
    if (sessionStorage.getItem(preferenceKey) === 'line') type = 'line';
  } catch { /* The chart also works when browser storage is unavailable. */ }
  const data = JSON.parse(source.textContent);
  const page = document.querySelector('.evolution-page');
  const css = () => getComputedStyle(page);
  const color = (name) => css().getPropertyValue(name).trim();
  const chart = new Chart(canvas, {
    type,
    data: {
      labels: data.labels,
      datasets: [
        {label: 'Incluídos', data: data.added, shade: '--evolution-added'},
        {label: 'Entregues', data: data.removed, shade: '--evolution-removed'},
      ].map(dataset => ({
        ...dataset,
        backgroundColor: color(dataset.shade),
        borderColor: color(dataset.shade),
        pointBackgroundColor: color(dataset.shade),
        pointBorderColor: color(dataset.shade),
        borderWidth: type === 'line' ? 2 : 0,
        borderRadius: 4,
        pointRadius: 3,
        pointHoverRadius: 5,
        pointHitRadius: 8,
        fill: false,
        tension: 0,
        spanGaps: false,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {legend: {labels: {color: color('--ink')}}},
      scales: {
        x: {offset: true, ticks: {color: color('--muted')}, grid: {display: false}},
        y: {beginAtZero: true, ticks: {precision: 0, color: color('--muted')}, grid: {color: color('--line')}},
      },
    },
  });
  const reflectType = () => {
    const label = type === 'line' ? 'linhas' : 'barras';
    canvas.setAttribute('aria-label', `Gráfico de ${label} de incluídos e entregues por dia. Os números também estão na tabela abaixo.`);
    if (status) status.textContent = `Exibindo gráfico de ${label}.`;
    if (toggle) toggle.textContent = type === 'line' ? 'Ver em barras' : 'Ver em linhas';
  };
  if (toggle) {
    toggle.addEventListener('click', () => {
      const visible = chart.data.datasets.map((_, index) => chart.isDatasetVisible(index));
      type = type === 'bar' ? 'line' : 'bar';
      chart.data.datasets.forEach((dataset, index) => {
        dataset.hidden = !visible[index];
        dataset.borderWidth = type === 'line' ? 2 : 0;
      });
      chart.config.type = type;
      chart.update('none');
      reflectType();
      try { sessionStorage.setItem(preferenceKey, type); } catch { /* Optional display preference. */ }
    });
    reflectType();
    toggle.hidden = false;
  }
  new MutationObserver(() => {
    chart.data.datasets.forEach(dataset => {
      const shade = color(dataset.shade);
      dataset.backgroundColor = shade;
      dataset.borderColor = shade;
      dataset.pointBackgroundColor = shade;
      dataset.pointBorderColor = shade;
    });
    chart.options.plugins.legend.labels.color = color('--ink');
    chart.options.scales.x.ticks.color = color('--muted');
    chart.options.scales.y.ticks.color = color('--muted');
    chart.options.scales.y.grid.color = color('--line');
    chart.update('none');
  }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
})();
