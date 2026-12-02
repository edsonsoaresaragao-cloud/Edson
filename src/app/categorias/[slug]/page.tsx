import Link from "next/link";
import { notFound } from "next/navigation";
import { db } from "@/lib/db";
import { searchContent } from "@/lib/content";
import { PageHeading, ContentCard, Empty } from "@/components/content";
import { IgnitionExplorer } from "@/components/ignition-explorer";
import { InjectionExplorer } from "@/components/injection-explorer";
import { AbsExplorer } from "@/components/abs-explorer";
import { SteeringExplorer } from "@/components/steering-explorer";
import { CoolingExplorer } from "@/components/cooling-explorer";
import { AlternatorExplorer } from "@/components/alternator-explorer";
import { HvacExplorer } from "@/components/hvac-explorer";
import "@/components/battery/battery.css";
import { BatteryExplorer } from "@/components/battery-explorer";
import { SuspensionExplorer } from "@/components/suspension-explorer";
import { SensorActuatorCatalog } from "@/components/sensor-actuator-catalog";
import { StarterExplorer } from "@/components/starter-explorer";
import { ManualTransmissionExplorer } from "@/components/manual-transmission-explorer";
import { EvaluationLanding } from "@/components/vehicle-evaluation/landing";
import { AutomaticTransmissionExplorer } from "@/components/automatic-transmission-explorer";
export const dynamic = "force-dynamic";
export default async function Category({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { slug } = await params;
  const s = await searchParams;
  const c = await db.category.findUnique({
    where: { slug },
    include: { children: true },
  });
  if (!c) notFound();
  const { items } = await searchContent({
    category: slug,
    q: s.q,
    brand: s.brand,
    model: s.model,
    year: s.year,
  });
  const courses = await db.course.findMany({
    where: { status: "PUBLISHED", categorySlugs: { has: slug } },
  });
  return (
    <div className="container page-content">
      <PageHeading title={c.name} description={c.description} />
      {slug === "avaliacao-de-veiculos" && <EvaluationLanding initial={s} />}
      {slug === "sensores-e-atuadores" && <SensorActuatorCatalog />}
      {slug === "motor-de-partida" && <StarterExplorer />}
      {slug === "transmissao-manual" && <ManualTransmissionExplorer />}
      {slug === "transmissao-automatica" && <AutomaticTransmissionExplorer />}
      {slug === "bateria" && <BatteryExplorer />}
      {slug === "suspensao" && <SuspensionExplorer />}
      {slug === "ar-condicionado" && <HvacExplorer />}
      {slug === "alternador" && <AlternatorExplorer />}
      {slug === "arrefecimento" && <CoolingExplorer />}
      {slug === "freios-e-abs" && <AbsExplorer />}
      {slug === "injecao-eletronica" && <InjectionExplorer />}
      {slug === "ignicao" && <IgnitionExplorer />}
      {slug === "direcao-hidraulica-e-eletrica" && <SteeringExplorer />}
      {slug === "motor-e-componentes-internos" && (
        <Link className="engine-entry card" href="/explodedview">
          <span className="eyebrow">NOVO / ATLAS DE MOTORES</span>
          <h2>Motores em vista explodida ↗</h2>
          <p>
            Explore famílias nacionais e importadas, seus conjuntos e
            componentes em um catálogo visual interativo.
          </p>
          <span className="button">Explorar motores</span>
        </Link>
      )}
      {c.children.map((child) => (
        <Link
          key={child.id}
          className="badge"
          href={"/categorias/" + child.slug}
        >
          {child.name}
        </Link>
      ))}
      {slug === "sensores-e-atuadores" && (
        <h2>Conteúdos e vídeos relacionados</h2>
      )}
      {slug === "avaliacao-de-veiculos" && (
        <h2>Conteúdos relacionados à avaliação veicular</h2>
      )}
      <form className="filters">
        <label>
          Pesquisar
          <input name="q" defaultValue={s.q} />
        </label>
        <label>
          Marca
          <input name="brand" defaultValue={s.brand} />
        </label>
        <label>
          Modelo
          <input name="model" defaultValue={s.model} />
        </label>
        <label>
          Ano
          <input name="year" type="number" defaultValue={s.year} />
        </label>
        <button className="button">Filtrar</button>
      </form>
      {items.length ? (
        <div className="grid three">
          {items.map((i) => (
            <ContentCard item={i} key={i.id} />
          ))}
        </div>
      ) : slug === "avaliacao-de-veiculos" ? (
        <p className="muted">
          Não há publicações relacionadas a este filtro. O módulo de avaliação e
          o treinamento estão disponíveis acima.
        </p>
      ) : (
        <Empty />
      )}
      {courses.map((course) => (
        <Link
          className="record"
          href={"/cursos/" + course.slug}
          key={course.id}
        >
          {course.title} →
        </Link>
      ))}
    </div>
  );
}
