import { randomUUID } from "node:crypto";
import { db } from "../db";
import { EvaluationError } from "./model";
import { trainingLessons } from "./training";
import { trainingAnswers } from "./training-answers";
import type { Actor } from "./repository";
export async function trainingProgress(actor: Actor) {
  const progress = await db.$queryRaw<
    {
      moduleId: string;
      score: number;
      passed: boolean;
      attempts: number;
      updatedAt: string;
    }[]
  >`SELECT "moduleId",score,passed,attempts,"updatedAt" FROM "EvaluationTrainingProgress" WHERE "userId"=${actor.id}`;
  const certificates = await db.$queryRaw<
    { id: string; studentName: string; createdAt: string }[]
  >`SELECT id,"studentName","createdAt" FROM "EvaluationTrainingCertificate" WHERE "userId"=${actor.id}`;
  return { progress, certificate: certificates[0] || null };
}
export function gradeTraining(moduleId: string, answers: number[]) {
  const lesson = trainingLessons.find((l) => l.id === moduleId),
    key = trainingAnswers[moduleId];
  if (
    !lesson ||
    !key ||
    answers.length !== key.length ||
    answers.some(
      (a, i) =>
        !Number.isInteger(a) ||
        a < 0 ||
        a >= lesson.questions[i].options.length,
    )
  )
    throw new EvaluationError("Confira as respostas do módulo.");
  const score = Math.round(
    (100 * key.filter((v, i) => answers[i] === v).length) / key.length,
  );
  return { score, passed: score >= 75 };
}
export async function submitTraining(
  actor: Actor,
  moduleId: string,
  answers: number[],
) {
  const result = gradeTraining(moduleId, answers);
  await db.$transaction(async (tx) => {
    await tx.$executeRaw`INSERT INTO "EvaluationTrainingProgress" ("userId","moduleId",score,passed,answers) VALUES (${actor.id},${moduleId},${result.score},${result.passed},${JSON.stringify(answers)}::jsonb) ON CONFLICT ("userId","moduleId") DO UPDATE SET score=GREATEST("EvaluationTrainingProgress".score,EXCLUDED.score),passed="EvaluationTrainingProgress".passed OR EXCLUDED.passed,attempts="EvaluationTrainingProgress".attempts+1,answers=EXCLUDED.answers,"updatedAt"=CURRENT_TIMESTAMP`;
    const progress = await tx.$queryRaw<
      { moduleId: string }[]
    >`SELECT "moduleId" FROM "EvaluationTrainingProgress" WHERE "userId"=${actor.id} AND passed=true`;
    if (trainingLessons.every((l) => progress.some((p) => p.moduleId === l.id)))
      await tx.$executeRaw`INSERT INTO "EvaluationTrainingCertificate" (id,"userId","studentName") VALUES (${randomUUID()},${actor.id},${actor.name}) ON CONFLICT ("userId") DO NOTHING`;
  });
  return { ...result, ...(await trainingProgress(actor)) };
}
