import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { installSpeech } from "./support/part-narration";
import {
  batteryParts,
  batteryImage,
  initialBatteryState,
} from "../../src/lib/battery-parts";
import { buildBatteryModel } from "../../src/lib/battery-model";
import {
  fitStudioCamera,
  visibleModelBounds,
} from "../../src/lib/automotive-studio";
import * as T from "three";
test.setTimeout(120000);
test.use({ actionTimeout: 15000 });
const route = "/categorias/bateria";
async function accessible(page: import("@playwright/test").Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  ).toBe(true);
  const results = await new AxeBuilder({ page })
    .include(".battery-explorer")
    .include(".battery-parts-catalog")
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(
    results.violations.map((v) => ({
      id: v.id,
      targets: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
}
test("battery images and twelve names speak the function; mute, replay, search and fallback work", async ({
  page,
}) => {
  await installSpeech(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(route + "?brand=Fiat&model=Teste");
  const root = page.locator(".battery-explorer");
  await expect(root).toHaveAttribute("data-renderer", "fallback");
  expect(await page.evaluate(() => window.__speechRecorder.calls.length)).toBe(
    0,
  );
  for (const part of batteryParts) {
    await root
      .getByRole("button", { name: `${part.id} · ${part.name}`, exact: true })
      .click();
    expect(
      await page.evaluate(() => window.__speechRecorder.calls.at(-1)?.text),
    ).toBe(`${part.name}. Função: ${part.description}`);
    await expect(root.locator(".suspension-detail img")).toHaveAttribute(
      "src",
      batteryImage(part.id),
    );
  }
  await root.getByRole("button", { name: "Ouvir peça novamente" }).click();
  expect(
    await page.evaluate(() => window.__speechRecorder.calls.at(-1)?.voice),
  ).toBe("Brasil local");
  await root.getByRole("button", { name: "Falar ao selecionar" }).click();
  const count = await page.evaluate(() => window.__speechRecorder.calls.length);
  await root
    .getByRole("button", { name: `1 · ${batteryParts[0].name}`, exact: true })
    .click();
  expect(await page.evaluate(() => window.__speechRecorder.calls.length)).toBe(
    count,
  );
  await root.getByRole("button", { name: "Falar ao selecionar" }).click();
  await page.getByLabel("Pesquisar componente").fill("9");
  await expect(page.locator(".battery-card")).toHaveCount(1);
  await expect(page.locator(".battery-card img")).toHaveAttribute(
    "src",
    batteryImage(9),
  );
  await page
    .getByRole("button", { name: "Ouvir nome e função", exact: true })
    .click();
  expect(
    await page.evaluate(() => window.__speechRecorder.calls.at(-1)?.text),
  ).toBe(`${batteryParts[8].name}. Função: ${batteryParts[8].description}`);
  await page
    .getByRole("button", {
      name: "Selecionar imagem: " + batteryParts[8].name,
      exact: true,
    })
    .click();
  expect(
    await page.evaluate(() => window.__speechRecorder.calls.at(-1)?.text),
  ).toBe(`${batteryParts[8].name}. Função: ${batteryParts[8].description}`);
  await page.getByRole("button", { name: "Limpar pesquisa" }).click();
  await expect(page.locator(".battery-card")).toHaveCount(12);
  for (const part of batteryParts) {
    const response = await page.request.get(batteryImage(part.id));
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
  }
  await accessible(page);
  await page
    .getByRole("button", { name: "Alternar tema claro e escuro" })
    .click();
  await accessible(page);
  expect(errors).toEqual([]);
});
test("battery WebGL supports mesh clicks, animated explosion, pause, zoom and labels", async ({
  page,
}, info) => {
  await installSpeech(page, true);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(route);
  const root = page.locator(".battery-explorer");
  await expect(root).toHaveAttribute("data-renderer", "ready", {
    timeout: 45000,
  });
  await root.getByRole("button", { name: "Pausar animação" }).click();
  await root.getByRole("button", { name: "Montada", exact: true }).click();
  const canvas = root.locator("canvas");
  await canvas.scrollIntoViewIfNeeded();
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  const model = buildBatteryModel();
  model.update(0, { ...initialBatteryState, explosion: 0, cutaway: false });
  const camera = new T.PerspectiveCamera(40, 1, 0.1, 60);
  fitStudioCamera(
    camera,
    visibleModelBounds(model.group),
    bounds!.width / bounds!.height,
    new T.Vector3(8, 3.7, 8),
    0.8,
  );
  const point = new T.Vector3(-0.8, 1.45, 1.42).project(camera);
  model.dispose();
  await page.mouse.click(
    bounds!.x + ((point.x + 1) * bounds!.width) / 2,
    bounds!.y + ((1 - point.y) * bounds!.height) / 2,
  );
  expect(
    await page.evaluate(() => window.__speechRecorder.calls.at(-1)?.text),
  ).toContain("Caixa e divisórias dos elementos. Função:");
  await root
    .getByRole("button", { name: "Vista explodida", exact: true })
    .click();
  await root
    .locator(".battery-annotations")
    .getByRole("button", { name: `9 · ${batteryParts[8].name}`, exact: true })
    .click();
  await expect(root.locator(".suspension-detail")).toContainText(
    batteryParts[8].description,
  );
  const line = root.locator(".battery-annotations line").nth(8),
    before = await line.getAttribute("x2");
  await root.getByRole("button", { name: "Aproximar modelo 3D" }).click();
  expect(await line.getAttribute("x2")).not.toBe(before);
  await root.getByRole("button", { name: "Restaurar câmera" }).click();
  await root
    .getByRole("button", { name: "Animar montagem", exact: true })
    .click();
  const y = await line.getAttribute("y2");
  await expect.poll(() => line.getAttribute("y2")).not.toBe(y);
  await root
    .getByRole("button", { name: "Pausar animação", exact: true })
    .click();
  const stopped = await line.getAttribute("y2");
  await page.waitForTimeout(180);
  expect(await line.getAttribute("y2")).toBe(stopped);
  await root
    .getByRole("combobox", { name: "Modo de energia da bateria" })
    .selectOption("charge");
  await expect(
    root.getByRole("heading", {
      name: "Recarga: energia elétrica volta a ser armazenada",
    }),
  ).toBeVisible();
  await root
    .getByRole("button", { name: "Vista explodida", exact: true })
    .click();
  await accessible(page);
  await root.locator(".suspension-stage").screenshot({
    path: "/tmp/battery-" + info.project.name + ".png",
    animations: "disabled",
    timeout: 60000,
  });
  expect(errors).toEqual([]);
});
