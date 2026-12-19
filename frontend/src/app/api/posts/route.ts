import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { postSchema } from "@/lib/validation";
export async function GET() {
  try {
    return json(await backend("/posts", { token: await requiredToken() }));
  } catch (error) {
    return errorResponse(error, true);
  }
}
export async function POST(request: Request) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend("/posts", {
        method: "POST",
        token: access,
        body: await readBody(request, postSchema),
      }),
      201,
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
