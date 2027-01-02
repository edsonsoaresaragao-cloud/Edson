import { expect, type Locator, type Page } from "@playwright/test";

declare global {
  interface Window {
    __modelVisibilityBatch: (states: boolean[]) => void;
  }
}

// Os controles podem tirar o canvas da tela. Use a rolagem real, sem a
// transição suave de foco, e espere a confirmação do observador do renderizador.
export async function showModel(host: Locator) {
  await host.evaluate((element) =>
    element.scrollIntoView({ block: "center", behavior: "instant" }),
  );
  await expect(host).toBeInViewport({ ratio: 0.5 });
  await expect(host).toHaveAttribute("data-animation-visible", "true");
}

export async function disableSmoothScroll(page: Page) {
  await page.addStyleTag({ content: "html { scroll-behavior: auto !important; }" });
}

// Reproduz a entrega em lote do navegador, sem substituir as notificações reais.
export async function installVisibilityBatch(page: Page, selector: string) {
  await page.addInitScript((selector) => {
    const NativeObserver = window.IntersectionObserver;
    window.IntersectionObserver = class extends NativeObserver {
      private callback: IntersectionObserverCallback;
      constructor(callback: IntersectionObserverCallback, options?: IntersectionObserverInit) {
        super(callback, options);
        this.callback = callback;
      }
      observe(target: Element) {
        super.observe(target);
        if (target.matches(selector)) {
          window.__modelVisibilityBatch = (states) =>
            this.callback(states.map((isIntersecting, index) => ({
              target, isIntersecting, time: performance.now() + index,
            }) as IntersectionObserverEntry), this);
        }
      }
    };
  }, selector);
}
