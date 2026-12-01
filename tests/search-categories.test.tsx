import { test } from "node:test";
import assert from "node:assert/strict";
import {
  emptyInput,
  type SearchCategory,
} from "../src/lib/automotive-search/contracts";
import { jobsFor, parseJob } from "../src/lib/automotive-search/providers";
import {
  categoryEnabled,
  sourceInCategory,
  readSearchTab,
} from "../src/lib/automotive-search/categories";
import { createAutomotiveSearch } from "../src/lib/automotive-search/service";
import { createUnifiedHandler } from "../src/lib/automotive-search/unified";
import { groundAnswer } from "../src/lib/automotive-search/ai";
import { readOfferFilters } from "../src/lib/parts/view-state";

const query = {
  ...emptyInput,
  q: "Sensor MAP",
  brand: "Hyundai",
  model: "HB20",
  year: "2026",
  engine: "1.0",
  code: "OEM-TEST",
};
const env = {
  AUTOMOTIVE_BRAVE_API_KEY: "PRIVATE_TEST_KEY",
  YOUTUBE_API_KEY: "PRIVATE_YT_KEY",
};

test("a consulta adicional usa apenas o adaptador da categoria e conserva os filtros", () => {
  for (const [category, id, focus] of [
    ["manuals", "brave-web", "manual de reparação"],
    ["diagrams", "brave-web", "diagrama elétrico"],
    ["diagnosis", "brave-web", "diagnóstico testes"],
    ["codes", "brave-web", "DTC"],
    ["images", "brave-image", "Sensor MAP"],
    ["videos", "youtube", "Sensor MAP"],
  ] as const) {
    const jobs = jobsFor({ ...query, category, source: "bosch" }, env);
    assert.equal(jobs.length, 1);
    assert.equal(jobs[0].id, id);
    assert.ok(jobs[0].url.searchParams.get("q")?.includes(focus));
    assert.match(
      jobs[0].url.searchParams.get("q")!,
      /Hyundai HB20 2026 1.0 OEM-TEST/,
    );
    if (category !== "videos")
      assert.match(jobs[0].url.searchParams.get("q")!, /site:bosch/);
  }
  assert.equal(
    jobsFor(
      { ...query, category: "videos" },
      { AUTOMOTIVE_BRAVE_API_KEY: "KEY" },
    ).length,
    0,
  );
});

test("um PDF com diagrama e DTC participa das categorias correspondentes sem inventar aplicação", () => {
  const source = parseJob(jobsFor(query, env)[0], {
    web: {
      results: [
        {
          title: "Manual do sensor MAP: diagrama e P0106",
          url: "https://www.bosch.com/manual-map.pdf",
          description:
            "Teste do circuito. Aplicação a conferir na documentação.",
        },
      ],
    },
  }).sources[0];
  assert.equal(source.kind, "manual");
  for (const category of [
    "manuals",
    "diagrams",
    "codes",
    "diagnosis",
  ] as SearchCategory[])
    assert.equal(sourceInCategory(source, category), true);
  assert.equal(sourceInCategory(source, "videos"), false);
  assert.equal(
    sourceInCategory({ ...source, kind: "video" }, "manuals"),
    false,
  );
});

