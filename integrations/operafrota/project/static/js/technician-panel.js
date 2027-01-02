(() => {
  const panel = document.querySelector("[data-technician-panel]");
  if (!panel) return;
  const source = document.getElementById('technician-panel-options');
  const technician = panel.querySelector('[data-panel-technician]');
  const nde = panel.querySelector('[name="nde"]');
  if (source && technician && nde && window.TomSelect) {
    const options = JSON.parse(source.textContent);
    const control = new TomSelect(technician, {
      create: false, maxItems: 1, allowEmptyOption: true,
      plugins: ['clear_button'], placeholder: 'Todos os técnicos',
    });
    const update = () => {
      const chosen = control.getValue();
      const allowed = options.filter(option => !nde.value || option.nde === nde.value);
      control.clear(true);
      control.clearOptions();
      control.addOption({value: '', text: 'Todos os técnicos'});
      control.addOptions(allowed);
      if (allowed.some(option => option.value === chosen)) control.setValue(chosen, true);
      control.refreshOptions(false);
    };
    nde.addEventListener('change', update);
    update();
  }
  const status = panel.querySelector("[data-panel-loading]");
  const results = panel.querySelector("[data-panel-results]");
  const loading = (active) => {
    status.textContent = active ? "Carregando a produção…" : "";
    if (results) results.setAttribute("aria-busy", String(active));
  };
  panel.querySelector("[data-panel-form]").addEventListener("submit", () => loading(true));
  panel.querySelectorAll("[data-panel-link]").forEach((link) =>
    link.addEventListener("click", (event) => {
      if (!(event.ctrlKey || event.metaKey || event.shiftKey || event.button)) loading(true);
    })
  );
  // The browser may restore this page with its previous state on "Voltar".
  window.addEventListener("pageshow", () => loading(false));
})();
