"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, Field, Notice } from "./primitives";
import {
  savePrivateDraft,
  readPrivateDraft,
  removePrivateDraft,
} from "./offline";
import type { Evidence } from "@/lib/vehicle-evaluation/model";
type Pending = {
  id: string;
  name: string;
  mime: string;
  data: string;
  target: string;
  caption: string;
};
async function prepare(file: File) {
  if (
    file.type === "application/pdf" ||
    file.name.toLowerCase().endsWith(".pdf")
  ) {
    if (file.size > 5 * 1024 * 1024)
      throw new Error("Documento deve ter até 5 MB.");
    return file;
  }
  if (!["image/jpeg", "image/png"].includes(file.type))
    throw new Error("Envie fotografias JPEG/PNG ou documento PDF.");
  if (file.size > 25 * 1024 * 1024)
    throw new Error(
      "Fotografia original deve ter até 25 MB antes da compressão.",
    );
  let image: ImageBitmap;
  try {
    image = await createImageBitmap(file);
  } catch {
    throw new Error(
      "Não foi possível abrir esta imagem. Selecione uma fotografia JPEG ou PNG válida.",
    );
  }
  try {
    const scale = Math.min(1, 1600 / Math.max(image.width, image.height)),
      canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Não foi possível preparar a fotografia.");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (v) =>
          v
            ? resolve(v)
            : reject(new Error("Falha ao comprimir a fotografia.")),
        "image/jpeg",
        0.78,
      ),
    );
    return new File([blob], file.name.replace(/\.[^.]+$/, "") + ".jpg", {
      type: "image/jpeg",
    });
  } finally {
    image.close();
  }
}
const encode = (file: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("Não foi possível ler o arquivo."));
    reader.readAsDataURL(file);
  });
