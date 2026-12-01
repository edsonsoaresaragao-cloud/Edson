const sorts = ["relevance", "low", "high", "brand", "total"];
const conditions = ["all", "new", "used", "refurbished", "unknown"];
const amount = (v: string | undefined) =>
  v && /^\d{1,9}(?:[.,]\d{1,2})?$/.test(v) ? v.replace(",", ".") : "";
export function readOfferFilters(params: Record<string, string | undefined>) {
  return {
    sort: sorts.includes(params.offer_sort || "")
      ? params.offer_sort!
      : "relevance",
    store: params.offer_store?.slice(0, 160) || "all",
    partBrand: params.offer_brand?.slice(0, 160) || "all",
    condition: conditions.includes(params.offer_condition || "")
      ? params.offer_condition!
      : "all",
    minPrice: amount(params.offer_min),
    maxPrice: amount(params.offer_max),
    onlyPhoto: params.offer_photo === "1",
    confirmedOnly: params.offer_confirmed === "1",
  };
}
