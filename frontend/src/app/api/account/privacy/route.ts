import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { privacySchema } from "@/lib/validation";
// Switch between a public and a private account. Going public approves every waiting request.
export async function PUT(request: Request) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    const body = await readBody(request, privacySchema);
    return json(
      await backend("/users/me/privacy", { method: "PUT", token, body }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
