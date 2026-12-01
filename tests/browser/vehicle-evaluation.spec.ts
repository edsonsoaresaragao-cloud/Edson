import { test, expect } from "@playwright/test";
import { SignJWT } from "jose";
import AxeBuilder from "@axe-core/playwright";
import { PDFDocument } from "pdf-lib";
import { evaluationFixture } from "../support/vehicle-evaluation-fixture";
import { db } from "../../src/lib/db";
import { components } from "../../src/lib/vehicle-evaluation/catalog";
import { trainingAnswers } from "../../src/lib/vehicle-evaluation/training-answers";
test.skip(
  !process.env.VEHICLE_EVALUATION_TEST_DATABASE_URL,
  "Requires explicitly isolated localhost test database",
);
test.setTimeout(120000);
test.use({ actionTimeout: 15000 });
let fixture: Awaited<ReturnType<typeof evaluationFixture>>;
test.beforeAll(async () => {
  fixture = await evaluationFixture();
});
test.afterAll(async () => {
  if (fixture) await fixture.cleanup();
  await db.$disconnect();
});
async function token(userId: string) {
  return new SignJWT({ v: 0 })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(userId)
    .setIssuer("edson-oficina")
    .setAudience("portal")
    .setIssuedAt()
    .setExpirationTime("1h")
    .sign(new TextEncoder().encode(process.env.SESSION_SECRET));
}
async function signIn(page: import("@playwright/test").Page, userId: string) {
  await page.context().addCookies([
    {
      name: "edson_session",
      value: await token(userId),
      url: "http://127.0.0.1:3100",
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
}
async function cleanLayout(page: import("@playwright/test").Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  ).toBe(true);
  const results = await new AxeBuilder({ page })
    .include(".ve")
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(
    results.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
}
test("category landing, responsive learning, private gate and real quiz", async ({
  page,
}) => {
  await page.goto("/categorias/avaliacao-de-veiculos?brand=jeep&model=&year=");
  await expect(
    page.getByText("MODO APRENDIZADO", { exact: true }),
  ).toBeVisible();
  await expect(
    page.locator('a[href="/avaliacao-veicular"]').first(),
  ).toHaveAttribute("href", "/avaliacao-veicular");
  await cleanLayout(page);
  await page.screenshot({
    path: "/tmp/evaluation-landing-" + test.info().project.name + ".png",
    fullPage: true,
  });
  if (test.info().project.name === "desktop") {
    await page.setViewportSize({ width: 820, height: 1180 });
    await cleanLayout(page);
    await page.setViewportSize({ width: 1280, height: 720 });
  }
  await page
    .getByRole("button", { name: "Alternar tema claro e escuro" })
    .click();
  await cleanLayout(page);
  await page.goto("/avaliacao-veicular/nova");
  await expect(
    page.getByRole("heading", { name: "Entre para realizar avaliações" }),
  ).toBeVisible();
  expect(
    (
      await page.request.get(
        "/api/vehicle-evaluation/evaluations?company=" + fixture.a,
      )
    ).status(),
  ).toBe(401);
  await signIn(page, fixture.actors.student.id);
  await page.goto("/avaliacao-veicular/treinamento");
  await expect(page.getByText("0 / 12 módulos concluídos")).toBeVisible();
  await page.getByLabel("Nível de aprendizagem").selectOption("Intermediário");
  await expect(
    page.getByRole("heading", { name: "Ferramentas e medições", exact: true }),
  ).toBeVisible();
  await cleanLayout(page);
  await page.getByLabel("Nível de aprendizagem").selectOption("Básico");
  const answers = trainingAnswers.fundamentos;
  for (let i = 0; i < answers.length; i++)
    await page
      .locator("fieldset")
      .nth(i)
      .getByRole("radio")
      .nth(answers[i])
      .check();
  await page.getByRole("button", { name: /Registrar respostas/ }).click();
  await expect(page.getByText("1 / 12 módulos concluídos")).toBeVisible();
  await page.reload();
  await expect(page.getByText("1 / 12 módulos concluídos")).toBeVisible();
});
test("operational inspection: autosave, evidence, conflicts, safety and immutable PDF", async ({
  page,
}) => {
  await signIn(page, fixture.actors.evaluator.id);
  await page.goto("/avaliacao-veicular/nova?brand=Jeep");
  await page
    .getByRole("button", { name: "Criar rascunho e identificar veículo" })
    .click();
  await expect(page).toHaveURL(/avaliacoes\/[0-9a-f-]+/);
  await expect(page.getByLabel("Marca", { exact: true })).toHaveValue("Jeep");
  const id = page.url().split("/").pop()!;
  await page.getByLabel("Placa (ABC1234 ou ABC1D23)").fill("ABC1D23");
  await page
    .getByLabel("Modelo", { exact: true })
    .fill("VEÍCULO FICTÍCIO — teste de navegador");
  await page.getByRole("button", { name: "Salvar agora", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Salvo no servidor" }),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Modelo", { exact: true })).toHaveValue(
    "VEÍCULO FICTÍCIO — teste de navegador",
  );
  await cleanLayout(page);
  await page
    .getByLabel("Permitir rascunho offline criptografado nesta aba")
    .check();
  await page.context().setOffline(true);
  await page.getByLabel("Cor", { exact: true }).fill("FICTÍCIO — offline");
  await expect(
    page
      .getByText(/Failed to fetch|Sem conexão|Falha de conexão|NetworkError/, {
        exact: false,
      })
      .first(),
  ).toBeVisible({ timeout: 10000 });
  await page.context().setOffline(false);
  await page.waitForFunction(() => navigator.onLine);
  await expect(
    page.getByRole("status").filter({ hasText: "Salvo no servidor" }),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Cor", { exact: true })).toHaveValue(
    "FICTÍCIO — offline",
  );
  const pdf = await PDFDocument.create();
  pdf.addPage();
  await page.locator("input[type=file]").setInputFiles([
    {
      name: "COMPROVANTE FICTÍCIO.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from(await pdf.save()),
    },
    {
      name: "IMAGEM FICTÍCIA.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        await page.evaluate(() => {
          const canvas = document.createElement("canvas");
          canvas.width = 320;
          canvas.height = 180;
          const ctx = canvas.getContext("2d")!;
          ctx.fillStyle = "#e8e8e8";
          ctx.fillRect(0, 0, 320, 180);
          ctx.fillStyle = "#152238";
          ctx.fillText("FOTOGRAFIA FICTÍCIA PARA TESTE", 20, 90);
          return canvas.toDataURL("image/png").split(",")[1];
        }),
        "base64",
      ),
    },
  ]);
  await expect(
    page.getByText("2 anexos no servidor · 0 pendentes"),
  ).toBeVisible();
  const loaded = await (
    await page.request.get("/api/vehicle-evaluation/evaluations/" + id)
  ).json();
  const file = loaded.evidence[0];
  expect(
    (
      await page.request.get("/api/vehicle-evaluation/files/" + file.id)
    ).status(),
  ).toBe(200);
  // Simulate another authorized tab saving an intervening revision.
  const newer = structuredClone(loaded.evaluation.data);
  newer.identification.version = "Outra aba fictícia";
  const saved = await page.request.put(
    "/api/vehicle-evaluation/evaluations/" + id,
    {
      headers: { Origin: "http://127.0.0.1:3100" },
      data: { revision: loaded.evaluation.revision, data: newer },
    },
  );
  expect(saved.status()).toBe(200);
  await page
    .getByLabel("Versão", { exact: true })
    .fill("Minha edição fictícia concorrente");
  await expect(
    page.getByRole("heading", { name: "Conflito de versões" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Usar a versão do servidor" }).click();
  await expect(page.getByLabel("Versão", { exact: true })).toHaveValue(
    "Outra aba fictícia",
  );
  await page
    .getByRole("button", { name: "8. Teste dinâmico", exact: true })
    .click();
  await expect(
    page.getByLabel("Teste dinâmico realizado pelo responsável"),
  ).toBeDisabled();
  await cleanLayout(page);
  await page
    .getByRole("button", { name: "3. Avarias e pintura", exact: true })
    .click();
  for (const view of ["rear", "left", "right", "top", "bottom", "front"]) {
    await page.getByLabel("Perspectiva do veículo").selectOption(view);
    await expect(page.locator(".ve-bodymap svg")).toBeVisible();
  }
  await page
    .getByRole("button", { name: "Selecionar Capô", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Medir pintura em Capô", exact: true })
    .click();
  await page.getByLabel("Material da superfície").selectOption("Aço");
  await page.getByLabel("Nova medição (µm)").fill("100");
  await page
    .getByRole("button", { name: "Adicionar medição", exact: true })
    .click();
  await page.getByLabel("Nova medição (µm)").fill("200");
  await page
    .getByRole("button", { name: "Adicionar medição", exact: true })
    .click();
  await expect(page.getByText("Média: 150.0 µm")).toBeVisible();
  await cleanLayout(page);
  await page
    .getByRole("button", { name: "4. Scanner e elétrica", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Adicionar código DTC", exact: true })
    .click();
  await page.getByLabel("Código DTC", { exact: true }).fill("P0106");
  await page
    .getByLabel("Módulo eletrônico", { exact: true })
    .fill("Módulo FICTÍCIO");
  await cleanLayout(page);
  await page
    .getByRole("button", { name: "5. Pneus e rodas", exact: true })
    .click();
  await page
    .getByLabel("Dianteiro esquerdo: classificação", { exact: true })
    .selectOption("conform");
  await page
    .getByRole("button", { name: "6. Manutenção", exact: true })
    .click();
  await page
    .getByRole("button", {
      name: "Adicionar registro de manutenção",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("heading", { name: /Histórico não comprovado/ }).first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "7. Documentos", exact: true })
    .click();
  await page
    .getByLabel("CRLV-e: natureza da informação", { exact: true })
    .selectOption("Autodeclarado");
  await page
    .getByRole("button", { name: "9. Custos e relatório", exact: true })
    .click();
  await page
    .getByLabel("Parecer, recomendações e limitações")
    .fill(
      "FICTÍCIO — inspeção incompleta, sem liberação e sem diagnóstico conclusivo.",
    );
  await page.getByRole("button", { name: "Salvar agora", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Salvo no servidor" }),
  ).toBeVisible();
  await page
    .getByRole("button", {
      name: "Emitir relatório técnico em PDF",
      exact: true,
    })
    .click();
  await expect(
    page.getByText(
      "Relatório emitido e revisão preservada. Abra o PDF nos relatórios abaixo.",
    ),
  ).toBeVisible();
  const final = await (
    await page.request.get("/api/vehicle-evaluation/evaluations/" + id)
  ).json();
  expect(final.evaluation.state).toBe("FINAL");
  const reportId = final.reports[0].id;
  const download = await page.request.get(
    "/api/vehicle-evaluation/reports/" + reportId + "?format=pdf",
  );
  expect(download.status()).toBe(200);
  const bytes = await download.body();
  expect(bytes.subarray(0, 4).toString()).toBe("%PDF");
  expect((await PDFDocument.load(bytes)).getPageCount()).toBeGreaterThan(5);
  await page.goto(
    "/avaliacao-veicular/avaliacoes/" + id + "?report=" + reportId,
  );
  await expect(
    page.getByRole("heading", { name: "Consulta à revisão emitida" }),
  ).toBeVisible();
  await cleanLayout(page);
  await page.goto("/aluno");
  await page.getByRole("button", { name: "Sair", exact: true }).click();
  await expect(page).toHaveURL("http://127.0.0.1:3100/");
  expect(
    await page.evaluate(
      () =>
        Object.keys(sessionStorage).filter((key) =>
          key.startsWith("edson-evaluation-"),
        ).length,
    ),
  ).toBe(0);
  expect(
    (
      await page.request.get("/api/vehicle-evaluation/files/" + file.id)
    ).status(),
  ).toBe(401);
  await signIn(page, fixture.actors.other.id);
  expect(
    (
      await page.request.get("/api/vehicle-evaluation/files/" + file.id)
    ).status(),
  ).toBe(404);
  expect(
    (
      await page.request.get("/api/vehicle-evaluation/reports/" + reportId)
    ).status(),
  ).toBe(404);
});
test("manager dashboards export actual XLSX and preserve CSRF protection", async ({
  page,
}) => {
  await signIn(page, fixture.actors.admin.id);
  await page.goto("/avaliacao-veicular/dashboard");
  await expect(
    page.getByRole("heading", { name: /Indicadores/ }),
  ).toBeVisible();
  await cleanLayout(page);
  for (const format of ["csv", "xlsx", "pdf"]) {
    const response = await page.request.get(
      "/api/vehicle-evaluation/exports?company=" +
        fixture.a +
        "&format=" +
        format,
    );
    expect(response.status()).toBe(200);
    if (format === "xlsx")
      expect((await response.body()).readUInt32LE()).toBe(0x04034b50);
  }
  expect(
    (
      await page.request.post("/api/vehicle-evaluation/evaluations", {
        headers: { Origin: "https://other.invalid" },
        data: { companyId: fixture.a },
      })
    ).status(),
  ).toBe(403);
  const invalid = await page.request.post(
    "/api/vehicle-evaluation/evaluations",
    {
      headers: { Origin: "http://127.0.0.1:3100" },
      data: { companyId: fixture.a, seed: { brand: "FICTÍCIO" } },
    },
  );
  expect(invalid.status()).toBe(201);
  const row = await invalid.json();
  const data = structuredClone(row.evaluation.data);
  data.items[components.find((c) => c.system === "brakes")!.id].status =
    "critical";
  data.dynamic.performed = true;
  const saved = await page.request.put(
    "/api/vehicle-evaluation/evaluations/" + row.evaluation.id,
    {
      headers: { Origin: "http://127.0.0.1:3100" },
      data: { revision: row.evaluation.revision, data },
    },
  );
  expect(saved.status()).toBe(200);
  expect((await saved.json()).data.dynamic.performed).toBe(false);
});
