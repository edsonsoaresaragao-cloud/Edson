import { components, systems } from "./catalog";
import type { EvaluationData, InspectionStatus } from "./model";
const points: Record<InspectionStatus, number> = {
  conform: 1,
  attention: 0.7,
  nonconform: 0.3,
  critical: 0,
  unassessed: 0,
  na: 0,
};
const round = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100;
export function effectiveItems(data: EvaluationData) {
  return components.map((c) => ({
    ...c,
    ...data.items[c.id],
    notes:
      c.system === "tires"
        ? data.tires[Number(c.id.split("-")[1]) - 1].notes
        : data.items[c.id]?.notes || "",
    status:
      c.system === "tires"
        ? data.tires[Number(c.id.split("-")[1]) - 1].status
        : data.items[c.id]?.status || "unassessed",
  }));
}
export function criticalFindings(data: EvaluationData) {
  return [
    ...effectiveItems(data)
      .filter(
        (c) =>
          c.status === "critical" || (c.safety && c.status === "nonconform"),
      )
      .map((c) => c.name),
    ...data.findings
      .filter(
        (f) =>
          !f.resolved &&
          (f.severity === "critical" ||
            ([
              "Deformação estrutural",
              "Solda não original",
              "Reparo inadequado",
            ].includes(f.type) &&
              f.severity === "nonconform")),
      )
      .map((f) => f.region + ": " + f.type),
    ...data.tires.filter((t) => t.status === "critical").map((t) => t.position),
  ].filter((v, i, a) => a.indexOf(v) === i);
}
export function scoreEvaluation(data: EvaluationData) {
  const items = effectiveItems(data),
    applicable = items.filter((i) => i.status !== "na"),
    assessed = applicable.filter((i) => i.status !== "unassessed");
  const bySystem = systems.map((s) => {
    const group = applicable.filter((i) => i.system === s.id);
    return {
      id: s.id,
      name: s.name,
      weight: data.policy.weights[s.id] || 0,
      applicable: group.length,
      assessed: group.filter((i) => i.status !== "unassessed").length,
      score: group.length
        ? round(
            (100 * group.reduce((n, i) => n + points[i.status], 0)) /
              group.length,
          )
        : null,
    };
  });
  const weight = bySystem
    .filter((s) => s.applicable)
    .reduce((n, s) => n + s.weight, 0);
  const score = weight
    ? round(
        bySystem.reduce((n, s) => n + (s.score || 0) * s.weight, 0) / weight,
      )
    : null;
  const coverage = applicable.length
    ? round((100 * assessed.length) / applicable.length)
    : null;
  const t = data.policy.thresholds;
  const classification =
    score === null || assessed.length === 0
      ? "Inconclusiva"
      : score >= t.excellent
        ? "Excelente"
        : score >= t.good
          ? "Boa"
          : score >= t.regular
            ? "Regular"
            : score >= t.bad
              ? "Ruim"
              : "Condição crítica";
  const blockers = criticalFindings(data);
  const minimumNames = new Set([
    "Vazamento de combustível",
    "Mangueiras",
    "Tubulações",
    "Curso e resistência do pedal",
    "Folga no volante",
    "Terminais",
    "Pivôs",
  ]);
  const minimum = items.filter(
    (c) =>
      minimumNames.has(c.name) || (c.system === "tires" && c.name !== "Estepe"),
  );
  const safetyMissing = minimum
    .filter(
      (c) =>
        !["conform", "attention", "na"].includes(c.status) ||
        (c.status === "na" && !c.notes?.trim()),
    )
    .map((c) => c.name);
  return {
    score,
    coverage,
    classification,
    bySystem,
    assessed: assessed.length,
    applicable: applicable.length,
    notApplicable: items.length - applicable.length,
    blockers,
    safetyMissing,
    dynamicAllowed:
      !blockers.length &&
      !safetyMissing.length &&
      data.dynamic.authorized &&
      data.dynamic.safetyChecked,
  };
}
export function financialSummary(data: EvaluationData) {
  const items = Object.values(data.items),
    parts = round(items.reduce((n, i) => n + i.parts, 0)),
    labor = round(items.reduce((n, i) => n + i.labor, 0)),
    services = round(items.reduce((n, i) => n + i.services, 0));
  const extra = round(data.finance.extras.reduce((n, i) => n + i.amount, 0)),
    repair = round(parts + labor + services + extra),
    downtime = round(data.finance.days * data.finance.daily),
    impact = round(repair + downtime);
  const discounts = round(
    (data.finance.deductRepair ? repair : 0) +
      (data.finance.deductDowntime ? downtime : 0) +
      data.finance.otherDiscount,
  );
  return {
    parts,
    labor,
    services,
    extra,
    repair,
    downtime,
    impact,
    discounts,
    net:
      data.finance.reference === null
        ? null
        : round(data.finance.reference - discounts),
  };
}
export function maintenanceState(
  row: EvaluationData["maintenance"][number],
  mileage: number | null,
  today: string,
) {
  if (row.proof !== "Comprovado") return "Histórico não comprovado";
  if (!row.specification || !row.reference)
    return "Especificação não confirmada";
  if (
    (row.nextDate && row.nextDate < today) ||
    (row.nextMileage !== null && mileage !== null && mileage >= row.nextMileage)
  )
    return "Vencida";
  if (!row.nextDate && row.nextMileage === null)
    return "Próxima revisão não informada";
  const days = row.nextDate
    ? (Date.parse(row.nextDate) - Date.parse(today)) / 86400000
    : Infinity;
  if (
    days <= 30 ||
    (row.nextMileage !== null &&
      mileage !== null &&
      row.nextMileage - mileage <= 1000)
  )
    return "Próxima do vencimento";
  return "Em dia";
}
export function validateFinal(data: EvaluationData) {
  const errors: string[] = [];
  if (!/^[A-Z]{3}\d[A-Z0-9]\d{2}$/.test(data.identification.plate))
    errors.push("Informe uma placa completa válida.");
  if (
    data.identification.vin &&
    !/^[A-HJ-NPR-Z0-9]{17}$/.test(data.identification.vin)
  )
    errors.push("Confira o chassi completo.");
  if (data.scanner.some((row) => !/^[PBCU][0-9A-F]{4}$/.test(row.code)))
    errors.push("Complete ou remova os registros DTC em edição.");
  const v = data.identification,
    s = scoreEvaluation(data);
  if (
    !v.plate ||
    !v.brand ||
    !v.model ||
    !v.date ||
    !v.evaluator ||
    !data.responsible
  )
    errors.push("Informe placa, marca, modelo, data, avaliador e responsável.");
  if (s.blockers.length && data.opinion !== "Não recomendado para liberação")
    errors.push(
      "Há condição impeditiva: o parecer deve ser Não recomendado para liberação.",
    );
  if (
    !s.blockers.length &&
    (s.coverage === null || s.coverage < 100) &&
    data.opinion.startsWith("Conforme")
  )
    errors.push("Cobertura incompleta não permite parecer de conformidade.");
  if (
    data.opinion === "Conforme aos itens inspecionados" &&
    (effectiveItems(data).some((item) =>
      ["attention", "nonconform", "critical"].includes(item.status),
    ) ||
      data.findings.some(
        (finding) =>
          !finding.resolved &&
          ["attention", "nonconform", "critical"].includes(finding.severity),
      ))
  )
    errors.push(
      "Há ressalvas ou falhas registradas: revise o parecer de conformidade integral.",
    );
  if (!data.conclusion.trim())
    errors.push("Registre o parecer técnico e as limitações da avaliação.");
  if (data.dynamic.performed && !s.dynamicAllowed)
    errors.push(
      "O teste dinâmico não está autorizado ou há condição impeditiva.",
    );
  for (const c of effectiveItems(data))
    if (c.status === "na" && !c.notes.trim())
      errors.push("Justifique Não aplicável: " + c.name);
  return errors;
}
export function localAdvice(data: EvaluationData) {
  return effectiveItems(data)
    .filter((c) => ["attention", "nonconform", "critical"].includes(c.status))
    .map((c) => ({
      componentId: c.id,
      component: c.name,
      priority:
        c.status === "critical" || c.safety ? "Alta" : "Programar investigação",
      hypothesis: systems.find((s) => s.id === c.system)!.causes,
      test: systems.find((s) => s.id === c.system)!.how,
      safety: systems.find((s) => s.id === c.system)!.safety,
    }));
}
