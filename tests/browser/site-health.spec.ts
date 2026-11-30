import { test, expect } from "@playwright/test";
import { installSpeech } from "./support/part-narration";

test("rotas públicas do sitemap e páginas essenciais respondem sem erro", async ({
  request,
}) => {
  const sitemap = await request.get("/sitemap.xml");
  expect(sitemap.status()).toBe(200);
  const paths = new Set(
    [...(await sitemap.text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map(
      (match) => new URL(match[1]).pathname,
    ),
  );
  expect(paths.size).toBeGreaterThan(40);
  for (const path of [
    "/academy/aulas",
    "/categorias/ignicao/atual",
    "/categorias/direcao-hidraulica-e-eletrica/eps",
    "/categorias/ar-condicionado/compressor",
    "/login",
    "/cadastro",
    "/recuperar-senha",
    "/privacidade",
    "/termos",
    "/apoiar",
    "/busca?q=bateria",
  ])
    paths.add(path);

  for (const path of paths) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(200);
    expect(await response.text(), path).toContain('id="conteudo"');
  }
  expect((await request.get("/pagina-inexistente-teste")).status()).toBe(404);
});

test("navegação do cabeçalho funciona no computador e fecha o menu no celular", async ({
  page,
  isMobile,
}) => {
  // O fallback já é parte do site; os testes 3D exercitam WebGL separadamente.
  await installSpeech(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  const menu = page.locator(".mobile-menu");
  const navigation = page.getByRole("navigation", {
    name: isMobile ? "Navegação móvel" : "Principal",
    exact: true,
  });
  for (const [name, path] of [
    ["Sistemas", "/categorias"],
    ["Peças", "/pecas"],
    ["Academy", "/academy"],
  ]) {
    if (isMobile) await menu.locator("summary").click();
    await navigation.getByRole("link", { name, exact: true }).click();
    await expect(page).toHaveURL(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    if (isMobile) await expect(menu).not.toHaveAttribute("open");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  }
  if (isMobile) {
    await menu.locator("summary").click();
    await navigation.getByRole("link").first().focus();
    await page.keyboard.press("Escape");
    await expect(menu).not.toHaveAttribute("open");
    await expect(menu.locator("summary")).toBeFocused();
  }
  expect(errors).toEqual([]);
});
