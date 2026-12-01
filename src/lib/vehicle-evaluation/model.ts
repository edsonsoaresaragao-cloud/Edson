import { z } from "zod";
import {
  components,
  systems,
  templateVersion,
  bodyRegions,
  occurrences,
  wheelNames,
} from "./catalog";
export const statusLabels = {
  conform: "Conforme",
  attention: "Atenção",
  nonconform: "Não conforme",
  critical: "Crítico",
  unassessed: "Não avaliado",
  na: "Não aplicável",
} as const;
export const statusSchema = z.enum([
  "conform",
  "attention",
  "nonconform",
  "critical",
  "unassessed",
  "na",
]);
export type InspectionStatus = z.infer<typeof statusSchema>;
export const roles = [
  "ADMIN",
  "GESTOR",
  "AVALIADOR",
  "TECNICO",
  "OFICINA",
  "ALUNO",
  "CONSULTOR",
] as const;
export type EvaluationRole = (typeof roles)[number];
export const roleLabels: Record<EvaluationRole, string> = {
  ADMIN: "Administrador",
  GESTOR: "Gestor",
  AVALIADOR: "Avaliador",
  TECNICO: "Técnico",
  OFICINA: "Oficina parceira",
  ALUNO: "Aluno",
  CONSULTOR: "Consultor",
};
const text = (max = 2000) => z.string().trim().max(max).default("");
const money = z.number().finite().min(0).max(1e9).default(0);
const optionalMoney = z
  .number()
  .finite()
  .min(0)
  .max(1e9)
  .nullable()
  .default(null);
const date = z.union([z.iso.date(), z.literal("")]).default("");
const year = z
  .number()
  .int()
  .min(1886)
  .max(new Date().getUTCFullYear() + 2)
  .nullable()
  .default(null);
export const purposes = [
  "Pré-compra",
  "Inspeção de frota",
  "Recebimento em oficina",
  "Entrega de veículo",
  "Desativação de frota",
  "Seminovos",
  "Inspeção preventiva",
  "Retorno de manutenção",
  "Avaliação de avarias",
] as const;
export const identificationSchema = z
  .object({
    plate: text(10).transform((v) => v.toUpperCase().replace(/[-\s]/g, "")),
    brand: text(60),
    model: text(150),
    version: text(160),
    manufactureYear: year,
    modelYear: year,
    engine: text(100),
    transmission: z
      .enum([
        "",
        "Manual",
        "Automática convencional",
        "Automatizada",
        "CVT",
        "Dupla embreagem",
        "Outra",
      ])
      .default(""),
    fuel: text(60),
    mileage: optionalMoney,
    vin: text(17).transform((v) => v.toUpperCase()),
    color: text(60),
    date,
    evaluator: text(160),
    company: text(160),
    branch: text(120),
    workshop: text(160),
    purpose: z.enum(purposes).default("Pré-compra"),
  })
  .strict()
  .refine((v) => !v.plate || /^[A-Z0-9]{0,7}$/.test(v.plate), {
    path: ["plate"],
    message: "Confira a placa: ABC1234 ou ABC1D23.",
  })
  .refine((v) => !v.vin || /^[A-HJ-NPR-Z0-9]{0,17}$/.test(v.vin), {
    path: ["vin"],
    message: "Chassi deve conter 17 caracteres, sem I, O e Q.",
  });
export const itemSchema = z
  .object({
    status: statusSchema.default("unassessed"),
    notes: text(),
    recommendation: text(),
    parts: money,
    labor: money,
    services: money,
  })
  .strict();
export type ItemRecord = z.infer<typeof itemSchema>;
const itemIds = new Set<string>(components.map((c) => c.id));
export const findingSchema = z
  .object({
    id: z.uuid(),
    view: z.enum(["front", "rear", "left", "right", "top", "bottom"]),
    region: text(160),
    type: z.enum(occurrences),
    severity: statusSchema,
    notes: text(),
    recommendation: text(),
    resolved: z.boolean().default(false),
  })
  .strict()
  .refine(
    (v) => (bodyRegions[v.view] as readonly string[]).includes(v.region),
    { path: ["region"], message: "Região não pertence à vista selecionada." },
  );
