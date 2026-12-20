import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
// PUT follows, DELETE unfollows. Both are safe to repeat and return the profile with new counts.
async function follow(
  method: "PUT" | "DELETE",
  request: Request,
  context: Context,
) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(
        `/users/${username((await context.params).username)}/follow`,
        { method, token: access },
      ),
    );
  } catch (error) {
    return errorResponse(memberError(error), true);
  }
}
export const PUT = (request: Request, context: Context) =>
  follow("PUT", request, context);
export const DELETE = (request: Request, context: Context) =>
  follow("DELETE", request, context);
