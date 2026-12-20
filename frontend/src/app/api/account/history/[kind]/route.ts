import { backend, errorResponse, json, requiredToken } from "@/lib/server/api";
import { historyPath } from "./path";
type Context = { params: Promise<{ kind: string }> };
export async function GET(request: Request, context: Context) {
  try {
    const incoming = new URL(request.url).searchParams;
    // Forward only the page parameters; FastAPI validates them.
    const query = new URLSearchParams();
    for (const name of ["limit", "cursor"]) {
      const value = incoming.get(name);
      if (value !== null) query.set(name, value);
    }
    const path = await historyPath(context);
    return json(
      await backend(query.size ? `${path}?${query}` : path, {
        token: await requiredToken(),
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
