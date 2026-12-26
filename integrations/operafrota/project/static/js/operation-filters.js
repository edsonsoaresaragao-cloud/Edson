(() => {
  const form = document.querySelector("[data-operation-filters]");
  const source = document.getElementById("operation-filter-data");
  if (!form || !source || !window.TomSelect) return;
  const data = JSON.parse(source.textContent);
  const keys = ["regiao", "tecnico", "fornecedor", "segmento"];
  const parents = {
    regiao: ["segmento"],
    tecnico: ["regiao", "segmento"],
    fornecedor: ["regiao", "tecnico", "segmento"],
    segmento: [],
  };
  const labels = {regiao: "Região", tecnico: "Técnico", fornecedor: "Fornecedor ou CNPJ", segmento: "Segmento"};
  const placeholders = {regiao: "Todas as regiões", tecnico: "Todos os técnicos", fornecedor: "Todos os fornecedores", segmento: "Todos os segmentos"};
  const suppliers = new Map(data.fields.fornecedor.map((item) => [item.value, item]));
  const controls = {};
  const status = form.querySelector("[data-filter-status]");
  let syncing = false;
  let scheduled = false;
  let lastChanged = null;

  function taxId(value) {
    if (!/^[\d.\/\s-]+$/.test(value)) return null;
    const digits = value.replace(/\D/g, "");
    return digits.length === 14 ? digits : null;
  }
  function supplierMatches(value, actual) {
    const tax = taxId(value);
    if (tax) return tax === actual;
    const fold = (text) => text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const query = fold(value);
    return fold(suppliers.get(actual)?.text || "").includes(query) || fold(actual).includes(query);
  }
  function options(field, selected) {
    const allowed = new Set();
    for (const row of data.links) {
      const matches = parents[field].every((parent) => {
        const value = selected[parent];
        if (!value.length) return true;
        const actual = row[keys.indexOf(parent)];
        return parent === "fornecedor" ? value.some((item) => supplierMatches(item, actual)) : value.includes(actual);
      });
      if (matches) allowed.add(row[keys.indexOf(field)]);
    }
    return data.fields[field].filter((item) => allowed.has(item.value));
  }
  function values() {
    return Object.fromEntries(keys.map((key) => [key, [...controls[key].getValue()]]));
  }
  function prepareRemoval(control, key) {
    control.settings.placeholder = control.items.length ? "" : placeholders[key];
    control.inputState();
    control.control.querySelectorAll('.item[data-value]').forEach((item) => {
      const remove = item.querySelector('.remove');
      if (!remove || remove.dataset.filterReady) return;
      remove.dataset.filterReady = 'true';
      remove.href = '#';
      remove.setAttribute('role', 'button');
      remove.setAttribute('aria-label', `Remover ${control.options[item.dataset.value]?.text || item.dataset.value} de ${labels[key]}`);
      remove.tabIndex = 0;
      remove.addEventListener('keydown', (event) => {
        if (!['Enter', ' '].includes(event.key)) return;
        event.preventDefault();
        event.stopPropagation();
        control.removeItem(item.dataset.value);
        control.focus();
      });
    });
  }
  function rebuild(selected) {
    for (const key of keys) {
      const control = controls[key];
      // Tom Select retains the selected item, including a bookmarked free search.
      control.clearOptions();
      for (const item of options(key, selected)) {
        if (control.options[item.value]) control.updateOption(item.value, {...item});
        else control.addOption({...item});
      }
      control.refreshOptions(false);
      if (!control.hasOptions && !control.inputValue()) control.close();
      prepareRemoval(control, key);
      control.wrapper.classList.toggle("filter-searching", Boolean(control.control_input.value));
    }
  }
  function synchronize(changed) {
    if (syncing) return;
    syncing = true;
    const selected = values();
    const descendants = changed === "segmento" ? ["regiao", "tecnico", "fornecedor"]
      : changed === "regiao" ? ["tecnico", "fornecedor"]
      : changed === "tecnico" ? ["fornecedor"] : [];
    const cleared = [];
    for (const key of descendants) {
      if (!selected[key].length) continue;
      const choices = options(key, selected);
      const compatible = selected[key].filter((value) => choices.some((item) => key === "fornecedor"
        ? supplierMatches(value, item.value) : value === item.value));
      if (compatible.length !== selected[key].length) {
        selected[key] = compatible;
        controls[key].setValue(compatible, true);
        cleared.push(labels[key]);
      }
    }
    rebuild(selected);
    syncing = false;
    if (status) status.textContent = cleared.length
      ? `Opções de ${cleared.join(" e ")} sem vínculo foram removidas. As demais seleções foram mantidas. Aplique os filtros para atualizar os resultados.`
      : "Listas sincronizadas. Aplique os filtros para atualizar os resultados.";
  }

  for (const key of keys) {
    const element = form.querySelector(`[data-filter-field="${key}"]`);
    const initial = data.selected[key] || [];
    const choices = data.fields[key].map((item) => ({...item}));
    for (const value of initial) {
      if (!choices.some((item) => item.value === value)) {
        choices.push({value, text: key === "fornecedor" ? value : `${labels[key]} indisponível`});
      }
    }
    const configuration = {
      maxItems: null,
      maxOptions: 100,
      refreshThrottle: 0,
      options: choices,
      items: initial,
      valueField: "value",
      labelField: "text",
      searchField: ["text", "search", "tax"],
      placeholder: placeholders[key],
      plugins: {remove_button: {title: "Remover seleção"}, clear_button: {title: "Limpar todas as seleções"}},
      closeAfterSelect: false,
      delimiter: "\u001f",
      selectOnTab: false,
      create: key === "fornecedor" ? (input) => ({value: input.trim(), text: input.trim()}) : false,
      createOnBlur: key === "fornecedor",
      persist: false,
      render: {
        option: (item, escape) => `<div><span>${escape(item.text)}</span>${item.tax ? `<small>${escape(item.tax)}</small>` : ""}</div>`,
        item: (item, escape) => `<div title="${escape(item.tax ? `${item.text} · ${item.tax}` : item.text)}"><span class="filter-item-label">${escape(item.text)}</span></div>`,
        no_results: () => '<div class="no-results">Nenhuma opção compatível com a busca.</div>',
        option_create: (item, escape) => `<div class="create">Pesquisar por <strong>${escape(item.input)}</strong></div>`,
      },
    };
    controls[key] = new TomSelect(element, configuration);
    controls[key].on("item_add", () => {
      controls[key].setTextboxValue("");
      controls[key].refreshOptions(false);
      if (!controls[key].hasOptions) controls[key].close();
    });
    controls[key].dropdown_content.setAttribute('aria-multiselectable', 'true');
    element.setAttribute("aria-hidden", "true");
    controls[key].control_input.removeAttribute("aria-labelledby");
    controls[key].control_input.setAttribute("aria-label", labels[key]);
    controls[key].control_input.setAttribute("placeholder", placeholders[key]);
    controls[key].on("type", (query) => controls[key].wrapper.classList.toggle("filter-searching", Boolean(query)));
    controls[key].on("blur", () => controls[key].wrapper.classList.remove("filter-searching"));
    const clear = controls[key].wrapper.querySelector(".clear-button");
    if (clear) {
      clear.setAttribute("role", "button");
      clear.setAttribute("aria-label", `Limpar ${labels[key]}`);
      clear.tabIndex = 0;
      clear.addEventListener("keydown", (event) => {
        if (!["Enter", " "].includes(event.key)) return;
        event.preventDefault();
        event.stopPropagation();
        controls[key].clear();
        controls[key].focus();
      });
    }
  }
  rebuild(values());
  for (const key of keys) controls[key].on("change", () => {
    if (syncing) return;
    lastChanged = key;
    if (scheduled) return;
    scheduled = true;
    // Reconcile a completed add/remove operation once, including batched clears.
    queueMicrotask(() => {
      scheduled = false;
      const changed = lastChanged;
      synchronize(changed);
    });
  });
})();
