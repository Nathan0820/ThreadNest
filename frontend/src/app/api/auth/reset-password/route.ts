import {
  assertSameOrigin,
  authenticate,
  backend,
  errorResponse,
  expiredLink,
  json,
  readBody,
} from "@/lib/server/api";
import { resetSchema } from "@/lib/validation";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const input = await readBody(request, resetSchema);
    let email: string;
    try {
      ({ email } = await backend<{ email: string }>("/password-reset", {
        method: "POST",
        body: input,
      }));
    } catch (error) {
      throw expiredLink(error);
    }
    try {
      return await authenticate({ email, password: input.password });
    } catch {
      return json({ requiresLogin: true }, 200);
    }
  } catch (error) {
    return errorResponse(error);
  }
}
