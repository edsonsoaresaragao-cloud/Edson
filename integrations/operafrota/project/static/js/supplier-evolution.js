(() => {
  const source = document.getElementById('supplier-evolution-data');
  const canvas = document.getElementById('supplier-evolution-chart');
  if (!source || !canvas || !window.Chart) return;
  const data = JSON.parse(source.textContent);
  const page = document.querySelector('.evolution-page');
  const css = () => getComputedStyle(page);
  const color = (name) => css().getPropertyValue(name).trim();
  const chart = new Chart(canvas, {
    type: 'bar',
    data: {
      labels: data.labels,
      datasets: [
        {label: 'Incluídos', data: data.added, backgroundColor: color('--evolution-added'), borderRadius: 4},
        {label: 'Entregues', data: data.removed, backgroundColor: color('--evolution-removed'), borderRadius: 4},
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {legend: {labels: {color: color('--ink')}}},
      scales: {
        x: {ticks: {color: color('--muted'), autoSkip: false, minRotation: 0, maxRotation: 0}, grid: {display: false}},
        y: {beginAtZero: true, ticks: {precision: 0, color: color('--muted')}, grid: {color: color('--line')}},
      },
    },
  });
  new MutationObserver(() => {
    chart.data.datasets[0].backgroundColor = color('--evolution-added');
    chart.data.datasets[1].backgroundColor = color('--evolution-removed');
    chart.options.plugins.legend.labels.color = color('--ink');
    chart.options.scales.x.ticks.color = color('--muted');
    chart.options.scales.y.ticks.color = color('--muted');
    chart.options.scales.y.grid.color = color('--line');
    chart.update('none');
  }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
})();
