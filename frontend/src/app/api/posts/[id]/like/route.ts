import {
  assertSameOrigin,
  backend,
  errorResponse,
  json,
  postId,
  requiredToken,
} from "@/lib/server/api";
type Context = { params: Promise<{ id: string }> };
// PUT likes, DELETE unlikes. Both are safe to repeat and return the post with its new count.
async function like(
  method: "PUT" | "DELETE",
  request: Request,
  context: Context,
) {
  try {
    assertSameOrigin(request);
    const access = await requiredToken();
    return json(
      await backend(`/posts/${postId((await context.params).id)}/like`, {
        method,
        token: access,
      }),
    );
  } catch (error) {
    return errorResponse(error, true);
  }
}
export const PUT = (request: Request, context: Context) =>
  like("PUT", request, context);
export const DELETE = (request: Request, context: Context) =>
  like("DELETE", request, context);
