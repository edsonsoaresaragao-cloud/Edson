"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./primitives";
import {
  readPrivateDraft,
  savePrivateDraft,
  removePrivateDraft,
} from "./offline";
import {
  permissions,
  type EvaluationData,
  type EvaluationRecord,
  type EvaluationRole,
  type Evidence,
} from "@/lib/vehicle-evaluation/model";
export type LoadedEvaluation = {
  evaluation: EvaluationRecord;
  role: EvaluationRole;
  evidence: Evidence[];
  reports: { id: string; revision: number; hash: string; createdAt: string }[];
};
export function useEvaluationDraft(id: string, userId: string) {
  const router = useRouter();
  const [loaded, setLoaded] = useState<LoadedEvaluation | null>(null),
    [data, setData] = useState<EvaluationData | null>(null),
    [dirty, setDirty] = useState(false),
    [saving, setSaving] = useState(false),
    [message, setMessage] = useState("Carregando avaliação…"),
    [conflict, setConflict] = useState(false),
    [offline, setOfflineState] = useState(false),
    [loadVersion, setLoadVersion] = useState(0),
    [retryBlocked, setRetryBlocked] = useState(false);
  const draft = useRef<EvaluationData | null>(null),
    revision = useRef(0),
    changes = useRef(0),
    saved = useRef(0),
    pending = useRef<Promise<boolean> | null>(null),
    active = useRef(true),
    offlineEnabled = useRef(false),
    offlineChain = useRef(Promise.resolve());
  const persist = useCallback(() => {
    offlineChain.current = offlineChain.current
      .then(async () => {
        if (offlineEnabled.current && draft.current)
          await savePrivateDraft(userId, id, {
            data: draft.current,
            revision: revision.current,
            pending: changes.current !== saved.current,
          });
      })
      .catch(() => {
        if (active.current)
          setMessage("Não foi possível gravar o rascunho offline nesta aba.");
      });
  }, [id, userId]);
  useEffect(() => {
    const abort = new AbortController();
    active.current = true;
    async function load() {
      try {
        const body = await api<LoadedEvaluation>("evaluations/" + id, {
          signal: abort.signal,
        });
        if (abort.signal.aborted) return;
        setLoaded(body);
        revision.current = body.evaluation.revision;
        changes.current = 0;
        saved.current = 0;
        let value = body.evaluation.data;
        const enabled =
          sessionStorage.getItem(
            "edson-evaluation-offline/" + userId + "/" + id,
          ) === "1";
        offlineEnabled.current = enabled;
        setOfflineState(enabled);
        let restored = false;
        if (enabled && body.evaluation.state === "DRAFT") {
          const local = await readPrivateDraft<{
            data: EvaluationData;
            revision: number;
            pending: boolean;
          }>(userId, id);
          if (local?.pending) {
            value = local.data;
            changes.current = 1;
            restored = true;
            setConflict(local.revision !== revision.current);
          }
        }
        draft.current = value;
        setData(value);
        setDirty(restored);
        setRetryBlocked(false);
        setMessage(
          restored
            ? "Rascunho local pendente restaurado. Confira a sincronização."
            : "Avaliação carregada do servidor.",
        );
      } catch (e) {
        if (!abort.signal.aborted)
          setMessage(
            e instanceof Error ? e.message : "Não foi possível carregar.",
          );
      }
    }
    void load();
    return () => {
      active.current = false;
      abort.abort();
    };
  }, [id, userId, loadVersion]);
  useEffect(() => {
    const clear = () => {
      offlineEnabled.current = false;
      setOfflineState(false);
      draft.current = null;
      saved.current = changes.current;
      setDirty(false);
      setLoaded(null);
      setData(null);
      setMessage("Sessão encerrada; os rascunhos locais foram removidos.");
    };
    window.addEventListener("edson-evaluation-offline-cleared", clear);
    return () =>
      window.removeEventListener("edson-evaluation-offline-cleared", clear);
  }, []);
  const edit = useCallback(
    (value: EvaluationData) => {
      draft.current = value;
      changes.current++;
      setData(value);
      setDirty(true);
      setRetryBlocked(false);
      setMessage("Alterações pendentes…");
      if (offlineEnabled.current) persist();
    },
    [persist],
  );
  const saveOnce = useCallback(async (): Promise<boolean> => {
    if (pending.current) return pending.current;
    if (!draft.current || saved.current === changes.current) return true;
    if (
      conflict ||
      !loaded ||
      loaded.evaluation.state !== "DRAFT" ||
      !permissions(loaded.role).write
    )
      return false;
    const sent = changes.current,
      value = draft.current;
    const task = (async () => {
      setSaving(true);
      setMessage("Salvando no servidor…");
      try {
        const result = await api<{
          revision: number;
          data: EvaluationData;
          warning: string;
        }>("evaluations/" + id, {
          method: "PUT",
          body: JSON.stringify({ revision: revision.current, data: value }),
        });
        if (!active.current) return false;
        revision.current = result.revision;
        saved.current = sent;
        setRetryBlocked(false);
        setLoaded((old) =>
          old
            ? {
                ...old,
                evaluation: {
                  ...old.evaluation,
                  revision: result.revision,
                  data: result.data,
                },
              }
            : old,
        );
        if (changes.current === sent) {
          draft.current = result.data;
          setData(result.data);
          setDirty(false);
        }
        if (offlineEnabled.current) persist();
        setMessage(
          result.warning ||
            "Salvo no servidor às " +
              new Date().toLocaleTimeString("pt-BR", {
                timeZone: "America/Fortaleza",
              }),
        );
        return true;
      } catch (e) {
        const status = (e as { status?: number }).status;
        if (status === 409) setConflict(true);
        if (status === 401 || status === 403 || status === 404) {
          setLoaded(null);
          setData(null);
        }
        setRetryBlocked(true);
        setMessage(
          e instanceof Error
            ? e.message
            : "Sem conexão. Rascunho pendente de sincronização.",
        );
        return false;
      } finally {
        setSaving(false);
        pending.current = null;
      }
    })();
    pending.current = task;
    return task;
  }, [conflict, id, loaded, persist]);
  const saveNow = useCallback(async () => {
    for (let i = 0; i < 5 && changes.current !== saved.current; i++)
      if (!(await saveOnce())) return false;
    return changes.current === saved.current;
  }, [saveOnce]);
  useEffect(() => {
    if (!dirty || saving || conflict || retryBlocked) return;
    const timer = setTimeout(() => void saveOnce(), 1000);
    return () => clearTimeout(timer);
  }, [data, dirty, saving, conflict, retryBlocked, saveOnce]);
  useEffect(() => {
    const online = () => {
      setRetryBlocked(false);
      if (dirty && !conflict) void saveNow();
    };
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, [dirty, conflict, saveNow]);
  useEffect(() => {
    const before = (event: BeforeUnloadEvent) => {
      if (changes.current !== saved.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", before);
    const link = async (event: MouseEvent) => {
      if (
        !dirty ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      )
        return;
      const a = (event.target as Element)?.closest(
        "a[href]",
      ) as HTMLAnchorElement | null;
      if (
        !a ||
        a.target === "_blank" ||
        a.download ||
        a.origin !== location.origin ||
        a.pathname === location.pathname
      )
        return;
      event.preventDefault();
      if (await saveNow()) router.push(a.pathname + a.search + a.hash);
    };
    document.addEventListener("click", link, true);
    return () => {
      window.removeEventListener("beforeunload", before);
      document.removeEventListener("click", link, true);
    };
  }, [dirty, router, saveNow]);
  async function setOffline(value: boolean) {
    offlineEnabled.current = value;
    setOfflineState(value);
    sessionStorage.setItem(
      "edson-evaluation-offline/" + userId + "/" + id,
      value ? "1" : "0",
    );
    if (!value) {
      await offlineChain.current;
      await removePrivateDraft(userId, id);
    } else persist();
  }
  async function duplicate() {
    if (!loaded || !draft.current) return;
    try {
      const result = await api<LoadedEvaluation>("evaluations", {
        method: "POST",
        body: JSON.stringify({
          companyId: loaded.evaluation.companyId,
          data: draft.current,
        }),
      });
      setDirty(false);
      saved.current = changes.current;
      router.push("/avaliacao-veicular/avaliacoes/" + result.evaluation.id);
    } catch (e) {
      setMessage(
        e instanceof Error ? e.message : "Não foi possível criar a cópia.",
      );
    }
  }
  return {
    loaded,
    data,
    dirty,
    saving,
    message,
    conflict,
    offline,
    edit,
    saveNow,
    setOffline,
    duplicate,
    async reload(discardLocal = false) {
      if (discardLocal) {
        await offlineChain.current;
        await removePrivateDraft(userId, id);
      }
      setConflict(false);
      setLoadVersion((v) => v + 1);
    },
    revision: () => revision.current,
    setLoaded,
  };
}
