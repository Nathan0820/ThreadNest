import {
  assertSameOrigin,
  authenticate,
  backend,
  errorResponse,
  json,
  readBody,
} from "@/lib/server/api";
import { registrationSchema } from "@/lib/validation";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const input = await readBody(request, registrationSchema);
    await backend("/users", { method: "POST", body: input });
    try {
      return await authenticate({
        email: input.email,
        password: input.password,
      });
    } catch {
      return json(
        {
          requiresLogin: true,
          message: "Your account is ready. Sign in to continue.",
        },
        201,
      );
    }
  } catch (error) {
    return errorResponse(error);
  }
}
