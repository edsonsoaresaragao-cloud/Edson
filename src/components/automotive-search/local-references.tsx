import Link from "next/link";
import type { SearchResponse } from "@/lib/automotive-search/contracts";

export function LocalReferences({
  references,
}: {
  references: SearchResponse["localReferences"];
}) {
  if (!references.length) return null;
  return (
    <section className="auto-local" aria-label="Referências do portal">
      <h3>Referências do portal</h3>
      <p>Conteúdo educativo do EDSON OFICINA, consultado no acervo local.</p>
      {references.map((reference) => (
        <article className="auto-source" key={reference.href + reference.name}>
          <h4>{reference.name}</h4>
          <p>{reference.function}</p>
          {reference.notes && <p>{reference.notes}</p>}
          <Link href={reference.href}>
            Explorar {reference.name} no portal ↗
          </Link>
        </article>
      ))}
    </section>
  );
}
