import {
  ApiError,
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  memberError,
  requiredToken,
  username,
} from "@/lib/server/api";
type Context = { params: Promise<{ username: string }> };
// PUT approves a follow request, DELETE declines it. Both are safe to repeat.
async function answer(
  method: "PUT" | "DELETE",
  request: Request,
  context: Context,
) {
  try {
    assertSameOrigin(request);
    const token = await requiredToken();
    await backend(
      `/users/me/follow-requests/${username((await context.params).username)}`,
      { method, token },
    );
    return json({ ok: true });
  } catch (error) {
    // The request was cancelled, or answered in another tab.
    if (error instanceof ApiError && error.status === 404 && method === "PUT")
      return json({ message: "That request is no longer waiting." }, 404);
    return errorResponse(memberError(error), true);
  }
}
export const PUT = (request: Request, context: Context) =>
  answer("PUT", request, context);
export const DELETE = (request: Request, context: Context) =>
  answer("DELETE", request, context);
