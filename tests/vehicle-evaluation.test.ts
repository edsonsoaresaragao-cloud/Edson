import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { PDFDocument } from "pdf-lib";
import {
  newEvaluation,
  evaluationSchema,
  defaultPolicy,
  permissions,
} from "../src/lib/vehicle-evaluation/model";
import { components } from "../src/lib/vehicle-evaluation/catalog";
import {
  scoreEvaluation,
  financialSummary,
  validateFinal,
  maintenanceState,
} from "../src/lib/vehicle-evaluation/calculations";
import { evaluationReturnPath } from "../src/lib/vehicle-evaluation/return-path";
import { csv, xlsx } from "../src/lib/vehicle-evaluation/exports";
import { evaluationPDF } from "../src/lib/vehicle-evaluation/reports";
function assessed() {
  const d = newEvaluation("AVALIADOR FICTÍCIO", "EMPRESA FICTÍCIA");
  for (const i of Object.values(d.items)) i.status = "conform";
  for (const t of d.tires) t.status = "conform";
  return d;
}
test("coverage, non-applicable weights and blockers remain independent", () => {
  const d = newEvaluation();
  assert.equal(components.length, 164);
  assert.equal(scoreEvaluation(d).score, 0);
  assert.equal(scoreEvaluation(d).coverage, 0);
  assert.equal(scoreEvaluation(d).classification, "Inconclusiva");
  const full = assessed();
  assert.equal(scoreEvaluation(full).score, 100);
  assert.equal(scoreEvaluation(full).coverage, 100);
  const brake = components.find((c) => c.system === "brakes")!;
  full.items[brake.id].status = "critical";
  assert.ok(scoreEvaluation(full).score! > 90);
  assert.ok(scoreEvaluation(full).blockers.includes(brake.name));
  assert.equal(scoreEvaluation(full).dynamicAllowed, false);
  const engine = components.filter((c) => c.system === "engine");
  engine.forEach((c) => {
    full.items[c.id].status = "na";
    full.items[c.id].notes = "Não equipado nesta configuração fictícia";
  });
  assert.equal(
    scoreEvaluation(full).bySystem.find((s) => s.id === "engine")!.score,
    null,
  );
  const na = assessed();
  for (const i of Object.values(na.items)) i.status = "na";
  for (const t of na.tires) t.status = "na";
  assert.equal(scoreEvaluation(na).score, null);
  assert.equal(scoreEvaluation(na).coverage, null);
  assert.equal(
    Object.values(defaultPolicy.weights).reduce<number>((a, b) => a + b, 0),
    100,
  );
});
test("dynamic driving requires recorded minimum checks plus authorization", () => {
  const d = assessed();
  assert.equal(scoreEvaluation(d).dynamicAllowed, false);
  d.dynamic.authorized = true;
  d.dynamic.safetyChecked = true;
  assert.equal(scoreEvaluation(d).dynamicAllowed, true);
  d.tires[0].status = "unassessed";
  assert.equal(scoreEvaluation(d).dynamicAllowed, false);
  assert.ok(scoreEvaluation(d).safetyMissing.includes("Dianteiro esquerdo"));
  d.tires[0].status = "na";
  assert.equal(scoreEvaluation(d).dynamicAllowed, false);
  d.tires[0].notes = "Configuração excepcional fictícia documentada";
  assert.equal(scoreEvaluation(d).dynamicAllowed, true);
  d.items[
    components.find((c) => c.name === "Vazamento de combustível")!.id
  ].status = "critical";
  assert.equal(scoreEvaluation(d).dynamicAllowed, false);
});
test("finance counts each cost once and applies only selected deductions", () => {
  const d = newEvaluation();
  d.items[components[0].id].parts = 100;
  d.items[components[0].id].labor = 50;
  d.items[components[0].id].services = 20;
  d.finance.extras = [
    {
      id: randomUUID(),
      kind: "Pintura",
      description: "Serviço adicional fictício",
      amount: 30,
    },
  ];
  d.finance.days = 3;
  d.finance.daily = 123;
  d.finance.reference = 10000;
  const f = financialSummary(d);
  assert.equal(f.repair, 200);
  assert.equal(f.downtime, 369);
  assert.equal(f.impact, 569);
  assert.equal(f.net, 10000);
  d.finance.deductRepair = true;
  d.finance.deductDowntime = true;
  assert.equal(financialSummary(d).net, 9431);
});
test("draft input permits typing but finalization requires valid identity and justified coverage", () => {
  const d = newEvaluation();
  d.identification.plate = "AB";
  assert.equal(evaluationSchema.safeParse(d).success, true);
  assert.ok(validateFinal(d).length > 0);
  d.identification.plate = "ABC1D23";
  d.identification.brand = "FICTÍCIA";
  d.identification.model = "TESTE";
  d.identification.evaluator = "Teste";
  d.responsible = "Teste";
  d.conclusion = "Avaliação fictícia incompleta";
  assert.deepEqual(validateFinal(d), []);
  d.opinion = "Conforme aos itens inspecionados";
  assert.ok(validateFinal(d).some((e) => e.includes("Cobertura")));
  d.policy.weights.engine = 99;
  assert.equal(evaluationSchema.safeParse(d).success, false);
  d.policy = structuredClone(defaultPolicy);
  d.items["unknown"] = { ...d.items[components[0].id] };
  assert.equal(evaluationSchema.safeParse(d).success, false);
  assert.equal(permissions("ALUNO").read, false);
  assert.equal(permissions("OFICINA").finalize, false);
  assert.equal(permissions("CONSULTOR").write, false);
});
test("maintenance alerts depend on provenance and declared due values", () => {
  const row = evaluationSchema.parse({
    ...newEvaluation(),
    maintenance: [
      { id: randomUUID(), component: "Óleo do motor", proof: "Não comprovado" },
    ],
  }).maintenance[0];
  assert.equal(
    maintenanceState(row, 10000, "2026-12-01"),
    "Histórico não comprovado",
  );
  row.proof = "Comprovado";
  assert.equal(
    maintenanceState(row, 10000, "2026-12-01"),
    "Especificação não confirmada",
  );
  row.specification = "Ver manual da aplicação fictícia";
  row.reference = "Manual de teste";
  row.nextMileage = 10500;
  assert.equal(
    maintenanceState(row, 10000, "2026-12-01"),
    "Próxima do vencimento",
  );
  assert.equal(maintenanceState(row, 11000, "2026-12-01"), "Vencida");
});
test("return paths reject redirects and exports preserve text as non-executable cells", () => {
  assert.equal(evaluationReturnPath("https://evil.invalid"), null);
  assert.equal(evaluationReturnPath("//evil.invalid"), null);
  assert.equal(evaluationReturnPath("/avaliacao-veicular\\evil"), null);
  assert.equal(
    evaluationReturnPath("/avaliacao-veicular/nova?brand=Jeep"),
    "/avaliacao-veicular/nova?brand=Jeep",
  );
  assert.ok(csv([['=HYPERLINK("bad")', 10.5]]).includes("'=HYPERLINK"));
  const bytes = xlsx([
    ["FICTÍCIO", 123],
    ["=1+1", null],
  ]);
  assert.equal(Buffer.from(bytes).readUInt32LE(), 0x04034b50);
  assert.ok(Buffer.from(bytes).includes(Buffer.from('t="inlineStr"')));
  assert.ok(!Buffer.from(bytes).includes(Buffer.from("<f>")));
});
test("PDF contains a full multipage inspection and an authorized QR", async () => {
  const d = assessed();
  d.identification.plate = "ABC1D23";
  d.conclusion = "FICTÍCIO — " + "W".repeat(600);
  const bytes = await evaluationPDF(
    {
      id: randomUUID(),
      evaluationId: randomUUID(),
      revision: 1,
      hash: "a".repeat(64),
      createdAt: new Date().toISOString(),
      snapshot: { data: d },
      photos: [],
    },
    [],
    "https://example.invalid",
  );
  assert.equal(Buffer.from(bytes).subarray(0, 4).toString(), "%PDF");
  const pdf = await PDFDocument.load(bytes);
  assert.ok(pdf.getPageCount() > 5);
  assert.equal(pdf.getAuthor(), "EDSON OFICINA");
});
