import {
  ApiError,
  backend,
  errorResponse,
  json,
  requiredToken,
} from "@/lib/server/api";
export async function GET(request: Request) {
  try {
    const incoming = new URL(request.url).searchParams;
    const published = incoming.get("published");
    if (published !== null && !["true", "false"].includes(published))
      throw new ApiError(400, "Choose a valid post filter.");
    // Forward only the filter and page parameters; FastAPI validates the page ones.
    const query = new URLSearchParams();
    for (const name of ["published", "paged", "limit", "cursor"]) {
      const value = incoming.get(name);
      if (value !== null) query.set(name, value);
    }
    const path = query.size ? "/posts/mine?" + query : "/posts/mine";
    return json(await backend(path, { token: await requiredToken() }));
  } catch (error) {
    return errorResponse(error, true);
  }
}
