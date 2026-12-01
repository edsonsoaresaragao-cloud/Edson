import { systems } from "./catalog";
import { randomUUID, createHash } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import { Prisma } from "@prisma/client";
import { db } from "../db";
import {
  evaluationSchema,
  EvaluationError,
  newEvaluation,
  permissions,
  defaultPolicy,
  type EvaluationData,
  type EvaluationRecord,
  type EvaluationRole,
  type Evidence,
} from "./model";
import {
  scoreEvaluation,
  financialSummary,
  effectiveItems,
  validateFinal,
} from "./calculations";
export type Actor = { id: string; name: string; role: string; email?: string };
type Database = Pick<Prisma.TransactionClient, "$queryRaw" | "$executeRaw">;
type Row = EvaluationRecord & { vehicleId: string; role: EvaluationRole };
export function summary(data: EvaluationData) {
  return {
    days: data.finance.days,
    opinion: data.opinion,
    ...scoreEvaluation(data),
    finance: financialSummary(data),
    issues: effectiveItems(data)
      .filter((c) => ["attention", "nonconform", "critical"].includes(c.status))
      .map((c) => ({
        id: c.id,
        name: c.name,
        system: c.system,
        status: c.status,
      })),
  };
}
export function rowAccess(
  row: Pick<Row, "createdBy" | "assignedTo" | "role">,
  actor: Actor,
  write = false,
) {
  const p = permissions(row.role);
  if (
    !p.read ||
    (write && !p.write) ||
    (!p.all && row.createdBy !== actor.id && row.assignedTo !== actor.id)
  )
    throw new EvaluationError(
      "Avaliação não encontrada ou sem permissão.",
      404,
    );
}
export async function companyAccess(
  companyId: string,
  actor: Actor,
  connection: Database = db,
) {
  const rows = await connection.$queryRaw<
    {
      id: string;
      name: string;
      settings: {
        policy: typeof defaultPolicy;
        branches: string[];
        workshops: string[];
      };
      role: EvaluationRole;
    }[]
  >`SELECT c.*,m.role FROM "InspectionCompany" c JOIN "InspectionMember" m ON m."companyId"=c.id WHERE c.id=${companyId} AND m."userId"=${actor.id}`;
  if (!rows[0])
    throw new EvaluationError("Empresa não encontrada ou sem permissão.", 404);
  return rows[0];
}
export async function context(actor: Actor) {
  const companies = await db.$queryRaw<
    { id: string; name: string; settings: unknown; role: EvaluationRole }[]
  >`SELECT c.id,c.name,c.settings,m.role FROM "InspectionCompany" c JOIN "InspectionMember" m ON m."companyId"=c.id WHERE m."userId"=${actor.id} ORDER BY c.name`;
  return {
    user: { id: actor.id, name: actor.name },
    siteAdmin: actor.role === "ADMIN",
    companies,
  };
}
async function audit(
  tx: Database,
  actor: Actor,
  companyId: string,
  evaluationId: string | null,
  action: string,
  details: unknown,
) {
  await tx.$executeRaw`INSERT INTO "EvaluationAudit" (id,"companyId","evaluationId","actorId",action,details) VALUES (${randomUUID()},${companyId},${evaluationId},${actor.id},${action},${JSON.stringify(details)}::jsonb)`;
}
export async function createCompany(actor: Actor, name: string) {
  if (actor.role !== "ADMIN")
    throw new EvaluationError(
      "Somente o administrador do portal pode cadastrar empresas.",
      403,
    );
  const id = randomUUID(),
    settings = { policy: defaultPolicy, branches: [], workshops: [] };
  await db.$transaction(async (tx) => {
    await tx.$executeRaw`INSERT INTO "InspectionCompany" (id,name,"createdBy",settings) VALUES (${id},${name},${actor.id},${JSON.stringify(settings)}::jsonb)`;
    await tx.$executeRaw`INSERT INTO "InspectionMember" ("companyId","userId",role) VALUES (${id},${actor.id},'ADMIN')`;
    await audit(tx, actor, id, null, "company.create", { name });
  });
  return { id };
}
export async function members(actor: Actor, id: string) {
  const company = await companyAccess(id, actor);
  if (!permissions(company.role).manage)
    throw new EvaluationError("Acesso restrito à gestão da empresa.", 403);
  return db.$queryRaw<
    { id: string; name: string; email: string; role: EvaluationRole }[]
  >`SELECT u.id,u.name,u.email,m.role FROM "InspectionMember" m JOIN "User" u ON u.id=m."userId" WHERE m."companyId"=${id} ORDER BY u.name`;
}
export async function setMember(
  actor: Actor,
  id: string,
  email: string,
  role: EvaluationRole,
) {
  return db.$transaction(async (tx) => {
    const c = await companyAccess(id, actor, tx);
    if (!permissions(c.role).manage || (role === "ADMIN" && c.role !== "ADMIN"))
      throw new EvaluationError("Sem permissão para definir este perfil.", 403);
    await tx.$queryRaw`SELECT id FROM "InspectionCompany" WHERE id=${id} FOR UPDATE`;
    const users = await tx.$queryRaw<
      { id: string }[]
    >`SELECT id FROM "User" WHERE lower(email)=lower(${email})`;
    const user = users[0];
    if (!user)
      throw new EvaluationError(
        "A pessoa precisa ter uma conta cadastrada no portal.",
        404,
      );
    const current = await tx.$queryRaw<
      { role: string }[]
    >`SELECT role FROM "InspectionMember" WHERE "companyId"=${id} AND "userId"=${user.id}`;
    if (current[0]?.role === "ADMIN" && c.role !== "ADMIN")
      throw new EvaluationError(
        "Somente administrador altera outro administrador.",
        403,
      );
    if (current[0]?.role === "ADMIN" && role !== "ADMIN") {
      const others = await tx.$queryRaw<
        { count: number }[]
      >`SELECT count(*)::int AS count FROM "InspectionMember" WHERE "companyId"=${id} AND role='ADMIN' AND "userId"<>${user.id}`;
      if (!others[0].count)
        throw new EvaluationError(
          "Mantenha ao menos um administrador na empresa.",
          409,
        );
    }
    await tx.$executeRaw`INSERT INTO "InspectionMember" ("companyId","userId",role) VALUES (${id},${user.id},${role}) ON CONFLICT ("companyId","userId") DO UPDATE SET role=EXCLUDED.role`;
    await audit(tx, actor, id, null, "member.update", {
      userId: user.id,
      role,
    });
    return { ok: true };
  });
}
export async function updateSettings(
  actor: Actor,
  id: string,
  settings: unknown,
) {
  const c = await companyAccess(id, actor);
  if (!permissions(c.role).manage)
    throw new EvaluationError("Acesso restrito à gestão.", 403);
  await db.$transaction(async (tx) => {
    await tx.$executeRaw`UPDATE "InspectionCompany" SET settings=${JSON.stringify(settings)}::jsonb WHERE id=${id}`;
    await audit(tx, actor, id, null, "company.settings", {
      before: c.settings,
      after: settings,
    });
  });
  return { ok: true };
}
async function document(
  actor: Actor,
  id: string,
  tx: Database = db,
  write = false,
  lock = false,
) {
  const rows = await tx.$queryRaw<Row[]>(
    Prisma.sql`SELECT e.*,m.role FROM "VehicleEvaluation" e JOIN "InspectionMember" m ON m."companyId"=e."companyId" AND m."userId"=${actor.id} WHERE e.id=${id} ${lock ? Prisma.sql`FOR UPDATE OF e` : Prisma.empty}`,
  );
  if (!rows[0])
    throw new EvaluationError(
      "Avaliação não encontrada ou sem permissão.",
      404,
    );
  rowAccess(rows[0], actor, write);
  return rows[0];
}
const metadata = Prisma.sql`id,"evaluationId",target,name,mime,size,caption,"createdAt"`;
async function evidence(tx: Database, id: string) {
  return tx.$queryRaw<Evidence[]>(
    Prisma.sql`SELECT ${metadata} FROM "EvaluationEvidence" WHERE "evaluationId"=${id} ORDER BY "createdAt"`,
  );
}
export async function getEvaluation(actor: Actor, id: string) {
  const row = await document(actor, id);
  const [files, reports] = await Promise.all([
    evidence(db, id),
    db.$queryRaw<
      { id: string; revision: number; createdAt: string; hash: string }[]
    >`SELECT id,revision,"createdAt",hash FROM "EvaluationReport" WHERE "evaluationId"=${id} AND "companyId"=${row.companyId} ORDER BY "createdAt" DESC`,
  ]);
  return { evaluation: row, evidence: files, reports, role: row.role };
}
export async function createEvaluation(
  actor: Actor,
  companyId: string,
  seed: Parameters<typeof newEvaluation>[2] = {},
  initialData?: unknown,
) {
  const c = await companyAccess(companyId, actor);
  if (!permissions(c.role).write)
    throw new EvaluationError("Seu perfil não permite criar avaliações.", 403);
  const id = randomUUID(),
    vehicle = randomUUID(),
    data = initialData
      ? evaluationSchema.parse(initialData)
      : newEvaluation(actor.name, c.name, seed);
  data.identification.company = c.name;
  data.policy = c.settings.policy;
  if (data.dynamic.performed && !scoreEvaluation(data).dynamicAllowed)
    data.dynamic.performed = false;
  await db.$transaction(async (tx) => {
    await tx.$executeRaw`INSERT INTO "InspectionVehicle" (id,"companyId",identification) VALUES (${vehicle},${companyId},${JSON.stringify(data.identification)}::jsonb)`;
    await tx.$executeRaw`INSERT INTO "VehicleEvaluation" (id,"companyId","vehicleId","createdBy",data,summary) VALUES (${id},${companyId},${vehicle},${actor.id},${JSON.stringify(data)}::jsonb,${JSON.stringify(summary(data))}::jsonb)`;
    await audit(tx, actor, companyId, id, "evaluation.create", {
      template: data.template,
    });
  });
  return getEvaluation(actor, id);
}
function changes(before: unknown, after: unknown, path = ""): unknown[] {
  if (JSON.stringify(before) === JSON.stringify(after)) return [];
  if (
    before &&
    after &&
    typeof before === "object" &&
    typeof after === "object" &&
    !Array.isArray(before) &&
    !Array.isArray(after)
  ) {
    const a = before as Record<string, unknown>,
      b = after as Record<string, unknown>;
    return [...new Set([...Object.keys(a), ...Object.keys(b)])].flatMap((k) =>
      changes(a[k], b[k], path ? path + "." + k : k),
    );
  }
  return [{ path, before: before ?? null, after: after ?? null }];
}
export async function saveEvaluation(
  actor: Actor,
  id: string,
  revision: number,
  input: unknown,
) {
  const data = evaluationSchema.parse(input);
  return db.$transaction(async (tx) => {
    const row = await document(actor, id, tx, true, true);
    if (row.state !== "DRAFT")
      throw new EvaluationError(
        "Relatório finalizado: reabra a avaliação para uma nova revisão.",
        409,
      );
    if (row.revision !== revision)
      throw new EvaluationError(
        "Há uma versão mais recente. Seu rascunho foi preservado; recarregue para revisar as alterações.",
        409,
      );
    if (!isDeepStrictEqual(data.policy, row.data.policy))
      throw new EvaluationError(
        "Os critérios pertencem à versão da avaliação e não podem ser alterados pelo formulário.",
        403,
      );
    data.identification.company = row.data.identification.company;
    const stats = scoreEvaluation(data);
    let warning = "";
    if (data.dynamic.performed && !stats.dynamicAllowed) {
      data.dynamic.performed = false;
      warning =
        "Teste dinâmico bloqueado: realização desmarcada por condição impeditiva ou autorização ausente.";
    }
    await tx.$executeRaw`UPDATE "VehicleEvaluation" SET data=${JSON.stringify(data)}::jsonb,summary=${JSON.stringify(summary(data))}::jsonb,revision=revision+1,"updatedAt"=CURRENT_TIMESTAMP WHERE id=${id}`;
    await tx.$executeRaw`UPDATE "InspectionVehicle" SET identification=${JSON.stringify(data.identification)}::jsonb WHERE id=${row.vehicleId}`;
    await audit(tx, actor, row.companyId, id, "evaluation.save", {
      revision: revision + 1,
      changes: changes(row.data, data),
      warning,
    });
    return { revision: revision + 1, data, warning };
  });
}
export async function assignEvaluation(
  actor: Actor,
  id: string,
  userId: string | null,
) {
  await db.$transaction(async (tx) => {
    const row = await document(actor, id, tx, false, true);
    if (!permissions(row.role).manage)
      throw new EvaluationError(
        "Somente a gestão pode designar responsáveis.",
        403,
      );
    if (userId) {
      const member = await tx.$queryRaw<
        { role: EvaluationRole }[]
      >`SELECT role FROM "InspectionMember" WHERE "companyId"=${row.companyId} AND "userId"=${userId}`;
      if (!member[0] || member[0].role === "ALUNO")
        throw new EvaluationError(
          "Escolha um integrante habilitado desta empresa.",
        );
    }
    await tx.$executeRaw`UPDATE "VehicleEvaluation" SET "assignedTo"=${userId},revision=revision+1,"updatedAt"=CURRENT_TIMESTAMP WHERE id=${id}`;
    await audit(tx, actor, row.companyId, id, "evaluation.assign", { userId });
  });
  return { ok: true };
}
export async function reopenEvaluation(
  actor: Actor,
  id: string,
  revision: number,
) {
  await db.$transaction(async (tx) => {
    const row = await document(actor, id, tx, true, true);
    if (!permissions(row.role).finalize)
      throw new EvaluationError(
        "Seu perfil não permite reabrir avaliações.",
        403,
      );
    if (row.revision !== revision)
      throw new EvaluationError("A avaliação foi alterada; recarregue.", 409);
    await tx.$executeRaw`UPDATE "VehicleEvaluation" SET state='DRAFT',revision=revision+1,"updatedAt"=CURRENT_TIMESTAMP WHERE id=${id}`;
    await audit(tx, actor, row.companyId, id, "evaluation.reopen", {
      revision: revision + 1,
    });
  });
  return getEvaluation(actor, id);
}
export async function finalizeEvaluation(
  actor: Actor,
  id: string,
  revision: number,
) {
  return db.$transaction(async (tx) => {
    const row = await document(actor, id, tx, true, true);
    if (!permissions(row.role).finalize)
      throw new EvaluationError(
        "Seu perfil não permite emitir relatório final.",
        403,
      );
    if (row.revision !== revision || row.state !== "DRAFT")
      throw new EvaluationError(
        "A avaliação foi alterada ou já finalizada. Recarregue.",
        409,
      );
    const data = evaluationSchema.parse(row.data),
      errors = validateFinal(data);
    if (errors.length) throw new EvaluationError(errors.slice(0, 5).join(" "));
    const photos = await evidence(tx, id),
      reportId = randomUUID(),
      snapshot = {
        data,
        summary: summary(data),
        evaluationId: id,
        revision,
        checklist: effectiveItems(data),
        systems: systems.map((s) => ({ id: s.id, name: s.name })),
        issuedByName: actor.name,
      },
      hash = createHash("sha256")
        .update(JSON.stringify({ snapshot, photos }))
        .digest("hex");
    await tx.$executeRaw`INSERT INTO "EvaluationReport" (id,"evaluationId","companyId",revision,snapshot,photos,hash,"issuedBy") VALUES (${reportId},${id},${row.companyId},${revision},${JSON.stringify(snapshot)}::jsonb,${JSON.stringify(photos)}::jsonb,${hash},${actor.id})`;
    await tx.$executeRaw`UPDATE "VehicleEvaluation" SET state='FINAL',revision=revision+1,"updatedAt"=CURRENT_TIMESTAMP WHERE id=${id}`;
    await audit(tx, actor, row.companyId, id, "report.issue", {
      reportId,
      revision,
      hash,
    });
    return { id: reportId, hash };
  });
}
export async function getReport(actor: Actor, id: string) {
  const reports = await db.$queryRaw<
    {
      id: string;
      evaluationId: string;
      companyId: string;
      revision: number;
      snapshot: { data: EvaluationData; summary: ReturnType<typeof summary> };
      photos: Evidence[];
      hash: string;
      createdAt: string;
    }[]
  >`SELECT id,"evaluationId","companyId",revision,snapshot,photos,hash,"createdAt","pdfHash" FROM "EvaluationReport" WHERE id=${id}`;
  const report = reports[0];
  if (!report) throw new EvaluationError("Relatório não encontrado.", 404);
  await document(actor, report.evaluationId);
  return report;
}
export async function getFile(actor: Actor, id: string) {
  const files = await db.$queryRaw<
    (Evidence & { bytes: Uint8Array; companyId: string })[]
  >`SELECT id,"evaluationId" FROM "EvaluationEvidence" WHERE id=${id}`;
  if (!files[0]) throw new EvaluationError("Arquivo não encontrado.", 404);
  await document(actor, files[0].evaluationId);
  const authorized = await db.$queryRaw<
    (Evidence & { bytes: Uint8Array; companyId: string })[]
  >`SELECT * FROM "EvaluationEvidence" WHERE id=${id}`;
  if (!authorized[0]) throw new EvaluationError("Arquivo não encontrado.", 404);
  return authorized[0];
}
export async function addEvidence(
  actor: Actor,
  id: string,
  file: {
    id: string;
    target: string;
    name: string;
    mime: string;
    bytes: Uint8Array;
    caption: string;
  },
) {
  const hash = createHash("sha256").update(file.bytes).digest("hex");
  return db.$transaction(async (tx) => {
    const row = await document(actor, id, tx, true, true);
    if (row.state !== "DRAFT")
      throw new EvaluationError(
        "Reabra a avaliação antes de anexar evidências.",
        409,
      );
    await tx.$queryRaw`SELECT id FROM "InspectionCompany" WHERE id=${row.companyId} FOR UPDATE`;
    const old = await tx.$queryRaw<
      { id: string; evaluationId: string; hash: string }[]
    >`SELECT id,"evaluationId",hash FROM "EvaluationEvidence" WHERE id=${file.id}`;
    if (old[0]) {
      if (old[0].evaluationId === id && old[0].hash === hash)
        return { id: file.id };
      throw new EvaluationError("Identificador do anexo já utilizado.", 409);
    }
    const sizes = await tx.$queryRaw<
      { companyBytes: bigint; evalBytes: bigint; count: number }[]
    >`SELECT coalesce(sum(size),0)::bigint AS "companyBytes",coalesce(sum(size) FILTER (WHERE "evaluationId"=${id}),0)::bigint AS "evalBytes",count(*) FILTER (WHERE "evaluationId"=${id})::int AS count FROM "EvaluationEvidence" WHERE "companyId"=${row.companyId}`;
    if (
      sizes[0].count >= 50 ||
      Number(sizes[0].evalBytes) + file.bytes.byteLength > 25 * 1024 * 1024 ||
      Number(sizes[0].companyBytes) + file.bytes.byteLength > 200 * 1024 * 1024
    )
      throw new EvaluationError(
        "Limite de evidências atingido (50 anexos/25 MB por avaliação; 200 MB por empresa).",
        413,
      );
    await tx.$executeRaw`INSERT INTO "EvaluationEvidence" (id,"evaluationId","companyId","uploadedBy",target,name,mime,size,hash,caption,bytes) VALUES (${file.id},${id},${row.companyId},${actor.id},${file.target},${file.name},${file.mime},${file.bytes.byteLength},${hash},${file.caption},${file.bytes})`;
    await audit(tx, actor, row.companyId, id, "evidence.add", {
      id: file.id,
      target: file.target,
      hash,
    });
    return { id: file.id };
  });
}
export async function deleteEvidence(actor: Actor, id: string) {
  await db.$transaction(async (tx) => {
    const files = await tx.$queryRaw<
      { evaluationId: string }[]
    >`SELECT "evaluationId" FROM "EvaluationEvidence" WHERE id=${id}`;
    if (!files[0]) throw new EvaluationError("Arquivo não encontrado.", 404);
    const row = await document(actor, files[0].evaluationId, tx, true, true);
    const reports = await tx.$queryRaw<
      { id: string }[]
    >`SELECT id FROM "EvaluationReport" WHERE "evaluationId"=${row.id} AND photos @> ${JSON.stringify([{ id }])}::jsonb LIMIT 1`;
    if (row.state !== "DRAFT" || reports.length)
      throw new EvaluationError(
        "Evidência vinculada a relatório não pode ser removida pelo formulário.",
        409,
      );
    await tx.$executeRaw`DELETE FROM "EvaluationEvidence" WHERE id=${id}`;
    await audit(tx, actor, row.companyId, row.id, "evidence.delete", { id });
  });
  return { ok: true };
}
export async function auditHistory(actor: Actor, id: string) {
  const row = await document(actor, id);
  if (!permissions(row.role).manage)
    throw new EvaluationError("Auditoria restrita à gestão.", 403);
  return db.$queryRaw`SELECT a.*,u.name AS "actorName" FROM "EvaluationAudit" a JOIN "User" u ON u.id=a."actorId" WHERE a."evaluationId"=${id} AND a."companyId"=${row.companyId} ORDER BY a."createdAt" DESC LIMIT 100`;
}
export type Filters = {
  q?: string;
  branch?: string;
  workshop?: string;
  brand?: string;
  model?: string;
  evaluator?: string;
  classification?: string;
  from?: string;
  to?: string;
  state?: string;
  issued?: "1";
  page?: number;
};
async function queryScope(actor: Actor, companyId: string, f: Filters) {
  const c = await companyAccess(companyId, actor),
    p = permissions(c.role);
  if (!p.read)
    throw new EvaluationError("Seu perfil permite somente aprendizado.", 403);
  return Prisma.sql`e."companyId"=${companyId} AND (${!f.issued} OR EXISTS (SELECT 1 FROM "EvaluationReport" report WHERE report."evaluationId"=e.id)) AND (${p.all} OR e."createdBy"=${actor.id} OR e."assignedTo"=${actor.id}) AND (${f.q || ""}='' OR position(lower(${f.q || ""}) in lower(e.data->'identification'->>'plate'))>0) AND (${f.branch || ""}='' OR e.data->'identification'->>'branch'=${f.branch || ""}) AND (${f.workshop || ""}='' OR e.data->'identification'->>'workshop'=${f.workshop || ""}) AND (${f.brand || ""}='' OR position(lower(${f.brand || ""}) in lower(e.data->'identification'->>'brand'))>0) AND (${f.model || ""}='' OR position(lower(${f.model || ""}) in lower(e.data->'identification'->>'model'))>0) AND (${f.evaluator || ""}='' OR position(lower(${f.evaluator || ""}) in lower(e.data->'identification'->>'evaluator'))>0) AND (${f.classification || ""}='' OR e.summary->>'classification'=${f.classification || ""}) AND (${f.state || ""}='' OR e.state=${f.state || ""}) AND (${f.from || ""}='' OR e.data->'identification'->>'date'>=${f.from || ""}) AND (${f.to || ""}='' OR e.data->'identification'->>'date'<=${f.to || ""})`;
}
export async function listEvaluations(
  actor: Actor,
  companyId: string,
  f: Filters,
  exporting = false,
) {
  const where = await queryScope(actor, companyId, f);
  const counts = await db.$queryRaw<{ total: number }[]>(
    Prisma.sql`SELECT count(*)::int AS total FROM "VehicleEvaluation" e WHERE ${where}`,
  );
  if (exporting && counts[0].total > 5000)
    throw new EvaluationError(
      "Refine o período para exportar até 5.000 avaliações por arquivo.",
      413,
    );
  const rows = await db.$queryRaw<
    (Pick<
      EvaluationRecord,
      "id" | "revision" | "state" | "createdAt" | "updatedAt"
    > & {
      identification: EvaluationData["identification"];
      summary: ReturnType<typeof summary>;
    })[]
  >(
    Prisma.sql`SELECT e.id,e.revision,e.state,e."createdAt",e."updatedAt",e.data->'identification' AS identification,e.summary FROM "VehicleEvaluation" e WHERE ${where} ORDER BY e."updatedAt" DESC LIMIT ${exporting ? 5000 : 50} OFFSET ${exporting ? 0 : ((f.page || 1) - 1) * 50}`,
  );
  return { rows, total: counts[0].total, page: f.page || 1 };
}
export async function dashboard(actor: Actor, companyId: string, f: Filters) {
  const where = await queryScope(actor, companyId, f);
  const totals = await db.$queryRaw(
    Prisma.sql`SELECT count(*)::int AS evaluations,count(DISTINCT NULLIF(e.data->'identification'->>'plate','')) FILTER (WHERE e.state='FINAL')::int AS vehicles,count(*) FILTER (WHERE state='DRAFT')::int AS pending,count(*) FILTER (WHERE e.data->>'opinion'='Conforme aos itens inspecionados' AND state='FINAL')::int AS conform,count(*) FILTER (WHERE e.data->>'opinion'='Conforme com ressalvas' AND state='FINAL')::int AS reservations,count(*) FILTER (WHERE e.data->>'opinion'='Não recomendado para liberação' AND state='FINAL')::int AS blocked,coalesce(sum((e.summary->'finance'->>'repair')::numeric),0)::float8 AS repair,coalesce(avg((e.summary->'finance'->>'repair')::numeric),0)::float8 AS average,coalesce(sum((e.summary->'finance'->>'impact')::numeric),0)::float8 AS impact,coalesce(sum((e.data->'finance'->>'days')::numeric),0)::float8 AS days FROM "VehicleEvaluation" e WHERE ${where}`,
  );
  const breakdown = await db.$queryRaw(
    Prisma.sql`SELECT d.dimension,d.label,count(*)::int AS count,coalesce(sum((e.summary->'finance'->>'repair')::numeric),0)::float8 AS repair FROM "VehicleEvaluation" e CROSS JOIN LATERAL (VALUES ('Filial',e.data->'identification'->>'branch'),('Oficina',e.data->'identification'->>'workshop'),('Marca',e.data->'identification'->>'brand'),('Modelo',e.data->'identification'->>'model'),('Avaliador',e.data->'identification'->>'evaluator'),('Mês',left(e.data->'identification'->>'date',7))) AS d(dimension,label) WHERE ${where} GROUP BY d.dimension,d.label ORDER BY d.dimension,count DESC LIMIT 500`,
  );
  const issues = await db.$queryRaw(
    Prisma.sql`SELECT i->>'system' AS system,i->>'name' AS component,count(*)::int AS count FROM "VehicleEvaluation" e CROSS JOIN LATERAL jsonb_array_elements(e.summary->'issues') i WHERE ${where} GROUP BY i->>'system',i->>'name' ORDER BY count DESC LIMIT 30`,
  );
  return { totals: (totals as unknown[])[0], breakdown, issues };
}

