(() => {
  const form = document.querySelector('[data-supplier-board-filters]');
  if (!form || !window.TomSelect) return;
  const links = JSON.parse(document.getElementById('supplier-board-filter-data').textContent);
  const branches = JSON.parse(document.getElementById('supplier-board-branches').textContent);
  const status = form.querySelector('[data-board-status]');
  const config = {
    maxItems: 1, maxOptions: null, create: false, closeAfterSelect: true,
    plugins: {clear_button: {title: 'Limpar seleção'}},
    render: {no_results: () => '<div class="no-results">Nenhuma opção compatível.</div>'},
  };
  const region = new TomSelect('#board-region', {...config, placeholder: 'Todas as regiões'});
  const branch = new TomSelect('#board-branch', {...config, placeholder: 'Todos os ramos'});
  region.on('change', () => {
    const selected = String(region.getValue() || '');
    const allowed = new Set(links.filter(item => !selected || item.region === selected).flatMap(item => item.branches));
    const previous = String(branch.getValue() || '');
    if (previous && !allowed.has(previous)) branch.clear(true);
    branch.clearOptions();
    branches.filter(([value]) => allowed.has(value)).forEach(([value, text]) => branch.addOption({value, text}));
    branch.refreshOptions(false);
    status.textContent = previous && !allowed.has(previous)
      ? 'O ramo anterior não atende a região selecionada e foi limpo. Aplique os filtros.'
      : 'Ramos sincronizados com a região. Aplique os filtros para atualizar os resultados.';
  });
})();
