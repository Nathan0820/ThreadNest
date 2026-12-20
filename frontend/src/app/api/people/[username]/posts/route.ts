import {
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
export async function GET(request: Request, context: Context) {
  try {
    const incoming = new URL(request.url).searchParams;
    // Forward only the page parameters; FastAPI validates them.
    const query = new URLSearchParams();
    for (const name of ["limit", "cursor"]) {
      const value = incoming.get(name);
      if (value !== null) query.set(name, value);
    }
    const path = `/users/${username((await context.params).username)}/posts`;
    return json(
      await backend(query.size ? path + "?" + query : path, {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(memberError(error), true);
  }
}
