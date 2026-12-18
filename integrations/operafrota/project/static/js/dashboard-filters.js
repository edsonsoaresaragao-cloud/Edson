(() => {
  const selectedTab = document.getElementById("dashboard-tab");
  if (!selectedTab) return;
  document.querySelectorAll('[data-bs-toggle="pill"]').forEach((button) => {
    button.addEventListener("shown.bs.tab", () => {
      const tab = button.getAttribute("data-bs-target")?.slice(1);
      if (!["visao", "prod", "nps"].includes(tab)) return;
      selectedTab.value = tab;
      const url = new URL(window.location.href);
      url.searchParams.set("tab", tab);
      window.history.replaceState(null, "", url);
      const clear = document.querySelector("[data-dashboard-clear]");
      if (clear) {
        const clearUrl = new URL(clear.href, window.location.href);
        clearUrl.searchParams.set("tab", tab);
        clear.href = clearUrl.toString();
      }
    });
  });
})();
