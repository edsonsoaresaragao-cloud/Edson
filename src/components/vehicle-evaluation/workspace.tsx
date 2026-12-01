"use client";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import Link from "next/link";
import { api, Field, Box, Notice } from "./primitives";
import {
  roleLabels,
  type EvaluationRole,
} from "@/lib/vehicle-evaluation/model";
type Company = {
  id: string;
  name: string;
  role: EvaluationRole;
  settings: { branches: string[]; workshops: string[]; policy: unknown };
};
type Session = {
  user: { id: string; name: string };
  siteAdmin: boolean;
  companies: Company[];
};
const WorkspaceContext = createContext<{
  session: Session | null;
  company: Company | null;
  setCompany: (id: string) => void;
  reload: () => void;
  loading: boolean;
  error: string;
}>({
  session: null,
  company: null,
  setCompany: () => {},
  reload: () => {},
  loading: true,
  error: "",
});
export const useWorkspace = () => useContext(WorkspaceContext);
export function EvaluationWorkspace({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null),
    [companyId, setCompanyId] = useState(""),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [version, setVersion] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const result = await api<Session>("context", { signal: abort.signal });
        setSession(result);
        setCompanyId((old) =>
          result.companies.some((c) => c.id === old)
            ? old
            : result.companies[0]?.id || "",
        );
        setError("");
      } catch (e) {
        if (!abort.signal.aborted)
          setError(
            e instanceof Error
              ? e.message
              : "Não foi possível carregar o acesso.",
          );
      } finally {
        if (!abort.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => abort.abort();
  }, [version]);
  return (
    <WorkspaceContext.Provider
      value={{
        session,
        company: session?.companies.find((c) => c.id === companyId) || null,
        setCompany: setCompanyId,
        reload: () => setVersion((v) => v + 1),
        loading,
        error,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}
export function WorkspaceGate({
  children,
  fixed = false,
}: {
  children: ReactNode;
  fixed?: boolean;
}) {
  const { session, company, loading, error, setCompany, reload } =
    useWorkspace();
  const [name, setName] = useState("Edson Oficina"),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  if (loading) return <Notice>Carregando seu acesso às avaliações…</Notice>;
  if (!session)
    return (
      <Box title="Entre para realizar avaliações">
        <p>
          A aprendizagem é pública. Inspeções, fotografias e relatórios ficam
          restritos a contas e empresas autorizadas.
        </p>
        <Notice error>{error || "Entre na sua conta."}</Notice>
        <Link
          className="ve-button"
          href={
            "/login?next=" +
            encodeURIComponent(
              typeof window !== "undefined"
                ? window.location.pathname + window.location.search
                : "/avaliacao-veicular",
            )
          }
        >
          Entrar na minha conta
        </Link>
      </Box>
    );
  return (
    <>
      <div className="ve-company-bar">
        {session.companies.length > 0 && (
          <label className="ve-field">
            <span>Selecionar empresa autorizada</span>
            <select
              disabled={fixed}
              value={company?.id || ""}
              onChange={(e) => setCompany(e.target.value)}
            >
              {session.companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} · {roleLabels[c.role]}
                </option>
              ))}
            </select>
          </label>
        )}
        <small>
          {session.user.name}
          {company ? " · " + roleLabels[company.role] : ""}
        </small>
      </div>
      {!company && (
        <Notice>
          Solicite ao administrador seu vínculo e perfil na empresa. O
          treinamento pode ser realizado pela sua conta.
        </Notice>
      )}
      {session.siteAdmin && (
        <details>
          <summary>Cadastrar uma empresa</summary>
          <form
            className="ve-actions"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                await api("companies", {
                  method: "POST",
                  body: JSON.stringify({ name }),
                });
                setNotice(
                  "Empresa cadastrada. Você é o administrador inicial.",
                );
                reload();
              } catch (e) {
                setNotice(
                  e instanceof Error ? e.message : "Falha ao cadastrar.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            <Field label="Nome da empresa" value={name} onChange={setName} />
            <button className="ve-button" disabled={busy}>
              Cadastrar empresa
            </button>
          </form>
          {notice && <Notice>{notice}</Notice>}
        </details>
      )}
      {company && children}
    </>
  );
}
