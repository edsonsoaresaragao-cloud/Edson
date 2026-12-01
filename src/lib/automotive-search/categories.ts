import type { SearchCategory, SearchResponse, SearchSource } from "./contracts";
import { normalizePartText } from "../parts/catalog";

export const searchTabs = [
  "PEÇAS",
  "TODOS",
  "IMAGENS",
  "VÍDEOS",
  "DIAGNÓSTICO",
  "ESQUEMAS",
  "CÓDIGOS",
  "MANUAIS",
] as const;
export const tabCategories: Partial<Record<number, SearchCategory>> = {
  2: "images",
  3: "videos",
  4: "diagnosis",
  5: "diagrams",
  6: "codes",
  7: "manuals",
};
const terms: Partial<Record<SearchCategory, RegExp>> = {
  diagnosis: /\b(diagnostico|defeito|testar|teste|testes|falha|reparo)\b/,
  diagrams:
    /\b(esquema|diagrama|diagramas|wiring|schematic|pinagem|vista explodida)\b/,
  codes: /\b[pcbu][0-9a-f]{4}\b|\b(dtc|codigo de falha|codigos de falha)\b/,
  manuals: /\b(manual|manuais|datasheet|boletim tecnico|catalogo tecnico)\b/,
};
const kinds = {
  diagnosis: "diagnosis",
  diagrams: "diagram",
  codes: "code",
  manuals: "manual",
} as const;

// A document may contain both a diagram and DTC information. Its original kind
// remains intact; category membership is not a claim about vehicle application.
export function sourceInCategory(
  source: SearchSource,
  category: SearchCategory,
) {
  if (category === "all") return true;
  if (category === "videos") return source.kind === "video";
  if (source.kind === "video" || category === "images") return false;
  if (source.kind === kinds[category]) return true;
  if (category === "manuals" && /\.pdf$/i.test(new URL(source.url).pathname))
    return true;
  return !!terms[category]?.test(
    normalizePartText(
      source.title + " " + source.snippet + " " + new URL(source.url).pathname,
    ),
  );
}

export function categoryEnabled(
  data: SearchResponse,
  category: SearchCategory,
) {
  return data.providers.some(
    ({ id, state }) =>
      state !== "not_configured" &&
      (category === "videos"
        ? id === "youtube"
        : category === "images"
          ? id.endsWith("-image")
          : id.endsWith("-web")),
  );
}

export function readSearchTab(params: URLSearchParams) {
  const tab = searchTabs.indexOf(
    params.get("auto_tab") as (typeof searchTabs)[number],
  );
  return tab < 0 ? null : tab;
}

export function updateSearchView(values: Record<string, string>) {
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(values)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  window.history.replaceState(null, "", url.pathname + url.search + url.hash);
}
