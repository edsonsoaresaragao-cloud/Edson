"use client";
import { EvaluationWorkspace, WorkspaceGate, useWorkspace } from "./workspace";
import { EvaluationNavigation } from "./landing";
import { Training, ChecklistReference, DiagnosticLearning } from "./learning";
import { EvaluationHistory } from "./management";
import { NewEvaluation, EvaluationEditor } from "./editor";
import { ReportView } from "./report-view";
import "./evaluation.css";
export function EvaluationModule({
  section,
  id,
  reportId,
}: {
  section: string;
  id?: string;
  reportId?: string;
}) {
  return (
    <section className="ve" aria-label="Módulo de avaliação técnica veicular">
      <EvaluationNavigation active={section} />
      <EvaluationWorkspace>
        <ModuleContent section={section} id={id} reportId={reportId} />
      </EvaluationWorkspace>
    </section>
  );
}
function ModuleContent({
  section,
  id,
  reportId,
}: {
  section: string;
  id?: string;
  reportId?: string;
}) {
  const { company } = useWorkspace();
  if (section === "treinamento") return <Training />;
  if (section === "checklist") return <ChecklistReference />;
  if (section === "diagnostico" || section === "manutencao")
    return <DiagnosticLearning maintenance={section === "manutencao"} />;
  return (
    <WorkspaceGate fixed={!!id}>
      {reportId ? (
        <ReportView id={reportId} />
      ) : id ? (
        <EvaluationEditor id={id} />
      ) : section === "nova" ? (
        <NewEvaluation />
      ) : (
        <EvaluationHistory key={company?.id} mode={section} />
      )}
    </WorkspaceGate>
  );
}
