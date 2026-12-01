"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEvaluationDraft, type LoadedEvaluation } from "./use-draft";
import { useWorkspace } from "./workspace";
import { EvidencePanel } from "./evidence";
import {
  Identification,
  Checklist,
  Bodywork,
  Scanner,
  Tires,
  Maintenance,
  Documents,
  DynamicTest,
  Financial,
  type SectionProps,
} from "./editor-sections";
import { api, Box, Field, Check, Notice, money } from "./primitives";
import {
  permissions,
  opinions,
  type EvaluationData,
  type EvaluationRole,
} from "@/lib/vehicle-evaluation/model";
import {
  scoreEvaluation,
  financialSummary,
  localAdvice,
  validateFinal,
} from "@/lib/vehicle-evaluation/calculations";
export function NewEvaluation() {
  const { company } = useWorkspace();
  const router = useRouter();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  if (!company) return null;
  if (!permissions(company.role).write)
    return (
      <Notice>
        Seu perfil não permite criar avaliações. Solicite acesso operacional à
        gestão da empresa.
      </Notice>
    );
  return (
    <Box title="Iniciar uma avaliação real">
      <p>
        O rascunho será vinculado à empresa <strong>{company.name}</strong> e
        poderá ser retomado pelo histórico. Os itens começam como Não avaliado.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            const params = new URLSearchParams(window.location.search),
              rawYear = params.get("year"),
              year =
                rawYear && /^\d{4}$/.test(rawYear) ? Number(rawYear) : null;
            const body = await api<LoadedEvaluation>("evaluations", {
              method: "POST",
              body: JSON.stringify({
                companyId: company.id,
                seed: {
                  brand: (params.get("brand") || "").slice(0, 60),
                  model: (params.get("model") || "").slice(0, 150),
                  modelYear: year,
                },
              }),
            });
            router.push("/avaliacao-veicular/avaliacoes/" + body.evaluation.id);
          } catch (e) {
            setError(
              e instanceof Error
                ? e.message
                : "Não foi possível criar o rascunho.",
            );
            setBusy(false);
          }
        }}
      >
        <button className="ve-button" disabled={busy}>
          {busy ? "Criando rascunho…" : "Criar rascunho e identificar veículo"}
        </button>
      </form>
      {error && <Notice error>{error}</Notice>}
      <p>
        Registre apenas dados e documentos que você tem autorização para tratar.
        Evidências não ficam em uma galeria pública.
      </p>
    </Box>
  );
}
const stepNames = [
  "Identificação",
  "Checklist",
  "Avarias e pintura",
  "Scanner e elétrica",
  "Pneus e rodas",
  "Manutenção",
  "Documentos",
  "Teste dinâmico",
  "Custos e relatório",
];
export function EvaluationEditor({ id }: { id: string }) {
  const { session, setCompany } = useWorkspace();
  const store = useEvaluationDraft(id, session!.user.id),
    [step, setStep] = useState(0),
    [target, setTarget] = useState({
      id: "initial",
      label: "Fotografias iniciais do veículo",
    }),
    [evidencePending, setEvidencePending] = useState(false),
    [action, setAction] = useState(false),
    [notice, setNotice] = useState("");
  const { loaded, data } = store;
  useEffect(() => {
    if (loaded) setCompany(loaded.evaluation.companyId);
  }, [loaded, setCompany]);
  const { setLoaded } = store;
  const refreshEvidence = useCallback(async () => {
    const result = await api<LoadedEvaluation>("evaluations/" + id);
    setLoaded((old) =>
      old
        ? { ...old, evidence: result.evidence, reports: result.reports }
        : old,
    );
  }, [id, setLoaded]);
  if (!loaded || !data)
    return (
      <Notice error={store.message !== "Carregando avaliação…"}>
        {store.message}
      </Notice>
    );
  const access = permissions(loaded.role),
    readOnly = !access.write || loaded.evaluation.state === "FINAL",
    score = scoreEvaluation(data),
    finance = financialSummary(data);
  const change: SectionProps["change"] = (fn) => {
    if (readOnly) return;
    const next = structuredClone(data);
    fn(next);
    const s = scoreEvaluation(next);
    if (next.dynamic.performed && !s.dynamicAllowed)
      next.dynamic.performed = false;
    store.edit(next);
  };
  const onPhoto = (next: string, label: string) => {
    setTarget({ id: next, label });
    setTimeout(
      () =>
        document.getElementById("ve-evidence")?.scrollIntoView({
          behavior: window.matchMedia("(prefers-reduced-motion: reduce)")
            .matches
            ? "auto"
            : "smooth",
          block: "start",
        }),
      0,
    );
  };
  const props = { data, change, onPhoto };
  const Section = [
    Identification,
    Checklist,
    Bodywork,
    Scanner,
    Tires,
    Maintenance,
    Documents,
    DynamicTest,
    Financial,
  ][step];
  return (
    <>
      <div className="ve-savebar">
        <div>
          <strong>
            {data.identification.plate || "Veículo em identificação"} ·{" "}
            {loaded.evaluation.state === "FINAL"
              ? "Avaliação finalizada"
              : "Rascunho"}
          </strong>
          <p role="status">{store.message}</p>
        </div>
        <div className="ve-actions">
          {!readOnly && (
            <button
              className="ve-button"
              disabled={store.saving || action || store.conflict}
              type="button"
              onClick={() => void store.saveNow()}
            >
              {store.saving ? "Salvando…" : "Salvar agora"}
            </button>
          )}
          <Link
            className="ve-button ve-secondary"
            href="/avaliacao-veicular/historico"
          >
            Histórico
          </Link>
        </div>
      </div>
      {store.conflict && (
        <Box title="Conflito de versões">
          <Notice error>
            Outra pessoa ou aba alterou esta avaliação. Seu rascunho permanece
            nesta página; ele não sobrescreverá a versão do servidor.
          </Notice>
          <div className="ve-actions">
            <button type="button" onClick={() => void store.reload(true)}>
              Usar a versão do servidor
            </button>
            <button
              type="button"
              disabled={evidencePending}
              onClick={() => void store.duplicate()}
            >
              Criar cópia do rascunho
            </button>
            <button
              type="button"
              onClick={() => {
                const blob = new Blob([JSON.stringify(data, null, 2)], {
                    type: "application/json",
                  }),
                  url = URL.createObjectURL(blob),
                  a = document.createElement("a");
                a.href = url;
                a.download = "rascunho-avaliacao-" + id + ".json";
                a.click();
                URL.revokeObjectURL(url);
              }}
            >
              Baixar meu rascunho
            </button>
          </div>
          <small>
            A cópia contém os campos do rascunho; anexos permanecem na avaliação
            original. O arquivo baixado contém dados do veículo e deve ser
            guardado pelo responsável.
          </small>
        </Box>
      )}
      {loaded.evaluation.state === "FINAL" && (
        <Notice>
          O relatório emitido preserva sua revisão.{" "}
          {access.finalize && (
            <button
              type="button"
              disabled={action}
              onClick={async () => {
                setAction(true);
                try {
                  await api("evaluations/" + id + "/reopen", {
                    method: "POST",
                    body: JSON.stringify({ revision: store.revision() }),
                  });
                  await store.reload();
                } catch (e) {
                  setNotice(
                    e instanceof Error ? e.message : "Falha ao reabrir.",
                  );
                } finally {
                  setAction(false);
                }
              }}
            >
              Reabrir para uma nova revisão
            </button>
          )}
        </Notice>
      )}
      <div className="ve-stat-grid">
        <div className="ve-stat">
          <strong>{score.score === null ? "—" : score.score + "/100"}</strong>
          <span>Índice interno · {score.classification}</span>
        </div>
        <div className="ve-stat">
          <strong>
            {score.coverage === null ? "—" : score.coverage + "%"}
          </strong>
          <span>
            Cobertura · {score.assessed}/{score.applicable} aplicáveis
          </span>
        </div>
        <div className="ve-stat">
          <strong>{score.blockers.length}</strong>
          <span>Condições impeditivas registradas</span>
        </div>
        <div className="ve-stat">
          <strong>{money(finance.impact)}</strong>
          <span>Impacto operacional estimado</span>
        </div>
      </div>
      <progress
        className="ve-progress"
        value={score.assessed}
        max={Math.max(1, score.applicable)}
        aria-label="Cobertura da inspeção"
      />
      {score.blockers.length > 0 && (
        <Notice error>
          <strong>Condução e liberação impedidas:</strong>{" "}
          {score.blockers.join("; ")}. Encaminhe para avaliação e correção
          profissional.
        </Notice>
      )}
      {!readOnly && (
        <Check
          label="Permitir rascunho offline criptografado nesta aba"
          checked={store.offline}
          onChange={(v) =>
            void store.setOffline(v).catch((e) => setNotice(e.message))
          }
        />
      )}{" "}
      {store.offline && (
        <Notice>
          Use somente aparelho autorizado. Rascunho e anexos pendentes são
          criptografados localmente; a chave fica na sessão desta aba.
          Sincronização ocorre quando a conexão volta. Fechar a sessão pode
          impedir a recuperação local. O primeiro carregamento desconectado não
          é garantido.
        </Notice>
      )}
      <nav className="ve-steps" aria-label="Etapas da avaliação">
        {stepNames.map((name, i) => (
          <button
            type="button"
            key={name}
            aria-pressed={step === i}
            onClick={() => setStep(i)}
          >
            {i + 1}. {name}
          </button>
        ))}
      </nav>
      <fieldset className="ve-editor-fields" disabled={readOnly}>
        <legend className="sr-only">Campos da avaliação</legend>
        <Section {...props} />
      </fieldset>
      {step === 8 && (
        <>
          <Box title="Parecer técnico e emissão">
            <p>
              Nota e faixas são critérios internos. Cobertura incompleta não
              permite parecer de conformidade; falhas impeditivas exigem Não
              recomendado para liberação.
            </p>
            <fieldset className="ve-editor-fields" disabled={readOnly}>
              <div className="ve-form-grid">
                <Field
                  label="Parecer interno do responsável"
                  value={data.opinion}
                  options={opinions}
                  onChange={(v) =>
                    change((d) => (d.opinion = v as typeof data.opinion))
                  }
                />
                <Field
                  label="Identificação do responsável"
                  value={data.responsible}
                  onChange={(v) => change((d) => (d.responsible = v))}
                />
                <Field
                  label="Parecer, recomendações e limitações"
                  value={data.conclusion}
                  type="textarea"
                  maxLength={5000}
                  onChange={(v) => change((d) => (d.conclusion = v))}
                />
              </div>
            </fieldset>
            <details>
              <summary>Critérios e pontuação por sistema</summary>
              {score.bySystem.map((s) => (
                <p key={s.id}>
                  {s.name}: {s.score ?? "Sem item aplicável"} · peso {s.weight}%
                  · cobertura {s.assessed}/{s.applicable}
                </p>
              ))}
            </details>
            {!readOnly && access.finalize && (
              <button
                className="ve-button"
                type="button"
                disabled={
                  action || store.saving || evidencePending || store.conflict
                }
                onClick={async () => {
                  setNotice("");
                  const errors = validateFinal(data);
                  if (errors.length) {
                    setNotice(errors.slice(0, 8).join(" "));
                    return;
                  }
                  setAction(true);
                  try {
                    if (!(await store.saveNow())) return;
                    const result = await api<{ id: string }>(
                      "evaluations/" + id + "/finalize",
                      {
                        method: "POST",
                        body: JSON.stringify({ revision: store.revision() }),
                      },
                    );
                    setNotice(
                      "Relatório emitido e revisão preservada. Abra o PDF nos relatórios abaixo.",
                    );
                    await store.reload();
                    window.history.replaceState(
                      null,
                      "",
                      window.location.pathname + "?issued=" + result.id,
                    );
                  } catch (e) {
                    setNotice(
                      e instanceof Error
                        ? e.message
                        : "Não foi possível emitir.",
                    );
                  } finally {
                    setAction(false);
                  }
                }}
              >
                {action
                  ? "Emitindo relatório…"
                  : "Emitir relatório técnico em PDF"}
              </button>
            )}
            {!access.finalize && (
              <Notice>
                Seu perfil pode registrar informações conforme a permissão
                atribuída; a emissão final depende de um avaliador ou da gestão
                autorizada.
              </Notice>
            )}
            {evidencePending && (
              <Notice>
                Conclua a sincronização das evidências antes de emitir.
              </Notice>
            )}
            <p>
              Relatório interno, sem assinatura digital certificada. Não
              substitui laudo cautelar oficial, certificação de segurança ou
              inspeção legal obrigatória.
            </p>
          </Box>
          <AssistantPanel
            data={data}
            evaluationId={id}
            allowed={access.write}
          />
        </>
      )}
      {notice && (
        <Notice error={!notice.startsWith("Relatório emitido")}>
          {notice}
        </Notice>
      )}
      <EvidencePanel
        evaluationId={id}
        userId={session!.user.id}
        files={loaded.evidence}
        target={target.id}
        label={target.label}
        offline={store.offline}
        readOnly={readOnly}
        onRefresh={refreshEvidence}
        onPendingChange={setEvidencePending}
      />
      <Box title="Relatórios emitidos">
        {loaded.reports.length ? (
          loaded.reports.map((report) => (
            <article className="ve-item" key={report.id}>
              <h4>Revisão inspecionada {report.revision}</h4>
              <p>
                {new Date(report.createdAt).toLocaleString("pt-BR", {
                  timeZone: "America/Fortaleza",
                })}
              </p>
              <div className="ve-actions">
                <a
                  className="ve-button"
                  href={
                    "/api/vehicle-evaluation/reports/" +
                    report.id +
                    "?format=pdf"
                  }
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Abrir PDF autorizado ↗
                </a>
                <Link
                  className="ve-button ve-secondary"
                  href={
                    "/avaliacao-veicular/avaliacoes/" +
                    id +
                    "?report=" +
                    report.id
                  }
                >
                  Consultar revisão emitida
                </Link>
              </div>
              <small>Integridade da revisão: {report.hash}</small>
            </article>
          ))
        ) : (
          <p>Nenhum relatório emitido. O rascunho permanece no histórico.</p>
        )}
      </Box>
      {access.manage && (
        <AssignmentAndAudit
          evaluationId={id}
          companyId={loaded.evaluation.companyId}
          assigned={loaded.evaluation.assignedTo}
          beforeChange={store.saveNow}
          reload={() => void store.reload()}
        />
      )}
    </>
  );
}
function AssistantPanel({
  data,
  evaluationId,
  allowed,
}: {
  data: EvaluationData;
  evaluationId: string;
  allowed: boolean;
}) {
  const suggestions = localAdvice(data),
    [consent, setConsent] = useState(false),
    [busy, setBusy] = useState(false),
    [result, setResult] = useState<
      { componentId: string; hypothesis: string; tests: string }[]
    >([]),
    [notice, setNotice] = useState("");
  return (
    <Box title="Apoio técnico: hipóteses e investigação">
      <p>
        As orientações abaixo são regras educativas baseadas nos itens
        registrados. Não aprovam o veículo e não substituem testes.
      </p>
      {suggestions.length ? (
        suggestions.map((s) => (
          <details className="ve-item" key={s.componentId}>
            <summary>
              {s.component} · prioridade {s.priority.toLowerCase()}
            </summary>
            <p>
              <strong>Possíveis causas: </strong>
              {s.hypothesis}
            </p>
            <p>
              <strong>Testes e referência: </strong>
              {s.test}
            </p>
            <Notice>{s.safety}</Notice>
          </details>
        ))
      ) : (
        <p>
          Nenhum item de atenção, não conformidade ou condição crítica
          registrado.
        </p>
      )}
      {allowed && (
        <>
          <h4>Análise externa opcional por IA</h4>
          <p>
            Envia somente nomes dos componentes selecionados e orientações
            técnicas gerais. Não envia placa, chassi, nomes, observações, fotos
            ou documentos. Depende de API configurada e pode consumir créditos.
          </p>
          <Check
            label="Autorizo esta análise externa dos itens selecionados, sem dados pessoais"
            checked={consent}
            onChange={setConsent}
          />
          <button
            type="button"
            disabled={!consent || busy || !suggestions.length}
            onClick={async () => {
              setBusy(true);
              try {
                const value = await api<{
                  state: string;
                  message: string;
                  suggestions?: typeof result;
                }>("evaluations/" + evaluationId + "/assistant", {
                  method: "POST",
                  body: JSON.stringify({ consent: true }),
                });
                setResult(value.suggestions || []);
                setNotice(value.message || "Análise recebida.");
              } catch (e) {
                setNotice(
                  e instanceof Error
                    ? e.message
                    : "Não foi possível consultar a IA.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Consultando…" : "Solicitar hipóteses à IA"}
          </button>
          {notice && <Notice>{notice}</Notice>}
          {result.map((s, i) => (
            <article className="ve-item" key={i}>
              <h4>
                Hipótese de IA ·{" "}
                {
                  suggestions.find((v) => v.componentId === s.componentId)
                    ?.component
                }
              </h4>
              <p>{s.hypothesis}</p>
              <p>{s.tests}</p>
              <small>
                Sujeita à confirmação profissional. Não altera o parecer
                automaticamente.
              </small>
            </article>
          ))}
        </>
      )}
    </Box>
  );
}
function AssignmentAndAudit({
  evaluationId,
  companyId,
  assigned,
  beforeChange,
  reload,
}: {
  evaluationId: string;
  companyId: string;
  assigned: string | null;
  beforeChange: () => Promise<boolean>;
  reload: () => void;
}) {
  const [members, setMembers] = useState<
      { id: string; name: string; role: EvaluationRole }[]
    >([]),
    [selected, setSelected] = useState(assigned || ""),
    [audit, setAudit] = useState<
      {
        id: string;
        actorName: string;
        action: string;
        createdAt: string;
        details: unknown;
      }[]
    >([]),
    [message, setMessage] = useState("");
  return (
    <details
      className="ve-box"
      onToggle={async (e) => {
        if (!e.currentTarget.open) return;
        try {
          const [m, a] = await Promise.all([
            api<{ members: typeof members }>(
              "companies/" + companyId + "/members",
            ),
            api<{ audit: typeof audit }>(
              "evaluations/" + evaluationId + "/audit",
            ),
          ]);
          setMembers(m.members);
          setAudit(a.audit);
        } catch (e) {
          setMessage(e instanceof Error ? e.message : "Acesso indisponível.");
        }
      }}
    >
      <summary>Responsável designado e auditoria da avaliação</summary>
      <label className="ve-field">
        <span>Integrante designado</span>
        <select value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">Sem designação adicional</option>
          {members
            .filter((m) => m.role !== "ALUNO")
            .map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
        </select>
      </label>
      <button
        type="button"
        onClick={async () => {
          try {
            if (!(await beforeChange())) return;
            await api("evaluations/" + evaluationId + "/assign", {
              method: "POST",
              body: JSON.stringify({ userId: selected || null }),
            });
            setMessage("Designação registrada.");
            reload();
          } catch (e) {
            setMessage(e instanceof Error ? e.message : "Falha ao designar.");
          }
        }}
      >
        Salvar designação
      </button>
      {message && <Notice>{message}</Notice>}
      <div className="ve-audit">
        {audit.map((a) => (
          <details key={a.id}>
            <summary>
              {new Date(a.createdAt).toLocaleString("pt-BR", {
                timeZone: "America/Fortaleza",
              })}{" "}
              · {a.actorName} · {a.action}
            </summary>
            <pre>{JSON.stringify(a.details, null, 2)}</pre>
          </details>
        ))}
      </div>
    </details>
  );
}
