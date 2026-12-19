import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  readBody,
  requiredToken,
} from "@/lib/server/api";
import { postSchema } from "@/lib/validation";
export async function GET(request: Request) {
  try {
    const incoming = new URL(request.url).searchParams;
    // Forward only the page parameters; FastAPI validates them.
    const query = new URLSearchParams();
    for (const name of ["paged", "limit", "cursor"]) {
      const value = incoming.get(name);
      if (value !== null) query.set(name, value);
    }
    const path = query.size ? "/posts?" + query : "/posts";
    return json(await backend(path, { token: await requiredToken() }));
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
