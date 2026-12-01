"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useWorkspace } from "./workspace";
import { api, Box, Notice, money } from "./primitives";
import {
  type EvaluationData,
  type Evidence,
  statusLabels,
} from "@/lib/vehicle-evaluation/model";
import type { summary } from "@/lib/vehicle-evaluation/repository";
import { components, systems } from "@/lib/vehicle-evaluation/catalog";
type Report = {
  id: string;
  evaluationId: string;
  companyId: string;
  revision: number;
  hash: string;
  createdAt: string;
  photos: Evidence[];
  snapshot: {
    data: EvaluationData;
    summary: ReturnType<typeof summary>;
    checklist?: {
      id: string;
      name: string;
      system: string;
      status: keyof typeof statusLabels;
      notes: string;
      recommendation: string;
    }[];
  };
};
export function ReportView({ id }: { id: string }) {
  const [report, setReport] = useState<Report | null>(null),
    [error, setError] = useState(""),
    { setCompany } = useWorkspace();
  useEffect(() => {
    const abort = new AbortController();
    api<Report>("reports/" + id, { signal: abort.signal })
      .then((value) => {
        setReport(value);
        setCompany(value.companyId);
      })
      .catch((e) => {
        if (!abort.signal.aborted) setError(e.message);
      });
    return () => abort.abort();
  }, [id, setCompany]);
  if (error) return <Notice error>{error}</Notice>;
  if (!report)
    return <Notice>Carregando revisão autorizada do relatório…</Notice>;
  const { data, summary: s } = report.snapshot,
    items =
      report.snapshot.checklist ||
      components.map((c) => ({ ...c, ...data.items[c.id] }));
  return (
    <>
      <Box title="Consulta à revisão emitida">
        <p>
          Este conteúdo pertence ao relatório preservado, não ao rascunho atual
          do veículo.
        </p>
        <h2>
          {data.identification.plate} · {data.identification.brand}{" "}
          {data.identification.model}
        </h2>
        <p>
          Avaliação {report.evaluationId} · revisão {report.revision} · emissão{" "}
          {new Date(report.createdAt).toLocaleString("pt-BR", {
            timeZone: "America/Fortaleza",
          })}
        </p>
        <div className="ve-actions">
          <a
            className="ve-button"
            href={"/api/vehicle-evaluation/reports/" + id + "?format=pdf"}
            target="_blank"
            rel="noopener noreferrer"
          >
            Abrir PDF desta revisão ↗
          </a>
          <Link
            className="ve-button ve-secondary"
            href={"/avaliacao-veicular/avaliacoes/" + report.evaluationId}
          >
            Abrir avaliação atual
          </Link>
        </div>
        <div className="ve-stat-grid">
          <div className="ve-stat">
            <strong>{s.score ?? "—"}/100</strong>
            <span>Índice interno da revisão</span>
          </div>
          <div className="ve-stat">
            <strong>{s.coverage ?? "—"}%</strong>
            <span>Cobertura inspecionada</span>
          </div>
          <div className="ve-stat">
            <strong>{money(s.finance.impact)}</strong>
            <span>Impacto operacional estimado</span>
          </div>
        </div>
        <h3>{data.opinion}</h3>
        <p>{data.conclusion}</p>
        <p>Responsável declarado: {data.responsible}</p>
        {s.blockers.length > 0 && (
          <Notice error>Condições impeditivas: {s.blockers.join("; ")}</Notice>
        )}
        <small>SHA-256 da revisão registrada: {report.hash}</small>
      </Box>
      <Box title="Checklist preservado">
        {systems.map((system) => (
          <details key={system.id}>
            <summary>{system.name}</summary>
            {items
              .filter((c) => c.system === system.id)
              .map((c) => (
                <article className="ve-item" key={c.id}>
                  <h4>
                    {c.name} · {statusLabels[c.status]}
                  </h4>
                  <p>{c.notes}</p>
                  <p>{c.recommendation}</p>
                </article>
              ))}
          </details>
        ))}
      </Box>
      <Box title="Evidências vinculadas a esta revisão">
        <div className="ve-file-grid">
          {report.photos.map((photo) => (
            <article className="ve-file" key={photo.id}>
              {photo.mime.startsWith("image/") && (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={"/api/vehicle-evaluation/files/" + photo.id}
                    alt={photo.caption || photo.name}
                    loading="lazy"
                  />
                </>
              )}
              <a
                href={"/api/vehicle-evaluation/files/" + photo.id}
                target="_blank"
                rel="noopener noreferrer"
              >
                {photo.name} ↗
              </a>
              <p>{photo.caption}</p>
            </article>
          ))}
        </div>
        <p>
          A consulta exige conta autorizada. Este relatório não substitui laudo
          cautelar oficial, certificação de segurança ou inspeção legal
          obrigatória.
        </p>
      </Box>
    </>
  );
}
