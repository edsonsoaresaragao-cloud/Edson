"use client";
import { useId, type ReactNode } from "react";
import {
  statusLabels,
  type InspectionStatus,
} from "@/lib/vehicle-evaluation/model";
export function Field({
  label,
  value,
  onChange,
  type = "text",
  options,
  nullable = false,
  readOnly = false,
  maxLength = 2000,
  min,
  max,
  step = "any",
  hint,
}: {
  label: string;
  value: string | number | null;
  onChange?: (v: string) => void;
  type?: string;
  options?: readonly string[];
  nullable?: boolean;
  readOnly?: boolean;
  maxLength?: number;
  min?: number;
  max?: number;
  step?: string;
  hint?: string;
}) {
  const id = useId();
  return (
    <label className="ve-field" htmlFor={id}>
      <span id={id + "-label"}>{label}</span>
      {options ? (
        <select
          id={id}
          aria-labelledby={id + "-label"}
          aria-describedby={hint ? id + "-hint" : undefined}
          value={value ?? ""}
          disabled={readOnly}
          onChange={(e) => onChange?.(e.target.value)}
        >
          {nullable && <option value="">Não informado</option>}
          {options.map((v) => (
            <option key={v} value={v}>
              {v || "Não informado"}
            </option>
          ))}
        </select>
      ) : type === "textarea" ? (
        <textarea
          id={id}
          aria-labelledby={id + "-label"}
          aria-describedby={hint ? id + "-hint" : undefined}
          value={value ?? ""}
          readOnly={readOnly}
          rows={3}
          maxLength={maxLength}
          onChange={(e) => onChange?.(e.target.value)}
        />
      ) : (
        <input
          id={id}
          aria-labelledby={id + "-label"}
          aria-describedby={hint ? id + "-hint" : undefined}
          type={type}
          value={value ?? ""}
          readOnly={readOnly}
          maxLength={maxLength}
          min={min}
          max={max}
          step={type === "number" ? step : undefined}
          onChange={(e) => onChange?.(e.target.value)}
        />
      )}{" "}
      {hint && <small id={id + "-hint"}>{hint}</small>}
    </label>
  );
}
export function Check({
  label,
  checked,
  onChange,
  disabled = false,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="ve-check">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}
export function StatusSelect({
  value,
  onChange,
  disabled = false,
  label = "Classificação",
}: {
  value: InspectionStatus;
  onChange: (v: InspectionStatus) => void;
  disabled?: boolean;
  label?: string;
}) {
  const id = useId();
  return (
    <label className="ve-status-select" data-status={value} htmlFor={id}>
      <span id={id + "-label"}>{label}</span>
      <select
        id={id}
        aria-labelledby={id + "-label"}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value as InspectionStatus)}
      >
        {Object.entries(statusLabels).map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Box({
  children,
  title,
}: {
  children: ReactNode;
  title?: string;
}) {
  return (
    <section className="ve-box">
      {title && <h3>{title}</h3>}
      {children}
    </section>
  );
}
export function Notice({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <p
      className={"ve-notice" + (error ? " ve-error" : "")}
      role={error ? "alert" : "status"}
    >
      {children}
    </p>
  );
}
export const numberValue = (s: string) => (s === "" ? null : Number(s));
export const money = (n: number | null) =>
  n === null
    ? "Não informado"
    : n.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export async function api<T = Record<string, unknown>>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch("/api/vehicle-evaluation/" + path, {
    ...init,
    cache: "no-store",
    headers: {
      ...(init.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...init.headers,
    },
  });
  const body = await response.json();
  if (!response.ok)
    throw Object.assign(
      new Error(body.error || "Não foi possível concluir a operação."),
      { status: response.status },
    );
  return body as T;
}