export const paintSchema = z
  .object({
    id: z.uuid(),
    view: z.enum(["front", "rear", "left", "right", "top", "bottom"]),
    region: text(160),
    material: z.enum([
      "Não identificado",
      "Aço",
      "Alumínio",
      "Plástico",
      "Outro",
    ]),
    equipment: text(160),
    reference: text(500),
    values: z.array(z.number().finite().min(0).max(10000)).max(30),
    suspected: z.boolean(),
    notes: text(),
  })
  .strict()
  .refine(
    (v) => (bodyRegions[v.view] as readonly string[]).includes(v.region),
    { path: ["region"], message: "Região não pertence à vista selecionada." },
  );
export const scannerSchema = z
  .object({
    id: z.uuid(),
    code: z
      .string()
      .trim()
      .toUpperCase()
      .regex(/^[PBCU0-9A-F]{0,5}$/),
    module: text(120),
    description: text(),
    condition: z.enum([
      "Ativa",
      "Intermitente",
      "Histórica",
      "Não determinada",
    ]),
    freezeFrame: text(4000),
    parameters: text(4000),
    causes: text(),
    tests: text(),
    result: text(),
  })
  .strict();
export const tireSchema = z
  .object({
    position: z.enum(wheelNames),
    status: statusSchema,
    brand: text(80),
    model: text(100),
    size: text(60),
    dot: text(30),
    groove: optionalMoney,
    twi: text(120),
    pressure: optionalMoney,
    pressureUnit: z.enum(["psi", "kPa", "bar"]),
    reference: text(500),
    wear: z
      .array(
        z.enum([
          "Central",
          "Lateral",
          "Irregular",
          "Bolha",
          "Corte",
          "Trinca",
          "Deformação",
          "Roda danificada",
        ]),
      )
      .max(8),
    notes: text(),
  })
  .strict();
export const maintenanceSchema = z
  .object({
    id: z.uuid(),
    component: text(160),
    lastDate: date,
    lastMileage: optionalMoney,
    nextDate: date,
    nextMileage: optionalMoney,
    specification: text(500),
    reference: text(500),
    proof: z.enum(["Comprovado", "Declarado", "Não comprovado"]),
    workshop: text(160),
    condition: text(500),
  })
  .strict();
export const documentSchema = z
  .object({
    itemId: z.string(),
    state: z.enum(["Verificado", "Autodeclarado", "Não consultado"]),
    source: text(500),
    date,
    notes: text(),
  })
  .strict()
  .refine(
    (v) =>
      components.some((c) => c.system === "documents" && c.id === v.itemId),
    { path: ["itemId"], message: "Documento inválido." },
  );
const financeSchema = z
  .object({
    reference: optionalMoney,
    marketValue: optionalMoney,
    origin: text(500),
    referenceDate: date,
    extras: z
      .array(
        z
          .object({
            id: z.uuid(),
            kind: z.enum([
              "Peças",
              "Mão de obra",
              "Preventiva",
              "Corretiva",
              "Funilaria",
              "Pintura",
              "Regularização",
              "Outros",
            ]),
            description: text(300),
            amount: money,
          })
          .strict(),
      )
      .max(100),
    days: z.number().finite().min(0).max(3650),
    daily: money,
    deductRepair: z.boolean(),
    deductDowntime: z.boolean(),
    otherDiscount: money,
    discountReason: text(500),
  })
  .strict();
const weightShape = Object.fromEntries(
  systems
    .filter((s) => s.weight > 0)
    .map((s) => [s.id, z.number().finite().min(0).max(100)]),
) as Record<string, z.ZodNumber>;
export const policySchema = z
  .object({
    weights: z
      .object(weightShape)
      .strict()
      .refine(
        (v) =>
          Math.abs(Object.values(v).reduce((a, b) => a + b, 0) - 100) < 0.001,
        "Os pesos devem somar 100%.",
      ),
    thresholds: z
      .object({
        excellent: z.number().min(1).max(100),
        good: z.number().min(1).max(99),
        regular: z.number().min(1).max(98),
        bad: z.number().min(1).max(97),
      })
      .strict()
      .refine(
        (v) => v.excellent > v.good && v.good > v.regular && v.regular > v.bad,
        "As faixas devem ser decrescentes e não sobrepostas.",
      ),
  })
  .strict();
