import Link from "next/link";
import { EngineCatalog } from "@/components/engine-catalog";
export const metadata = {
  title: "Motores em vista explodida",
  description:
    "Catálogo educativo de famílias de motores nacionais e importados, com vistas explodidas ilustrativas e componentes interativos.",
};
export default function ExplodedViewPage() {
  return (
    <div className="container page-content engine-page">
      <Link
        className="engine-back"
        href="/categorias/motor-e-componentes-internos"
      >
        ← Motor e componentes internos
      </Link>
      <EngineCatalog />
      <section className="card section">
        <h2>Volkswagen Tera — distribuição e arrefecimento</h2>
        <Link href="/academy/aulas/volkswagen-tera-correia-dentada" className="text-link">
          Ver esquema da correia, do tensor e da bomba d’água
        </Link>
      </section>
    </div>
  );
}