test("pesquisa adicional tem cache próprio; falha parcial pode ser recuperada sem esperar expiração", async () => {
  let calls = 0,
    imageFailure = true;
  const search = createAutomotiveSearch({
    fetcher: async (input) => {
      calls++;
      const url = new URL(String(input));
      if (url.pathname.includes("/images/"))
        return imageFailure
          ? new Response("limite", { status: 429 })
          : Response.json({ results: [] });
      return Response.json({
        web: {
          results: [
            {
              title: "Manual Sensor MAP",
              url: "https://www.bosch.com/manual-map.pdf",
              description: "Informação da fonte.",
            },
          ],
        },
      });
    },
  });
  const key = { AUTOMOTIVE_BRAVE_API_KEY: env.AUTOMOTIVE_BRAVE_API_KEY };
  const partial = await search(query, key);
  assert.equal(
    partial.providers.find((p) => p.id === "brave-image")?.state,
    "limited",
  );
  assert.equal(partial.sources.length, 1);
  imageFailure = false;
  const recovered = await search(query, key);
  assert.equal(recovered.cached, false);
  assert.equal(
    recovered.providers.find((p) => p.id === "brave-image")?.state,
    "ok",
  );
  assert.equal(calls, 4);
  await search(query, key);
  assert.equal(calls, 4);
  const category = await search({ ...query, category: "manuals" }, key);
  assert.equal(calls, 5);
  assert.equal(category.query.category, "manuals");
  assert.equal(
    (await search({ ...query, category: "manuals" }, key)).cached,
    true,
  );
  assert.equal(calls, 5);
  assert.equal(categoryEnabled(category, "manuals"), true);
  assert.equal(categoryEnabled(category, "videos"), false);
});

test("o endpoint valida a categoria antes de chamar fontes e não repete ofertas no complemento técnico", async () => {
  let technical = 0,
    commercial = 0;
  const handler = createUnifiedHandler({
    technical: async (request) => {
      technical++;
      assert.equal(
        new URL(request.url).searchParams.get("category"),
        "manuals",
      );
      return Response.json({ version: 1, sources: [], status: "empty" });
    },
    commercial: async () => {
      commercial++;
      throw new Error("Não deve consultar ofertas");
    },
  });
  assert.equal(
    (
      await handler(
        new Request(
          "https://portal.test/api?q=MAP&scope=technical&category=invalid",
        ),
      )
    ).status,
    400,
  );
  assert.equal(technical, 0);
  assert.equal(
    (
      await handler(
        new Request(
          "https://portal.test/api?q=MAP&scope=technical&category=manuals",
        ),
      )
    ).status,
    200,
  );
  assert.equal(technical, 1);
  assert.equal(commercial, 0);
});

test("a resposta direta contém apenas fatos aprovados e mantém a classificação de hipótese", () => {
  const source = parseJob(jobsFor(query, env)[0], {
    web: {
      results: [
        {
          title: "Sensor MAP",
          url: "https://www.bosch.com/map",
          description: "Mede pressão. Conexão danificada pode causar falha.",
        },
      ],
    },
  }).sources[0];
  const answer = groundAnswer(
    {
      summary: "Troque imediatamente; use 999 V.",
      facts: [
        {
          category: "function",
          text: "Mede pressão.",
          sourceIds: [source.id],
          status: "general",
        },
        {
          category: "diagnosis",
          text: "Conexão danificada pode causar falha.",
          sourceIds: [source.id],
          status: "general",
        },
        {
          category: "technical",
          text: "Use 999 V.",
          sourceIds: [source.id],
          status: "general",
        },
      ],
      missing: [],
      related: [],
    },
    [source],
  );
  assert.match(answer.summary, /Mede pressão/);
  assert.match(answer.summary, /Hipótese: Conexão/);
  assert.doesNotMatch(answer.summary, /999|Troque/);
  assert.equal(answer.facts.length, 2);
});

test("links compartilhados validam aba e filtros de preço antes da restauração", () => {
  assert.equal(readSearchTab(new URLSearchParams("auto_tab=MANUAIS")), 7);
  assert.equal(
    readSearchTab(new URLSearchParams("auto_tab=inexistente")),
    null,
  );
  assert.deepEqual(
    readOfferFilters({
      offer_sort: "bad",
      offer_condition: "bad",
      offer_min: "-1",
      offer_max: "Infinity",
    }),
    readOfferFilters({}),
  );
  assert.deepEqual(
    readOfferFilters({
      offer_sort: "low",
      offer_store: "Loja A",
      offer_max: "150,50",
      offer_photo: "1",
    }),
    {
      ...readOfferFilters({}),
      sort: "low",
      store: "Loja A",
      maxPrice: "150.50",
      onlyPhoto: true,
    },
  );
});
