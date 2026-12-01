"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useWorkspace } from "./workspace";
import { api, Box, Field, Notice, money } from "./primitives";
import {
  permissions,
  roles,
  roleLabels,
  defaultPolicy,
  policySchema,
  type EvaluationRole,
  type EvaluationData,
} from "@/lib/vehicle-evaluation/model";
import type { summary } from "@/lib/vehicle-evaluation/repository";
import { systems } from "@/lib/vehicle-evaluation/catalog";
type Filters = {
  q: string;
  brand: string;
  model: string;
  branch: string;
  workshop: string;
  evaluator: string;
  classification: string;
  state: string;
  from: string;
  to: string;
};
const empty: Filters = {
  q: "",
  brand: "",
  model: "",
  branch: "",
  workshop: "",
  evaluator: "",
  classification: "",
  state: "",
  from: "",
  to: "",
};
type Row = {
  id: string;
  state: string;
  updatedAt: string;
  identification: EvaluationData["identification"];
  summary: ReturnType<typeof summary>;
};
type Stats = {
  totals: {
    evaluations: number;
    vehicles: number;
    pending: number;
    conform: number;
    reservations: number;
    blocked: number;
    repair: number;
    average: number;
    impact: number;
    days: number;
  };
  breakdown: {
    dimension: string;
    label: string;
    count: number;
    repair: number;
  }[];
  issues: { system: string; component: string; count: number }[];
};
export function EvaluationHistory({ mode = "historico" }: { mode?: string }) {
  const { company } = useWorkspace();
  const [draft, setDraft] = useState(empty),
    [filters, setFilters] = useState(empty),
    [page, setPage] = useState(1),
    [list, setList] = useState<{ rows: Row[]; total: number } | null>(null),
    [stats, setStats] = useState<Stats | null>(null),
    [busy, setBusy] = useState(true),
    [error, setError] = useState("");
  const params = new URLSearchParams({
    company: company!.id,
    ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
  });
  params.set("page", String(page));
  if (mode === "relatorios") params.set("issued", "1");
  const query = params.toString();
  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      setBusy(true);
      setError("");
      try {
        const [rows, totals] = await Promise.all([
          api<{ rows: Row[]; total: number }>("evaluations?" + query, {
            signal: abort.signal,
          }),
          mode === "dashboard"
            ? api<Stats>("dashboard?" + query, { signal: abort.signal })
            : Promise.resolve(null),
        ]);
        if (!abort.signal.aborted) {
          setList(rows);
          setStats(totals);
        }
      } catch (e) {
        if (!abort.signal.aborted)
          setError(
            e instanceof Error ? e.message : "Falha ao carregar avaliações.",
          );
      } finally {
        if (!abort.signal.aborted) setBusy(false);
      }
    }
    void load();
    return () => abort.abort();
  }, [query, mode]);
  if (!company) return null;
  if (!permissions(company.role).read)
    return (
      <Notice>
        Seu perfil permite o treinamento. Solicite à gestão acesso operacional
        às avaliações.
      </Notice>
    );
  return (
    <>
      <Box
        title={
          mode === "dashboard"
            ? "Indicadores da empresa"
            : mode === "relatorios"
              ? "Avaliações e relatórios emitidos"
              : "Histórico de avaliações"
        }
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            setFilters({ ...draft });
          }}
        >
          <div className="ve-filters">
            {[
              ["q", "Placa"],
              ["branch", "Filial"],
              ["workshop", "Oficina"],
              ["brand", "Marca"],
              ["model", "Modelo"],
              ["evaluator", "Avaliador"],
            ].map(([key, label]) => (
              <Field
                key={key}
                label={label}
                value={draft[key as keyof Filters]}
                maxLength={key === "q" ? 20 : 150}
                onChange={(v) => setDraft({ ...draft, [key]: v })}
              />
            ))}
            <Field
              label="Início do período"
              value={draft.from}
              type="date"
              onChange={(v) => setDraft({ ...draft, from: v })}
            />
            <Field
              label="Fim do período"
              value={draft.to}
              type="date"
              onChange={(v) => setDraft({ ...draft, to: v })}
            />
            <Field
              label="Classificação interna"
              value={draft.classification}
              options={[
                "",
                "Excelente",
                "Boa",
                "Regular",
                "Ruim",
                "Condição crítica",
                "Inconclusiva",
              ]}
              onChange={(v) => setDraft({ ...draft, classification: v })}
            />
            <label className="ve-field">
              <span>Estado da avaliação</span>
              <select
                value={draft.state}
                onChange={(e) => setDraft({ ...draft, state: e.target.value })}
              >
                <option value="">Todos</option>
                <option value="DRAFT">Rascunho</option>
                <option value="FINAL">Finalizada</option>
              </select>
            </label>
          </div>
          <div className="ve-actions">
            <button className="ve-button" disabled={busy}>
              Aplicar filtros
            </button>
            <button
              type="button"
              onClick={() => {
                setDraft(empty);
                setFilters(empty);
                setPage(1);
              }}
            >
              Limpar filtros
            </button>
            {permissions(company.role).write && (
              <Link
                className="ve-button ve-secondary"
                href="/avaliacao-veicular/nova"
              >
                Nova avaliação
              </Link>
            )}
          </div>
        </form>
        {error && <Notice error>{error}</Notice>}
        {busy && <Notice>Consultando registros autorizados…</Notice>}
        {stats && (
          <>
            <div className="ve-stat-grid">
              {[
                ["Avaliações registradas", stats.totals.evaluations],
                ["Veículos com relatório emitido", stats.totals.vehicles],
                ["Avaliações pendentes", stats.totals.pending],
                ["Conformes nos itens inspecionados", stats.totals.conform],
                ["Com ressalvas", stats.totals.reservations],
                ["Não recomendados para liberação", stats.totals.blocked],
                ["Reparação estimada total", money(stats.totals.repair)],
                ["Reparação média estimada", money(stats.totals.average)],
                ["Dias estimados parados", stats.totals.days],
                ["Impacto financeiro estimado", money(stats.totals.impact)],
              ].map(([label, value]) => (
                <div className="ve-stat" key={String(label)}>
                  <strong>{value}</strong>
                  <span>{label}</span>
                </div>
              ))}
            </div>
            <p>
              Custos são estimativas informadas e incluem rascunhos.
              Conformidade considera somente relatórios emitidos; não é
              certificação oficial.
            </p>
            {["Filial", "Oficina", "Marca", "Modelo", "Mês", "Avaliador"].map(
              (dimension) => {
                const rows = stats.breakdown.filter(
                  (r) => r.dimension === dimension,
                );
                const max = Math.max(1, ...rows.map((r) => r.count));
                return (
                  <details key={dimension} open={dimension === "Mês"}>
                    <summary>
                      Avaliações por {dimension.toLocaleLowerCase("pt-BR")}
                    </summary>
                    {rows.map((r, i) => (
                      <div className="ve-chart-row" key={i}>
                        <span>{r.label || "Não informado"}</span>
                        <progress
                          value={r.count}
                          max={max}
                          aria-label={
                            (r.label || "Não informado") +
                            ": " +
                            r.count +
                            " avaliações"
                          }
                        />
                        <strong>{r.count}</strong>
                      </div>
                    ))}
                    {!rows.length && <p>Nenhum registro no período.</p>}
                  </details>
                );
              },
            )}
            <h4>
              Componentes com atenção, não conformidade ou condição crítica
              registrada
            </h4>
            <div
              className="ve-table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Tabela de registros: role para consultar todas as colunas"
            >
              <table>
                <thead>
                  <tr>
                    <th>Sistema</th>
                    <th>Componente</th>
                    <th>Registros</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.issues.map((r, i) => (
                    <tr key={i}>
                      <td>
                        {systems.find((s) => s.id === r.system)?.name ||
                          r.system}
                      </td>
                      <td>{r.component}</td>
                      <td>{r.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        {list && (
          <>
            <div className="ve-actions">
              <strong>{list.total} avaliações no filtro</strong>
              {["csv", "xlsx", "pdf"].map((format) => {
                const p = new URLSearchParams(params);
                p.set("format", format);
                p.delete("page");
                return (
                  <a
                    className="ve-button ve-secondary"
                    key={format}
                    href={"/api/vehicle-evaluation/exports?" + p}
                    download={"avaliacoes." + format}
                  >
                    {format === "xlsx"
                      ? "Exportar Excel"
                      : "Exportar " + format.toUpperCase()}
                  </a>
                );
              })}
            </div>
            {list.rows.map((row) => (
              <Link
                className="ve-record"
                key={row.id}
                href={"/avaliacao-veicular/avaliacoes/" + row.id}
              >
                <div className="ve-record-head">
                  <strong>
                    {row.identification.plate || "Placa em preenchimento"} ·{" "}
                    {row.identification.brand} {row.identification.model}
                  </strong>
                  <span className="ve-badge">
                    {row.state === "FINAL" ? "Finalizada" : "Rascunho"}
                  </span>
                </div>
                <p>
                  {row.identification.branch || "Filial não informada"} ·{" "}
                  {row.identification.evaluator} · {row.identification.date}
                </p>
                <p>
                  Índice {row.summary.score ?? "—"}/100 · Cobertura{" "}
                  {row.summary.coverage ?? "—"}% ·{" "}
                  {row.summary.blockers.length
                    ? "Condição impeditiva registrada"
                    : row.summary.classification}{" "}
                  · Reparação estimada {money(row.summary.finance.repair)}
                </p>
                <small>Abrir avaliação e relatórios →</small>
              </Link>
            ))}
            {!list.rows.length && (
              <div className="ve-empty">
                <h3>Nenhuma avaliação neste filtro</h3>
                <p>
                  Os indicadores serão calculados a partir das avaliações reais
                  registradas pela sua equipe.
                </p>
              </div>
            )}
            <div className="ve-actions">
              <button
                type="button"
                disabled={page === 1 || busy}
                onClick={() => setPage((v) => v - 1)}
              >
                Página anterior
              </button>
              <span>Página {page}</span>
              <button
                type="button"
                disabled={page * 50 >= list.total || busy}
                onClick={() => setPage((v) => v + 1)}
              >
                Próxima página
              </button>
            </div>
          </>
        )}
      </Box>
      {permissions(company.role).manage && <CompanySettings key={company.id} />}
    </>
  );
}
function CompanySettings() {
  const { company, reload } = useWorkspace();
  const [members, setMembers] = useState<
      { id: string; name: string; email: string; role: EvaluationRole }[]
    >([]),
    [email, setEmail] = useState(""),
    [role, setRole] = useState<EvaluationRole>("AVALIADOR"),
    [policy, setPolicy] = useState(() =>
      policySchema.parse(company?.settings.policy || defaultPolicy),
    ),
    [branches, setBranches] = useState(
      company?.settings.branches.join("\n") || "",
    ),
    [workshops, setWorkshops] = useState(
      company?.settings.workshops.join("\n") || "",
    ),
    [message, setMessage] = useState(""),
    [version, setVersion] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    api<{ members: typeof members }>("companies/" + company!.id + "/members", {
      signal: abort.signal,
    })
      .then((r) => setMembers(r.members))
      .catch((e) => {
        if (!abort.signal.aborted) setMessage(e.message);
      });
    return () => abort.abort();
  }, [company, version]);
  return (
    <details className="ve-box">
      <summary>Gestão de perfis, filiais e critérios internos</summary>
      <h3>Integrantes autorizados</h3>
      <p>
        A pessoa deve ter conta no portal. O perfil vale somente nesta empresa;
        aluno não acessa as inspeções e consultor tem leitura das avaliações
        designadas.
      </p>
      <form
        className="ve-form-grid"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api("companies/" + company!.id + "/members", {
              method: "POST",
              body: JSON.stringify({ email, role }),
            });
            setMessage("Perfil atualizado nesta empresa.");
            setVersion((v) => v + 1);
          } catch (e) {
            setMessage(
              e instanceof Error ? e.message : "Falha ao alterar perfil.",
            );
          }
        }}
      >
        <Field
          label="E-mail da conta cadastrada"
          type="email"
          value={email}
          onChange={setEmail}
        />
        <label className="ve-field">
          <span>Perfil na empresa</span>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as EvaluationRole)}
          >
            {roles.map((r) => (
              <option
                key={r}
                value={r}
                disabled={r === "ADMIN" && company!.role !== "ADMIN"}
              >
                {roleLabels[r]}
              </option>
            ))}
          </select>
        </label>
        <button className="ve-button">Adicionar / atualizar acesso</button>
      </form>
      <div
        className="ve-table-wrap"
        tabIndex={0}
        role="region"
        aria-label="Tabela de registros: role para consultar todas as colunas"
      >
        <table>
          <thead>
            <tr>
              <th>Nome</th>
              <th>E-mail</th>
              <th>Perfil</th>
              <th>Ação</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.id}>
                <td>{m.name}</td>
                <td>{m.email}</td>
                <td>{roleLabels[m.role]}</td>
                <td>
                  <button
                    type="button"
                    onClick={() => {
                      setEmail(m.email);
                      setRole(m.role);
                    }}
                  >
                    Editar perfil
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>Critérios das próximas avaliações</h3>
      <p>
        Critérios internos, sem certificação oficial. Avaliações existentes
        preservam sua versão de pesos e faixas. Regras impeditivas continuam
        independentes da nota.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            const settings = {
              policy: policySchema.parse(policy),
              branches: [
                ...new Set(
                  branches
                    .split("\n")
                    .map((v) => v.trim())
                    .filter(Boolean),
                ),
              ],
              workshops: [
                ...new Set(
                  workshops
                    .split("\n")
                    .map((v) => v.trim())
                    .filter(Boolean),
                ),
              ],
            };
            await api("companies/" + company!.id + "/settings", {
              method: "PUT",
              body: JSON.stringify(settings),
            });
            setMessage(
              "Critérios e cadastros atualizados para novas avaliações.",
            );
            reload();
          } catch (e) {
            setMessage(
              e instanceof Error ? e.message : "Confira os critérios.",
            );
          }
        }}
      >
        <div className="ve-form-grid">
          {systems
            .filter((s) => s.weight > 0)
            .map((s) => (
              <Field
                key={s.id}
                label={s.name + ": peso (%)"}
                value={policy.weights[s.id]}
                type="number"
                min={0}
                max={100}
                onChange={(v) =>
                  setPolicy({
                    ...policy,
                    weights: { ...policy.weights, [s.id]: Number(v) },
                  })
                }
              />
            ))}
          {[
            ["excellent", "Excelente a partir de"],
            ["good", "Boa a partir de"],
            ["regular", "Regular a partir de"],
            ["bad", "Ruim a partir de"],
          ].map(([key, label]) => (
            <Field
              key={key}
              label={label}
              value={policy.thresholds[key as keyof typeof policy.thresholds]}
              type="number"
              min={1}
              max={100}
              onChange={(v) =>
                setPolicy({
                  ...policy,
                  thresholds: { ...policy.thresholds, [key]: Number(v) },
                })
              }
            />
          ))}
          <Field
            label="Filiais (uma por linha)"
            value={branches}
            maxLength={10000}
            type="textarea"
            onChange={setBranches}
          />
          <Field
            label="Oficinas (uma por linha)"
            value={workshops}
            maxLength={10000}
            type="textarea"
            onChange={setWorkshops}
          />
        </div>
        <div className="ve-actions">
          <button className="ve-button">Salvar critérios internos</button>
        </div>
      </form>
      {message && <Notice>{message}</Notice>}
    </details>
  );
}