export async function reportPDFBytes(actor: Actor, id: string) {
  await getReport(actor, id);
  const rows = await db.$queryRaw<
    { pdfBytes: Uint8Array | null }[]
  >`SELECT "pdfBytes" FROM "EvaluationReport" WHERE id=${id}`;
  return rows[0]?.pdfBytes || null;
}
export async function preserveReportPDF(
  actor: Actor,
  id: string,
  bytes: Uint8Array,
) {
  const report = await getReport(actor, id);
  if (bytes.byteLength > 32 * 1024 * 1024)
    throw new EvaluationError(
      "O PDF excede 32 MB; revise o tamanho dos anexos.",
      413,
    );
  const hash = createHash("sha256").update(bytes).digest("hex");
  await db.$transaction(async (tx) => {
    await tx.$queryRaw`SELECT id FROM "InspectionCompany" WHERE id=${report.companyId} FOR UPDATE`;
    const existing = await tx.$queryRaw<
      { ready: boolean }[]
    >`SELECT ("pdfBytes" IS NOT NULL) AS ready FROM "EvaluationReport" WHERE id=${id}`;
    if (existing[0]?.ready) return;
    const used = await tx.$queryRaw<
      { size: bigint }[]
    >`SELECT coalesce(sum(octet_length("pdfBytes")),0)::bigint AS size FROM "EvaluationReport" WHERE "companyId"=${report.companyId}`;
    if (Number(used[0].size) + bytes.byteLength > 200 * 1024 * 1024)
      throw new EvaluationError(
        "Limite de 200 MB de PDFs preservados nesta empresa atingido.",
        413,
      );
    await tx.$executeRaw`UPDATE "EvaluationReport" SET "pdfBytes"=${bytes},"pdfHash"=${hash} WHERE id=${id} AND "pdfBytes" IS NULL`;
    await audit(
      tx,
      actor,
      report.companyId,
      report.evaluationId,
      "report.render",
      { reportId: id, pdfHash: hash },
    );
  });
  return (await reportPDFBytes(actor, id))!;
}
export async function recordAIConsent(
  actor: Actor,
  id: string,
  componentIds: string[],
) {
  const row = await document(actor, id, db, true);
  await audit(db, actor, row.companyId, id, "assistant.consent", {
    scope: "component identifiers and catalog guidance only",
    componentIds,
  });
}
