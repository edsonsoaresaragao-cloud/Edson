CREATE TABLE "InspectionCompany" (
 "id" TEXT PRIMARY KEY, "name" TEXT NOT NULL, "createdBy" TEXT NOT NULL REFERENCES "User"("id"),
 "settings" JSONB NOT NULL, "createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE "InspectionMember" (
 "companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id") ON DELETE CASCADE,
 "userId" TEXT NOT NULL REFERENCES "User"("id") ON DELETE CASCADE,
 "role" TEXT NOT NULL CHECK ("role" IN ('ADMIN','GESTOR','AVALIADOR','TECNICO','OFICINA','ALUNO','CONSULTOR')),
 PRIMARY KEY ("companyId","userId")
);
CREATE TABLE "InspectionVehicle" (
 "id" TEXT PRIMARY KEY,"companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id") ON DELETE CASCADE,
 "identification" JSONB NOT NULL,"createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE "VehicleEvaluation" (
 "id" TEXT PRIMARY KEY,"companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id") ON DELETE CASCADE,
 "vehicleId" TEXT NOT NULL REFERENCES "InspectionVehicle"("id"),"createdBy" TEXT NOT NULL REFERENCES "User"("id"),
 "assignedTo" TEXT REFERENCES "User"("id"),"revision" INTEGER NOT NULL DEFAULT 1 CHECK ("revision">0),
 "state" TEXT NOT NULL DEFAULT 'DRAFT' CHECK ("state" IN ('DRAFT','FINAL')),
 "data" JSONB NOT NULL,"summary" JSONB NOT NULL,
 "createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,"updatedAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "VehicleEvaluation_company_updated" ON "VehicleEvaluation"("companyId","updatedAt" DESC);
CREATE INDEX "VehicleEvaluation_company_creator" ON "VehicleEvaluation"("companyId","createdBy");
CREATE INDEX "VehicleEvaluation_company_assignee" ON "VehicleEvaluation"("companyId","assignedTo");
CREATE INDEX "VehicleEvaluation_plate" ON "VehicleEvaluation"("companyId",(("data"->'identification'->>'plate')));
CREATE TABLE "EvaluationEvidence" (
 "id" TEXT PRIMARY KEY,"evaluationId" TEXT NOT NULL REFERENCES "VehicleEvaluation"("id") ON DELETE CASCADE,
 "companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id") ON DELETE CASCADE,
 "uploadedBy" TEXT NOT NULL REFERENCES "User"("id"),"target" TEXT NOT NULL,"name" TEXT NOT NULL,
 "mime" TEXT NOT NULL CHECK ("mime" IN ('image/jpeg','image/png','application/pdf')),
 "size" INTEGER NOT NULL CHECK ("size">0 AND "size"<=5242880),"hash" TEXT NOT NULL,
 "caption" TEXT NOT NULL DEFAULT '',"bytes" BYTEA NOT NULL CHECK (octet_length("bytes")="size"),
 "createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "EvaluationEvidence_evaluation" ON "EvaluationEvidence"("evaluationId");
CREATE TABLE "EvaluationReport" (
 "id" TEXT PRIMARY KEY,"evaluationId" TEXT NOT NULL REFERENCES "VehicleEvaluation"("id"),
 "companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id"),"revision" INTEGER NOT NULL,
 "snapshot" JSONB NOT NULL,"photos" JSONB NOT NULL,"hash" TEXT NOT NULL,"issuedBy" TEXT NOT NULL REFERENCES "User"("id"),
 "createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,"pdfBytes" BYTEA,"pdfHash" TEXT,
 UNIQUE ("evaluationId","revision")
);
CREATE INDEX "EvaluationReport_company_created" ON "EvaluationReport"("companyId","createdAt" DESC);
CREATE TABLE "EvaluationAudit" (
 "id" TEXT PRIMARY KEY,"companyId" TEXT NOT NULL REFERENCES "InspectionCompany"("id"),
 "evaluationId" TEXT REFERENCES "VehicleEvaluation"("id"),"actorId" TEXT NOT NULL REFERENCES "User"("id"),
 "action" TEXT NOT NULL,"details" JSONB NOT NULL,"createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX "EvaluationAudit_evaluation_created" ON "EvaluationAudit"("evaluationId","createdAt" DESC);
CREATE TABLE "EvaluationTrainingProgress" (
 "userId" TEXT NOT NULL REFERENCES "User"("id") ON DELETE CASCADE,"moduleId" TEXT NOT NULL,
 "score" INTEGER NOT NULL CHECK ("score" BETWEEN 0 AND 100),"passed" BOOLEAN NOT NULL,
 "attempts" INTEGER NOT NULL DEFAULT 1,"answers" JSONB NOT NULL,"updatedAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY ("userId","moduleId")
);
CREATE TABLE "EvaluationTrainingCertificate" (
 "id" TEXT PRIMARY KEY,"userId" TEXT NOT NULL UNIQUE REFERENCES "User"("id") ON DELETE CASCADE,
 "studentName" TEXT NOT NULL,"createdAt" TIMESTAMPTZ(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);
