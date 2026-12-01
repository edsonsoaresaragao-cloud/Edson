"use client";
import { useEffect, useRef, useState } from "react";
import type {
  SearchCategory,
  SearchResponse,
  SearchSource,
} from "@/lib/automotive-search/contracts";
import {
  categoryEnabled,
  sourceInCategory,
  tabCategories,
} from "@/lib/automotive-search/categories";
import { readUnifiedEvents } from "@/lib/automotive-search/stream";

type Entry = {
  epoch: number;
  busy: boolean;
  result: SearchResponse | null;
  error: string;
  retryRequested?: boolean;
};

export function useCategorySearch(
  base: SearchResponse | null,
  tab: number,
  busy: boolean,
  epoch: number,
) {
  const [entries, setEntries] = useState<
    Partial<Record<SearchCategory, Entry>>
  >({});
  const controllers = useRef(new Map<SearchCategory, AbortController>());
  const category = tabCategories[tab];
  const entry =
    category && entries[category]?.epoch === epoch
      ? entries[category]
      : undefined;
  useEffect(() => {
    const current = controllers.current;
    return () => {
      for (const abort of current.values()) abort.abort();
      current.clear();
    };
  }, [epoch]);

  useEffect(() => {
    if (
      !base ||
      busy ||
      !category ||
      (entry && !entry.retryRequested) ||
      !categoryEnabled(base, category)
    )
      return;
    const available = [
      base,
      ...Object.values(entries)
        .filter((e) => e?.epoch === epoch)
        .map((e) => e?.result),
    ];
    const present = available.some(
      (r) =>
        r &&
        (category === "images"
          ? r.images.length || r.sources.some((s) => s.image && s.imagePage)
          : r.sources.some((s) => sourceInCategory(s, category))),
    );
    if (present && !entry?.retryRequested) return;
    const abort = new AbortController();
    controllers.current.set(category, abort);
    async function load() {
      setEntries((all) => ({
        ...all,
        [category!]: {
          epoch,
          busy: true,
          result: entry?.result || null,
          error: "",
        },
      }));
      let result: SearchResponse | null = entry?.result || null;
      let error = "";
      try {
        const params = new URLSearchParams({
          ...base!.query,
          category: category!,
          scope: "technical",
          stream: "1",
        });
        const response = await fetch(
          "/api/automotive-search/unified?" + params,
          { signal: abort.signal, cache: "no-store" },
        );
        await readUnifiedEvents(response, (event) => {
          if (event.type === "technical") {
            if (event.outcome.value?.status === "unavailable") {
              if (!result) result = event.outcome.value;
              error =
                "As fontes desta categoria não responderam. Os resultados disponíveis foram preservados.";
              return;
            }
            result = event.outcome.value || result;
            error = event.outcome.error || "";
          }
        });
        if (!result && !error)
          error =
            "Esta categoria não respondeu. Os demais resultados continuam disponíveis.";
      } catch {
        error =
          "Não foi possível atualizar esta categoria. Os demais resultados continuam disponíveis.";
      }
      if (!abort.signal.aborted) {
        setEntries((all) => ({
          ...all,
          [category!]: { epoch, busy: false, result, error },
        }));
        controllers.current.delete(category!);
      }
    }
    void load();
  }, [base, tab, busy, epoch, category, entry, entries]);

  const results = Object.values(entries)
    .filter((e): e is Entry => !!e && e.epoch === epoch && !!e.result)
    .map((e) => e.result!);
  const sources: SearchSource[] = [];
  const seen = new Set<string>();
  for (const result of [base, ...results]) {
    for (const source of result?.sources || []) {
      if (seen.has(source.url)) continue;
      seen.add(source.url);
      sources.push({ ...source, queriedAt: result!.queriedAt });
    }
  }
  return {
    sources,
    answer:
      base?.answer || results.find((result) => result.answer)?.answer || null,
    images: [base, ...results].flatMap((r) => r?.images || []),
    entry,
    category,
    retry() {
      if (!category) return;
      controllers.current.get(category)?.abort();
      setEntries((all) => ({
        ...all,
        [category]: {
          epoch,
          busy: false,
          result: all[category]?.result || null,
          error: "",
          retryRequested: true,
        },
      }));
    },
  };
}
