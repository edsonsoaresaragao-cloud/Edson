(() => {
  const form = document.querySelector('[data-supplier-board-filters]');
  if (!form || !window.TomSelect) return;
  const links = JSON.parse(document.getElementById('supplier-board-filter-data').textContent);
  const branches = JSON.parse(document.getElementById('supplier-board-branches').textContent);
  const status = form.querySelector('[data-board-status]');
  const config = {
    maxItems: null, maxOptions: null, create: false, closeAfterSelect: false,
    plugins: {remove_button: {title: 'Remover seleção'}, clear_button: {title: 'Limpar todas as seleções'}},
    render: {
      item: (item, escape) => `<div title="${escape(item.text)}"><span class="filter-item-label">${escape(item.text)}</span></div>`,
      no_results: () => '<div class="no-results">Nenhuma opção compatível.</div>',
    },
  };
  const region = new TomSelect('#board-region', {...config, placeholder: 'Todas as regiões'});
  const branch = new TomSelect('#board-branch', {...config, placeholder: 'Todos os ramos'});
  function prepare(control, label) {
    control.settings.placeholder = control.items.length ? '' : control === region ? 'Todas as regiões' : 'Todos os ramos';
    control.inputState();
    control.input.setAttribute('aria-hidden', 'true');
    control.control_input.removeAttribute('aria-labelledby');
    control.control_input.setAttribute('aria-label', label);
    control.dropdown_content.setAttribute('aria-multiselectable', 'true');
    control.control.querySelectorAll('.item[data-value]').forEach(item => {
      const remove = item.querySelector('.remove');
      if (!remove || remove.dataset.filterReady) return;
      remove.dataset.filterReady = 'true';
      remove.href = '#';remove.tabIndex = 0;remove.setAttribute('role', 'button');
      remove.setAttribute('aria-label', `Remover ${control.options[item.dataset.value]?.text || item.dataset.value} de ${label}`);
      remove.addEventListener('keydown', event => {
        if (!['Enter',' '].includes(event.key)) return;
        event.preventDefault();event.stopPropagation();control.removeItem(item.dataset.value);control.focus();
      });
    });
    const clear = control.wrapper.querySelector('.clear-button');
    if (clear && !clear.dataset.filterReady) {
      clear.dataset.filterReady = 'true';clear.tabIndex = 0;clear.setAttribute('role','button');clear.setAttribute('aria-label',`Limpar ${label}`);
      clear.addEventListener('keydown', event => {
        if (!['Enter',' '].includes(event.key)) return;
        event.preventDefault();event.stopPropagation();control.clear();control.focus();
      });
    }
  }
  for (const [control,label] of [[region,'Região'],[branch,'Ramo de atividade']]) {
    prepare(control,label);
    control.on('change', () => prepare(control,label));
    control.on('item_add', () => {
      control.setTextboxValue('');
      control.refreshOptions(false);
      if (!control.hasOptions) control.close();
      prepare(control,label);
    });
  }
  region.on('change', () => {
    const selected = region.getValue();
    const allowed = new Set(links.filter(item => !selected.length || selected.includes(item.region)).flatMap(item => item.branches));
    const previous = branch.getValue();
    const kept = previous.filter(value => allowed.has(value));
    if (kept.length !== previous.length) branch.setValue(kept,true);
    branch.clearOptions();
    branches.filter(([value]) => allowed.has(value)).forEach(([value, text]) => branch.addOption({value, text}));
    branch.refreshOptions(false);
    prepare(branch,'Ramo de atividade');
    status.textContent = previous.length !== kept.length
      ? 'Ramos sem vínculo com as regiões selecionadas foram removidos. As demais seleções foram mantidas. Aplique os filtros.'
      : 'Ramos sincronizados com a região. Aplique os filtros para atualizar os resultados.';
  });
})();
