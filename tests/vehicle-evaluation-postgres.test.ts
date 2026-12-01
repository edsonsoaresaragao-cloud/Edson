import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { PDFDocument } from "pdf-lib";
import * as r from "../src/lib/vehicle-evaluation/repository";
import { db } from "../src/lib/db";
import { evaluationFixture } from "./support/vehicle-evaluation-fixture";
import { components } from "../src/lib/vehicle-evaluation/catalog";
import { trainingLessons } from "../src/lib/vehicle-evaluation/training";
import { trainingAnswers } from "../src/lib/vehicle-evaluation/training-answers";
import {
  submitTraining,
  trainingProgress,
} from "../src/lib/vehicle-evaluation/training-repository";
import { evaluationPDF } from "../src/lib/vehicle-evaluation/reports";
const rejected = (status: number) => (e: unknown) =>
  (e as { status?: number }).status === status;
test(
  "real PostgreSQL: tenant roles, optimistic saves, immutable reports, private photos and learning",
  { skip: !process.env.VEHICLE_EVALUATION_TEST_DATABASE_URL },
  async (t) => {
    const f = await evaluationFixture(),
      { actors: a } = f;
    try {
      let loaded = await r.createEvaluation(a.evaluator, f.a, {
        plate: "ABC1D23",
        brand: "FICTÍCIO",
        model: "TESTE",
      });
      const id = loaded.evaluation.id;
      assert.equal(
        (await r.listEvaluations(a.evaluator, f.a, { issued: "1" })).total,
        0,
      );
      await t.test(
        "roles isolate companies and unassigned records",
        async () => {
          await assert.rejects(r.getEvaluation(a.other, id), rejected(404));
          await assert.rejects(
            r.getEvaluation(a.consultant, id),
            rejected(404),
          );
          await assert.rejects(
            r.createEvaluation(a.student, f.a),
            rejected(403),
          );
          await assert.rejects(
            r.setMember(a.manager, f.a, a.consultant.email, "ADMIN"),
            rejected(403),
          );
          await assert.rejects(
            r.setMember(a.admin, f.a, a.admin.email, "CONSULTOR"),
            rejected(409),
          );
          await r.assignEvaluation(a.admin, id, a.consultant.id);
          loaded = await r.getEvaluation(a.evaluator, id);
          assert.equal(
            (await r.getEvaluation(a.consultant, id)).role,
            "CONSULTOR",
          );
          await assert.rejects(
            r.saveEvaluation(
              a.consultant,
              id,
              loaded.evaluation.revision,
              loaded.evaluation.data,
            ),
            rejected(404),
          );
          assert.equal(
            (await r.listEvaluations(a.evaluator, f.a, {})).total,
            1,
          );
          assert.equal((await r.listEvaluations(a.other, f.b, {})).total, 0);
        },
      );
      await t.test(
        "CAS preserves the newer version; audit contains changes",
        async () => {
          const d = structuredClone(loaded.evaluation.data);
          d.identification.workshop = "OFICINA FICTÍCIA";
          const result = await r.saveEvaluation(
            a.evaluator,
            id,
            loaded.evaluation.revision,
            d,
          );
          assert.equal(result.revision, loaded.evaluation.revision + 1);
          await assert.rejects(
            r.saveEvaluation(
              a.evaluator,
              id,
              loaded.evaluation.revision,
              loaded.evaluation.data,
            ),
            rejected(409),
          );
          loaded = await r.getEvaluation(a.evaluator, id);
          assert.equal(
            loaded.evaluation.data.identification.workshop,
            "OFICINA FICTÍCIA",
          );
          const history = await r.auditHistory(a.admin, id);
          assert.ok(Array.isArray(history) && history.length >= 3);
          await assert.rejects(r.auditHistory(a.evaluator, id), rejected(403));
        },
      );
      let fileId = "",
        reportId = "";
      await t.test("private evidence is idempotent and scoped", async () => {
        const pdf = await PDFDocument.create();
        pdf.addPage();
        const bytes = await pdf.save();
        fileId = randomUUID();
        const file = {
          id: fileId,
          target: "initial",
          name: "COMPROVANTE FICTÍCIO.pdf",
          mime: "application/pdf",
          bytes,
          caption: "Apenas demonstração automatizada",
        };
        await r.addEvidence(a.evaluator, id, file);
        await r.addEvidence(a.evaluator, id, file);
        assert.equal(
          (await r.getEvaluation(a.evaluator, id)).evidence.length,
          1,
        );
        assert.equal((await r.getFile(a.evaluator, fileId)).size, bytes.length);
        await assert.rejects(r.getFile(a.other, fileId), rejected(404));
      });
      await t.test(
        "critical defects block driving and require non-release opinion",
        async () => {
          const d = structuredClone(loaded.evaluation.data);
          d.items[components.find((c) => c.system === "brakes")!.id].status =
            "critical";
          d.dynamic.performed = true;
          d.conclusion = "FICTÍCIO — freio crítico; inspeção incompleta.";
          let saved = await r.saveEvaluation(
            a.evaluator,
            id,
            loaded.evaluation.revision,
            d,
          );
          assert.equal(saved.data.dynamic.performed, false);
          assert.ok(saved.warning);
          await assert.rejects(
            r.finalizeEvaluation(a.evaluator, id, saved.revision),
            rejected(400),
          );
          d.dynamic.performed = false;
          d.opinion = "Não recomendado para liberação";
          saved = await r.saveEvaluation(a.evaluator, id, saved.revision, d);
          reportId = (
            await r.finalizeEvaluation(a.evaluator, id, saved.revision)
          ).id;
          loaded = await r.getEvaluation(a.evaluator, id);
          assert.equal(loaded.evaluation.state, "FINAL");
          await assert.rejects(
            r.saveEvaluation(a.evaluator, id, loaded.evaluation.revision, d),
            rejected(409),
          );
          const snapshot = await r.getReport(a.evaluator, reportId);
          assert.equal(
            snapshot.snapshot.data.opinion,
            "Não recomendado para liberação",
          );
          assert.equal(snapshot.photos.length, 1);
          await assert.rejects(r.getReport(a.other, reportId), rejected(404));
        },
      );
      await t.test(
        "reopening preserves issued revision, evidence and PDF bytes",
        async () => {
          const report = await r.getReport(a.evaluator, reportId),
            bytes = await evaluationPDF(
              { ...report, createdAt: String(report.createdAt) },
              [],
              "http://127.0.0.1:3100",
            );
          const stored = await r.preserveReportPDF(
            a.evaluator,
            reportId,
            bytes,
          );
          assert.deepEqual(Buffer.from(stored), Buffer.from(bytes));
          assert.deepEqual(
            Buffer.from(
              await r.preserveReportPDF(
                a.evaluator,
                reportId,
                new Uint8Array([1, 2, 3]),
              ),
            ),
            Buffer.from(bytes),
          );
          loaded = await r.reopenEvaluation(
            a.evaluator,
            id,
            loaded.evaluation.revision,
          );
          const d = structuredClone(loaded.evaluation.data);
          d.conclusion = "REVISÃO FICTÍCIA ALTERADA";
          await r.saveEvaluation(
            a.evaluator,
            id,
            loaded.evaluation.revision,
            d,
          );
          assert.notEqual(
            (await r.getReport(a.evaluator, reportId)).snapshot.data.conclusion,
            d.conclusion,
          );
          await assert.rejects(
            r.deleteEvidence(a.evaluator, fileId),
            rejected(409),
          );
          assert.deepEqual(
            Buffer.from((await r.reportPDFBytes(a.evaluator, reportId))!),
            Buffer.from(bytes),
          );
          assert.equal(
            (await r.listEvaluations(a.evaluator, f.a, { issued: "1" })).total,
            1,
          );
          const dashboard = await r.dashboard(a.admin, f.a, {});
          assert.equal(
            (dashboard.totals as { evaluations: number }).evaluations,
            1,
          );
          assert.equal(
            (await r.listEvaluations(a.admin, f.a, { workshop: "unknown" }))
              .total,
            0,
          );
        },
      );
      await t.test(
        "grading is server-side, progress survives attempts, certificate requires every module",
        async () => {
          let result = await submitTraining(
            a.student,
            trainingLessons[0].id,
            [0, 1, 0, 0],
          );
          assert.equal(result.passed, false);
          assert.equal(result.certificate, null);
          for (const lesson of trainingLessons)
            result = await submitTraining(a.student, lesson.id, [
              ...trainingAnswers[lesson.id],
            ]);
          assert.ok(result.certificate?.id);
          assert.equal(result.progress.filter((p) => p.passed).length, 12);
          await submitTraining(a.student, trainingLessons[0].id, [0, 1, 0, 0]);
          assert.equal(
            (await trainingProgress(a.student)).progress.find(
              (p) => p.moduleId === trainingLessons[0].id,
            )!.score,
            100,
          );
          assert.equal((await trainingProgress(a.evaluator)).certificate, null);
        },
      );
    } finally {
      await f.cleanup();
      await db.$disconnect();
    }
  },
);
