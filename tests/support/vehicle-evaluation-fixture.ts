import { randomUUID } from "node:crypto";
import { db } from "../../src/lib/db";
import { Prisma } from "@prisma/client";
import * as repo from "../../src/lib/vehicle-evaluation/repository";
export async function evaluationFixture() {
  const target = process.env.VEHICLE_EVALUATION_TEST_DATABASE_URL;
  if (
    !target ||
    target !== process.env.DATABASE_URL ||
    !["127.0.0.1", "localhost"].includes(new URL(target).hostname)
  )
    throw new Error(
      "Use only the explicitly isolated localhost evaluation test database.",
    );
  const names = [
    "admin",
    "other",
    "evaluator",
    "consultant",
    "student",
    "manager",
    "workshop",
  ] as const;
  const actors = Object.fromEntries(
    names.map((name) => [
      name,
      {
        id: randomUUID(),
        email: `evaluation-fixture-${randomUUID()}@example.invalid`,
        name: `FICTÍCIO — ${name}`,
        role: ["admin", "other"].includes(name) ? "ADMIN" : "STUDENT",
      },
    ]),
  ) as Record<(typeof names)[number], repo.Actor & { email: string }>;
  for (const user of Object.values(actors))
    await db.$executeRaw`INSERT INTO "User" (id,name,email,"passwordHash",role) VALUES (${user.id},${user.name},${user.email},'fixture-no-login-password',${user.role})`;
  const a = (
    await repo.createCompany(
      actors.admin,
      "EMPRESA FICTÍCIA — testes de avaliação",
    )
  ).id;
  const b = (
    await repo.createCompany(
      actors.other,
      "OUTRA EMPRESA FICTÍCIA — isolamento",
    )
  ).id;
  for (const [key, role] of [
    ["evaluator", "AVALIADOR"],
    ["consultant", "CONSULTOR"],
    ["student", "ALUNO"],
    ["manager", "GESTOR"],
    ["workshop", "OFICINA"],
  ] as const)
    await repo.setMember(actors.admin, a, actors[key].email, role);
  return {
    actors,
    a,
    b,
    async cleanup() {
      const companies = Prisma.join([a, b]);
      await db.$transaction(async (tx) => {
        for (const table of [
          "EvaluationReport",
          "EvaluationEvidence",
          "EvaluationAudit",
          "VehicleEvaluation",
          "InspectionVehicle",
          "InspectionMember",
        ])
          await tx.$executeRaw(
            Prisma.sql`DELETE FROM ${Prisma.raw('"' + table + '"')} WHERE "companyId" IN (${companies})`,
          );
        await tx.$executeRaw(
          Prisma.sql`DELETE FROM "InspectionCompany" WHERE id IN (${companies})`,
        );
        await tx.$executeRaw(
          Prisma.sql`DELETE FROM "User" WHERE id IN (${Prisma.join(Object.values(actors).map((u) => u.id))})`,
        );
      });
    },
  };
}
