(() => {
  "use strict";

  document.querySelectorAll("[data-history-back]").forEach((link) => {
    link.addEventListener("click", (event) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        event.altKey ||
        window.history.length <= 1
      ) {
        return;
      }

      event.preventDefault();
      window.history.back();
    });
  });
})();
