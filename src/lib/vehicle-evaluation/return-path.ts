export function evaluationReturnPath(value: unknown) {
  if (
    typeof value !== "string" ||
    value.length > 600 ||
    /[\\\x00-\x1f]/.test(value)
  )
    return null;
  try {
    const url = new URL(value, "https://return.invalid");
    if (
      url.origin !== "https://return.invalid" ||
      !(
        url.pathname === "/avaliacao-veicular" ||
        url.pathname.startsWith("/avaliacao-veicular/")
      )
    )
      return null;
    return url.pathname + url.search;
  } catch {
    return null;
  }
}
