"use client";
import { useState } from "react";
import Link from "next/link";
import {
  components,
  systems,
  componentGuide,
  bodyRegions,
  views,
  occurrences,
} from "@/lib/vehicle-evaluation/catalog";
import { purposes, type EvaluationData } from "@/lib/vehicle-evaluation/model";
import {
  financialSummary,
  scoreEvaluation,
  maintenanceState,
  effectiveItems,
} from "@/lib/vehicle-evaluation/calculations";
import {
  Box,
  Field,
  Check,
  StatusSelect,
  Notice,
  numberValue,
  money,
} from "./primitives";
import { BodyMap, TireWearGuide, InstrumentPanel } from "./visuals";
export type SectionProps = {
  data: EvaluationData;
  change: (fn: (data: EvaluationData) => void) => void;
  onPhoto: (target: string, label: string) => void;
};
export function Identification({ data, change }: SectionProps) {
  const v = data.identification;
  function field(
    key: keyof typeof v,
    label: string,
    type = "text",
    numeric = false,
  ) {
    return (
      <Field
        key={key}
        label={label}
        value={v[key]}
        type={type}
        min={numeric ? 0 : undefined}
        onChange={(value) =>
          change((d) => {
            (d.identification as Record<string, unknown>)[key] = numeric
              ? numberValue(value)
              : value;
          })
        }
      />
    );
  }
  return (
    <Box title="Identificação do veículo">
      <div className="ve-form-grid">
        {field("plate", "Placa (ABC1234 ou ABC1D23)")}
        {field("brand", "Marca")}
        {field("model", "Modelo")}
        {field("version", "Versão")}
        {field("manufactureYear", "Ano de fabricação", "number", true)}
        {field("modelYear", "Ano-modelo", "number", true)}
        {field("engine", "Motorização")}
        <Field
          label="Tipo de transmissão"
          value={v.transmission}
          options={[
            "",
            "Manual",
            "Automática convencional",
            "Automatizada",
            "CVT",
            "Dupla embreagem",
            "Outra",
          ]}
          onChange={(value) =>
            change(
              (d) =>
                (d.identification.transmission =
                  value as typeof v.transmission),
            )
          }
        />
        {field("fuel", "Combustível")}
        {field("mileage", "Quilometragem (km)", "number", true)}
        {field("vin", "Chassi (17 caracteres)")}
        {field("color", "Cor")}
        {field("date", "Data da avaliação", "date")}
        {field("evaluator", "Nome do avaliador")}
        <Field label="Empresa" value={v.company} readOnly />
        {field("branch", "Filial")}
        {field("workshop", "Oficina responsável")}
        <Field
          label="Finalidade"
          value={v.purpose}
          options={purposes}
          onChange={(value) =>
            change(
              (d) => (d.identification.purpose = value as typeof v.purpose),
            )
          }
        />
      </div>
      <p>
        Marca, versão, motorização e documentos são informados pelo responsável;
        nenhuma consulta de placa ou chassi é simulada.
      </p>
    </Box>
  );
}
export function Checklist({ data, change, onPhoto }: SectionProps) {
  const [system, setSystem] = useState("engine"),
    [q, setQ] = useState(""),
    [onlyPending, setOnlyPending] = useState(false);
  const group = systems.find((s) => s.id === system)!;
  const items = components.filter(
    (c) =>
      c.system === system &&
      c.name
        .toLocaleLowerCase("pt-BR")
        .includes(q.toLocaleLowerCase("pt-BR")) &&
      (!onlyPending || data.items[c.id].status === "unassessed"),
  );
  return (
    <>
      <Box title="Checklist técnico">
        <div className="ve-form-grid">
          <label className="ve-field">
            <span>Sistema em inspeção</span>
            <select value={system} onChange={(e) => setSystem(e.target.value)}>
              {systems
                .filter((s) => s.id !== "tires")
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
            </select>
          </label>
          <Field label="Localizar componente" value={q} onChange={setQ} />
          <Check
            label="Somente não avaliados"
            checked={onlyPending}
            onChange={setOnlyPending}
          />
        </div>
        <Notice>{group.safety}</Notice>
        <p>
          Registre a condição observada. Para pneus, use a etapa individual das
          cinco posições. Para Não aplicável, justifique a ausência ou
          inaplicabilidade.
        </p>
        {items.map((c) => {
          const record = data.items[c.id],
            guide = componentGuide(c.id)!;
          return (
            <article key={c.id} className="ve-item" data-status={record.status}>
              <div className="ve-item-head">
                <h4>{c.name}</h4>
                <StatusSelect
                  label={c.name + ": classificação"}
                  value={record.status}
                  onChange={(value) =>
                    change((d) => (d.items[c.id].status = value))
                  }
                />
              </div>
              <details>
                <summary>Função, inspeção e critérios</summary>
                <p>
                  <strong>Função e descrição: </strong>
                  {guide.function}
                </p>
                <p>
                  <strong>Como inspecionar: </strong>
                  {guide.how}
                </p>
                <p>
                  <strong>Ferramentas: </strong>
                  {guide.tools}
                </p>
                <p>
                  <strong>Sintomas e possíveis causas: </strong>
                  {guide.symptoms}
                </p>
                <p>
                  <strong>Consequências: </strong>
                  {guide.consequences}
                </p>
                <p>
                  <strong>Critérios: </strong>
                  {guide.criteria}
                </p>
              </details>
              <div className="ve-form-grid">
                <Field
                  label={c.name + ": observações / justificativa"}
                  value={record.notes}
                  type="textarea"
                  onChange={(value) =>
                    change((d) => (d.items[c.id].notes = value))
                  }
                />
                <Field
                  label={c.name + ": recomendação"}
                  value={record.recommendation}
                  type="textarea"
                  onChange={(value) =>
                    change((d) => (d.items[c.id].recommendation = value))
                  }
                />
                <div>
                  <button
                    type="button"
                    onClick={() => onPhoto("item:" + c.id, c.name)}
                  >
                    Fotografar / anexar evidência
                  </button>
                  {c.safety && (
                    <p>
                      Não conformidade de segurança pode impedir a liberação.
                    </p>
                  )}
                </div>
              </div>
              <details>
                <summary>Estimativa de reparo deste item</summary>
                <div className="ve-inline-cost">
                  {[
                    ["parts", "Peças (R$)"],
                    ["labor", "Mão de obra (R$)"],
                    ["services", "Serviços adicionais (R$)"],
                  ].map(([key, label]) => (
                    <Field
                      key={key}
                      label={c.name + ": " + label}
                      value={record[key as "parts" | "labor" | "services"]}
                      type="number"
                      min={0}
                      onChange={(value) =>
                        change(
                          (d) =>
                            (d.items[c.id][
                              key as "parts" | "labor" | "services"
                            ] = numberValue(value) ?? 0),
                        )
                      }
                    />
                  ))}
                </div>
                <small>
                  Esses valores já entram no total financeiro; não repita em
                  despesas extras.
                </small>
              </details>
            </article>
          );
        })}
        {!items.length && (
          <Notice>Nenhum item corresponde ao filtro nesta seção.</Notice>
        )}
      </Box>
    </>
  );
}
export function Bodywork({ data, change, onPhoto }: SectionProps) {
  const [view, setView] = useState<keyof typeof views>("front"),
    [selected, setSelected] = useState<string>(bodyRegions.front[0]);
  return (
    <Box title="Mapa de avarias e pintura">
      <label className="ve-field">
        <span>Perspectiva do veículo</span>
        <select
          value={view}
          onChange={(e) => {
            const next = e.target.value as keyof typeof views;
            setView(next);
            setSelected(bodyRegions[next][0]);
          }}
        >
          {Object.entries(views).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <BodyMap
        view={view}
        selected={selected}
        onSelect={setSelected}
        marked={data.findings
          .filter((f) => f.view === view && !f.resolved)
          .map((f) => f.region)}
      />
      <div className="ve-actions">
        <button
          type="button"
          onClick={() =>
            change((d) =>
              d.findings.push({
                id: crypto.randomUUID(),
                view,
                region: selected,
                type: "Arranhão",
                severity: "attention",
                notes: "",
                recommendation: "",
                resolved: false,
              }),
            )
          }
        >
          Registrar ocorrência em {selected}
        </button>
        <button
          type="button"
          onClick={() =>
            change((d) =>
              d.paint.push({
                id: crypto.randomUUID(),
                view,
                region: selected,
                material: "Não identificado",
                equipment: "",
                reference: "",
                values: [],
                suspected: false,
                notes: "",
              }),
            )
          }
        >
          Medir pintura em {selected}
        </button>
      </div>
      {data.findings.map((f) => (
        <article
          className="ve-item"
          data-status={f.resolved ? "conform" : f.severity}
          key={f.id}
        >
          <h4>
            {views[f.view]} · {f.region}
          </h4>
          <div className="ve-form-grid">
            <Field
              label="Tipo de ocorrência"
              value={f.type}
              options={occurrences}
              onChange={(v) =>
                change((d) => {
                  d.findings.find((i) => i.id === f.id)!.type =
                    v as typeof f.type;
                })
              }
            />
            <StatusSelect
              label="Gravidade da ocorrência"
              value={f.severity}
              onChange={(v) =>
                change((d) => {
                  d.findings.find((i) => i.id === f.id)!.severity = v;
                })
              }
            />
            <Check
              label="Resolução informada pelo responsável"
              checked={f.resolved}
              onChange={(v) =>
                change((d) => {
                  d.findings.find((i) => i.id === f.id)!.resolved = v;
                })
              }
            />
            <Field
              label="Observação da avaria"
              value={f.notes}
              type="textarea"
              onChange={(v) =>
                change((d) => {
                  d.findings.find((i) => i.id === f.id)!.notes = v;
                })
              }
            />
            <Field
              label="Recomendação para a avaria"
              value={f.recommendation}
              type="textarea"
              onChange={(v) =>
                change((d) => {
                  d.findings.find((i) => i.id === f.id)!.recommendation = v;
                })
              }
            />
          </div>
          <div className="ve-actions">
            <button
              type="button"
              onClick={() =>
                onPhoto("finding:" + f.id, f.region + " · " + f.type)
              }
            >
              Fotografar ocorrência
            </button>
            <button
              type="button"
              onClick={() =>
                change((d) => {
                  d.findings = d.findings.filter((i) => i.id !== f.id);
                })
              }
            >
              Remover ocorrência do rascunho
            </button>
          </div>
        </article>
      ))}
      <h3>Medições de pintura</h3>
      <p>
        Não há espessura universal para confirmar repintura. Compare regiões
        equivalentes, material, fabricante, processo e equipamento. O destaque
        de suspeita é uma observação do avaliador.
      </p>
      {data.paint.map((row) => (
        <PaintRecord key={row.id} row={row} change={change} onPhoto={onPhoto} />
      ))}
    </Box>
  );
}
function PaintRecord({
  row,
  change,
  onPhoto,
}: {
  row: EvaluationData["paint"][number];
  change: SectionProps["change"];
  onPhoto: SectionProps["onPhoto"];
}) {
  const [reading, setReading] = useState("");
  function update(key: keyof typeof row, value: unknown) {
    change((d) => {
      (d.paint.find((i) => i.id === row.id)! as Record<string, unknown>)[key] =
        value;
    });
  }
  return (
    <article className="ve-item">
      <h4>
        {views[row.view]} · {row.region}
      </h4>
      <div className="ve-form-grid">
        <Field
          label="Material da superfície"
          value={row.material}
          options={["Não identificado", "Aço", "Alumínio", "Plástico", "Outro"]}
          onChange={(v) => update("material", v)}
        />
        <Field
          label="Equipamento / identificação"
          value={row.equipment}
          onChange={(v) => update("equipment", v)}
        />
        <Field
          label="Referência de comparação"
          value={row.reference}
          onChange={(v) => update("reference", v)}
        />
        <Field
          label="Nova medição (µm)"
          value={reading}
          type="number"
          min={0}
          max={10000}
          onChange={setReading}
        />
        <button
          type="button"
          disabled={
            reading === "" || Number(reading) < 0 || Number(reading) > 10000
          }
          onClick={() => {
            update("values", [...row.values, Number(reading)]);
            setReading("");
          }}
        >
          Adicionar medição
        </button>
        <strong>
          Média:{" "}
          {row.values.length
            ? (
                row.values.reduce((a, b) => a + b, 0) / row.values.length
              ).toFixed(1) + " µm"
            : "Sem medições"}
        </strong>
      </div>
      <div className="ve-actions">
        {row.values.map((v, i) => (
          <button
            key={i}
            type="button"
            aria-label={"Remover medição " + v + " micrômetros"}
            onClick={() =>
              update(
                "values",
                row.values.filter((_, index) => index !== i),
              )
            }
          >
            {v} µm ×
          </button>
        ))}
      </div>
      <Check
        label="Suspeita de intervenção a investigar"
        checked={row.suspected}
        onChange={(v) => update("suspected", v)}
      />
      <Field
        label="Observações da pintura"
        value={row.notes}
        type="textarea"
        onChange={(v) => update("notes", v)}
      />
      <div className="ve-actions">
        <button
          type="button"
          onClick={() => onPhoto("paint:" + row.id, "Pintura · " + row.region)}
        >
          Fotografar medição
        </button>
        <button
          type="button"
          onClick={() =>
            change((d) => {
              d.paint = d.paint.filter((r) => r.id !== row.id);
            })
          }
        >
          Remover registro de pintura
        </button>
      </div>
    </article>
  );
}
export function Scanner({ data, change, onPhoto }: SectionProps) {
  return (
    <>
      <InstrumentPanel />
      <Box title="Registros do scanner">
        <Notice>
          Registro manual de resultados. Não há conexão simulada com hardware.
          Um DTC não confirma uma peça defeituosa.
        </Notice>
        <button
          type="button"
          onClick={() =>
            change((d) =>
              d.scanner.push({
                id: crypto.randomUUID(),
                code: "",
                module: "",
                description: "",
                condition: "Não determinada",
                freezeFrame: "",
                parameters: "",
                causes: "",
                tests: "",
                result: "",
              }),
            )
          }
        >
          Adicionar código DTC
        </button>
        {data.scanner.map((row) => {
          function update(key: keyof typeof row, value: string) {
            change((d) => {
              (
                d.scanner.find((r) => r.id === row.id)! as Record<
                  string,
                  string
                >
              )[key] = value;
            });
          }
          return (
            <article className="ve-item" key={row.id}>
              <h4>
                {row.code || "Código em edição"} ·{" "}
                {row.module || "Módulo não informado"}
              </h4>
              <div className="ve-form-grid">
                <Field
                  label="Código DTC"
                  value={row.code}
                  maxLength={5}
                  onChange={(v) => update("code", v.toUpperCase())}
                  hint="P: propulsão · B: carroceria · C: chassi · U: comunicação"
                />
                <Field
                  label="Módulo eletrônico"
                  value={row.module}
                  onChange={(v) => update("module", v)}
                />
                <Field
                  label="Condição da falha"
                  value={row.condition}
                  options={[
                    "Ativa",
                    "Intermitente",
                    "Histórica",
                    "Não determinada",
                  ]}
                  onChange={(v) => update("condition", v)}
                />
                {[
                  ["description", "Descrição informada pelo scanner"],
                  ["freezeFrame", "Freeze frame"],
                  ["parameters", "Parâmetros em tempo real e unidades"],
                  ["causes", "Possíveis causas (hipóteses)"],
                  ["tests", "Testes recomendados e referência"],
                  ["result", "Resultado da investigação"],
                ].map(([key, label]) => (
                  <Field
                    key={key}
                    label={label}
                    type="textarea"
                    maxLength={
                      key === "freezeFrame" || key === "parameters"
                        ? 4000
                        : 2000
                    }
                    value={row[key as keyof typeof row]}
                    onChange={(v) => update(key as keyof typeof row, v)}
                  />
                ))}
              </div>
              <div className="ve-actions">
                <button
                  type="button"
                  onClick={() =>
                    onPhoto(
                      "scanner:" + row.id,
                      "Scanner · " + (row.code || "DTC"),
                    )
                  }
                >
                  Anexar fotografia ou arquivo do scanner
                </button>
                {/^[PBCU][0-9A-F]{4}$/.test(row.code) && (
                  <Link
                    className="ve-button ve-secondary"
                    href={
                      "/pecas?auto=" +
                      encodeURIComponent(
                        [
                          row.code,
                          data.identification.brand,
                          data.identification.model,
                          data.identification.modelYear,
                        ]
                          .filter(Boolean)
                          .join(" "),
                      )
                    }
                    target="_blank"
                  >
                    Pesquisar referências do DTC ↗
                  </Link>
                )}
                <button
                  type="button"
                  onClick={() =>
                    change((d) => {
                      d.scanner = d.scanner.filter((r) => r.id !== row.id);
                    })
                  }
                >
                  Remover registro DTC
                </button>
              </div>
            </article>
          );
        })}
      </Box>
    </>
  );
}
export function Tires({ data, change, onPhoto }: SectionProps) {
  return (
    <>
      <TireWearGuide />
      <Box title="Avaliação individual dos pneus e rodas">
        {data.tires.map((t, index) => {
          function update(key: keyof typeof t, value: unknown) {
            change((d) => {
              (d.tires[index] as Record<string, unknown>)[key] = value;
            });
          }
          return (
            <article
              key={t.position}
              className="ve-item"
              data-status={t.status}
            >
              <div className="ve-item-head">
                <h4>{t.position}</h4>
                <StatusSelect
                  label={t.position + ": classificação"}
                  value={t.status}
                  onChange={(v) => update("status", v)}
                />
              </div>
              <div className="ve-form-grid">
                {[
                  ["brand", "Marca do pneu"],
                  ["model", "Modelo do pneu"],
                  ["size", "Medida do pneu"],
                  ["dot", "DOT"],
                  ["twi", "Condição do TWI"],
                  ["reference", "Etiqueta / manual e referência"],
                ].map(([key, label]) => (
                  <Field
                    key={key}
                    label={t.position + ": " + label}
                    value={t[key as "brand"]}
                    onChange={(v) => update(key as keyof typeof t, v)}
                  />
                ))}
                <Field
                  label={t.position + ": profundidade mínima medida (mm)"}
                  value={t.groove}
                  type="number"
                  min={0}
                  onChange={(v) => update("groove", numberValue(v))}
                />
                <Field
                  label={t.position + ": pressão medida"}
                  value={t.pressure}
                  type="number"
                  min={0}
                  onChange={(v) => update("pressure", numberValue(v))}
                />
                <Field
                  label={t.position + ": unidade da pressão"}
                  value={t.pressureUnit}
                  options={["psi", "kPa", "bar"]}
                  onChange={(v) => update("pressureUnit", v)}
                />
              </div>
              <div className="ve-actions">
                {[
                  "Central",
                  "Lateral",
                  "Irregular",
                  "Bolha",
                  "Corte",
                  "Trinca",
                  "Deformação",
                  "Roda danificada",
                ].map((w) => (
                  <Check
                    key={w}
                    label={w}
                    checked={t.wear.includes(w as (typeof t.wear)[number])}
                    onChange={(checked) =>
                      update(
                        "wear",
                        checked
                          ? [...t.wear, w]
                          : t.wear.filter((v) => v !== w),
                      )
                    }
                  />
                ))}
              </div>
              <Field
                label={t.position + ": observações / justificativa"}
                value={t.notes}
                type="textarea"
                onChange={(v) => update("notes", v)}
              />
              <button
                type="button"
                onClick={() => onPhoto("tire:" + index, t.position)}
              >
                Fotografar {t.position.toLowerCase()}
              </button>
            </article>
          );
        })}
      </Box>
    </>
  );
}
export function Maintenance({ data, change, onPhoto }: SectionProps) {
  return (
    <Box title="Histórico de manutenção">
      <p>
        Preencha somente datas, limites e especificações que você consegue
        identificar. O alerta de proximidade usa uma janela interna de 30 dias
        ou 1.000 km sobre a próxima revisão informada, sem criar o intervalo do
        fabricante.
      </p>
      <button
        type="button"
        onClick={() =>
          change((d) =>
            d.maintenance.push({
              id: crypto.randomUUID(),
              component: "Óleo do motor",
              lastDate: "",
              lastMileage: null,
              nextDate: "",
              nextMileage: null,
              specification: "",
              reference: "",
              proof: "Não comprovado",
              workshop: "",
              condition: "",
            }),
          )
        }
      >
        Adicionar registro de manutenção
      </button>
      {data.maintenance.map((row) => {
        function update(key: keyof typeof row, value: unknown) {
          change((d) => {
            (
              d.maintenance.find((r) => r.id === row.id)! as Record<
                string,
                unknown
              >
            )[key] = value;
          });
        }
        return (
          <article className="ve-item" key={row.id}>
            <h4>
              {row.component} ·{" "}
              {maintenanceState(
                row,
                data.identification.mileage,
                data.identification.date,
              )}
            </h4>
            <div className="ve-form-grid">
              <Field
                label="Item de manutenção"
                value={row.component}
                options={components
                  .filter((c) => c.system === "maintenance")
                  .map((c) => c.name)}
                onChange={(v) => update("component", v)}
              />
              <Field
                label="Última substituição: data"
                value={row.lastDate}
                type="date"
                onChange={(v) => update("lastDate", v)}
              />
              <Field
                label="Última substituição: km"
                value={row.lastMileage}
                type="number"
                min={0}
                onChange={(v) => update("lastMileage", numberValue(v))}
              />
              <Field
                label="Próxima revisão: data informada"
                value={row.nextDate}
                type="date"
                onChange={(v) => update("nextDate", v)}
              />
              <Field
                label="Próxima revisão: km informado"
                value={row.nextMileage}
                type="number"
                min={0}
                onChange={(v) => update("nextMileage", numberValue(v))}
              />
              <Field
                label="Natureza do histórico"
                value={row.proof}
                options={["Comprovado", "Declarado", "Não comprovado"]}
                onChange={(v) => update("proof", v)}
              />
              <Field
                label="Especificação do fabricante"
                value={row.specification}
                onChange={(v) => update("specification", v)}
              />
              <Field
                label="Fonte específica / manual / página"
                value={row.reference}
                onChange={(v) => update("reference", v)}
              />
              <Field
                label="Oficina responsável pelo serviço"
                value={row.workshop}
                onChange={(v) => update("workshop", v)}
              />
              <Field
                label="Condição atual e limitações"
                value={row.condition}
                type="textarea"
                onChange={(v) => update("condition", v)}
              />
            </div>
            <div className="ve-actions">
              <button
                type="button"
                onClick={() =>
                  onPhoto(
                    "maintenance:" + row.id,
                    "Comprovante · " + row.component,
                  )
                }
              >
                Anexar comprovante
              </button>
              <button
                type="button"
                onClick={() =>
                  change((d) => {
                    d.maintenance = d.maintenance.filter(
                      (r) => r.id !== row.id,
                    );
                  })
                }
              >
                Remover registro de manutenção
              </button>
            </div>
          </article>
        );
      })}
    </Box>
  );
}
export function Documents({ data, change, onPhoto }: SectionProps) {
  return (
    <Box title="Inspeção documental">
      <Notice>
        Sem consulta automática a restrições, sinistro, leilão ou recall.
        Diferencie documento verificado, declaração e informação não consultada.
      </Notice>
      {components
        .filter((c) => c.system === "documents")
        .map((c) => {
          const row = data.documents.find((r) => r.itemId === c.id) || {
            itemId: c.id,
            state: "Não consultado" as const,
            source: "",
            date: "",
            notes: "",
          };
          function update(key: keyof typeof row, value: string) {
            change((d) => {
              let current = d.documents.find((r) => r.itemId === c.id);
              if (!current) {
                current = { ...row };
                d.documents.push(current);
              }
              (current as Record<string, string>)[key] = value;
            });
          }
          return (
            <article className="ve-item" key={c.id}>
              <div className="ve-item-head">
                <h4>{c.name}</h4>
                <StatusSelect
                  label={c.name + ": classificação documental"}
                  value={data.items[c.id].status}
                  onChange={(v) => change((d) => (d.items[c.id].status = v))}
                />
              </div>
              <div className="ve-form-grid">
                <Field
                  label={c.name + ": natureza da informação"}
                  value={row.state}
                  options={["Verificado", "Autodeclarado", "Não consultado"]}
                  onChange={(v) => update("state", v)}
                />
                <Field
                  label={c.name + ": fonte consultada"}
                  value={row.source}
                  onChange={(v) => update("source", v)}
                />
                <Field
                  label={c.name + ": data da consulta"}
                  value={row.date}
                  type="date"
                  onChange={(v) => update("date", v)}
                />
                <Field
                  label={c.name + ": observações"}
                  value={row.notes}
                  type="textarea"
                  onChange={(v) => {
                    update("notes", v);
                  }}
                />
                <Field
                  label={c.name + ": justificativa da classificação"}
                  value={data.items[c.id].notes}
                  type="textarea"
                  onChange={(v) => change((d) => (d.items[c.id].notes = v))}
                />
              </div>
              <button
                type="button"
                onClick={() =>
                  onPhoto("document:" + c.id, "Documento · " + c.name)
                }
              >
                Anexar documento autorizado
              </button>
            </article>
          );
        })}
    </Box>
  );
}
export function DynamicTest({ data, change }: SectionProps) {
  const score = scoreEvaluation(data);
  const minimumNames = new Set([...score.safetyMissing]);
  return (
    <Box title="Teste dinâmico em condições controladas">
      <Notice error={!score.dynamicAllowed}>
        {score.dynamicAllowed
          ? "Condições mínimas registradas. A realização continua dependendo de autorização, condutor e local adequados."
          : "Teste dinâmico bloqueado até registrar as condições mínimas e resolver condições impeditivas."}
      </Notice>
      {score.blockers.length > 0 && (
        <ul>
          {score.blockers.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      )}
      {score.safetyMissing.length > 0 && (
        <>
          <h4>Checagens mínimas ainda pendentes</h4>
          {effectiveItems(data)
            .filter((c) => minimumNames.has(c.name))
            .map((c) => (
              <div className="ve-form-grid" key={c.id}>
                <StatusSelect
                  label={c.name}
                  value={c.status}
                  onChange={(v) =>
                    change((d) => {
                      if (c.system === "tires")
                        d.tires[Number(c.id.split("-")[1]) - 1].status = v;
                      else d.items[c.id].status = v;
                    })
                  }
                />
                <Field
                  label={c.name + ": observação ou justificativa"}
                  value={c.notes}
                  onChange={(v) =>
                    change((d) => {
                      if (c.system === "tires")
                        d.tires[Number(c.id.split("-")[1]) - 1].notes = v;
                      else d.items[c.id].notes = v;
                    })
                  }
                />
              </div>
            ))}
        </>
      )}
      <Check
        label="Autorização para condução registrada e condutor habilitado"
        checked={data.dynamic.authorized}
        onChange={(v) => change((d) => (d.dynamic.authorized = v))}
      />
      <Check
        label="Condições mínimas de segurança e local adequado verificados"
        checked={data.dynamic.safetyChecked}
        onChange={(v) => change((d) => (d.dynamic.safetyChecked = v))}
      />
      <Check
        label="Teste dinâmico realizado pelo responsável"
        checked={data.dynamic.performed}
        disabled={!score.dynamicAllowed}
        onChange={(v) => change((d) => (d.dynamic.performed = v))}
      />
      <div className="ve-form-grid">
        <Field
          label="Condições e local do ensaio"
          value={data.dynamic.conditions}
          type="textarea"
          onChange={(v) => change((d) => (d.dynamic.conditions = v))}
        />
        <Field
          label="Resultado e limitações do teste"
          value={data.dynamic.notes}
          type="textarea"
          onChange={(v) => change((d) => (d.dynamic.notes = v))}
        />
      </div>
      <h4>Registros do ensaio</h4>
      {components
        .filter((c) => c.system === "dynamic")
        .map((c) => (
          <article className="ve-item" key={c.id}>
            <StatusSelect
              label={c.name + ": teste dinâmico"}
              value={data.items[c.id].status}
              disabled={!score.dynamicAllowed}
              onChange={(v) => change((d) => (d.items[c.id].status = v))}
            />
            <Field
              label={c.name + ": resultado observado"}
              value={data.items[c.id].notes}
              type="textarea"
              readOnly={!score.dynamicAllowed}
              onChange={(v) => change((d) => (d.items[c.id].notes = v))}
            />
          </article>
        ))}
    </Box>
  );
}
export function Financial({ data, change }: SectionProps) {
  const f = financialSummary(data),
    v = data.finance;
  function update(key: keyof typeof v, value: unknown) {
    change((d) => {
      (d.finance as Record<string, unknown>)[key] = value;
    });
  }
  return (
    <Box title="Estimativas financeiras e improdutividade">
      <p>
        Valores informados pelo responsável. Custos dos itens do checklist já
        entram no total; despesas extras devem conter somente o que ainda não
        foi contabilizado.
      </p>
      <div className="ve-form-grid">
        <Field
          label="Valor de referência de mercado (R$)"
          value={v.reference}
          type="number"
          min={0}
          onChange={(s) => update("reference", numberValue(s))}
        />
        <Field
          label="Valor de mercado informado (R$)"
          value={v.marketValue}
          type="number"
          min={0}
          onChange={(s) => update("marketValue", numberValue(s))}
        />
        <Field
          label="Origem / fonte do valor de referência"
          value={v.origin}
          onChange={(s) => update("origin", s)}
        />
        <Field
          label="Data da referência de mercado"
          value={v.referenceDate}
          type="date"
          onChange={(s) => update("referenceDate", s)}
        />
        <Field
          label="Dias estimados de indisponibilidade"
          value={v.days}
          type="number"
          min={0}
          onChange={(s) => update("days", numberValue(s) ?? 0)}
        />
        <Field
          label="Custo diário informado (R$)"
          value={v.daily}
          type="number"
          min={0}
          onChange={(s) => update("daily", numberValue(s) ?? 0)}
          hint="R$ 123,00 é somente um exemplo inicial editável."
        />
      </div>
      <h4>Despesas adicionais não incluídas nos itens</h4>
      <button
        type="button"
        onClick={() =>
          change((d) =>
            d.finance.extras.push({
              id: crypto.randomUUID(),
              kind: "Outros",
              description: "",
              amount: 0,
            }),
          )
        }
      >
        Adicionar despesa extra
      </button>
      {v.extras.map((row) => (
        <article className="ve-item" key={row.id}>
          <div className="ve-form-grid">
            <Field
              label="Tipo de despesa extra"
              value={row.kind}
              options={[
                "Peças",
                "Mão de obra",
                "Preventiva",
                "Corretiva",
                "Funilaria",
                "Pintura",
                "Regularização",
                "Outros",
              ]}
              onChange={(s) =>
                change((d) => {
                  d.finance.extras.find((e) => e.id === row.id)!.kind =
                    s as typeof row.kind;
                })
              }
            />
            <Field
              label="Descrição da despesa extra"
              value={row.description}
              onChange={(s) =>
                change((d) => {
                  d.finance.extras.find((e) => e.id === row.id)!.description =
                    s;
                })
              }
            />
            <Field
              label="Valor da despesa extra (R$)"
              value={row.amount}
              type="number"
              min={0}
              onChange={(s) =>
                change((d) => {
                  d.finance.extras.find((e) => e.id === row.id)!.amount =
                    numberValue(s) ?? 0;
                })
              }
            />
          </div>
          <button
            type="button"
            onClick={() =>
              change((d) => {
                d.finance.extras = d.finance.extras.filter(
                  (e) => e.id !== row.id,
                );
              })
            }
          >
            Remover despesa
          </button>
        </article>
      ))}
      <div className="ve-stat-grid">
        {[
          ["Reparação", f.repair],
          ["Improdutividade", f.downtime],
          ["Impacto operacional", f.impact],
          ["Valor líquido estimado", f.net],
        ].map(([label, value]) => (
          <div className="ve-stat" key={String(label)}>
            <strong>{money(value as number | null)}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <h4>Descontos para a estimativa líquida</h4>
      <Check
        label="Descontar o total de reparação uma única vez"
        checked={v.deductRepair}
        onChange={(s) => update("deductRepair", s)}
      />
      <Check
        label="Descontar a improdutividade uma única vez"
        checked={v.deductDowntime}
        onChange={(s) => update("deductDowntime", s)}
      />
      <div className="ve-form-grid">
        <Field
          label="Desconto adicional não incluído nos custos (R$)"
          value={v.otherDiscount}
          type="number"
          min={0}
          onChange={(s) => update("otherDiscount", numberValue(s) ?? 0)}
        />
        <Field
          label="Justificativa do desconto adicional"
          value={v.discountReason}
          onChange={(s) => update("discountReason", s)}
        />
      </div>
      <small>
        Valor líquido = referência menos os descontos selecionados. Impacto
        operacional não é descontado novamente por padrão.
      </small>
    </Box>
  );
}
