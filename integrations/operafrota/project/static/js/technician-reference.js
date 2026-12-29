(() => {
  const form = document.querySelector('[data-technician-reference]');
  const source = document.getElementById('technician-directory-options');
  if (!form || !source || !window.TomSelect) return;
  const options = JSON.parse(source.textContent);
  const config = {create: false, maxItems: 1, maxOptions: null, plugins: ['clear_button'],
    render: {no_results: () => '<div class="no-results">Nenhum técnico encontrado neste NDE. Use Cadastrar técnico.</div>'}};
  const region = new TomSelect(form.querySelector('[name="origin_region"]'), {...config, placeholder: 'Selecione o NDE'});
  const technician = new TomSelect(form.querySelector('[name="technician"]'), {...config, placeholder: 'Busque pelo nome do técnico'});
  const status = form.querySelector('[data-technician-status]');
  const createLink = form.querySelector('[data-technician-create]');
  function refresh() {
    const nde = region.getValue();
    const selected = technician.getValue();
    const available = options.filter(option => option.nde === nde);
    technician.clear(true);
    technician.clearOptions();
    technician.addOptions(available);
    if (available.some(option => option.value === selected)) technician.setValue(selected, true);
    technician.refreshOptions(false);
    if (nde) technician.enable(); else technician.disable();
    status.textContent = !nde ? 'Selecione o NDE de origem para buscar o técnico.' : available.length
      ? `${available.length} técnico(s) neste NDE. Busque pelo nome ou cadastre um técnico.`
      : 'Nenhum técnico cadastrado neste NDE. Use Cadastrar técnico.';
    const url = new URL(createLink.href);
    url.searchParams.set('nde', nde);
    createLink.href = url.toString();
  }
  region.on('change', refresh);
  refresh();
})();