function decode(row: Pending) {
  return new Blob([Uint8Array.from(atob(row.data), (c) => c.charCodeAt(0))], {
    type: row.mime,
  });
}
export function EvidencePanel({
  evaluationId,
  userId,
  files,
  target,
  label,
  offline,
  readOnly,
  onRefresh,
  onPendingChange,
}: {
  evaluationId: string;
  userId: string;
  files: Evidence[];
  target: string;
  label: string;
  offline: boolean;
  readOnly: boolean;
  onRefresh: () => Promise<void>;
  onPendingChange: (pending: boolean) => void;
}) {
  const [pending, setPending] = useState<Pending[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [caption, setCaption] = useState(""),
    [all, setAll] = useState(false),
    [retry, setRetry] = useState(0),
    [preparing, setPreparing] = useState(false);
  const queue = useRef<Pending[]>([]),
    active = useRef(true),
    syncing = useRef(false),
    enabled = useRef(offline),
    chain = useRef(Promise.resolve());
  const persist = useCallback(() => {
    chain.current = chain.current
      .then(async () => {
        if (enabled.current && active.current)
          await savePrivateDraft(
            userId,
            evaluationId + "/files",
            queue.current,
          );
      })
      .catch(() => {
        if (active.current)
          setError("Não foi possível guardar os anexos offline nesta aba.");
      });
  }, [evaluationId, userId]);
  const update = useCallback(
    (next: Pending[]) => {
      queue.current = next;
      setPending(next);
      persist();
    },
    [persist],
  );
  useEffect(() => {
    active.current = true;
    async function load() {
      if (!offline) return;
      const saved = await readPrivateDraft<Pending[]>(
        userId,
        evaluationId + "/files",
      );
      if (saved && active.current) {
        queue.current = saved;
        setPending(saved);
      }
    }
    void load();
    return () => {
      active.current = false;
    };
  }, [evaluationId, userId, offline]);
  useEffect(() => {
    enabled.current = offline;
    if (!offline) {
      void chain.current
        .then(() => removePrivateDraft(userId, evaluationId + "/files"))
        .catch(() => {});
    } else persist();
  }, [offline, evaluationId, userId, persist]);
  useEffect(() => {
    const clear = () => {
      enabled.current = false;
      queue.current = [];
      setPending([]);
    };
    window.addEventListener("edson-evaluation-offline-cleared", clear);
    return () =>
      window.removeEventListener("edson-evaluation-offline-cleared", clear);
  }, []);
  useEffect(() => {
    const online = () => setRetry((v) => v + 1);
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, []);
  const sync = useCallback(async () => {
    if (
      readOnly ||
      syncing.current ||
      !queue.current.length ||
      !navigator.onLine
    )
      return;
    syncing.current = true;
    setBusy(true);
    setError("");
    try {
      while (queue.current.length && active.current) {
        const row = queue.current[0],
          form = new FormData();
        form.set("id", row.id);
        form.set("target", row.target);
        form.set("caption", row.caption);
        form.set("file", decode(row), row.name);
        await api("evaluations/" + evaluationId + "/evidence", {
          method: "POST",
          body: form,
        });
        if (!active.current) break;
        update(queue.current.filter((p) => p.id !== row.id));
      }
      if (active.current) await onRefresh();
    } catch (e) {
      if (active.current)
        setError(
          e instanceof Error
            ? e.message
            : "Anexo pendente; tente novamente após reconectar.",
        );
    } finally {
      syncing.current = false;
      if (active.current) setBusy(false);
    }
  }, [evaluationId, readOnly, update, onRefresh]);
  useEffect(() => {
    void sync();
  }, [sync, retry, pending.length]);
  useEffect(
    () => onPendingChange(pending.length > 0 || busy || preparing),
    [pending.length, busy, preparing, onPendingChange],
  );
  const visible = files.filter((f) => all || f.target === target),
    local = pending.filter((f) => all || f.target === target);
  return (
    <section className="ve-box" id="ve-evidence">
      <h3>Evidências: {all ? "todas as regiões" : label}</h3>
      <p>
        Arquivos privados vinculados a esta avaliação. Fotografias são reduzidas
        para envio; o original do aparelho não é alterado.
      </p>
      <div className="ve-actions">
        <button type="button" onClick={() => setAll((v) => !v)}>
          {all ? "Mostrar região selecionada" : "Todas as evidências"}
        </button>
        <span>
          {files.length} anexos no servidor · {pending.length} pendentes
        </span>
      </div>
      {!readOnly && (
        <div className="ve-photo-upload">
          <Field
            label="Observação da próxima fotografia ou documento"
            value={caption}
            onChange={setCaption}
            maxLength={500}
          />
          <label className="ve-field">
            <span>Fotografar ou anexar arquivos em {label}</span>
            <input
              type="file"
              multiple
              capture="environment"
              accept="image/jpeg,image/png,application/pdf"
              disabled={busy || preparing}
              onChange={async (e) => {
                setPreparing(true);
                onPendingChange(true);
                const selected = Array.from(e.target.files || []);
                e.target.value = "";
                try {
                  if (selected.length > 10)
                    throw new Error("Selecione até 10 arquivos por envio.");
                  const prepared: Pending[] = [];
                  for (const file of selected) {
                    const ready = await prepare(file);
                    prepared.push({
                      id: crypto.randomUUID(),
                      name: ready.name,
                      mime: ready.type,
                      target,
                      caption,
                      data: await encode(ready),
                    });
                  }
                  if (
                    queue.current.reduce(
                      (n, p) => n + p.data.length * 0.75,
                      0,
                    ) +
                      prepared.reduce((n, p) => n + p.data.length * 0.75, 0) >
                    25 * 1024 * 1024
                  )
                    throw new Error("A fila local excede 25 MB.");
                  update([...queue.current, ...prepared]);
                  setRetry((v) => v + 1);
                } catch (e) {
                  setError(
                    e instanceof Error
                      ? e.message
                      : "Falha ao preparar arquivos.",
                  );
                } finally {
                  setPreparing(false);
                }
              }}
            />
          </label>
          <small>
            JPEG/PNG e PDF. Até 5 MB por arquivo; 50 anexos e 25 MB por
            avaliação. A câmera depende do navegador e das permissões do
            aparelho.{" "}
            {!offline &&
              "Sem a opção offline, anexos pendentes ficam apenas na memória desta página."}
          </small>
        </div>
      )}
      {error && <Notice error>{error}</Notice>}
      {pending.length > 0 && !busy && (
        <button type="button" onClick={() => setRetry((v) => v + 1)}>
          Tentar enviar anexos pendentes
        </button>
      )}
      {busy && (
        <Notice>
          Enviando evidências… Aguarde a conclusão antes de emitir o relatório.
        </Notice>
      )}
      <div className="ve-file-grid">
        {visible.map((file) => (
          <article className="ve-file" key={file.id}>
            {file.mime.startsWith("image/") && (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={"/api/vehicle-evaluation/files/" + file.id}
                  alt={file.caption || file.name}
                  loading="lazy"
                />
              </>
            )}
            <a
              href={"/api/vehicle-evaluation/files/" + file.id}
              target="_blank"
              rel="noopener noreferrer"
            >
              {file.name} ↗
            </a>
            <p>{file.caption}</p>
            <small>{file.target}</small>
            {!readOnly && (
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  try {
                    await api("files/" + file.id, { method: "DELETE" });
                    await onRefresh();
                  } catch (e) {
                    setError(
                      e instanceof Error ? e.message : "Falha ao remover.",
                    );
                  }
                }}
              >
                Remover anexo
              </button>
            )}
          </article>
        ))}
        {local.map((file) => (
          <article className="ve-file" key={file.id}>
            {file.mime.startsWith("image/") && (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={"data:" + file.mime + ";base64," + file.data}
                  alt={file.caption || file.name}
                  loading="lazy"
                />
              </>
            )}
            <p>{file.name}</p>
            <strong className="ve-compact">Pendente de sincronização</strong>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                update(queue.current.filter((p) => p.id !== file.id))
              }
            >
              Descartar pendente
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}
