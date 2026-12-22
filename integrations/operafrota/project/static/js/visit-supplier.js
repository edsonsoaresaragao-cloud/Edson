(() => {
  const element = document.querySelector('[data-visit-supplier]');
  if (!element || !window.TomSelect) return;
  element.closest('p')?.classList.add('filter-field');
  const options = Array.from(element.options)
    .filter((option) => option.value)
    .map((option) => {
      const tax = option.dataset.cnpj || '';
      const formattedTax = tax.length === 14
        ? `${tax.slice(0, 2)}.${tax.slice(2, 5)}.${tax.slice(5, 8)}/${tax.slice(8, 12)}-${tax.slice(12)}`
        : tax;
      return {value: option.value, text: option.textContent, tax, formattedTax};
    });
  const control = new window.TomSelect(element, {
    options,
    maxItems: 1,
    maxOptions: 100,
    valueField: 'value',
    labelField: 'text',
    searchField: ['text', 'tax', 'formattedTax'],
    placeholder: 'Digite o nome ou CNPJ',
    create: false,
    closeAfterSelect: true,
    selectOnTab: false,
    plugins: {clear_button: {title: 'Limpar fornecedor'}},
    render: {
      option: (item, escape) => `<div><span>${escape(item.text)}</span><small>${escape(item.formattedTax)}</small></div>`,
      item: (item, escape) => `<div title="${escape(item.formattedTax)}">${escape(item.text)}</div>`,
      no_results: () => '<div class="no-results">Nenhum fornecedor encontrado.</div>',
    },
  });
  element.setAttribute('aria-hidden', 'true');
  control.control_input.removeAttribute('aria-labelledby');
  control.control_input.setAttribute('aria-label', 'Fornecedores');
  control.control_input.setAttribute('aria-required', 'true');
  if (element.getAttribute('aria-invalid')) {
    control.control_input.setAttribute('aria-invalid', element.getAttribute('aria-invalid'));
  }
  if (element.getAttribute('aria-describedby')) {
    control.control_input.setAttribute('aria-describedby', element.getAttribute('aria-describedby'));
  }
  control.on('type', (query) => control.wrapper.classList.toggle('filter-searching', Boolean(query)));
  control.on('blur', () => control.wrapper.classList.remove('filter-searching'));
  const clear = control.wrapper.querySelector('.clear-button');
  if (clear) {
    clear.setAttribute('role', 'button');
    clear.setAttribute('aria-label', 'Limpar fornecedor');
    clear.tabIndex = 0;
    clear.addEventListener('keydown', (event) => {
      if (!['Enter', ' '].includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      control.clear();
      control.focus();
    });
  }
})();
