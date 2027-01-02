import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { installSpeech } from "./support/part-narration";
import { starterParts, starterStages } from "../../src/lib/starter-parts";
import {
  disableSmoothScroll,
  installVisibilityBatch,
  showModel,
} from "./support/model-motion";
const path = process.env.STARTER_PREVIEW_PATH || "/categorias/motor-de-partida";
test.setTimeout(120000);

test("WebGL real: vistas, 11 imagens, isolamento, sequência e acessibilidade", async ({
  page,
}, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto(path);
  const root = page.locator(".starter-explorer"),
    aside = root.getByRole("complementary", {
      name: "Componentes do motor de partida",
    });
  await expect(root).toHaveAttribute("data-renderer", "ready", {
    timeout: 45000,
  });
  await root.getByRole("button", { name: "Ⅱ Pausar", exact: true }).click();
  await expect(root.locator(".starter-stage canvas")).toHaveCount(1);
  await expect(aside.getByRole("button")).toHaveCount(11);
  await root.getByRole("button", { name: "Montado", exact: true }).click();
  await expect(
    root.getByRole("button", { name: "Montado", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await root
    .getByRole("button", { name: "Corte em funcionamento", exact: true })
    .click();
  await root.locator(".starter-stage").screenshot({
    path: `test-results/starter-${info.project.name}-cutaway.png`,
  });
  await root
    .getByRole("button", { name: "Vista explodida", exact: true })
    .click();
  await root.locator(".starter-stage").screenshot({
    path: `test-results/starter-${info.project.name}-exploded.png`,
  });
  for (const part of starterParts) {
    await aside
      .getByRole("button")
      .nth(part.id - 1)
      .click();
    await expect(root.locator(".starter-selected-detail h3")).toHaveText(
      part.name,
    );
    await expect(
      root.locator(".starter-selected-detail").getByRole("img"),
    ).toHaveAccessibleName(`Ilustração didática gerada: ${part.name}`);
  }
  await root.getByLabel("Isolar peça selecionada").check();
  await expect(root.locator(".starter-annotations button:visible")).toHaveCount(
    1,
  );
  await root.locator(".starter-stage").screenshot({
    path: `test-results/starter-${info.project.name}-isolated.png`,
  });
  for (let index = 0; index < starterStages.length; index++) {
    await root.locator(".starter-steps button").nth(index).click();
    await expect(root.locator(".starter-phase h3")).toHaveText(
      starterStages[index].name,
    );
  }
  await root.locator(".starter-steps button").nth(2).click();
  await expect(root.locator(".starter-signals")).toContainText(
    "Contato de potência fechado",
  );
  await root.locator(".starter-steps button").nth(3).click();
  await expect(root.locator(".starter-signals")).toContainText(
    "Roda livre em sobrevelocidade",
  );
  await expect(root.locator(".starter-signals")).toContainText(
    "Contato de potência aberto",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  for (const theme of ["light", "dark"]) {
    const result = await new AxeBuilder({ page })
      .include(".starter-explorer")
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect(
      result.violations.map((item) => ({
        id: item.id,
        nodes: item.nodes.map((node) => node.target),
      })),
    ).toEqual([]);
    if (theme === "light")
      await page
        .getByRole("button", { name: "Alternar tema claro e escuro" })
        .click();
  }
  expect(errors).toEqual([]);
  // Exercise the cleanup/fallback event route while retaining the accessible UI.
  await root
    .locator("canvas")
    .evaluate((canvas) =>
      canvas.dispatchEvent(new Event("webglcontextlost", { cancelable: true })),
    );
  await expect(root).toHaveAttribute("data-renderer", "fallback");
  await expect(root.locator("canvas")).toHaveCount(0);
});

test("movimento real altera a imagem e a pausa mantém o quadro", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  // A voz real do sistema pode falhar no Chromium do CI e deslocar a etapa.
  // Como nos testes de transmissão, mantenha a narração determinística.
  await installSpeech(page, true);
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (
      this: HTMLCanvasElement,
      kind: string,
      ...args: unknown[]
    ) {
      // Leia os pixels realmente renderizados (não o layout da página).
      // Esta opção é exclusiva do teste e não altera os modelos ou sua física.
      if (["webgl", "webgl2", "experimental-webgl"].includes(kind)) {
        const options = (args[0] || {}) as WebGLContextAttributes;
        return Reflect.apply(original, this, [
          kind,
          { ...options, preserveDrawingBuffer: true },
        ]);
      }
      return Reflect.apply(original, this, [kind, ...args]);
    } as typeof original;
  });
  await installVisibilityBatch(page, ".starter-explorer .suspension-canvas");
  await page.goto(path);
  await disableSmoothScroll(page);
  const root = page.locator(".starter-explorer");
  await expect(root).toHaveAttribute("data-renderer", "ready", {
    timeout: 45000,
  });
  await root
    .getByRole("button", { name: "Corte em funcionamento", exact: true })
    .click();
  await root.locator(".starter-steps button").nth(2).click();
  await root.getByRole("slider", { name: /Velocidade didática/ }).press("End");
  const stage = root.locator(".starter-stage"),
    host = stage.locator(".suspension-canvas"),
    canvas = host.locator("canvas");
  const animationTime = () => host.evaluate((element) => Number(element.dataset.animationTime));
  // O framebuffer WebGL não inclui cabeçalho fixo, voz, scroll ou WhatsApp.
  // A igualdade continua exata, pixel a pixel do modelo em movimento/pausa.
  const snapshot = () =>
    canvas.evaluate((element) => (element as HTMLCanvasElement).toDataURL("image/png"));
  await showModel(host);
  await expect(host).toHaveAttribute("data-animation-paused", "true");
  const before = await snapshot();
  const start = await animationTime();
  await root.getByRole("button", { name: "▶ Reproduzir", exact: true }).click();
  await showModel(host);
  await expect(host).toHaveAttribute("data-animation-paused", "false");
  await expect.poll(animationTime, { timeout: 15000 }).toBeGreaterThan(start + 0.1);
  await page.evaluate(() => window.__modelVisibilityBatch([true, false]));
  const outside = await animationTime();
  await page.waitForTimeout(180);
  expect(await animationTime()).toBe(outside);
  await page.evaluate(() => window.__modelVisibilityBatch([false, true]));
  await expect.poll(animationTime, { timeout: 15000 }).toBeGreaterThan(outside + 0.1);
  // O callback da etapa também vem do modelo em movimento.
  await expect(root.locator(".starter-phase h3")).not.toHaveText(
    "Motor em partida", { timeout: 45000 },
  );
  await root.getByRole("button", { name: "Ⅱ Pausar", exact: true }).click();
  await expect(host).toHaveAttribute("data-animation-paused", "true");
  await showModel(host);
  const stillTime = await animationTime();
  const still = await snapshot();
  expect(before).toMatch(/^data:image\/png;base64,/);
  expect(still).toMatch(/^data:image\/png;base64,/);
  expect(still).not.toBe(before);
  await page.waitForTimeout(180);
  expect(await animationTime()).toBe(stillTime);
  expect(await snapshot()).toBe(still);
});

test("sem WebGL mantém desenho, imagens, seleção e etapas manuais", async ({
  page,
}, info) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      value: function (
        this: HTMLCanvasElement,
        type: string,
        ...args: unknown[]
      ) {
        if (["webgl", "webgl2", "experimental-webgl"].includes(type))
          return null;
        return Reflect.apply(original, this, [type, ...args]);
      },
    });
  });
  await page.goto(path);
  const root = page.locator(".starter-explorer");
  await expect(root).toHaveAttribute("data-renderer", "fallback", {
    timeout: 45000,
  });
  await expect(
    root.getByText("Vista 2D interativa:", { exact: false }),
  ).toBeVisible();
  const aside = root.getByRole("complementary", {
    name: "Componentes do motor de partida",
  });
  await aside.getByRole("button").nth(9).click();
  await expect(root.locator(".starter-selected-detail h3")).toHaveText(
    "Escovas de carvão",
  );
  await root.getByRole("button", { name: "Montado", exact: true }).click();
  await root.getByRole("slider", { name: /Separação das peças/ }).press("Home");
  await root
    .getByRole("slider", { name: /Separação das peças/ })
    .press("ArrowRight");
  await expect(
    root.getByRole("slider", { name: /Separação das peças/ }),
  ).toHaveValue("1");
  await root.locator(".starter-steps button").nth(2).click();
  await expect(root.locator(".starter-phase h3")).toHaveText(
    "Motor em partida",
  );
  await root
    .getByRole("button", { name: "Avançar etapa", exact: true })
    .click();
  await expect(root.locator(".starter-phase h3")).toHaveText(
    "Motor pega / roda livre",
  );
  await root.locator(".starter-stage").screenshot({
    path: `test-results/starter-${info.project.name}-fallback.png`,
  });
});
