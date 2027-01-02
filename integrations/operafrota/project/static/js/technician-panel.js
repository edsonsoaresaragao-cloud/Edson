(() => {
  const panel = document.querySelector("[data-technician-panel]");
  if (!panel) return;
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
