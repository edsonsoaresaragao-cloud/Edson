import { notFound } from "next/navigation";
import { PageHeading } from "@/components/content";
import { EvaluationLanding } from "@/components/vehicle-evaluation/landing";
import { EvaluationModule } from "@/components/vehicle-evaluation/module";
export const dynamic = "force-dynamic";
export const metadata = {
  title: "Avaliação Técnica Veicular",
  description:
    "Aprendizagem, inspeções privadas, evidências e relatórios internos de avaliação veicular.",
};
const names: Record<string, string> = {
  nova: "Nova avaliação veicular",
  historico: "Histórico de avaliações",
  checklist: "Checklist de inspeção",
  treinamento: "Aprendizado em avaliação veicular",
  diagnostico: "Diagnóstico por evidências",
  manutencao: "Manutenção e histórico",
  relatorios: "Relatórios técnicos internos",
  dashboard: "Gestão técnica veicular",
};
export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ section?: string[] }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const paths = (await params).section || [],
    query = await searchParams;
  if (!paths.length)
    return (
      <div className="container page-content">
        <PageHeading
          title="Avaliação Técnica Veicular"
          description="Aprenda a avaliar e documente inspeções com evidências, critérios internos e responsabilidade profissional."
        />
        <EvaluationLanding initial={query} />
      </div>
    );
  const section = paths[0],
    id = section === "avaliacoes" && paths.length === 2 ? paths[1] : undefined;
  if (id && !/^[0-9a-f-]{36}$/i.test(id)) notFound();
  if (!id && (!names[section] || paths.length !== 1)) notFound();
  return (
    <div className="container page-content">
      <PageHeading
        title={id ? "Avaliação técnica do veículo" : names[section]}
        description="EDSON OFICINA · Conhecimento, evidências e decisões profissionais."
      />
      <EvaluationModule
        section={section}
        id={id}
        reportId={typeof query.report === "string" ? query.report : undefined}
      />
    </div>
  );
}
