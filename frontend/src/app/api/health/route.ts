import { backend, json } from "@/lib/server/api";

export async function GET() {
  try {
    const readiness = await backend<{ status: string }>("/health/ready");
    if (readiness.status !== "ok") throw new Error("API unavailable");
    return json({
      status: "ok",
      revision:
        process.env.RELEASE_REVISION ||
        process.env.VERCEL_GIT_COMMIT_SHA ||
        "local",
    });
  } catch {
    return json({ status: "unavailable" }, 503);
  }
}