export const defaultPolicy = {
  weights: Object.fromEntries(
    systems.filter((s) => s.weight > 0).map((s) => [s.id, s.weight]),
  ),
  thresholds: { excellent: 90, good: 75, regular: 60, bad: 40 },
};
export const opinions = [
  "Conforme aos itens inspecionados",
  "Conforme com ressalvas",
  "Necessita manutenção",
  "Não recomendado para liberação",
  "Avaliação inconclusiva",
] as const;
export const evaluationSchema = z
  .object({
    template: z.literal(templateVersion),
    identification: identificationSchema,
    items: z
      .record(z.string(), itemSchema)
      .refine(
        (v) => Object.keys(v).every((k) => itemIds.has(k)),
        "Há item desconhecido no checklist.",
      ),
    findings: z.array(findingSchema).max(100),
    paint: z.array(paintSchema).max(150),
    scanner: z.array(scannerSchema).max(100),
    tires: z
      .array(tireSchema)
      .length(5)
      .refine(
        (v) => new Set(v.map((t) => t.position)).size === 5,
        "Registre cada posição uma única vez.",
      ),
    maintenance: z.array(maintenanceSchema).max(100),
    documents: z
      .array(documentSchema)
      .max(13)
      .refine(
        (v) => new Set(v.map((d) => d.itemId)).size === v.length,
        "Documento duplicado.",
      ),
    dynamic: z
      .object({
        authorized: z.boolean(),
        safetyChecked: z.boolean(),
        performed: z.boolean(),
        conditions: text(),
        notes: text(),
      })
      .strict(),
    finance: financeSchema,
    policy: policySchema,
    opinion: z.enum(opinions),
    conclusion: text(5000),
    responsible: text(160),
  })
  .strict()
  .superRefine((value, ctx) => {
    for (const field of [
      "findings",
      "paint",
      "scanner",
      "maintenance",
    ] as const)
      if (
        new Set(value[field].map((item) => item.id)).size !==
        value[field].length
      )
        ctx.addIssue({
          code: "custom",
          path: [field],
          message: "Identificadores duplicados.",
        });
  })
  .transform((v) => ({
    ...v,
    items: Object.fromEntries(
      components.map((c) => [c.id, v.items[c.id] || itemSchema.parse({})]),
    ),
  }));
export type EvaluationData = z.infer<typeof evaluationSchema>;
export function newEvaluation(
  name = "",
  company = "",
  seed: Partial<EvaluationData["identification"]> = {},
): EvaluationData {
  return evaluationSchema.parse({
    template: templateVersion,
    identification: {
      evaluator: name,
      company,
      date: new Intl.DateTimeFormat("en-CA", {
        timeZone: "America/Fortaleza",
      }).format(new Date()),
      ...seed,
    },
    items: {},
    findings: [],
    paint: [],
    scanner: [],
    tires: wheelNames.map((position) => ({
      position,
      status: "unassessed",
      pressureUnit: "psi",
      wear: [],
    })),
    maintenance: [],
    documents: [],
    dynamic: { authorized: false, safetyChecked: false, performed: false },
    finance: {
      extras: [],
      days: 0,
      daily: 123,
      deductRepair: false,
      deductDowntime: false,
    },
    policy: defaultPolicy,
    opinion: "Avaliação inconclusiva",
    responsible: name,
  });
}
export function permissions(role: EvaluationRole) {
  return {
    manage: ["ADMIN", "GESTOR"].includes(role),
    write: ["ADMIN", "GESTOR", "AVALIADOR", "TECNICO", "OFICINA"].includes(
      role,
    ),
    finalize: ["ADMIN", "GESTOR", "AVALIADOR", "TECNICO"].includes(role),
    read: role !== "ALUNO",
    all: ["ADMIN", "GESTOR"].includes(role),
  };
}
export type EvaluationRecord = {
  id: string;
  companyId: string;
  createdBy: string;
  assignedTo: string | null;
  revision: number;
  state: "DRAFT" | "FINAL";
  data: EvaluationData;
  createdAt: string;
  updatedAt: string;
};
export type Evidence = {
  id: string;
  evaluationId: string;
  target: string;
  name: string;
  mime: string;
  size: number;
  caption: string;
  createdAt: string;
};
export class EvaluationError extends Error {
  constructor(
    message: string,
    public status = 400,
  ) {
    super(message);
  }
}
