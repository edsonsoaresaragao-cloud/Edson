import { handleEvaluation } from "@/lib/vehicle-evaluation/http";
export const dynamic = "force-dynamic";
export const runtime = "nodejs";
async function handle(
  request: Request,
  { params }: { params: Promise<{ path: string[] }> },
) {
  return handleEvaluation(request, (await params).path);
}
export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const DELETE = handle;
