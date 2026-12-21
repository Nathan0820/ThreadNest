import {
  assertSameOrigin,
  backend,
  errorResponse,
  expiredLink,
  json,
  readBody,
} from "@/lib/server/api";
import { linkSchema } from "@/lib/validation";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    await backend("/email-verification", {
      method: "POST",
      body: await readBody(request, linkSchema),
    }).catch((error) => {
      throw expiredLink(error);
    });
    return json({ verified: true });
  } catch (error) {
    return errorResponse(error);
  }
}
