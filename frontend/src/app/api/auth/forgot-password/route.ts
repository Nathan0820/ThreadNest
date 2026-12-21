import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBody,
} from "@/lib/server/api";
import { recoverySchema } from "@/lib/validation";
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    // The API answers the same for every email, so this never reveals an account.
    await backend("/password-recovery", {
      method: "POST",
      body: await readBody(request, recoverySchema),
    });
    return json({ sent: true }, 202);
  } catch (error) {
    return errorResponse(error);
  }
}
