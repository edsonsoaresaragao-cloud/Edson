import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { LocalReferences } from "../src/components/automotive-search/local-references";
import { createAutomotiveSearch } from "../src/lib/automotive-search/service";
import { emptyInput } from "../src/lib/automotive-search/contracts";

test("a busca sem API exibe a referência real do sensor MAP com origem local", async () => {
  const search = createAutomotiveSearch({
    fetcher: async () => {
      throw new Error("Uma consulta sem API não deve acessar fontes externas.");
    },
  });
  const result = await search({ ...emptyInput, q: "Sensor MAP HB20 2026" }, {});
  assert.equal(result.status, "not_configured");
  assert.equal(result.sources.length, 0);
  assert.ok(result.localReferences.length > 0);
  const markup = renderToStaticMarkup(
    createElement(LocalReferences, { references: result.localReferences }),
  );
  assert.match(markup, /Referências do portal/);
  assert.match(markup, /acervo local/);
  for (const reference of result.localReferences) {
    assert.ok(markup.includes(reference.name));
    assert.ok(markup.includes(reference.href.replace(/&/g, "&amp;")));
  }
  assert.doesNotMatch(markup, /VER OFERTA|Preço no anúncio|www\.youtube/);
});

test("consulta sem correspondência local não cria uma referência fictícia", () => {
  assert.equal(
    renderToStaticMarkup(createElement(LocalReferences, { references: [] })),
    "",
  );
});
