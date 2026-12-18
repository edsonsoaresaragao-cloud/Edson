(() => {
  const root = document.documentElement;
  const storageKey = "operafrota-theme";
  let currentTheme = "dark";

  function apply(theme) {
    currentTheme = theme === "light" ? "light" : "dark";
    root.dataset.theme = currentTheme;
    root.dataset.bsTheme = currentTheme;
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      const next = currentTheme === "dark" ? "claro" : "escuro";
      button.setAttribute("aria-label", `Ativar tema ${next}`);
      button.title = `Ativar tema ${next}`;
      button.querySelector("[data-theme-label]").textContent = `Tema ${next}`;
      button.hidden = false;
    });
  }

  try {
    currentTheme = localStorage.getItem(storageKey) === "light" ? "light" : "dark";
  } catch { /* The interface also works when browser storage is unavailable. */ }
  apply(currentTheme);

  document.addEventListener("DOMContentLoaded", () => {
    apply(currentTheme);
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      button.addEventListener("click", () => {
        apply(currentTheme === "dark" ? "light" : "dark");
        try { localStorage.setItem(storageKey, currentTheme); } catch { /* Optional preference. */ }
      });
    });
    document.querySelectorAll("[data-distribution]").forEach((chart) => {
      const bars = [...chart.querySelectorAll("[data-count]")];
      const total = bars.reduce((sum, bar) => sum + Number(bar.dataset.count || 0), 0);
      bars.forEach((bar) => {
        bar.style.flexGrow = total ? Number(bar.dataset.count || 0) / total : 0;
        bar.hidden = !Number(bar.dataset.count || 0);
      });
      chart.hidden = !total;
    });
  });

  window.addEventListener("storage", (event) => {
    if (event.key === storageKey) apply(event.newValue);
  });
})();
